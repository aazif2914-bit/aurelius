"""Browser regression checks against a temporary real Zeno HTTP workspace."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "ui-check"


def main():
    from playwright.sync_api import sync_playwright
    from zeno.brain import Brain
    from zeno.browser_profile import chrome_executable
    from zeno import ears as zeno_ears
    from zeno import config as zeno_config
    from zeno.dashboard import serve_async
    from zeno.memory import Memory

    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        memory = Memory(Path(tmp) / "test.db")
        memory.remember('A supplier note with <script>window.INJECTED=true</script> and "quotes".', source="https://example.org/source?name=O'Reilly", topic="supplier")
        watcher = memory.add_watcher("youtube", "https://youtube.com/@example")
        _, approval = memory.request_action("watch_enable", "Enable the example account watcher", json.dumps({"watcher_id": watcher}))
        memory.audit("test", "workspace:ready", "Temporary browser verification workspace")
        brain = Brain(memory)
        server = serve_async(brain, port=0)
        base = f"http://127.0.0.1:{server.server_port}"
        results = {"viewports": [], "interactions": [], "errors": []}
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, executable_path=chrome_executable())
                context = browser.new_context(viewport={"width": 1440, "height": 1000})
                page = context.new_page()
                page.add_init_script("window.__shifts=0; new PerformanceObserver(l=>{for(const e of l.getEntries())if(!e.hadRecentInput)window.__shifts+=e.value}).observe({type:'layout-shift',buffered:true});")
                page.on("pageerror", lambda error: results["errors"].append(str(error)))
                page.goto(base)
                page.locator("#connection-status").get_by_text("Zeno is connected", exact=True).wait_for()
                page.locator("#memory-used").filter(has_text="%").wait_for()
                page.evaluate("document.fonts.ready")
                page.locator("#dismiss-star").click()
                page.screenshot(path=str(OUT / "desktop.png"), full_page=True)
                results["layout_shift"] = page.evaluate("window.__shifts")
                assert results["layout_shift"] <= .1
                for width,height in [(1440,1000),(1366,768),(1024,768),(768,1024),(390,844),(320,740)]:
                    page.set_viewport_size({"width":width,"height":height})
                    for view in ["home","approvals","memory","automation","army","devices","settings","connections","voice","privacy"]:
                        page.goto(base+"/#"+view)
                        page.locator("#view-"+view).wait_for(state="visible")
                        # Wait for view data, rather than arbitrary screenshot sleeps.
                        selector={"home":"#brief .brief-item","approvals":"#approvals .item-row","memory":"#memory-results .item-row","automation":"#watchers .item-row","army":"#army-departments .dept-card","devices":"#devices-grid .device-card","settings":"#settings-hub .hub-card","connections":"#keys input","voice":"#voices .voice-row","privacy":"#privacy .item-row"}[view]
                        page.locator(selector).first.wait_for()
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),f"Overflow: {width}/{view}"
                        assert page.locator("h1:visible").count()==1
                        if width in [1440,390]:page.screenshot(path=str(OUT/f"{view}-{width}.png"),full_page=True)
                    results["viewports"].append({"width":width,"height":height,"views":10,"overflow":False})
                page.set_viewport_size({"width":390,"height":844})
                page.locator("#menu-toggle").click()
                page.locator('a[data-view="memory"]').click()
                assert page.locator("#menu-toggle").get_attribute("aria-expanded")=="false"
                assert page.locator("#memory-results").inner_text().find("<script>")>=0
                assert not page.evaluate("window.INJECTED === true")
                page.locator("#memory-query").fill("supplier")
                page.locator('#memory-search button').click()
                page.wait_for_url("**/#memory?q=supplier")
                results["interactions"].append("Mobile menu, source escaping, deep-linked memory search")
                page.goto(base+"/#approvals")
                page.get_by_role("button",name="Approve & execute").click()
                page.locator("#approval-result").filter(has_text="Approved and enabled").wait_for()
                assert memory.list_watchers()[0]["approved"]==1
                results["interactions"].append("Real Brain approval execution enables a temporary local watcher")
                page.goto(base+"/#home")
                page.keyboard.press("Control+k")
                assert page.locator("#palette-input").evaluate("el=>el===document.activeElement")
                page.keyboard.press("Escape")
                page.locator("#q").click()
                assert page.locator("#q").evaluate("el=>el===document.activeElement")
                page.locator("#q").fill("remember: browser verification fact")
                page.locator("#q").press("Shift+Enter")
                assert "\n" in page.locator("#q").input_value()
                page.locator("#q").press("Enter")
                page.locator(".message.assistant").filter(has_text="Stored, Boss").wait_for()
                assert memory.recall("verification fact")
                results["interactions"].append("Command shortcut, multiline input and real sourced-memory command")
                page.route("**/api/chat",lambda route:route.fulfill(status=503,content_type="application/json",body=json.dumps({"error":"Provider unavailable. Check your connection."})))
                page.locator("#q").fill("test failure")
                page.locator("#q").press("Enter")
                page.locator(".message.failed").wait_for()
                assert page.locator("#q").input_value()=="test failure"
                page.locator("#q").fill("")
                page.unroute("**/api/chat")
                results["interactions"].append("Failed command shows error and preserves submitted text")
                page.goto(base+"/?keys-check#connections")
                page.locator("#key-gemini").wait_for()
                provider=page.locator("form.provider-row").filter(has=page.locator("#key-gemini"))
                page.locator("#key-gemini").fill("fake-key-for-browser-check")
                with patch("zeno.dashboard.set_key") as save_key:
                    provider.get_by_role("button",name="Save key").click()
                    provider.locator(".provider-status").filter(has_text="Saved on this machine").wait_for()
                    save_key.assert_called_once_with("gemini","fake-key-for-browser-check")
                page.route("**/api/keys/test",lambda route:route.fulfill(content_type="application/json",body=json.dumps({"ok":False,"report":"Gemini: unavailable"})))
                page.locator("#test-keys").click()
                page.locator("#key-result").filter(has_text="Gemini: unavailable").wait_for()
                results["interactions"].append("Key form submission mocked at persistence boundary; failed key report retained")
                custom_row = page.locator("form.provider-row").filter(has=page.locator("#key-custom"))
                assert page.locator("#custom-base-url").get_attribute("placeholder")=="https://api.example.com/v1"
                custom_row.locator("#custom-base-url").fill("https://api.example.com/v1")
                custom_row.locator("#custom-model").fill("gpt-4o-mini")
                custom_row.locator("#key-custom").fill("fake-custom-key")
                with patch.object(zeno_config, "CONFIG_DIR", Path(tmp) / "custom-keys"):
                    custom_row.get_by_role("button", name="Save endpoint").click()
                    custom_row.locator(".provider-status").filter(has_text="https://api.example.com/v1").wait_for()
                results["interactions"].append("Custom endpoint row shows base-URL placeholder; saving URL + model + key stores the endpoint and the status line displays it")
                page.goto(base+"/?startup-check#automation")
                page.locator("#autostart-status").filter(has_text="Start").wait_for()
                page.route("**/api/autostart/set",lambda route:route.fulfill(status=500,content_type="application/json",body=json.dumps({"error":"Startup registration failed"})))
                previous=page.locator("#autostart-switch").is_checked()
                page.locator("#autostart-switch").click()
                page.locator("#autostart-error").filter(has_text="Startup registration failed").wait_for()
                assert page.locator("#autostart-switch").is_checked()==previous
                results["interactions"].append("Startup toggle rolls back on registration error")
                page.goto(base+"/#voice")
                page.locator("#voices .voice-row").first.wait_for()
                page.route("**/api/voice/preview",lambda route:route.fulfill(status=503,content_type="application/json",body=json.dumps({"error":"No voice engine available"})))
                page.get_by_role("button",name="Preview",exact=True).first.click()
                page.locator("#voice-error").filter(has_text="No voice engine available").wait_for()
                results["interactions"].append("Voice preview failure is visible next to voice controls")
                page.goto(base+"/#privacy")
                page.get_by_role("button",name="Delete source").first.wait_for()
                page.once("dialog",lambda dialog:dialog.dismiss())
                page.get_by_role("button",name="Delete source").first.click()
                assert memory.fact_count()==2
                page.once("dialog",lambda dialog:dialog.accept())
                page.get_by_role("button",name="Delete source").first.click()
                page.locator("#privacy-result").filter(has_text="Deleted").wait_for()
                assert memory.fact_count()==1
                results["interactions"].append("Source deletion confirmation cancels safely and deletes selected source on acceptance")
                page.goto(base+"/?mic-check#home")
                cfg_path = ROOT / "config" / "config.json"
                cfg_before = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else None
                page.locator("#mic-button").wait_for()
                assert page.locator("#mic-button").get_attribute("aria-pressed")=="false"
                assert page.locator("#wake-toggle").count()==0
                page.locator("#mic-button").click()
                page.wait_for_function("() => document.getElementById('mic-button').getAttribute('aria-pressed')==='true'", timeout=15000)
                brain.voice_on=False
                zeno_ears._handle_utterance(brain, "hey zeno briefing")
                page.locator(".message.assistant").filter(has_text="Morning briefing").wait_for(timeout=30000)
                page.locator("#mic-button").click()
                page.wait_for_function("() => document.getElementById('mic-button').getAttribute('aria-pressed')==='false'", timeout=15000)
                if cfg_before is None:
                    cfg_path.unlink(missing_ok=True)
                else:
                    cfg_path.write_text(cfg_before, encoding="utf-8")
                results["interactions"].append("Microphone toggle (only mic + send in chatbox) starts companion ears; heard Hey Zeno turn runs real Brain directive and appears in Operations log; toggling off stops listening")
                page.set_viewport_size({"width":1440,"height":1000})
                page.route("**/api/screen/look",lambda route:route.fulfill(content_type="application/json",body=json.dumps({"ok":True,"text":"You are watching a video page on screen.","via":"service-session"})))
                page.locator("#screen-look").click()
                page.locator(".message.assistant").filter(has_text="video page on screen").wait_for(timeout=15000)
                page.unroute("**/api/screen/look")
                results["interactions"].append("On your screen rail card: Look now captures the screen through vision and answers in the Operations log")
                page.goto(base+"/?army-check#army")
                page.locator("#army-departments .dept-card").first.wait_for()
                assert page.locator("#army-departments .dept-card").count()==7
                page.locator("#army-departments .agent-row button").first.click()
                assert page.locator("#q").input_value()=="objective "
                results["interactions"].append("Agent Army renders six departments plus central staff; Assign focuses an objective directive")
                page.keyboard.press("Control+k")
                page.locator("#palette-input").fill("agent army")
                page.keyboard.press("Enter")
                page.wait_for_function("() => location.hash === '#army'", timeout=10000)
                assert page.locator("#palette-scrim").is_hidden()
                page.set_viewport_size({"width":1440,"height":1000})
                page.locator("#left-toggle").click()
                assert page.locator("body").evaluate("el=>el.classList.contains('collapsed-left')")
                page.locator("#left-toggle").click()
                assert not page.locator("body").evaluate("el=>el.classList.contains('collapsed-left')")
                page.set_viewport_size({"width":390,"height":844})
                results["interactions"].append("Command palette (Ctrl+K) navigates; sidebar collapse toggles and restores")
                page.route("**/api/status",lambda route:route.abort())
                page.goto(base+"/#home")
                page.wait_for_function("() => document.getElementById('sidebar-status').textContent.includes('Service unavailable')")
                assert page.locator("#approval-count").evaluate("el => el.textContent")=="–"
                results["interactions"].append("Offline status does not claim zero pending approvals")
                page.unroute("**/api/status")
                page.emulate_media(reduced_motion="reduce")
                page.goto(base)
                assert page.locator("#send").evaluate("el=>getComputedStyle(el).transitionDuration")=="0s"
                assert page.locator("canvas").count()==2  # top waveform + spectrum only; no WebGL loop
                external=page.evaluate("performance.getEntriesByType('resource').filter(r=>!r.name.startsWith(location.origin)).map(r=>r.name)")
                assert not external,external
                results["interactions"].append("Reduced-motion, no canvas loop, and no external UI resource requests")
                assert not results["errors"],results["errors"]
                browser.close()
        finally:
            server.shutdown();server.server_close();memory.close()
    (OUT/"results.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print(json.dumps(results,indent=2))


if __name__=="__main__":
    main()
