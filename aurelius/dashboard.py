"""Local dashboard (stdlib http.server — no framework, stays light).

Routes: / (HUD panel), /assets/logo.png, /api/status, /api/keys (POST set),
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
<title>AURELIUS — Command Deck</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Orbitron:wght@600;800&family=Rajdhani:wght@500;600;700&display=swap" rel="stylesheet">
<style>
:root{--bg:#02060d;--panel:rgba(8,28,44,.72);--panel2:rgba(10,38,58,.55);--cyan:#53e9ff;--cyan2:#1fb6d9;--green:#34d399;--amber:#ffb454;--red:#ff6b6b;--txt:#dff6ff;--dim:#7fb3c8;--line:rgba(83,233,255,.28)}
*{box-sizing:border-box}
body{margin:0;font-family:"Segoe UI",system-ui,sans-serif;color:var(--txt);background:
 radial-gradient(900px 500px at 75% -10%,rgba(31,182,217,.16),transparent 60%),
 radial-gradient(700px 500px at 10% 110%,rgba(52,211,153,.10),transparent 60%),
 linear-gradient(rgba(83,233,255,.045) 1px,transparent 1px),
 linear-gradient(90deg,rgba(83,233,255,.045) 1px,transparent 1px),var(--bg);
 background-size:auto,auto,44px 44px,44px 44px;min-height:100vh}
a{color:var(--cyan)} button{cursor:pointer;background:rgba(18,52,78,.8);color:var(--txt);border:1px solid rgba(83,233,255,.45);border-radius:3px;padding:.45rem .85rem;font-weight:600;letter-spacing:.06em;text-transform:uppercase;font-size:.72rem;clip-path:polygon(8px 0,100% 0,100% calc(100% - 8px),calc(100% - 8px) 100%,0 100%,0 8px)}
button:hover{border-color:var(--cyan);box-shadow:0 6px 18px rgba(0,0,0,.5);color:#fff}
button.primary{background:linear-gradient(180deg,#2dd4ff,#0e9bc7);color:#01202e;border:none}
button.danger{background:transparent} button.danger:hover{border-color:var(--red);color:var(--red);box-shadow:0 6px 18px rgba(0,0,0,.5)}
input,select,textarea{background:rgba(2,14,24,.85);color:var(--txt);border:1px solid rgba(83,233,255,.35);border-radius:3px;padding:.5rem .7rem;font-family:Consolas,monospace}
pre{white-space:pre-wrap;background:rgba(2,14,24,.75);border:1px solid #12344d;padding:1rem;border-radius:4px;line-height:1.6;font-family:Consolas,monospace;font-size:.86rem;color:#bfeaff}
#boot{position:fixed;inset:0;background:#010409;z-index:50;display:flex;align-items:center;justify-content:center;flex-direction:column;gap:.6rem;transition:opacity .6s;pointer-events:none}
#boot b{letter-spacing:.5em;color:var(--cyan);font-size:1.1rem} #boot span{color:var(--dim);font-family:Consolas,monospace;font-size:.75rem;letter-spacing:.2em}
.layout{display:grid;grid-template-columns:238px 1fr;min-height:100vh}
aside{background:linear-gradient(180deg,rgba(4,18,32,.92),rgba(2,10,20,.96));border-right:1px solid var(--line);padding:1.1rem .8rem;position:sticky;top:0;height:100vh;display:flex;flex-direction:column;gap:.35rem;box-shadow:inset -18px 0 30px -18px rgba(0,0,0,.55)}
.brand{display:flex;align-items:center;gap:.65rem;padding:.2rem .4rem 1rem;border-bottom:1px solid rgba(83,233,255,.18);margin-bottom:.8rem}
.brand img{width:46px;height:46px;border-radius:50%;box-shadow:0 8px 22px rgba(0,0,0,.55)}
.brand b{font-size:1.05rem;letter-spacing:.3em;color:#fff}
.brand small{display:block;color:var(--cyan);letter-spacing:.34em;font-size:.72rem;margin-top:.15rem}
nav button{display:flex;align-items:center;gap:.55rem;width:100%;text-align:left;background:transparent;border:1px solid transparent;color:var(--dim);padding:.6rem .7rem;font-size:.74rem;clip-path:none;border-radius:3px}
nav button:before{content:'';width:7px;height:7px;border:1px solid var(--cyan2);transform:rotate(45deg);flex:none}
nav button:hover{color:#fff} nav button.on{color:var(--cyan);border-color:rgba(83,233,255,.4);background:linear-gradient(90deg,rgba(83,233,255,.14),transparent)}
.sidefoot{margin-top:auto;color:var(--dim);font-family:Consolas,monospace;font-size:.75rem;line-height:1.7;padding:.4rem;border-top:1px solid rgba(83,233,255,.15)}
.pill{display:inline-block;width:8px;height:8px;border-radius:50%;background:#33566b;margin-right:.4rem}
.pill.ok{background:var(--green)} .pill.warn{background:var(--amber)}
main{padding:1.1rem 1.3rem 2rem;max-width:1220px;width:100%;margin:0 auto}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap;margin-bottom:1rem}
#pagetitle{font-size:1.05rem;letter-spacing:.4em;color:#fff;margin:0;text-transform:uppercase}
#clock{font-family:Consolas,monospace;color:var(--cyan);letter-spacing:.15em;font-size:.85rem}
.tabpage{display:none} .tabpage.on{display:block;animation:fade .3s ease}
@keyframes fade{from{opacity:0;transform:translateY(5px)}to{opacity:1}}
h2{font-size:.72rem;color:var(--cyan);text-transform:uppercase;letter-spacing:.34em;margin:1.5rem 0 .6rem;display:flex;align-items:center;gap:.6rem}
h2:after{content:'';flex:1;height:1px;background:linear-gradient(90deg,rgba(83,233,255,.5),transparent)}
.card{background:linear-gradient(160deg,var(--panel2),var(--panel));border:1px solid var(--line);padding:1rem 1.1rem;position:relative;clip-path:polygon(16px 0,100% 0,100% calc(100% - 16px),calc(100% - 16px) 100%,0 100%,0 16px);box-shadow:0 10px 20px rgba(0,0,0,.45)}
.card:before{content:'';position:absolute;top:0;left:0;width:26px;height:26px;border-top:2px solid var(--cyan);border-left:2px solid var(--cyan);opacity:.9}
.card:after{content:'';position:absolute;bottom:0;right:0;width:26px;height:26px;border-bottom:2px solid var(--cyan);border-right:2px solid var(--cyan);opacity:.9}
.grid{display:grid;gap:1rem} .stats{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}
.stat b{font-size:1.45rem;display:block;color:#fff;font-family:Consolas,monospace}
.stat span{color:var(--cyan);font-size:.72rem;text-transform:uppercase;letter-spacing:.22em}
.bar{height:5px;background:#0a2438;border-radius:3px;margin-top:.55rem;overflow:hidden}
.bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--cyan2),var(--cyan));transition:width 1s ease}
#starnotice{display:flex;gap:.8rem;align-items:center;justify-content:space-between;background:linear-gradient(90deg,rgba(18,83,52,.85),rgba(6,24,40,.9));border:1px solid var(--green);border-radius:4px;padding:.7rem 1rem;margin-bottom:1rem;box-shadow:0 10px 30px rgba(0,0,0,.45)}
#starnotice a{font-weight:700;text-decoration:none;color:var(--green)} #starnotice button{background:var(--green);color:#04120b;border:none}
.keygrid{grid-template-columns:repeat(auto-fit,minmax(262px,1fr))}
.keycard label{font-weight:700;text-transform:uppercase;letter-spacing:.18em;font-size:.78rem;display:flex;align-items:center;color:#fff}
.keycard .row{display:flex;gap:.4rem;margin-top:.55rem} .keycard input{flex:1;min-width:0}
.voicegrid{grid-template-columns:repeat(auto-fit,minmax(215px,1fr))}
.vcard{text-align:left} .vcard.on{border-color:var(--green);background:rgba(20,83,45,.35)}
.vcard b{display:block;margin-bottom:.3rem;letter-spacing:.14em;text-transform:uppercase;font-size:.8rem} .vcard small{color:var(--dim)}
.appr{border-left:4px solid var(--amber)} .appr .row{display:flex;gap:.5rem;margin-top:.6rem;flex-wrap:wrap}
table{width:100%;border-collapse:collapse;font-size:.86rem;font-family:Consolas,monospace} td,th{padding:.42rem .5rem;border-bottom:1px solid rgba(83,233,255,.12);text-align:left}
.chips{display:flex;gap:.45rem;flex-wrap:wrap;margin:.5rem 0}
#orbwrap{text-align:center;padding:.6rem}
#orbstate{color:var(--cyan);letter-spacing:.34em;text-transform:uppercase;font-size:.75rem;margin-top:.1rem;text-shadow:none}
#ticker{border-top:1px solid rgba(83,233,255,.2);margin-top:1.4rem;padding:.55rem .2rem;font-family:Consolas,monospace;font-size:.74rem;color:var(--dim);letter-spacing:.08em}
#ticker b{color:var(--cyan)}
.switch{position:relative;width:54px;height:28px;flex:none} .switch input{opacity:0;width:100%;height:100%;position:absolute;cursor:pointer;z-index:2}
.switch i{position:absolute;inset:0;background:#0a2438;border:1px solid var(--line);border-radius:999px;transition:.2s;cursor:pointer}
.switch i:before{content:'';position:absolute;width:20px;height:20px;border-radius:50%;background:#5b8296;top:3px;left:4px;transition:.2s}
.switch input:checked + i{background:#14532d;border-color:var(--green)} .switch input:checked + i:before{transform:translateX(25px);background:var(--green)}
@media(max-width:820px){.layout{grid-template-columns:1fr}aside{position:static;height:auto}nav{display:flex;overflow-x:auto}nav button{width:auto;white-space:nowrap}.sidefoot{display:none}}
/* ── Craft pass (vibe-web-craft): type, motion, targets, stability ── */
body{font-family:"Rajdhani","Segoe UI",system-ui,sans-serif;font-size:17px}
h1,.brand b,#pagetitle{font-family:"Orbitron","Rajdhani",sans-serif}
.stat b,#clock,td{font-variant-numeric:tabular-nums}
button{min-height:44px;transition:transform .12s cubic-bezier(.16,1,.3,1),box-shadow .18s ease,border-color .18s ease}
button:active{transform:scale(.96)}
button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--cyan);outline-offset:2px}
nav button{min-height:44px;transition:background .18s cubic-bezier(.16,1,.3,1),color .18s ease}
.tabpage.on{animation:pagein .22s cubic-bezier(.16,1,.3,1)}
@keyframes pagein{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.tabpage.on .card{animation:rise .38s cubic-bezier(.16,1,.3,1) both}
.tabpage.on .card:nth-child(2){animation-delay:40ms}.tabpage.on .card:nth-child(3){animation-delay:80ms}
.tabpage.on .card:nth-child(4){animation-delay:120ms}.tabpage.on .card:nth-child(5){animation-delay:160ms}
.tabpage.on .card:nth-child(6){animation-delay:200ms}.tabpage.on .card:nth-child(7){animation-delay:240ms}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
.card{transition:transform .18s cubic-bezier(.16,1,.3,1),box-shadow .18s ease}
.card:hover{transform:translateY(-2px);box-shadow:0 16px 36px rgba(0,0,0,.55)}
.ovtop{display:grid;grid-template-columns:330px 1fr;gap:1rem;align-items:stretch}
.ovtop .stats{align-content:start}
.stat{min-height:96px}
pre{min-height:96px}
#brief{min-height:132px} #insights{min-height:96px}
#orbwrap{display:flex;flex-direction:column;align-items:center;justify-content:center}
.bar i{transition:width .9s cubic-bezier(.16,1,.3,1)}
@media(max-width:980px){.ovtop{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){
  *,*:before,*:after{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important}
  #boot{display:none}
}
</style></head><body>
<div id="boot"><b>AURELIUS OS</b><span>INITIALIZING COMMAND DECK…</span></div>
<div class="layout">
<aside>
  <div class="brand"><img src="/assets/logo.png" alt="AURELIUS"><div><b>AURELIUS</b><small>COMMAND DECK</small></div></div>
  <nav id="tabs">
    <button data-tab="overview" class="on">Overview</button>
    <button data-tab="approvals">Approvals <span id="apprcount"></span></button>
    <button data-tab="keys">API Keys Hub</button>
    <button data-tab="voice">Voice</button>
    <button data-tab="automation">Automation</button>
    <button data-tab="privacy">Audit &amp; Privacy</button>
    <button data-tab="ask">Ask AURELIUS</button>
  </nav>
  <div class="sidefoot" id="sidefoot">booting…</div>
</aside>
<main>
<div class="topbar"><h1 id="pagetitle">Overview</h1><div id="clock">--:--:--</div></div>
<div id="starnotice" style="display:none">
  <span>⭐ Enjoying AURELIUS? <a href="https://github.com/aazif2914/aurelius" target="_blank" rel="noopener" onclick="starDone()">Star it on GitHub</a> — it helps the project grow.</span>
  <span><button onclick="starDone()">Star ★</button> <button onclick="dismissStar()" style="background:#26334d;color:#dbe4f0">Dismiss</button></span>
</div>

<section class="tabpage on" data-page="overview">
  <div class="ovtop">
    <div class="card" id="orbwrap"><div id="orb3d" style="width:300px;height:300px;position:relative"><canvas id="orb" width="300" height="300"></canvas></div><div id="orbstate">standby</div></div>
    <div class="grid stats">
      <div class="card stat"><b id="st-facts">–</b><span>Memory facts</span><div class="bar"><i id="bar-facts"></i></div></div>
      <div class="card stat"><b id="st-knowledge">–</b><span>Learned items</span><div class="bar"><i id="bar-knowledge"></i></div></div>
      <div class="card stat"><b id="st-watchers">–</b><span>Watchers</span><div class="bar"><i id="bar-watchers"></i></div></div>
      <div class="card stat"><b id="st-approvals">–</b><span>Approvals waiting</span><div class="bar"><i id="bar-approvals"></i></div></div>
      <div class="card stat"><b id="st-disk">–</b><span>Disk free</span><div class="bar"><i id="bar-disk"></i></div></div>
      <div class="card stat"><b id="st-mem">–</b><span>Memory used</span><div class="bar"><i id="bar-mem"></i></div></div>
    </div>
  </div>
  <h2>War Room Core</h2>
  <p style="color:var(--dim);margin-top:-.4rem">Reactor state mirrors your approvals queue — amber means something needs your decision.</p>
  <h2>Briefing</h2><pre id="brief">loading…</pre>
  <h2>Systems Insights</h2><pre id="insights">loading systems…</pre>
  <canvas id="spark" width="720" height="90" style="width:100%;background:rgba(2,14,24,.75);border:1px solid #12344d;border-radius:4px"></canvas>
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
  <p id="voiceengines" style="color:var(--dim);font-family:Consolas,monospace"></p>
</section>

<section class="tabpage" data-page="automation">
  <div class="card" style="display:flex;align-items:center;gap:1rem;flex-wrap:wrap">
    <label class="switch"><input type="checkbox" id="autostartsw" onchange="setautostart(this.checked)"><i></i></label>
    <div><b>Start AURELIUS at login</b><div id="autostart" style="color:var(--dim);font-size:.85rem">…</div></div>
  </div>
  <h2>Account watchers</h2><div class="card" id="watchers">loading…</div>
</section>

<section class="tabpage" data-page="privacy">
  <p style="color:var(--dim)">Everything AURELIUS stored, by source. Purge by source permanently deletes those facts.</p>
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
<div id="ticker"><b>SYS&gt;</b> <span id="tickertext">all systems nominal</span></div>
</main></div>
<script>
async function j(u,o){try{const r=await fetch(u,o);return await r.json()}catch(e){return {error:String(e)}}}
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
document.querySelectorAll('#tabs button').forEach(b=>{b.setAttribute('role','tab');b.setAttribute('aria-selected',b.classList.contains('on')?'true':'false')});
document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>{
  document.querySelectorAll('#tabs button').forEach(x=>{x.classList.toggle('on',x===b);x.setAttribute('aria-selected',x===b?'true':'false')});
  document.querySelectorAll('.tabpage').forEach(p=>p.classList.toggle('on',p.dataset.page===b.dataset.tab));
  $('pagetitle').textContent=b.textContent.trim();
  if(b.dataset.tab==='approvals')loadapprovals();
  if(b.dataset.tab==='privacy')loadprivacy();
});
function tickClock(){$('clock').textContent=new Date().toLocaleTimeString('en-GB')}
setInterval(tickClock,1000);tickClock();
setTimeout(()=>{const b=$('boot');b.style.opacity='0';setTimeout(()=>b.remove(),650)},950);
let tickerItems=['all systems nominal'],tickerIdx=0;
setInterval(()=>{if(tickerItems.length){tickerIdx=(tickerIdx+1)%tickerItems.length;$('tickertext').textContent=tickerItems[tickerIdx]}},4200);
async function loadstatus(){
  const s=await j('/api/status');
  $('st-facts').textContent=s.facts??'–'; $('st-knowledge').textContent=s.knowledge??'–';
  const w=s.watchers||[]; $('st-watchers').textContent=w.filter(x=>x.approved).length+'/'+w.length;
  $('st-approvals').textContent=s.pending_approvals??'–';
  $('bar-facts').style.width=Math.min(100,(s.facts||0))+'%';
  $('bar-knowledge').style.width=Math.min(100,(s.knowledge||0)*3)+'%';
  $('bar-watchers').style.width=(w.length?w.filter(x=>x.approved).length/w.length*100:0)+'%';
  $('bar-approvals').style.width=Math.min(100,(s.pending_approvals||0)*25)+'%';
  $('apprcount').textContent=s.pending_approvals?('('+s.pending_approvals+')'):'';
  $('sidefoot').innerHTML='AURELIUS OS v0.1<br>localhost · secure link';
  $('watchers').innerHTML=w.length?('<table>'+w.map(x=>'<tr><td>'+esc(x.platform)+'</td><td>'+esc(x.target)+'</td><td>'+(x.approved?'APPROVED':'awaiting')+'</td></tr>').join('')+'</table>'):'No watchers yet — add one with <code>watch youtube &lt;url&gt;</code>';
}
async function load(){
  $('brief').textContent=(await j('/api/briefing')).text||'…';
  const ks=(await j('/api/keys')).status||{};
  $('keys').innerHTML=Object.entries(ks).map(([k,v])=>{
    const filled=v&&v!=='— missing';
    return '<div class="card keycard"><label><span class="pill '+(filled?'ok':'')+'"></span>'+esc(k)+'</label><div style="color:var(--dim);font-size:.85rem;margin-top:.2rem;font-family:Consolas,monospace">'+esc(v)+'</div><div class="row"><input type="password" id="k_'+k+'" placeholder="paste key"><button onclick="setk(\\''+k+'\\')">Save</button></div></div>'}).join('');
}
async function setk(k){await j('/api/keys',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider:k,key:document.getElementById('k_'+k).value})});load()}
async function testkeys(){const o=$('keytest');o.style.display='block';o.textContent='testing…';const r=await j('/api/keys/test');o.textContent=r.report||'done'}
async function loadapprovals(){
  const r=await j('/api/approvals');const list=r.approvals||[];
  $('approvals').innerHTML=list.length?list.map(a=>
    '<div class="card appr"><b>#'+a.id+' · '+esc(a.kind)+'</b><div style="margin-top:.3rem">'+esc(a.detail)+'</div><div class="row"><button class="primary" onclick="decide('+a.id+',true)">✓ Approve &amp; execute</button><button class="danger" onclick="decide('+a.id+',false)">✕ Deny</button></div></div>').join('')
    :'✓ No approvals waiting, Boss. The empire is quiet.';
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
const REDUCED=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
function drawOrb2D(alert){
  if(window.__orb3d)return;
  const c=$('orb');if(!c)return;const x=c.getContext('2d');orbT+=REDUCED?0:0.016;
  const W=c.width,H=c.height,cx=W/2,cy=H/2;
  x.clearRect(0,0,W,H);
  const base=alert?'#ffb454':'#53e9ff', glow=alert?'rgba(255,180,84,':'rgba(83,233,255,';
  // outer tick dial
  x.strokeStyle=base;x.lineWidth=2;
  for(let i=0;i<72;i++){const a=i/72*Math.PI*2+orbT*0.05;const r1=118,r2=(i%6===0)?132:125;
    x.beginPath();x.moveTo(cx+Math.cos(a)*r1,cy+Math.sin(a)*r1);x.lineTo(cx+Math.cos(a)*r2,cy+Math.sin(a)*r2);x.stroke();}
  // segmented counter-rotating rings
  const rings=[[100,10,orbT*0.7],[86,7,-orbT*1.1],[72,5,orbT*1.7]];
  rings.forEach(([r,w,off],idx)=>{
    x.lineWidth=w;x.strokeStyle=glow+(0.85-idx*0.18)+')';
    for(let s=0;s<3;s++){const a0=off+s*(Math.PI*2/3);x.beginPath();x.arc(cx,cy,r,a0,a0+1.15);x.stroke();}
  });
  // sweep line
  const sa=orbT*1.4;x.strokeStyle=glow+'0.5)';x.lineWidth=2;
  x.beginPath();x.moveTo(cx,cy);x.lineTo(cx+Math.cos(sa)*126,cy+Math.sin(sa)*126);x.stroke();
  // pulsing core
  const pulse=1+Math.sin(orbT*3)*0.05, r=58*pulse;
  let g=x.createRadialGradient(cx,cy,6,cx,cy,r*2.4);g.addColorStop(0,base);g.addColorStop(0.35,glow+'0.55)');g.addColorStop(1,'rgba(0,0,0,0)');
  x.fillStyle=g;x.beginPath();x.arc(cx,cy,r*2.4,0,7);x.fill();
  x.fillStyle='#02101c';x.beginPath();x.arc(cx,cy,r*0.66,0,7);x.fill();
  x.strokeStyle=base;x.lineWidth=2.5;x.beginPath();x.arc(cx,cy,r*0.66,0,7);x.stroke();
  x.fillStyle=base;x.font='bold 44px system-ui';x.textAlign='center';x.textBaseline='middle';x.fillText('A',cx,cy+2);
  // orbiting particles
  x.fillStyle=base;
  for(let i=0;i<7;i++){const a=orbT*(0.8+i*0.13)+i*0.9;const rr=92+Math.sin(orbT*2+i)*7;
    x.beginPath();x.arc(cx+Math.cos(a)*rr,cy+Math.sin(a)*rr,2.2,0,7);x.fill();}
  $('orbstate').textContent=alert?'attention — approvals waiting':'all systems nominal';
  if(!REDUCED)requestAnimationFrame(()=>drawOrb2D(alert));
}
async function loadinsights(){
  const i=await j('/api/insights');
  if(window.__orb3d){window.setOrbAlert&&window.setOrbAlert(i.pending_approvals>0)}
  else{drawOrb2D(i.pending_approvals>0)}
  const s=i.system||{};
  $('st-disk').textContent=s.disk_free_gb!=null?(s.disk_free_gb+' GB'):'–';
  $('st-mem').textContent=s.memory&&s.memory.used_pct!=null?(s.memory.used_pct+'%'):'–';
  if(s.disk_total_gb)$('bar-disk').style.width=(s.disk_free_gb/s.disk_total_gb*100)+'%';
  if(s.memory&&s.memory.used_pct!=null)$('bar-mem').style.width=s.memory.used_pct+'%';
  $('insights').textContent='System: '+(s.platform||'')+' · disk free '+(s.disk_free_gb||'?')+'GB · memory '+JSON.stringify(s.memory||{})
    +'\\nProactive: '+((i.proactive||[]).join(' | '))
    +'\\nTop entities: '+((i.entities||[]).map(e=>e.name+' ×'+e.count).join(', '));
  if(i.proactive&&i.proactive.length)tickerItems=i.proactive.concat(tickerItems);
  const rev=i.revenue_series||[];const c=$('spark');
  if(c&&rev.length){const x=c.getContext('2d');x.clearRect(0,0,720,90);
    const mx=Math.max(...rev,1);x.strokeStyle='#53e9ff';x.lineWidth=2;x.shadowColor='#53e9ff';x.shadowBlur=8;x.beginPath();
    rev.forEach((v,idx)=>{const px=idx*(700/(rev.length-1||1))+10,py=82-(v/mx)*70;idx?x.lineTo(px,py):x.moveTo(px,py)});
    x.stroke();x.shadowBlur=0;x.fillStyle='#7fb3c8';x.font='11px Consolas,monospace';x.fillText('REVENUE 14D (WOOCOMMERCE): MAX $'+mx,10,14);}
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
// Pointer tilt on stat cards (3D lift, disabled for reduced motion)
if(!REDUCED){document.querySelectorAll('.stat').forEach(card=>{
  card.addEventListener('pointermove',e=>{const r=card.getBoundingClientRect();
    const px=(e.clientX-r.left)/r.width-0.5, py=(e.clientY-r.top)/r.height-0.5;
    card.style.transform='perspective(800px) rotateX('+(-py*7)+'deg) rotateY('+(px*9)+'deg) translateY(-2px)';});
  card.addEventListener('pointerleave',()=>{card.style.transform='';});
});}
// Star notice: shows for 10s on open; once starred/dismissed it never pops again (this browser).
function dismissStar(){localStorage.setItem('aurelius_star_notice','done');document.getElementById('starnotice').style.display='none'}
function starDone(){dismissStar()}
if(!localStorage.getItem('aurelius_star_notice')){
  const n=document.getElementById('starnotice');n.style.display='flex';
  setTimeout(()=>{n.style.display='none'},10000);
}
</script>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js"}}</script>
<script type="module">
try{
  const THREE=await import('three');
  const container=document.getElementById('orb3d');
  const canvas=document.getElementById('orb');
  const REDUCED=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const renderer=new THREE.WebGLRenderer({canvas:canvas,antialias:true,alpha:true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));
  renderer.setSize(300,300,false);
  const scene=new THREE.Scene();
  const camera=new THREE.PerspectiveCamera(42,1,0.1,100);
  camera.position.set(0,0,5.4);
  const group=new THREE.Group();scene.add(group);
  const CYAN=new THREE.Color(0x2fd8ff), AMBER=new THREE.Color(0xffb454);
  let targetColor=CYAN.clone();
  const coreMat=new THREE.MeshStandardMaterial({color:0x062a3a,emissive:CYAN.clone(),emissiveIntensity:1.6,roughness:0.25,metalness:0.1});
  const core=new THREE.Mesh(new THREE.SphereGeometry(0.62,48,48),coreMat);group.add(core);
  const shell=new THREE.Mesh(new THREE.IcosahedronGeometry(1.08,1),new THREE.MeshBasicMaterial({color:0x53e9ff,wireframe:true,transparent:true,opacity:0.32}));
  group.add(shell);
  const ringMats=[];
  function ring(radius,tube,rx,ry,op){
    const m=new THREE.MeshStandardMaterial({color:0x53e9ff,emissive:CYAN.clone(),emissiveIntensity:0.9,roughness:0.3,metalness:0.7,transparent:true,opacity:op});
    ringMats.push(m);
    const mesh=new THREE.Mesh(new THREE.TorusGeometry(radius,tube,16,120),m);
    mesh.rotation.x=rx;mesh.rotation.y=ry;group.add(mesh);return mesh;
  }
  const r1=ring(1.32,0.035,Math.PI*0.42,0.2,0.95);
  const r2=ring(1.52,0.022,Math.PI*0.62,Math.PI*0.3,0.8);
  const r3=ring(1.7,0.014,Math.PI*0.18,Math.PI*0.55,0.55);
  const light=new THREE.PointLight(0x53e9ff,30,20);light.position.set(2,2,3);scene.add(light);
  scene.add(new THREE.AmbientLight(0x224455,1.2));
  const pGeo=new THREE.BufferGeometry();const pts=[];
  for(let i=0;i<260;i++){
    const th=Math.random()*Math.PI*2, ph=Math.acos(2*Math.random()-1), rr=1.95+Math.random()*0.45;
    pts.push(rr*Math.sin(ph)*Math.cos(th),rr*Math.sin(ph)*Math.sin(th),rr*Math.cos(ph));
  }
  pGeo.setAttribute('position',new THREE.Float32BufferAttribute(pts,3));
  const particles=new THREE.Points(pGeo,new THREE.PointsMaterial({color:0x53e9ff,size:0.022,transparent:true,opacity:0.75}));
  group.add(particles);
  window.setOrbAlert=(alert)=>{targetColor=(alert?AMBER:CYAN).clone();
    const el=document.getElementById('orbstate');
    if(el)el.textContent=alert?'attention — approvals waiting':'all systems nominal';};
  let mx=0,my=0;
  container.addEventListener('pointermove',e=>{const b=container.getBoundingClientRect();
    mx=((e.clientX-b.left)/b.width-0.5)*2;my=((e.clientY-b.top)/b.height-0.5)*2;});
  container.addEventListener('pointerleave',()=>{mx=0;my=0});
  const clock=new THREE.Clock();let t=0;
  function animate(){
    const dt=Math.min(clock.getDelta(),0.05);t+=dt;
    r1.rotation.z+=dt*0.55;r2.rotation.z-=dt*0.4;r3.rotation.y+=dt*0.3;r3.rotation.x+=dt*0.12;
    shell.rotation.y+=dt*0.22;shell.rotation.x+=dt*0.1;
    particles.rotation.y+=dt*0.06;
    const pulse=1+Math.sin(t*2.6)*0.045;core.scale.setScalar(pulse);
    coreMat.emissive.lerp(targetColor,0.07);coreMat.emissiveIntensity=1.05+Math.sin(t*2.6)*0.18;
    ringMats.forEach(m=>{m.emissive.lerp(targetColor,0.07);m.color.lerp(targetColor,0.07)});
    shell.material.color.lerp(targetColor,0.07);
    light.color.lerp(targetColor,0.07);
    group.rotation.y+=((mx*0.35)-group.rotation.y)*0.06;
    group.rotation.x+=((my*0.28)-group.rotation.x)*0.06;
    renderer.render(scene,camera);
    if(!REDUCED)requestAnimationFrame(animate);
  }
  window.__orb3d=true;
  animate();
  window.addEventListener('resize',()=>{renderer.setSize(300,300,false)});
}catch(err){console.warn('AURELIUS 3D orb unavailable, 2D fallback active:',err)}
</script>
</body></html>"""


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
