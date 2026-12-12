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
<title>Zeno — Command Deck</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@500;600;700;800&display=swap" rel="stylesheet">
<style>
:root{--bg:#070b10;--panel:#0d141d;--panel2:#111a26;--line:rgba(255,255,255,.08);--txt:#e9f1f8;--dim:#93a4b5;--acc:#22d3ee;--green:#34d399;--amber:#fbbf24;--red:#f87171}
*{box-sizing:border-box}
::selection{background:rgba(34,211,238,.35);color:#fff}
html{scroll-behavior:smooth}
body{margin:0;font-family:"Manrope","Segoe UI",system-ui,sans-serif;font-size:16.5px;color:var(--txt);background:var(--bg);caret-color:var(--acc)}
::-webkit-scrollbar{width:9px;height:9px}::-webkit-scrollbar-thumb{background:#1d2f42;border-radius:6px}::-webkit-scrollbar-track{background:#05080d}
a{color:var(--acc)}
button{cursor:pointer;background:#16222f;color:var(--txt);border:1px solid rgba(255,255,255,.14);border-radius:10px;padding:.55rem .95rem;min-height:44px;font-family:inherit;font-weight:700;font-size:.82rem;letter-spacing:.02em;transition:transform .12s cubic-bezier(.16,1,.3,1),border-color .18s ease,background .18s ease}
button:hover{border-color:rgba(34,211,238,.6);color:#fff}
button:active{transform:scale(.97)}
button.primary{background:var(--acc);color:#04222b;border:1px solid transparent}
button.danger{background:transparent} button.danger:hover{border-color:var(--red);color:var(--red)}
button:focus-visible,input:focus-visible,select:focus-visible,a:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
input,select,textarea{background:#0a1119;color:var(--txt);border:1px solid rgba(255,255,255,.14);border-radius:10px;padding:.55rem .75rem;font-family:Consolas,monospace;min-height:44px}
pre{white-space:pre-wrap;background:#0a1119;border:1px solid rgba(255,255,255,.07);padding:1rem 1.1rem;border-radius:14px;line-height:1.65;font-family:Consolas,monospace;font-size:.88rem;color:#c4d6e4;min-height:96px}
header.top{position:sticky;top:0;z-index:40;display:flex;align-items:center;gap:1rem;padding:.7rem 1.4rem;background:rgba(7,11,16,.88);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:.65rem;text-decoration:none;color:var(--txt)}
.brand img{width:38px;height:38px;border-radius:50%}
.brand b{font-size:1.12rem;font-weight:800;letter-spacing:-.01em}
.brand small{display:block;color:var(--dim);letter-spacing:.16em;font-size:.72rem;font-weight:700}
#syspill{margin-left:auto;font-size:.78rem;font-weight:700;letter-spacing:.08em;padding:.42rem .85rem;border-radius:999px;border:1px solid rgba(52,211,153,.45);color:var(--green);background:rgba(20,83,45,.22)}
#syspill.alert{border-color:rgba(251,191,36,.55);color:var(--amber);background:rgba(120,72,10,.22)}
#clock{font-family:Consolas,monospace;color:var(--dim);font-size:.88rem;font-variant-numeric:tabular-nums}
.starbtn{text-decoration:none;background:var(--acc);color:#04222b;font-weight:800;padding:.6rem 1rem;border-radius:10px;font-size:.82rem}
nav.chips{position:sticky;top:58px;z-index:39;display:flex;gap:.4rem;overflow-x:auto;padding:.6rem 1.4rem;background:rgba(7,11,16,.85);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
nav.chips a{color:var(--dim);text-decoration:none;padding:.5rem .85rem;border-radius:999px;border:1px solid rgba(255,255,255,.1);font-size:.82rem;font-weight:700;white-space:nowrap;min-height:40px;display:flex;align-items:center}
nav.chips a:hover{color:#fff;border-color:rgba(34,211,238,.55)}
main{max-width:1160px;margin:0 auto;padding:2rem 1.4rem 3rem}
#starnotice{display:flex;gap:.8rem;align-items:center;justify-content:space-between;background:#0c1f18;border:1px solid rgba(52,211,153,.45);border-radius:14px;padding:.65rem 1rem;margin-bottom:1.4rem}
#starnotice a{color:var(--green);font-weight:700;text-decoration:none}
#starnotice button{background:var(--green);color:#04120b;border:none}
.hero{display:grid;grid-template-columns:minmax(290px,400px) 1fr;gap:1.6rem;align-items:center}
.panel{background:linear-gradient(180deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:18px;padding:1.25rem 1.3rem;box-shadow:0 18px 40px rgba(0,0,0,.32)}
#orbwrap{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:1.4rem 1rem 1.1rem;background:radial-gradient(320px 240px at 50% 55%,rgba(34,211,238,.13),transparent 70%),linear-gradient(180deg,var(--panel2),var(--panel))}
#orbstate{color:var(--dim);letter-spacing:.14em;text-transform:uppercase;font-size:.74rem;margin-top:.5rem;font-weight:700}
#greeting{font-size:clamp(1.9rem,3.6vw,2.7rem);font-weight:800;letter-spacing:-.02em;line-height:1.12;margin:.1rem 0 .5rem;color:#fff}
#greetline{color:var(--dim);font-size:1.08rem;margin:0 0 1.3rem;max-width:60ch}
.statgrid{display:grid;grid-template-columns:1fr 1fr;gap:.2rem 1.6rem}
.statrow{display:grid;grid-template-columns:36px 1fr auto;gap:.75rem;align-items:center;padding:.7rem .2rem;border-bottom:1px solid rgba(255,255,255,.06)}
.statrow .ic{width:36px;height:36px;border-radius:11px;border:1px solid rgba(255,255,255,.1);display:flex;align-items:center;justify-content:center;color:var(--acc);background:rgba(34,211,238,.06)}
.statrow .ic svg{width:19px;height:19px}
.statrow b{display:block;font-family:Consolas,monospace;font-size:1.3rem;color:#fff;font-variant-numeric:tabular-nums;line-height:1.15}
.statrow span{color:var(--dim);font-size:.76rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase}
.statrow .bar{grid-column:2/4;height:4px;background:#16222f;border-radius:3px;overflow:hidden}
.statrow .bar i{display:block;height:100%;width:0;background:var(--acc);transition:width .9s cubic-bezier(.16,1,.3,1)}
#spark{width:100%;margin-top:1rem;background:#0a1119;border:1px solid rgba(255,255,255,.07);border-radius:14px}
h2{font-size:1.08rem;font-weight:800;letter-spacing:-.01em;color:#fff;margin:2rem 0 .8rem;display:flex;align-items:baseline;gap:.7rem}
h2 .tag{margin-left:auto;font-family:Consolas,monospace;font-size:.76rem;color:var(--dim);font-weight:500}
.grid{display:grid;gap:1rem}
.keygrid{grid-template-columns:repeat(auto-fit,minmax(262px,1fr))}
.keycard label{font-weight:700;text-transform:capitalize;display:flex;align-items:center;color:#fff}
.keycard .row{display:flex;gap:.4rem;margin-top:.55rem} .keycard input{flex:1;min-width:0}
.pill{display:inline-block;width:8px;height:8px;border-radius:50%;background:#3c4c5e;margin-right:.45rem;flex:none}
.pill.ok{background:var(--green)} .pill.warn{background:var(--amber)}
.voicegrid{grid-template-columns:repeat(auto-fit,minmax(215px,1fr))}
.vcard{text-align:left} .vcard.on{border-color:rgba(52,211,153,.55);background:linear-gradient(180deg,rgba(20,83,45,.35),var(--panel))}
.vcard b{display:block;margin-bottom:.3rem;font-size:.95rem} .vcard small{color:var(--dim)}
.vcard .row{display:flex;gap:.4rem;margin-top:.65rem;flex-wrap:wrap}
.appr{border-color:rgba(251,191,36,.5)} .appr .row{display:flex;gap:.5rem;margin-top:.65rem;flex-wrap:wrap}
table{width:100%;border-collapse:collapse;font-size:.9rem;font-family:Consolas,monospace}
td,th{padding:.45rem .5rem;border-bottom:1px solid rgba(255,255,255,.06);text-align:left}
.switch{position:relative;width:56px;height:32px;flex:none} .switch input{opacity:0;width:100%;height:100%;position:absolute;cursor:pointer;z-index:2;margin:0}
.switch i{position:absolute;inset:0;background:#16222f;border:1px solid rgba(255,255,255,.18);border-radius:999px;transition:.18s;cursor:pointer}
.switch i:before{content:'';position:absolute;width:22px;height:22px;border-radius:50%;background:#5b8296;top:4px;left:4px;transition:.18s}
.switch input:checked + i{background:#14532d;border-color:var(--green)} .switch input:checked + i:before{transform:translateX(26px);background:var(--green)}
.switch input:focus-visible + i{outline:2px solid var(--acc);outline-offset:2px}
.chips{display:flex;gap:.45rem;flex-wrap:wrap;margin:.5rem 0}
#ticker{border-top:1px solid var(--line);margin-top:2rem;padding:.6rem .2rem;font-family:Consolas,monospace;font-size:.8rem;color:var(--dim)}
#ticker b{color:var(--acc)}
.rise{animation:rise .4s cubic-bezier(.16,1,.3,1) both}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
.d1{animation-delay:50ms}.d2{animation-delay:100ms}.d3{animation-delay:150ms}
@media(max-width:980px){.hero{grid-template-columns:1fr}}
@media(max-width:640px){.statgrid{grid-template-columns:1fr}#clock{display:none}}
@media(prefers-reduced-motion:reduce){
  *,*:before,*:after{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important}
  html{scroll-behavior:auto}
}
</style></head><body>
<header class="top">
  <a class="brand" href="#top"><img src="/assets/logo.png" alt="Zeno"><span><b>Zeno</b><small>COMMAND DECK</small></span></a>
  <span id="syspill">SYSTEMS NOMINAL</span>
  <span id="clock">--:--:--</span>
  <a class="starbtn" href="https://github.com/aazif2914/zeno" target="_blank" rel="noopener" onclick="starDone()">★ Star</a>
</header>
<nav class="chips" aria-label="Sections">
  <a href="#sec-overview">Overview</a><a href="#sec-approvals">Approvals <span id="apprcount"></span></a><a href="#sec-keys">Keys Hub</a><a href="#sec-voice">Voice</a><a href="#sec-auto">Automation</a><a href="#sec-privacy">Audit &amp; Privacy</a><a href="#sec-ask">Ask</a>
</nav>
<main id="top">
<div id="starnotice" style="display:none">
  <span>⭐ Enjoying Zeno? <a href="https://github.com/aazif2914/zeno" target="_blank" rel="noopener" onclick="starDone()">Star it on GitHub</a> — it helps the project grow.</span>
  <span><button onclick="starDone()">Star ★</button> <button onclick="dismissStar()" style="background:#26334d;color:#dbe4f0">Dismiss</button></span>
</div>

<section id="sec-overview">
  <div class="hero">
    <div class="panel rise" id="orbwrap">
      <div id="orb3d" style="width:280px;height:280px;position:relative"><canvas id="orb" width="280" height="280"></canvas></div>
      <div id="orbstate">standby</div>
    </div>
    <div class="rise d1">
      <h1 id="greeting">At your service, Boss.</h1>
      <p id="greetline">All systems nominal. Your approvals, memory and automations are on this deck.</p>
      <div class="statgrid">
        <div class="statrow"><span class="ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><ellipse cx="12" cy="5" rx="7" ry="3"/><path d="M5 5v14c0 1.7 3.1 3 7 3s7-1.3 7-3V5"/><path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3"/></svg></span><div><b id="st-facts">–</b><span>Memory facts</span></div><span></span><div class="bar"><i id="bar-facts"></i></div></div>
        <div class="statrow"><span class="ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1" fill="currentColor"/></svg></span><div><b id="st-knowledge">–</b><span>Learned items</span></div><span></span><div class="bar"><i id="bar-knowledge"></i></div></div>
        <div class="statrow"><span class="ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6Z"/><circle cx="12" cy="12" r="3"/></svg></span><div><b id="st-watchers">–</b><span>Watchers</span></div><span></span><div class="bar"><i id="bar-watchers"></i></div></div>
        <div class="statrow"><span class="ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 21V4"/><path d="M5 4h12l-2.5 4L17 12H5"/></svg></span><div><b id="st-approvals">–</b><span>Approvals waiting</span></div><span></span><div class="bar"><i id="bar-approvals"></i></div></div>
        <div class="statrow"><span class="ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 12h.01M11 12h.01M15 12h2"/></svg></span><div><b id="st-disk">–</b><span>Disk free</span></div><span></span><div class="bar"><i id="bar-disk"></i></div></div>
        <div class="statrow"><span class="ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2 4 14h6l-1 8 9-12h-6l1-8Z"/></svg></span><div><b id="st-mem">–</b><span>Memory used</span></div><span></span><div class="bar"><i id="bar-mem"></i></div></div>
      </div>
      <canvas id="spark" width="720" height="86"></canvas>
    </div>
  </div>
  <h2>Briefing <span class="tag">today · live</span></h2><pre id="brief">loading…</pre>
  <h2>Systems insights</h2><pre id="insights">loading systems…</pre>
</section>

<section id="sec-approvals">
  <h2>Approvals inbox <span class="tag">approve executes · deny kills</span></h2>
  <div class="grid" id="approvals" style="grid-template-columns:1fr">loading…</div>
  <p><button onclick="loadapprovals()">↻ Refresh</button></p>
  <pre id="apprresult" style="display:none"></pre>
</section>

<section id="sec-keys">
  <h2>API Keys Hub <span class="tag">local only · masked</span></h2>
  <p style="color:var(--dim)">Keys stay on this machine (`config/keys.json`, git-ignored) or in environment variables.</p>
  <div class="grid keygrid" id="keys"></div>
  <p><button class="primary" onclick="testkeys()">▶ Test all filled keys</button></p>
  <pre id="keytest" style="display:none"></pre>
</section>

<section id="sec-voice">
  <h2>Voice <span class="tag">free engines · villain warp</span></h2>
  <div class="grid voicegrid" id="voice"></div>
  <p id="voiceengines" style="color:var(--dim);font-family:Consolas,monospace"></p>
</section>

<section id="sec-auto">
  <h2>Automation</h2>
  <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(300px,1fr))">
    <div class="panel" style="display:flex;align-items:center;gap:1rem;flex-wrap:wrap">
      <label class="switch"><input type="checkbox" id="autostartsw" onchange="setautostart(this.checked)"><i></i></label>
      <div><b>Start Zeno at login</b><div id="autostart" style="color:var(--dim);font-size:.9rem">…</div></div>
    </div>
    <div class="panel"><b>Account watchers</b><div id="watchers" style="margin-top:.5rem">loading…</div></div>
  </div>
</section>

<section id="sec-privacy">
  <h2>Audit &amp; Privacy <span class="tag">purge is permanent</span></h2>
  <p style="color:var(--dim)">Everything Zeno stored, by source. Purge deletes those facts for good.</p>
  <div class="panel" id="privacy">loading…</div>
  <h2>Recent audit trail</h2><div class="panel" id="audit">loading…</div>
  <p><button onclick="loadprivacy()">↻ Refresh</button></p>
</section>

<section id="sec-ask">
  <h2>Ask Zeno</h2>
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
</main>
<script>
async function j(u,o){try{const r=await fetch(u,o);return await r.json()}catch(e){return {error:String(e)}}}
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function tickClock(){$('clock').textContent=new Date().toLocaleTimeString('en-GB')}
setInterval(tickClock,1000);tickClock();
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
  $('watchers').innerHTML=w.length?('<table>'+w.map(x=>'<tr><td>'+esc(x.platform)+'</td><td>'+esc(x.target)+'</td><td>'+(x.approved?'APPROVED':'awaiting')+'</td></tr>').join('')+'</table>'):'No watchers yet — add one with <code>watch youtube &lt;url&gt;</code>';
}
async function load(){
  $('brief').textContent=(await j('/api/briefing')).text||'…';
  const ks=(await j('/api/keys')).status||{};
  $('keys').innerHTML=Object.entries(ks).map(([k,v])=>{
    const filled=v&&v!=='— missing';
    return '<div class="panel keycard"><label><span class="pill '+(filled?'ok':'')+'"></span>'+esc(k)+'</label><div style="color:var(--dim);font-size:.9rem;margin-top:.2rem;font-family:Consolas,monospace">'+esc(v)+'</div><div class="row"><input type="password" id="k_'+k+'" placeholder="paste key"><button onclick="setk(\\''+k+'\\')">Save</button></div></div>'}).join('');
}
async function setk(k){await j('/api/keys',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider:k,key:document.getElementById('k_'+k).value})});load()}
async function testkeys(){const o=$('keytest');o.style.display='block';o.textContent='testing…';const r=await j('/api/keys/test');o.textContent=r.report||'done'}
async function loadapprovals(){
  const r=await j('/api/approvals');const list=r.approvals||[];
  $('approvals').innerHTML=list.length?list.map(a=>
    '<div class="panel appr"><b>#'+a.id+' · '+esc(a.kind)+'</b><div style="margin-top:.3rem">'+esc(a.detail)+'</div><div class="row"><button class="primary" onclick="decide('+a.id+',true)">✓ Approve &amp; execute</button><button class="danger" onclick="decide('+a.id+',false)">✕ Deny</button></div></div>').join('')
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
    '<div class="panel vcard '+(p===v.current?'on':'')+'"><b>'+esc(p)+(p===v.current?' · ACTIVE':'')+'</b><small>villain-grade warp profiles</small><div class="row"><button onclick="preview(\\''+p+'\\')">▶ Preview</button>'+(p===v.current?'':'<button onclick="setvoice(\\''+p+'\\')">Use this</button>')+'</div></div>').join('');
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
  x.strokeStyle=base;x.lineWidth=2;
  for(let i=0;i<48;i++){const a=i/48*Math.PI*2+orbT*0.05;const r1=104,r2=(i%6===0)?116:110;
    x.beginPath();x.moveTo(cx+Math.cos(a)*r1,cy+Math.sin(a)*r1);x.lineTo(cx+Math.cos(a)*r2,cy+Math.sin(a)*r2);x.stroke();}
  const rings=[[88,7,orbT*0.7],[74,5,-orbT*1.1],[60,4,orbT*1.7]];
  rings.forEach(([r,w,off],idx)=>{
    x.lineWidth=w;x.strokeStyle=glow+(0.85-idx*0.18)+')';
    for(let s=0;s<3;s++){const a0=off+s*(Math.PI*2/3);x.beginPath();x.arc(cx,cy,r,a0,a0+1.15);x.stroke();}
  });
  const sa=orbT*1.4;x.strokeStyle=glow+'0.5)';x.lineWidth=2;
  x.beginPath();x.moveTo(cx,cy);x.lineTo(cx+Math.cos(sa)*112,cy+Math.sin(sa)*112);x.stroke();
  const pulse=1+Math.sin(orbT*3)*0.05, r=50*pulse;
  let g=x.createRadialGradient(cx,cy,6,cx,cy,r*2.4);g.addColorStop(0,base);g.addColorStop(0.35,glow+'0.55)');g.addColorStop(1,'rgba(0,0,0,0)');
  x.fillStyle=g;x.beginPath();x.arc(cx,cy,r*2.4,0,7);x.fill();
  x.fillStyle='#02101c';x.beginPath();x.arc(cx,cy,r*0.66,0,7);x.fill();
  x.strokeStyle=base;x.lineWidth=2.5;x.beginPath();x.arc(cx,cy,r*0.66,0,7);x.stroke();
  x.fillStyle=base;x.font='bold 40px system-ui';x.textAlign='center';x.textBaseline='middle';x.fillText('Z',cx,cy+2);
  x.fillStyle=base;
  for(let i=0;i<5;i++){const a=orbT*(0.8+i*0.13)+i*0.9;const rr=80+Math.sin(orbT*2+i)*6;
    x.beginPath();x.arc(cx+Math.cos(a)*rr,cy+Math.sin(a)*rr,2,0,7);x.fill();}
  $('orbstate').textContent=alert?'attention — approvals waiting':'all systems nominal';
  if(!REDUCED)requestAnimationFrame(()=>drawOrb2D(alert));
}
async function loadinsights(){
  const i=await j('/api/insights');
  const alert=i.pending_approvals>0;
  if(window.__orb3d){window.setOrbAlert&&window.setOrbAlert(alert)}
  else{drawOrb2D(alert)}
  const pill=$('syspill');
  pill.textContent=alert?('ATTENTION · '+i.pending_approvals+' APPROVAL(S)'):'SYSTEMS NOMINAL';
  pill.classList.toggle('alert',alert);
  if(i.proactive&&i.proactive.length){
    $('greetline').textContent=i.proactive[0];
    tickerItems=i.proactive.concat(['all systems nominal']);
  }
  const s=i.system||{};
  $('st-disk').textContent=s.disk_free_gb!=null?(s.disk_free_gb+' GB'):'–';
  $('st-mem').textContent=s.memory&&s.memory.used_pct!=null?(s.memory.used_pct+'%'):'–';
  if(s.disk_total_gb)$('bar-disk').style.width=(s.disk_free_gb/s.disk_total_gb*100)+'%';
  if(s.memory&&s.memory.used_pct!=null)$('bar-mem').style.width=s.memory.used_pct+'%';
  $('insights').textContent='System: '+(s.platform||'')+' · disk free '+(s.disk_free_gb||'?')+'GB · memory '+JSON.stringify(s.memory||{})
    +String.fromCharCode(10)+'Proactive: '+((i.proactive||[]).join(' | '))
    +String.fromCharCode(10)+'Top entities: '+((i.entities||[]).map(e=>e.name+' ×'+e.count).join(', '));
  const rev=i.revenue_series||[];const c=$('spark');
  if(c&&rev.length){const x=c.getContext('2d');x.clearRect(0,0,720,90);
    const mx=Math.max(...rev,1);x.strokeStyle='#53e9ff';x.lineWidth=2;x.beginPath();
    rev.forEach((v,idx)=>{const px=idx*(700/(rev.length-1||1))+10,py=82-(v/mx)*70;idx?x.lineTo(px,py):x.moveTo(px,py)});
    x.stroke();x.fillStyle='#8fc3d9';x.font='11px Consolas,monospace';x.fillText('REVENUE 14D (WOOCOMMERCE): MAX $'+mx,10,14);}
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
function dismissStar(){localStorage.setItem('zeno_star_notice','done');document.getElementById('starnotice').style.display='none'}
function starDone(){dismissStar()}
if(!localStorage.getItem('zeno_star_notice')){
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
  const renderer=new THREE.WebGLRenderer({canvas:canvas,antialias:true,alpha:true,powerPreference:'low-power'});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.5));
  renderer.setSize(280,280,false);
  const scene=new THREE.Scene();
  const camera=new THREE.PerspectiveCamera(42,1,0.1,100);
  camera.position.set(0,0,5.2);
  const group=new THREE.Group();scene.add(group);
  const CYAN=new THREE.Color(0x2fd8ff), AMBER=new THREE.Color(0xffb454);
  let targetColor=CYAN.clone();
  const coreMat=new THREE.MeshStandardMaterial({color:0x062a3a,emissive:CYAN.clone(),emissiveIntensity:1.05,roughness:0.25,metalness:0.1});
  const core=new THREE.Mesh(new THREE.SphereGeometry(0.62,32,24),coreMat);group.add(core);
  const ringMats=[];
  function ring(radius,tube,rx,ry,op){
    const m=new THREE.MeshStandardMaterial({color:0x53e9ff,emissive:CYAN.clone(),emissiveIntensity:0.9,roughness:0.3,metalness:0.7,transparent:true,opacity:op});
    ringMats.push(m);
    const mesh=new THREE.Mesh(new THREE.TorusGeometry(radius,tube,12,90),m);
    mesh.rotation.x=rx;mesh.rotation.y=ry;group.add(mesh);return mesh;
  }
  const r1=ring(1.25,0.032,Math.PI*0.42,0.2,0.95);
  const r2=ring(1.45,0.02,Math.PI*0.62,Math.PI*0.3,0.8);
  const light=new THREE.PointLight(0x53e9ff,30,20);light.position.set(2,2,3);scene.add(light);
  scene.add(new THREE.AmbientLight(0x224455,1.2));
  const pGeo=new THREE.BufferGeometry();const pts=[];
  for(let i=0;i<120;i++){
    const th=Math.random()*Math.PI*2, ph=Math.acos(2*Math.random()-1), rr=1.85+Math.random()*0.4;
    pts.push(rr*Math.sin(ph)*Math.cos(th),rr*Math.sin(ph)*Math.sin(th),rr*Math.cos(ph));
  }
  pGeo.setAttribute('position',new THREE.Float32BufferAttribute(pts,3));
  const particles=new THREE.Points(pGeo,new THREE.PointsMaterial({color:0x53e9ff,size:0.02,transparent:true,opacity:0.7}));
  group.add(particles);
  window.setOrbAlert=(alert)=>{targetColor=(alert?AMBER:CYAN).clone();
    const el=document.getElementById('orbstate');
    if(el)el.textContent=alert?'attention — approvals waiting':'all systems nominal';};
  let mx=0,my=0,orbVisible=true;
  container.addEventListener('pointermove',e=>{const b=container.getBoundingClientRect();
    mx=((e.clientX-b.left)/b.width-0.5)*2;my=((e.clientY-b.top)/b.height-0.5)*2;});
  container.addEventListener('pointerleave',()=>{mx=0;my=0});
  if('IntersectionObserver' in window){
    new IntersectionObserver(en=>{orbVisible=en[0].isIntersecting},{threshold:0.05}).observe(container);
  }
  const clock=new THREE.Clock();let t=0;
  function animate(){
    const dt=Math.min(clock.getDelta(),0.05);
    if(orbVisible&&!document.hidden){
      t+=dt;
      r1.rotation.z+=dt*0.5;r2.rotation.z-=dt*0.35;
      particles.rotation.y+=dt*0.05;
      const pulse=1+Math.sin(t*2.6)*0.045;core.scale.setScalar(pulse);
      coreMat.emissive.lerp(targetColor,0.07);coreMat.emissiveIntensity=1.05+Math.sin(t*2.6)*0.18;
      ringMats.forEach(m=>{m.emissive.lerp(targetColor,0.07);m.color.lerp(targetColor,0.07)});
      light.color.lerp(targetColor,0.07);
      group.rotation.y+=((mx*0.35)-group.rotation.y)*0.06;
      group.rotation.x+=((my*0.28)-group.rotation.x)*0.06;
      renderer.render(scene,camera);
    }
    if(!REDUCED)requestAnimationFrame(animate);
  }
  renderer.compile(scene,camera);
  window.__orb3d=true;
  animate();
  window.addEventListener('resize',()=>{renderer.setSize(280,280,false)});
}catch(err){console.warn('Zeno 3D orb unavailable, 2D fallback active:',err)}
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
    print(f"Zeno dashboard: http://{host}:{port}  (Ctrl+C to stop)")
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
