"""Video-to-website pipeline: learn + frames + vision + generate (mocked seams)."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from zeno import video_build
from zeno.brain import Brain
from zeno.memory import Memory

URL = "https://www.youtube.com/watch?v=abc12345678"
HTML = "<!DOCTYPE html><html><head><title>Cafe</title></head><body>Hi</body></html>"


class VideoBuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)
        self.memory = Memory(self.root / "vb.db")
        self.brain = Brain(self.memory)
        self.brain.voice_on = False

    def tearDown(self):
        self.memory.close()
        self.tmp.cleanup()

    def _wait_job_done(self, timeout=8.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            job = video_build.last_job()
            if job["status"] in ("done", "failed", "partial"):
                return job
            time.sleep(0.05)
        return video_build.last_job()

    def test_watch_and_build_pipeline(self):
        thumb = self.root / "thumb.jpg"
        thumb.write_bytes(b"\xff\xd8\xff" + b"x" * 6000)
        with mock.patch.object(video_build, "DATA_DIR", self.root), \
             mock.patch("zeno.learning.learn_youtube_video",
                        return_value={"new": True, "facts": 3, "id": "abc12345678"}), \
             mock.patch("zeno.learning._yt_video_meta", return_value=("My Cafe Tour", "")), \
             mock.patch("zeno.learning._yt_transcript",
                        return_value="We designed a dark cafe site with a big hero."), \
             mock.patch.object(video_build, "extract_frames", return_value=[thumb]), \
             mock.patch.object(video_build, "describe_frame",
                               return_value="- dark hero, big title, warm accent"), \
             mock.patch.object(video_build, "generate_site_html", return_value=HTML) as gen:
            result = video_build.watch_and_build(self.memory, URL)
        self.assertTrue(result["ok"])
        self.assertEqual(result["via"], "llm")
        index = Path(result["path"])
        self.assertTrue(index.is_file())
        self.assertIn("<html", index.read_text(encoding="utf-8").lower())
        self.assertIn("My Cafe Tour", gen.call_args[0][0])

    def test_watch_and_build_template_fallback(self):
        forged = self.root / "sites" / "x" / "index.html"
        forged.parent.mkdir(parents=True)
        forged.write_text("<html>template</html>", encoding="utf-8")
        with mock.patch.object(video_build, "DATA_DIR", self.root), \
             mock.patch("zeno.learning.learn_youtube_video",
                        return_value={"new": True, "facts": 1, "id": "abc12345678"}), \
             mock.patch("zeno.learning._yt_video_meta", return_value=("Title Here", "")), \
             mock.patch("zeno.learning._yt_transcript", return_value=""), \
             mock.patch.object(video_build, "extract_frames", return_value=[]), \
             mock.patch.object(video_build, "generate_site_html", return_value=""), \
             mock.patch.object(video_build, "_template_fallback",
                               return_value={"path": str(forged)}):
            result = video_build.watch_and_build(self.memory, URL)
        self.assertTrue(result["ok"])
        self.assertEqual(result["via"], "template")

    def test_build_website_llm_fallback_when_no_cli(self):
        with mock.patch.object(video_build, "DATA_DIR", self.root), \
             mock.patch("zeno.devtools.run_dev_task",
                        return_value={"ok": False, "detail": "no cli"}), \
             mock.patch.object(video_build, "generate_site_html", return_value=HTML):
            result = video_build.build_website("My Cafe", self.memory)
        self.assertTrue(result["ok"])
        self.assertEqual(result["via"], "llm")
        self.assertTrue(Path(result["path"]).is_file())

    def test_brain_watch_and_build_ack_opens_preview(self):
        (self.root / "index.html").write_text("<html>Preview</html>", encoding="utf-8")
        with mock.patch.object(video_build, "watch_and_build",
                               return_value={"ok": True, "path": str(self.root / "index.html"),
                                             "url": (self.root / "index.html").as_uri(),
                                             "title": "My Cafe Tour", "detail": "ready"}), \
             mock.patch("webbrowser.open", return_value=True) as opener:
            out = self.brain.handle(f"watch and build {URL}")
            self.assertIn("Website draft job", out)
            job = self._wait_job_done()
        self.assertEqual(job["status"], "done")
        opener.assert_called_once()

    def test_brain_build_website_ack(self):
        (self.root / "index.html").write_text("<html>Preview</html>", encoding="utf-8")
        with mock.patch.object(video_build, "build_website",
                               return_value={"ok": True, "path": str(self.root / "index.html"),
                                             "url": (self.root / "index.html").as_uri(),
                                             "title": "my cafe", "detail": "ready"}), \
             mock.patch("webbrowser.open", return_value=True):
            out = self.brain.handle("build a website for my cafe")
            self.assertIn("building a website for 'my cafe'", out)
            job = self._wait_job_done()
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["kind"], "build-website")

    def test_watch_and_learn_native_gemini(self):
        clip = self.root / "clip.mp4"
        clip.write_bytes(b"\x00" * 5000)
        with mock.patch.object(video_build, "DATA_DIR", self.root), \
             mock.patch("zeno.learning.learn_youtube_video",
                        return_value={"new": True, "facts": 2, "id": "abc12345678"}), \
             mock.patch("zeno.learning._yt_video_meta", return_value=("Python Loops", "")), \
             mock.patch("zeno.learning._yt_transcript", return_value="for loops iterate items"), \
             mock.patch.object(video_build, "_download_video", return_value=clip), \
             mock.patch.object(video_build, "_prepare_clip", return_value=clip), \
             mock.patch.object(video_build, "resolve_key", return_value="fake-gemini-key"), \
             mock.patch("zeno.providers.direct.call_direct_video",
                        return_value={"content": "[0:05] Code editor shows for loop syntax."}) as vid_call:
            result = video_build.watch_and_learn(self.memory, URL)
        vid_call.assert_called_once()
        self.assertTrue(result["ok"])
        self.assertEqual(result["via"], "gemini-video")
        self.assertTrue(self.memory.recall("for loop syntax"))

    def test_watch_and_learn_fallback_frames(self):
        clip = self.root / "clip.mp4"
        clip.write_bytes(b"\x00" * 5000)
        thumb = self.root / "thumb.jpg"
        thumb.write_bytes(b"\xff\xd8\xff" + b"x" * 6000)
        with mock.patch.object(video_build, "DATA_DIR", self.root), \
             mock.patch("zeno.learning.learn_youtube_video",
                        return_value={"new": True, "facts": 1, "id": "abc12345678"}), \
             mock.patch("zeno.learning._yt_video_meta", return_value=("Python Loops", "")), \
             mock.patch("zeno.learning._yt_transcript", return_value="loops explained"), \
             mock.patch.object(video_build, "_download_video", return_value=clip), \
             mock.patch.object(video_build, "_prepare_clip", return_value=clip), \
             mock.patch.object(video_build, "resolve_key", return_value=""), \
             mock.patch("zeno.providers.opencode_service.call_service",
                        side_effect=Exception("service cannot see video")), \
             mock.patch.object(video_build, "extract_frames", return_value=[thumb]), \
             mock.patch.object(video_build, "describe_frame",
                               return_value="- dark UI with code on screen"):
            result = video_build.watch_and_learn(self.memory, URL)
        self.assertTrue(result["ok"])
        self.assertEqual(result["via"], "frames")
        self.assertTrue(self.memory.recall("code on screen"))

    def test_brain_watch_and_learn_ack(self):
        with mock.patch.object(video_build, "watch_and_learn",
                               return_value={"ok": True, "title": "Python Loops",
                                             "via": "frames", "path": "",
                                             "detail": "learned via frames",
                                             "speak": "Learned, Boss: Python Loops."}):
            out = self.brain.handle(f"watch and learn {URL}")
            self.assertIn("Video notes job", out)
            job = self._wait_job_done()
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["kind"], "watch-and-learn")

    def test_gemini_video_payload_shape(self):
        from zeno.providers import direct as direct_mod

        resp = mock.Mock(status_code=200)
        resp.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "timestamped notes"}]}}]}
        with mock.patch.object(direct_mod, "resolve_key", return_value="k"), \
             mock.patch.object(direct_mod.requests, "post", return_value=resp) as post:
            result = direct_mod.call_direct_video("learn this", "QUFBQQ==")
        self.assertEqual(result["content"], "timestamped notes")
        self.assertEqual(result["via"], "direct-gemini-video")
        parts = post.call_args.kwargs["json"]["contents"][0]["parts"]
        self.assertEqual(parts[1]["inline_data"],
                         {"mime_type": "video/mp4", "data": "QUFBQQ=="})

    def test_video_title_falls_back_to_ytdlp(self):
        fake = mock.Mock(stdout='{"title": "Real Title From YT-DLP"}', returncode=0)
        with mock.patch("zeno.learning._yt_video_meta", return_value=("", "")), \
             mock.patch.object(video_build.subprocess, "run", return_value=fake), \
             mock.patch.object(video_build.shutil, "which", return_value="yt-dlp"):
            self.assertEqual(video_build._video_title(URL, "abc12345678"),
                             "Real Title From YT-DLP")

    def test_research_stores_sources(self):
        rows = [{"title": "Best earbuds 2026", "url": "https://example.com/a",
                 "snippet": "Battery life tested at 30 hours."},
                {"title": "Earbuds guide", "url": "https://example.com/b",
                 "snippet": "ANC compared."}]
        with mock.patch("zeno.brain.scout", return_value=rows):
            out = self.brain.handle("research wireless earbuds")
        self.assertIn("Research done", out)
        self.assertTrue(self.memory.recall("Battery life tested"))
        self.assertTrue(self.memory.recall("ANC compared"))

    def test_explain_youtube_short_watches_and_explains(self):
        short_url = "https://www.youtube.com/shorts/dQw4w9WgXcQ"
        with mock.patch.object(video_build, "watch_and_learn",
                               return_value={"ok": True, "title": "Quick Demo Short", "coverage": "Captions", "facts": 1}), \
             mock.patch.object(self.memory, "facts_by_source",
                               return_value=[{"text": "Shows a 30-second automation tip."}]), \
             mock.patch.object(video_build, "call_brain",
                               return_value={"content": "This Short shows a quick 30-second automation trick."}):
            reply = self.brain.handle(f"explain this youtube short {short_url}")
        self.assertIn("automation trick", reply)
        self.assertIn("Quick Demo Short", reply)
