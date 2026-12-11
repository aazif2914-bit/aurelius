"""Local dashboard (stdlib http.server — no framework, stays light).

Routes: / (panel), /api/status, /api/keys (POST set), /api/approvals,
/api/briefing, /api/memory?q=, /api/chat (POST {text}).
Binds localhost only.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .brief import build_briefing
from .config import PROVIDER_NAMES, key_status, set_key
from .keys_hub import test_keys

PAGE = """<!doctype html><meta charset=utf-8><title>AURELIUS</title>
<style>body{font-family:system-ui;background:#0b0e14;color:#dbe4f0;margin:2rem}
input,button,textarea{background:#141b29;color:#dbe4f0;border:1px solid #26334d;border-radius:8px;padding:.5rem}
button{cursor:pointer}pre{white-space:pre-wrap;background:#0f1622;padding:1rem;border-radius:8px}</style>
<h1>AURELIUS — Boss panel</h1>
<pre id=brief>loading…</pre>
<h2>API Keys Hub</h2><div id=keys></div>
<h2>Voice</h2>
<div id=voice></div>
<h2>Autostart</h2>
<div id=autostart>…</div>
<h2>War Room</h2>
<div id=orbwrap style="text-align:center;padding:1rem">
  <canvas id=orb width=220 height=220></canvas>
  <div id=orbstate style="color:#8aa0b8">standby</div>
</div>
<div id=insights>loading systems…</div>
<h2>Ask AURELIUS</h2>
<input id=q size=70 placeholder="ask / command"> <button onclick=ask()>Send</button>
<pre id=out></pre>
<script>
async function j(u,o){const r=await fetch(u,o);return r.json()}
async function load(){
  document.getElementById('brief').textContent=(await j('/api/briefing')).text;
  const ks=(await j('/api/keys')).status;
  document.getElementById('keys').innerHTML=Object.entries(ks).map(([k,v])=>
    `<div>${k}: ${v} <input type=password id="k_${k}" placeholder="paste key"> <button onclick="setk('${k}')">Save</button></div>`).join('');
}
async function setk(k){await j('/api/keys',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider:k,key:document.getElementById('k_'+k).value})});load()}
async function loadvoice(){
  const v=await j('/api/voice');
  document.getElementById('voice').innerHTML=
    `<select id=vsel>${v.profiles.map(p=>`<option ${p===v.current?'selected':''}>${p}</option>`).join('')}</select>
     <button onclick="preview()">▶ Preview</button> <button onclick="setvoice()">Use this voice</button>
     <span>${v.engines}</span>`;
}
async function preview(){
  const p=document.getElementById('vsel').value;
  const r=await j('/api/voice/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile:p})});
  if(r.wav_b64){new Audio('data:audio/wav;base64,'+r.wav_b64).play()}
}
async function setvoice(){const p=document.getElementById('vsel').value;await j('/api/voice/set',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile:p})});loadvoice()}
async function loadautostart(){
  const a=await j('/api/autostart');
  document.getElementById('autostart').innerHTML=
    `Status: <b>${a.registered?'ON — starts at next login':'OFF'}</b> (${a.platform})
     <button onclick="setautostart(true)">Enable autostart</button>
     <button onclick="setautostart(false)">Disable</button>`;
}
async function setautostart(on){await j('/api/autostart/set',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:on})});loadautostart()}
let orbT=0;
function drawOrb(alert){
  const c=document.getElementById('orb'),x=c.getContext('2d');orbT+=0.03;
  x.clearRect(0,0,220,220);
  const base=alert?'#f59e0b':'#34d399', r=58+Math.sin(orbT*2)*5;
  const g=x.createRadialGradient(110,110,10,110,110,r*1.7);
  g.addColorStop(0,base);g.addColorStop(1,'rgba(0,0,0,0)');
  x.fillStyle=g;x.beginPath();x.arc(110,110,r*1.7,0,7);x.fill();
  x.strokeStyle=base;x.lineWidth=3;x.beginPath();x.arc(110,110,r,0,7);x.stroke();
  x.fillStyle='#0b0e14';x.beginPath();x.arc(110,110,r*0.55,0,7);x.fill();
  x.fillStyle=base;x.font='bold 44px system-ui';x.textAlign='center';x.textBaseline='middle';
  x.fillText('A',110,112);
  document.getElementById('orbstate').textContent=alert?'attention — approvals waiting':'all systems nominal';
  requestAnimationFrame(()=>drawOrb(alert));
}
async function loadinsights(){
  const i=await j('/api/insights');
  drawOrb(i.pending_approvals>0);
  const s=i.system||{};
  document.getElementById('insights').innerHTML=
   `<pre>System: ${s.platform||''} · disk free ${s.disk_free_gb||'?'}GB · memory ${JSON.stringify(s.memory||{})}
Proactive: ${(i.proactive||[]).join(' | ')}
Top entities: ${(i.entities||[]).map(e=>e.name+' ×'+e.count).join(', ')}</pre>`;
}
async function ask(){const q=document.getElementById('q').value;document.getElementById('out').textContent='…';const r=await j('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:q})});document.getElementById('out').textContent=r.reply}
load();
loadvoice();
loadautostart();
loadinsights();
</script>"""


def make_handler(brain):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # quiet
            pass

        def _send(self, body, code=200, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json_body(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                return json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                return {}

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                return self._send(PAGE, ctype="text/html; charset=utf-8")
            if u.path == "/api/status":
                m = brain.memory
                return self._send(json.dumps({
                    "facts": m.fact_count(), "knowledge": m.knowledge_count(),
                    "pending_approvals": len(m.pending_approvals()),
                    "watchers": m.list_watchers()}))
            if u.path == "/api/keys":
                return self._send(json.dumps({"status": key_status(), "providers": list(PROVIDER_NAMES)}))
            if u.path == "/api/approvals":
                return self._send(json.dumps({"approvals": brain.memory.pending_approvals()}))
            if u.path == "/api/briefing":
                return self._send(json.dumps({"text": build_briefing(brain.memory)}))
            if u.path == "/api/memory":
                q = parse_qs(u.query).get("q", [""])[0]
                return self._send(json.dumps({"facts": brain.memory.recall(q, limit=30)}))
            if u.path == "/api/keys/test":
                ok, report = test_keys()
                return self._send(json.dumps({"ok": ok, "report": report}))
            if u.path == "/api/insights":
                from .perception import memory_graph, proactive_suggestions
                from .workstation import system_status
                m = brain.memory
                try:
                    graph = memory_graph(m, limit=8)
                except Exception:
                    graph = {"entities": []}
                return self._send(json.dumps({
                    "system": system_status(),
                    "pending_approvals": len(m.pending_approvals()),
                    "proactive": proactive_suggestions(m),
                    "entities": graph.get("entities", [])}))
            if u.path == "/api/autostart":
                from .autostart import status as autostart_status
                return self._send(json.dumps(autostart_status()))
            if u.path == "/api/voice":
                from .voice import available_engines, current_profile, load_profiles
                eng = available_engines()
                return self._send(json.dumps({
                    "profiles": list(load_profiles().keys()),
                    "current": current_profile(),
                    "engines": ", ".join(f"{k}={'ready' if v else 'off'}" for k, v in eng.items())}))
            return self._send(json.dumps({"error": "not found"}), 404)

        def do_POST(self):
            u = urlparse(self.path)
            body = self._json_body()
            if u.path == "/api/keys":
                try:
                    set_key(body.get("provider", ""), body.get("key", ""))
                    return self._send(json.dumps({"status": key_status()}))
                except ValueError as e:
                    return self._send(json.dumps({"error": str(e)}), 400)
            if u.path == "/api/chat":
                text = str(body.get("text") or "")
                return self._send(json.dumps({"reply": brain.handle(text)}))
            if u.path == "/api/approve":
                aid = int(body.get("id") or 0)
                brain.memory.decide(aid, approve=True)
                return self._send(json.dumps({"ok": True}))
            if u.path == "/api/autostart/set":
                from .autostart import set_autostart, status as autostart_status
                ok, msg = set_autostart(bool(body.get("enabled")))
                return self._send(json.dumps({"ok": ok, "message": msg,
                                               "status": autostart_status()}))
            if u.path == "/api/voice/set":
                from .voice import set_default_profile
                ok = set_default_profile(str(body.get("profile") or ""))
                return self._send(json.dumps({"ok": ok}), 200 if ok else 400)
            if u.path == "/api/voice/preview":
                import base64
                from pathlib import Path as _P

                from .voice import SAMPLE_LINE, synthesize
                res = synthesize(SAMPLE_LINE, str(body.get("profile") or "") or None)
                if res.get("ok") and res.get("wav"):
                    data = _P(res["wav"]).read_bytes()
                    return self._send(json.dumps({
                        "ok": True, "engine": res["engine"],
                        "wav_b64": base64.b64encode(data).decode()}))
                return self._send(json.dumps({"ok": False, "error": "no engine available"}), 503)
            return self._send(json.dumps({"error": "not found"}), 404)

    return Handler


def serve(brain, host: str = "127.0.0.1", port: int = 8765) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(brain))
    print(f"AURELIUS dashboard: http://{host}:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


def serve_async(brain, host: str = "127.0.0.1", port: int = 8765):
    """Start the dashboard on a background thread (for `service` mode)."""
    import threading

    server = ThreadingHTTPServer((host, port), make_handler(brain))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server
