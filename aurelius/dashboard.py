"""Local dashboard (stdlib http.server — no framework, stays light).

Routes: / (panel), /assets/logo.png, /api/status, /api/keys (POST set),
/api/keys/test, /api/approvals, /api/approve|deny (executes via Brain),
/api/briefing, /api/memory?q=, /api/insights, /api/privacy(+purge),
/api/audit, /api/autostart(+set), /api/voice(+set/preview), /api/chat.
Binds localhost only.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .brief import build_briefing
from .config import PROVIDER_NAMES, ROOT, key_status, set_key
from .keys_hub import test_keys

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AURELIUS — Command Center</title>
<style>
:root{--bg:#070b12;--panel:#0e1622;--panel2:#111c2d;--line:#22334d;--txt:#e2ebf7;--dim:#8aa0b8;--acc:#34d399;--amber:#f59e0b;--red:#f87171}
*{box-sizing:border-box} body{margin:0;font-family:system-ui,Segoe UI,Roboto,sans-serif;background:radial-gradient(1200px 600px at 70% -10%,#10261d 0%,var(--bg) 55%);color:var(--txt)}
a{color:var(--acc)} button{cursor:pointer;background:#16263d;color:var(--txt);border:1px solid var(--line);border-radius:9px;padding:.45rem .8rem;font-weight:600}
button:hover{border-color:var(--acc)} button.primary{background:var(--acc);color:#04120b;border:none} button.danger:hover{border-color:var(--red);color:var(--red)}
input,select,textarea{background:#0a1220;color:var(--txt);border:1px solid var(--line);border-radius:9px;padding:.5rem .7rem}
pre{white-space:pre-wrap;background:#0a1220;border:1px solid #16263d;padding:1rem;border-radius:12px;line-height:1.55}
.layout{display:grid;grid-template-columns:230px 1fr;min-height:100vh}
aside{background:rgba(10,18,32,.85);border-right:1px solid var(--line);padding:1.1rem .8rem;position:sticky;top:0;height:100vh;display:flex;flex-direction:column;gap:.4rem}
.brand{display:flex;align-items:center;gap:.6rem;padding:.2rem .4rem 1rem}
.brand img{width:44px;height:44px;border-radius:12px}
.brand b{font-size:1.05rem;letter-spacing:.12em} .brand small{display:block;color:var(--dim);letter-spacing:0;font-size:.68rem}
nav button{display:block;width:100%;text-align:left;background:transparent;border:1px solid transparent;padding:.55rem .7rem;border-radius:9px;color:var(--dim)}
nav button:hover{color:var(--txt)} nav button.on{background:#12283f;color:var(--acc);border-color:var(--line)}
.sidefoot{margin-top:auto;color:var(--dim);font-size:.75rem;line-height:1.5;padding:.4rem}
.pill{display:inline-block;width:9px;height:9px;border-radius:50%;background:#64748b;margin-right:.35rem;vertical-align:middle}
.pill.ok{background:var(--acc);box-shadow:0 0 8px var(--acc)} .pill.warn{background:var(--amber);box-shadow:0 0 8px var(--amber)}
main{padding:1.2rem 1.4rem 3rem;max-width:1180px;width:100%;margin:0 auto}
.tabpage{display:none} .tabpage.on{display:block;animation:fade .25s ease}
@keyframes fade{from{opacity:0;transform:translateY(4px)}to{opacity:1}}
h1{font-size:1.35rem;margin:.2rem 0 1rem;letter-spacing:.04em} h2{font-size:1rem;color:var(--dim);text-transform:uppercase;letter-spacing:.14em;margin:1.4rem 0 .6rem}
.card{background:linear-gradient(180deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:16px;padding:1rem 1.1rem}
.grid{display:grid;gap:1rem} .stats{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}
.stat b{font-size:1.5rem;display:block} .stat span{color:var(--dim);font-size:.78rem;text-transform:uppercase;letter-spacing:.1em}
#starnotice{display:flex;gap:.8rem;align-items:center;justify-content:space-between;background:linear-gradient(90deg,#123524,#0f1622);border:1px solid var(--acc);border-radius:14px;padding:.7rem 1rem;margin-bottom:1rem}
#starnotice a{font-weight:700;text-decoration:none} #starnotice button{background:var(--acc);color:#04120b;border:none}
.keygrid{grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}
.keycard label{font-weight:700;text-transform:capitalize;display:flex;align-items:center}
.keycard .row{display:flex;gap:.4rem;margin-top:.55rem} .keycard input{flex:1;min-width:0}
.voicegrid{grid-template-columns:repeat(auto-fit,minmax(210px,1fr))}
.vcard{text-align:left;padding:.9rem} .vcard.on{border-color:var(--acc);box-shadow:inset 0 0 0 1px var(--acc)}
.vcard b{display:block;margin-bottom:.3rem} .vcard small{color:var(--dim)}
.appr{border-left:4px solid var(--amber)} .appr .row{display:flex;gap:.5rem;margin-top:.6rem;flex-wrap:wrap}
table{width:100%;border-collapse:collapse;font-size:.88rem} td,th{padding:.4rem .5rem;border-bottom:1px solid #16263d;text-align:left}
.chips{display:flex;gap:.45rem;flex-wrap:wrap;margin:.5rem 0} .chips button{font-weight:500;color:var(--dim)}
#orbwrap{text-align:center} #orbstate{color:var(--dim);letter-spacing:.18em;text-transform:uppercase;font-size:.72rem;margin-top:.2rem}
.switch{position:relative;width:52px;height:28px;flex:none} .switch input{opacity:0}
.switch i{position:absolute;inset:0;background:#26334d;border-radius:999px;transition:.2s;cursor:pointer}
.switch i:before{content:'';position:absolute;width:22px;height:22px;border-radius:50%;background:#94a3b8;top:3px;left:3px;transition:.2s}
.switch input:checked + i{background:#14532d} .switch input:checked + i:before{transform:translateX(24px);background:var(--acc)}
@media(max-width:820px){.layout{grid-template-columns:1fr}aside{position:static;height:auto}nav{display:flex;overflow-x:auto}nav button{width:auto;white-space:nowrap}}
</style></head><body>
<div class="layout">
<aside>
  <div class="brand"><img src="/assets/logo.png" alt="AURELIUS"><div><b>AURELIUS</b><small>COMMAND CENTER</small></div></div>
  <nav id="tabs">
    <button data-tab="overview" class="on">◉ Overview</button>
    <button data-tab="approvals">⚑ Approvals <span id="apprcount"></span></button>
    <button data-tab="keys">⚿ API Keys Hub</button>
    <button data-tab="voice">♪ Voice</button>
    <button data-tab="automation">⏱ Automation</button>
    <button data-tab="privacy">🛡 Audit &amp; Privacy</button>
    <button data-tab="ask">✦ Ask AURELIUS</button>
  </nav>
  <div class="sidefoot" id="sidefoot">booting…</div>
</aside>
<main>
<h1 id="pagetitle">Overview</h1>
<div id="starnotice" style="display:none">
  <span>⭐ Enjoying AURELIUS? <a href="https://github.com/aazif2914-bit/aurelius" target="_blank" rel="noopener" onclick="starDone()">Star it on GitHub</a> — it helps the project grow.</span>
  <span><button onclick="starDone()">Star ★</button> <button onclick="dismissStar()" style="background:#26334d;color:#dbe4f0">Dismiss</button></span>
</div>

<section class="tabpage on" data-page="overview">
  <div class="grid stats">
    <div class="card stat"><b id="st-facts">–</b><span>Memory facts</span></div>
    <div class="card stat"><b id="st-knowledge">–</b><span>Learned items</span></div>
    <div class="card stat"><b id="st-watchers">–</b><span>Watchers</span></div>
    <div class="card stat"><b id="st-approvals">–</b><span>Approvals waiting</span></div>
    <div class="card stat"><b id="st-disk">–</b><span>Disk free</span></div>
    <div class="card stat"><b id="st-mem">–</b><span>Memory used</span></div>
  </div>
  <h2>War Room</h2>
  <div class="card" id="orbwrap"><canvas id="orb" width="250" height="250"></canvas><div id="orbstate">standby</div></div>
  <h2>Briefing</h2><pre id="brief">loading…</pre>
  <h2>Systems Insights</h2><pre id="insights">loading systems…</pre>
  <canvas id="spark" width="720" height="90" style="width:100%;background:#0a1220;border:1px solid #16263d;border-radius:12px"></canvas>
</section>

<section class="tabpage" data-page="approvals">
  <p style="color:var(--dim)">Important actions wait here. Approve executes it; Deny kills it. Everything is audit-logged.</p>
  <div class="grid" id="approvals" style="grid-template-columns:1fr">loading…</div>
  <p><button onclick="loadapprovals()">↻ Refresh</button></p>
  <pre id="apprresult" style="display:none"></pre>
</section>

<section class="tabpage" data-page="keys">
  <p style="color:var(--dim)">Keys stay on this machine (`config/keys.json`, git-ignored) or in environment variables. Status is masked.</p>
  <div class="grid keygrid" id="keys"></div>
  <p><button class="primary" onclick="testkeys()">▶ Test all filled keys</button></p>
  <pre id="keytest" style="display:none"></pre>
</section>

<section class="tabpage" data-page="voice">
  <div class="grid voicegrid" id="voice"></div>
  <p id="voiceengines" style="color:var(--dim)"></p>
</section>

<section class="tabpage" data-page="automation">
  <div class="card" style="display:flex;align-items:center;gap:1rem;flex-wrap:wrap">
    <label class="switch"><input type="checkbox" id="autostartsw" onchange="setautostart(this.checked)"><i></i></label>
    <div><b>Start AURELIUS at login</b><div id="autostart" style="color:var(--dim);font-size:.85rem">…</div></div>
  </div>
  <h2>Account watchers</h2><div class="card" id="watchers">loading…</div>
</section>

<section class="tabpage" data-page="privacy">
  <p style="color:var(--dim)">Everything AURELIUS stored, by source. Purge by topic permanently deletes those facts.</p>
  <div class="card" id="privacy">loading…</div>
  <h2>Recent audit trail</h2><div class="card" id="audit">loading…</div>
  <p><button onclick="loadprivacy()">↻ Refresh</button></p>
</section>

<section class="tabpage" data-page="ask">
  <div class="chips">
    <button onclick="quick('briefing')">Morning briefing</button>
    <button onclick="quick('system status')">System status</button>
    <button onclick="quick('proactive')">Proactive check</button>
    <button onclick="quick('what do you see?')">What do you see?</button>
    <button onclick="quick('memory graph')">Memory graph</button>
    <button onclick="quick('help')">Commands</button>
  </div>
  <div style="display:flex;gap:.5rem"><input id="q" style="flex:1" placeholder="Ask / command — try: briefing · remind 10m | stretch · site forge Widget | 49" onkeydown="if(event.key==='Enter')ask()">
  <button class="primary" onclick="ask()">Send</button></div>
  <pre id="out" style="display:none"></pre>
</section>
</main></div>
<script>
async function j(u,o){try{const r=await fetch(u,o);return await r.json()}catch(e){return {error:String(e)}}}
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>{
  document.querySelectorAll('#tabs button').forEach(x=>x.classList.toggle('on',x===b));
  document.querySelectorAll('.tabpage').forEach(p=>p.classList.toggle('on',p.dataset.page===b.dataset.tab));
  $('pagetitle').textContent=b.textContent.replace(/^[◉⚑⚿♪⏱🛡✦]\\s*/,'').trim();
  if(b.dataset.tab==='approvals')loadapprovals();
  if(b.dataset.tab==='privacy')loadprivacy();
});
async function loadstatus(){
  const s=await j('/api/status');
  $('st-facts').textContent=s.facts??'–'; $('st-knowledge').textContent=s.knowledge??'–';
  const w=s.watchers||[]; $('st-watchers').textContent=w.filter(x=>x.approved).length+'/'+w.length;
  $('st-approvals').textContent=s.pending_approvals??'–';
  const badge=$('apprcount'); badge.textContent=s.pending_approvals?('('+s.pending_approvals+')'):'';
  $('sidefoot').innerHTML='AURELIUS v'+'0.1'+'<br>localhost · '+new Date().toLocaleTimeString();
  $('watchers').innerHTML=w.length?('<table>'+w.map(x=>'<tr><td>'+esc(x.platform)+'</td><td>'+esc(x.target)+'</td><td>'+(x.approved?'APPROVED':'awaiting')+'</td></tr>').join('')+'</table>'):'No watchers yet — add one with <code>watch youtube &lt;url&gt;</code>';
}
async function load(){
  $('brief').textContent=(await j('/api/briefing')).text||'…';
  const ks=(await j('/api/keys')).status||{};
  $('keys').innerHTML=Object.entries(ks).map(([k,v])=>{
    const filled=v&&v!=='— missing';
    return '<div class="card keycard"><label><span class="pill '+(filled?'ok':'')+'"></span>'+esc(k)+'</label><div style="color:var(--dim);font-size:.85rem;margin-top:.2rem">'+esc(v)+'</div><div class="row"><input type="password" id="k_'+k+'" placeholder="paste key"><button onclick="setk(\\''+k+'\\')">Save</button></div></div>'}).join('');
}
async function setk(k){await j('/api/keys',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider:k,key:document.getElementById('k_'+k).value})});load()}
async function testkeys(){const o=$('keytest');o.style.display='block';o.textContent='testing…';const r=await j('/api/keys/test');o.textContent=r.report||'done'}
async function loadapprovals(){
  const r=await j('/api/approvals');const list=r.approvals||[];
  $('approvals').innerHTML=list.length?list.map(a=>
    '<div class="card appr"><b>#'+a.id+' · '+esc(a.kind)+'</b><div style="margin-top:.3rem">'+esc(a.detail)+'</div><div class="row"><button class="primary" onclick="decide('+a.id+',true)">✓ Approve &amp; execute</button><button class="danger" onclick="decide('+a.id+',false)">✕ Deny</button></div></div>').join('')
    :'🎉 No approvals waiting, Boss. The empire is quiet.';
  $('apprcount').textContent=list.length?('('+list.length+')'):'';
}
async function decide(id,ok){
  const o=$('apprresult');o.style.display='block';o.textContent='working…';
  const r=await j(ok?'/api/approve':'/api/deny',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:id})});
  o.textContent=r.reply||(r.ok?'done':'failed'); loadapprovals(); loadstatus();
}
async function loadvoice(){
  const v=await j('/api/voice');
  $('voiceengines').textContent='Engines: '+(v.engines||'');
  $('voice').innerHTML=(v.profiles||[]).map(p=>
    '<div class="card vcard '+(p===v.current?'on':'')+'"><b>'+esc(p)+(p===v.current?' · ACTIVE':'')+'</b><small>villain-grade warp profiles</small><div style="margin-top:.6rem;display:flex;gap:.4rem"><button onclick="preview(\\''+p+'\\')">▶ Preview</button>'+(p===v.current?'':'<button onclick="setvoice(\\''+p+'\\')">Use this</button>')+'</div></div>').join('');
}
async function preview(p){const r=await j('/api/voice/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile:p})});if(r.wav_b64){new Audio('data:audio/wav;base64,'+r.wav_b64).play()}}
async function setvoice(p){await j('/api/voice/set',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile:p})});loadvoice()}
async function loadautostart(){
  const a=await j('/api/autostart');
  $('autostartsw').checked=!!a.registered;
  $('autostart').textContent=a.registered?('ON — starts at next login ('+a.platform+')'):'OFF ('+(a.platform||'')+')';
}
async function setautostart(on){await j('/api/autostart/set',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:on})});loadautostart()}
let orbT=0;
function drawOrb(alert){
  const c=$('orb');if(!c)return;const x=c.getContext('2d');orbT+=0.028;
  const W=c.width,H=c.height,cx=W/2,cy=H/2;
  x.clearRect(0,0,W,H);
  const base=alert?'#f59e0b':'#34d399';
  const r=64+Math.sin(orbT*2)*6;
  let g=x.createRadialGradient(cx,cy,8,cx,cy,r*2.1);g.addColorStop(0,base);g.addColorStop(1,'rgba(0,0,0,0)');
  x.fillStyle=g;x.beginPath();x.arc(cx,cy,r*2.1,0,7);x.fill();
  x.strokeStyle=base;x.lineWidth=2;
  for(let i=0;i<3;i++){x.beginPath();x.ellipse(cx,cy,r+14+i*13,(r+14+i*13)*0.42,orbT*(0.4+i*0.23),0,7);x.stroke();}
  x.fillStyle='#0b0e14';x.beginPath();x.arc(cx,cy,r*0.62,0,7);x.fill();
  x.strokeStyle=base;x.lineWidth=3;x.beginPath();x.arc(cx,cy,r*0.62,0,7);x.stroke();
  x.fillStyle=base;x.font='bold 52px system-ui';x.textAlign='center';x.textBaseline='middle';x.fillText('A',cx,cy+2);
  $('orbstate').textContent=alert?'attention — approvals waiting':'all systems nominal';
  requestAnimationFrame(()=>drawOrb(alert));
}
async function loadinsights(){
  const i=await j('/api/insights');
  drawOrb(i.pending_approvals>0);
  const s=i.system||{};
  $('st-disk').textContent=s.disk_free_gb!=null?(s.disk_free_gb+' GB'):'–';
  $('st-mem').textContent=s.memory&&s.memory.used_pct!=null?(s.memory.used_pct+'%'):'–';
  $('insights').textContent='System: '+(s.platform||'')+' · disk free '+(s.disk_free_gb||'?')+'GB · memory '+JSON.stringify(s.memory||{})
    +'\\nProactive: '+((i.proactive||[]).join(' | '))
    +'\\nTop entities: '+((i.entities||[]).map(e=>e.name+' ×'+e.count).join(', '));
  const rev=i.revenue_series||[];const c=$('spark');
  if(c&&rev.length){const x=c.getContext('2d');x.clearRect(0,0,720,90);
    const mx=Math.max(...rev,1);x.strokeStyle='#34d399';x.lineWidth=2;x.beginPath();
    rev.forEach((v,idx)=>{const px=idx*(700/(rev.length-1||1))+10,py=82-(v/mx)*70;idx?x.lineTo(px,py):x.moveTo(px,py)});
    x.stroke();x.fillStyle='#8aa0b8';x.font='11px system-ui';x.fillText('Revenue 14d (WooCommerce): max $'+mx,10,14);}
}
async function loadprivacy(){
  const p=await j('/api/privacy');const a=await j('/api/audit');
  $('privacy').innerHTML=(p.facts&&p.facts.length)?('<table><tr><th>Source</th><th>Topic</th><th>Count</th><th></th></tr>'+p.facts.map(r=>'<tr><td>'+esc(r.source)+'</td><td>'+esc(r.topic||'(general)')+'</td><td>'+r.n+'</td><td><button onclick="purge(\\'source\\',\\''+esc(r.source).replace(/'/g,'')+'\\')">Purge source</button></td></tr>').join('')+'</table>'):'Nothing stored yet.';
  $('audit').innerHTML=(a.audit&&a.audit.length)?('<table>'+a.audit.map(r=>'<tr><td>'+esc(r.actor)+'</td><td>'+esc(r.action)+'</td><td>'+esc(r.detail)+'</td></tr>').join('')+'</table>'):'No audit entries yet.';
}
async function purge(kind,val){if(!confirm('Permanently purge '+kind+' "'+val+'"?'))return;
  const body={};body[kind]=val;await j('/api/privacy/purge',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});loadprivacy();loadstatus()}
function quick(t){$('q').value=t;ask()}
async function ask(){const q=$('q').value;const o=$('out');o.style.display='block';o.textContent='…';const r=await j('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:q})});o.textContent=r.reply||r.error||'(no reply)';loadstatus()}
loadstatus();load();loadvoice();loadautostart();loadinsights();loadprivacy();loadapprovals();
// Star notice: shows for 10s on open; once starred/dismissed it never pops again (this browser).
function dismissStar(){localStorage.setItem('aurelius_star_notice','done');document.getElementById('starnotice').style.display='none'}
function starDone(){dismissStar()}
if(!localStorage.getItem('aurelius_star_notice')){
  const n=document.getElementById('starnotice');n.style.display='flex';
  setTimeout(()=>{n.style.display='none'},10000);
}
</script></body></html>"""


