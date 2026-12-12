"""Desktop shell: launch the dashboard in one native ZENO window.

The HTTP server still runs behind the scenes on an ephemeral localhost port
(never a fixed, user-facing URL), but the operator only sees a single app
window — no separate Chrome tab. When pywebview or its WebView2 runtime is
unavailable, this falls back to serving the same dashboard in the browser.
"""
from __future__ import annotations

import threading

from .config import ASSET_ROOT
from .dashboard import serve_async

TITLE = "ZENO"
DEFAULT_SIZE = (1280, 820)
MIN_SIZE = (900, 600)


def _safe_shutdown(server) -> None:
    try:
        server.shutdown()
    except Exception:
        pass
    try:
        server.server_close()
    except Exception:
        pass


def _wait_forever(server) -> int:
    """Fallback when no desktop runtime exists: keep serving until Ctrl+C."""
    print(f"ZENO dashboard: http://127.0.0.1:{server.server_port}  (Ctrl+C to stop)")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        _safe_shutdown(server)
    return 0


def _start_scheduler_thread(brain) -> None:
    from .scheduler import daemon

    threading.Thread(
        target=daemon,
        kwargs={"memory": brain.memory, "interval_s": 60, "brain": brain},
        daemon=True,
    ).start()


def _icon_path() -> str | None:
    icon = ASSET_ROOT / "assets" / "zeno.ico"
    return str(icon) if icon.exists() else None


def run_desktop(brain, *, width: int = DEFAULT_SIZE[0], height: int = DEFAULT_SIZE[1],
                start_scheduler: bool = True, _webview=None) -> int:
    """Serve the dashboard inside one native window; block until it closes."""
    if start_scheduler:
        _start_scheduler_thread(brain)
    server = serve_async(brain, port=0)  # ephemeral port: nothing for the user to type
    url = f"http://127.0.0.1:{server.server_port}/"

    webview = _webview
    if webview is None:
        try:
            import webview
        except Exception as exc:  # noqa: BLE001 - desktop shell is optional
            print(f"Desktop window unavailable ({exc}); opening the browser dashboard instead.")
            return _wait_forever(server)
    if webview is False:
        return _wait_forever(server)

    try:
        window = webview.create_window(
            TITLE, url,
            width=width, height=height, min_size=MIN_SIZE,
            background_color="#090e13", text_select=True,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Desktop window could not start ({exc}); opening the browser dashboard instead.")
        return _wait_forever(server)
    if window is None:
        return _wait_forever(server)

    def _on_closed():
        threading.Thread(target=_safe_shutdown, args=(server,), daemon=True).start()

    try:
        window.events.closed += _on_closed
    except Exception:
        pass
    try:
        webview.start(debug=False, icon=_icon_path())
    finally:
        _safe_shutdown(server)
    return 0
