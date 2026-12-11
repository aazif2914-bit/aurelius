"""Tests: Meta Graph module (mocked HTTP) + browser-profile helpers + IG brain commands."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aurelius import browser_profile, meta_api


class TestMetaApi(unittest.TestCase):
    def test_not_configured_without_token_or_id(self):
        with mock.patch.object(meta_api, "resolve_key", return_value=""), \
             mock.patch.object(meta_api, "load_settings", return_value={"meta": {}}):
            self.assertFalse(meta_api.configured())
            st = meta_api.status()
            self.assertFalse(st["has_token"])

    def test_publish_image_flow(self):
        calls = []

        def fake_post(path, params):
            calls.append((path, params))
            if path.endswith("/media"):
                return {"id": "container1"}
            return {"id": "media1"}

        def fake_get(path, params=None):
            calls.append((path, params))
            return {"permalink": "https://instagram.com/p/xyz/"}

        with mock.patch.object(meta_api, "resolve_key", return_value="tok"), \
             mock.patch.object(meta_api, "_ig_user_id", return_value="1784"), \
             mock.patch.object(meta_api, "_post", side_effect=fake_post), \
             mock.patch.object(meta_api, "_get", side_effect=fake_get):
            res = meta_api.publish_media(image_url="https://x/img.jpg", caption="hi")
        self.assertEqual(res["id"], "media1")
        self.assertEqual(res["permalink"], "https://instagram.com/p/xyz/")
        self.assertEqual(calls[0][1].get("image_url"), "https://x/img.jpg")

    def test_publish_video_polls_container(self):
        sleeps = []

        def fake_post(path, params):
            return {"id": "c2"} if path.endswith("/media") else {"id": "m2"}

        seq = iter([{"status_code": "IN_PROGRESS"}, {"status_code": "FINISHED"}])

        def fake_get(path, params=None):
            if "status_code" in str(params):
                return next(seq)
            return {"permalink": "https://instagram.com/reel/abc/"}

        with mock.patch.object(meta_api, "resolve_key", return_value="tok"), \
             mock.patch.object(meta_api, "_ig_user_id", return_value="1784"), \
             mock.patch.object(meta_api, "_post", side_effect=fake_post), \
             mock.patch.object(meta_api, "_get", side_effect=fake_get):
            res = meta_api.publish_media(video_url="https://x/v.mp4", caption="r",
                                         poll_delay_s=0, sleep=lambda s: sleeps.append(s))
        self.assertEqual(res["id"], "m2")
        self.assertEqual(sleeps, [0])

    def test_publish_requires_media_url(self):
        with mock.patch.object(meta_api, "_ig_user_id", return_value="1"):
            with self.assertRaises(RuntimeError):
                meta_api.publish_media(caption="nothing")


class TestBrowserProfile(unittest.TestCase):
    def test_extract_post_links_dedupes_and_caps(self):
        html = ('<a href="/p/ABC123/"></a><a href="/reel/XYZ789/"></a>'
                '<a href="/p/ABC123/"></a><a href="/p/DEF456/"></a>')
        self.assertEqual(browser_profile.extract_post_links(html, cap=2),
                         ["ABC123", "XYZ789"])
        self.assertEqual(browser_profile.plan_posts(["a", "b", "c"], 2), ["a", "b"])

    def test_has_session_false_without_profile(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            with mock.patch.object(browser_profile, "PROFILE_DIR", Path(td)):
                self.assertFalse(browser_profile.has_session())
            cookies = Path(td) / "Default"
            cookies.mkdir()
            (cookies / "Cookies").write_bytes(b"x" * 10)
            with mock.patch.object(browser_profile, "PROFILE_DIR", Path(td)):
                self.assertTrue(browser_profile.has_session())

    def test_scrape_requires_login(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            from aurelius.memory import Memory
            m = Memory(Path(td) / "m.db")
            with mock.patch.object(browser_profile, "PROFILE_DIR", Path(td) / "nope"):
                res = browser_profile.scrape_account(m, "@someone", cap=3)
            self.assertFalse(res["ok"])
            self.assertEqual(res["reason"], "not_logged_in")
            m.close()


class TestBrainInstagramCommands(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        from aurelius.brain import Brain
        from aurelius.memory import Memory
        self.brain = Brain(Memory(Path(self.tmp.name) / "ig.db"))

    def tearDown(self):
        self.brain.memory.close()
        self.tmp.cleanup()

    def test_connect_prints_steps_and_status(self):
        out = self.brain.handle("instagram connect")
        self.assertIn("long-lived", out)
        with mock.patch("aurelius.meta_api.configured", return_value=False), \
             mock.patch("aurelius.browser_profile.has_session", return_value=False):
            out = self.brain.handle("instagram status")
        self.assertIn("not logged in", out)
        self.assertIn("not configured", out)

    def test_post_requires_meta_connection(self):
        with mock.patch("aurelius.meta_api.configured", return_value=False):
            out = self.brain.handle("instagram post https://x/i.jpg | hello")
        self.assertIn("isn't connected", out)
        self.assertEqual(self.brain.memory.pending_approvals(), [])

    def test_post_queues_approval_when_connected(self):
        with mock.patch("aurelius.meta_api.configured", return_value=True):
            out = self.brain.handle("instagram post https://x/i.jpg | hello")
        self.assertIn("Approval #", out)
        pending = self.brain.memory.pending_approvals()
        self.assertEqual(pending[0]["kind"], "post_social")
        payload = json.loads(pending[0]["payload"])
        self.assertEqual(payload["image_url"], "https://x/i.jpg")

    def test_approved_post_publishes_via_meta(self):
        with mock.patch("aurelius.meta_api.configured", return_value=True):
            self.brain.handle("instagram post https://x/v.mp4 | reel time")
        aid = self.brain.memory.pending_approvals()[0]["id"]
        # decide() is called inside handle for "approve N" — simulate via command
        with mock.patch("aurelius.meta_api.publish_media",
                        return_value={"id": "m9", "permalink": "https://instagram.com/reel/z/"}) as pub:
            out = self.brain.handle(f"approve {aid}")
        self.assertIn("Posted to your Instagram", out)
        self.assertEqual(pub.call_args.kwargs.get("video_url"), "https://x/v.mp4")


if __name__ == "__main__":
    unittest.main()