def _revenue() -> list:
    try:
        from .commerce2 import revenue_series
        return revenue_series(days=14)
    except Exception:
        return []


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
            if u.path == "/assets/logo.png":
                logo = ROOT / "assets" / "logo.png"
                if logo.exists():
                    return self._send(logo.read_bytes(), ctype="image/png")
                return self._send(json.dumps({"error": "not found"}), 404)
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
            if u.path == "/api/privacy":
                return self._send(json.dumps({"facts": brain.memory.facts_by_source()}))
            if u.path == "/api/audit":
                return self._send(json.dumps({"audit": brain.memory.recent_audit(limit=30)}))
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
                    "revenue_series": _revenue(),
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
            if u.path == "/api/privacy/purge":
                n = brain.memory.purge_facts(source=body.get("source") or None,
                                             topic=body.get("topic") or None)
                return self._send(json.dumps({"purged": n}))
            if u.path in ("/api/approve", "/api/deny"):
                # Execute through the Brain so approvals actually RUN
                # (watch_enable, publish, post, dev tasks, hands, ...),
                # identically to typing `approve <id>` in the console.
                aid = int(body.get("id") or 0)
                verb = "approve" if u.path == "/api/approve" else "deny"
                reply = brain.handle(f"{verb} {aid}")
                return self._send(json.dumps({"ok": True, "reply": reply}))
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
