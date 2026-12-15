"""A separate, opt-in LAN listener for Zeno's phone browser companion."""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

_LAN = tuple(ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def lan_addresses() -> list[str]:
    addresses = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            # Resolve the default adapter without sending a packet.
            sock.connect(("192.0.2.1", 9))
            addresses.append(sock.getsockname()[0])
    except OSError:
        pass
    try:
        addresses.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return [addr for addr in dict.fromkeys(addresses)
            if any(ipaddress.ip_address(addr) in network for network in _LAN)]


class PhoneCompanion:
    def __init__(self):
        self.server = None
        self.lock = threading.RLock()
        self.chat_slot = threading.Lock()
        self.code = ""
        self.expires = 0.0
        self.tokens: dict[str, dict] = {}
        self.ui = Path(__file__).with_name("ui") / "phone.html"

    def status(self):
        with self.lock:
            return {"active": self.server is not None, "addresses": lan_addresses(),
                    "devices": [{"id": device["id"], "name": device["name"]}
                                for device in self.tokens.values()]}

    def start(self, address=None):
        import qrcode

        addresses = lan_addresses()
        address = address or (addresses[0] if addresses else None)
        if address not in addresses:
            raise ValueError("Connect the PC to Wi-Fi and choose its local address.")
        with self.lock:
            if self.server and self.server.server_address[0] != address:
                raise ValueError("Stop phone access before switching the network adapter.")
            if self.server is None:
                try:
                    self.server = ThreadingHTTPServer((address, 8766), self.handler())
                except OSError as error:
                    raise ValueError("Phone access could not open port 8766 on this adapter.") from error
                threading.Thread(target=self.server.serve_forever, daemon=True, name="zeno-phone").start()
            self.code = secrets.token_urlsafe(24)
            self.expires = time.monotonic() + 180
            url = f"http://{address}:8766/#pair={self.code}"
            image = BytesIO()
            qrcode.make(url).save(image, format="PNG")
            return {"url": url, "qr": base64.b64encode(image.getvalue()).decode(), "expires_s": 180}

    def stop(self):
        with self.lock:
            server, self.server = self.server, None
            self.code = ""
            self.tokens.clear()
        if server is not None:
            server.shutdown()
            server.server_close()

    def forget(self, device_id):
        with self.lock:
            self.tokens = {token: dev for token, dev in self.tokens.items() if dev["id"] != device_id}

    def pair(self, code, name):
        with self.lock:
            valid = (self.server and self.code and time.monotonic() < self.expires
                     and secrets.compare_digest(code.encode("utf-8"), self.code.encode("utf-8")))
            if not valid:
                return None
            if len(self.tokens) >= 8:
                raise ValueError("Forget a device on the PC before adding another.")
            self.code = ""
            token = secrets.token_urlsafe(32)
            self.tokens[self._digest(token)] = {
                "id": secrets.token_hex(8), "name": name.strip()[:48] or "Phone",
            }
            return token

    @staticmethod
    def _digest(token):
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def handler(self):
        companion = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                super().setup()
                self.connection.settimeout(8)

            def log_message(self, *_args):
                pass

            def send_data(self, content, code=200):
                is_json = isinstance(content, dict)
                payload = json.dumps(content).encode() if is_json else content
                self.send_response(code)
                self.send_header("Content-Type", "application/json" if is_json else "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
                self.end_headers()
                self.wfile.write(payload)

            def expected_host(self):
                return f"{self.server.server_address[0]}:{self.server.server_port}"

            def do_GET(self):
                if self.path != "/" or self.headers.get("Host") != self.expected_host():
                    return self.send_data({"error": "Not found."}, 404)
                return self.send_data(companion.ui.read_bytes())

            def do_POST(self):
                host = self.expected_host()
                if self.headers.get("Host") != host or self.headers.get("Origin") != f"http://{host}":
                    return self.send_data({"error": "Open the pairing page directly on your phone."}, 403)
                if self.path not in ("/pair", "/status", "/chat", "/disconnect"):
                    return self.send_data({"error": "Not found."}, 404)
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 8192 or self.headers.get_content_type() != "application/json":
                        raise ValueError
                    body = json.loads(self.rfile.read(length))
                    if not isinstance(body, dict):
                        raise ValueError
                except (ValueError, OSError):
                    return self.send_data({"error": "Invalid request."}, 400)
                if self.path == "/pair":
                    try:
                        token = companion.pair(str(body.get("code", "")), str(body.get("name", "")))
                    except ValueError as error:
                        return self.send_data({"error": str(error)}, 409)
                    return self.send_data({"token": token} if token else
                                          {"error": "Code expired or already used. Generate a new QR on the PC."},
                                          200 if token else 401)
                token = self.headers.get("Authorization", "").removeprefix("Bearer ")
                with companion.lock:
                    device = companion.tokens.get(companion._digest(token))
                if not device:
                    return self.send_data({"error": "Pair this phone again using Add device on the PC."}, 401)
                if self.path == "/status":
                    return self.send_data({"name": device["name"]})
                if self.path == "/disconnect":
                    companion.forget(device["id"])
                    return self.send_data({"ok": True})
                from .conversation import private_input
                from .providers.base import reply_budget
                from .providers.router import call_brain

                message = str(body.get("message", "")).strip()
                if not 0 < len(message) <= 1500 or private_input(message):
                    return self.send_data({"error": "Enter a short message without keys or PINs."}, 400)
                if not companion.chat_slot.acquire(blocking=False):
                    return self.send_data({"error": "Zeno is already answering a phone request."}, 429)
                try:
                    with reply_budget(32):
                        result = call_brain(message, purpose="chat", text_only=True)
                    reply = str(result.get("content") or "").strip()
                except Exception:
                    reply = ""
                finally:
                    companion.chat_slot.release()
                return self.send_data({"reply": reply[:8000]} if reply else
                                      {"error": "Zeno’s model did not answer. Check Connections on the PC."},
                                      200 if reply else 503)

        return Handler
