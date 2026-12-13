'use strict';
const $ = id => document.getElementById(id);
const ZENO_TOKEN = (document.querySelector('meta[name="zeno-token"]') || {}).content || '';
const ICONS = {
  plus:'M12 5v14M5 12h14', home:'m3 10 9-7 9 7v10H3ZM9 20v-7h6v7',
  inbox:'M4 4h16l2 11v5H2v-5ZM2 15h6l2 3h4l2-3h6',
  layers:'m3 7 9-5 9 5-9 5ZM3 12l9 5 9-5M3 17l9 5 9-5',
  flow:'M5 3v12a4 4 0 0 0 4 4h9M5 7h10a4 4 0 0 1 4 4v8M2 3h6M16 16l3 3 3-3',
  plug:'M8 2v5M16 2v5M5 7h14M7 7v5a5 5 0 0 0 10 0V7M12 17v5',
  wave:'M3 10v4M7 6v12M12 3v18M17 6v12M21 10v4',
  shield:'m12 2 8 3v6c0 5-4 8-8 11-4-3-8-6-8-11V5ZM8 12l3 3 5-6',
  github:'M8 21v-4c-5 1-5-3-7-3M16 21v-4c0-2-1-3-1-3 5 0 6-3 6-6 0-2-1-3-2-4 0-1 0-2-1-3-3 0-4 2-6 2S9 1 6 1C5 2 5 3 5 4 4 5 3 6 3 8c0 3 1 6 6 6 0 0-1 1-1 3',
  menu:'M4 6h16M4 12h16M4 18h16', 'arrow-up':'M12 19V5m-6 6 6-6 6 6',
  sun:'M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1 1M18 18l1 1M5 19l1-1M18 6l1-1M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  screen:'M3 3h18v14H3ZM8 21h8M12 17v4', bookmark:'M6 3h12v18l-6-4-6 4Z',
  refresh:'M20 7V2l-4 4M4 17v5l4-4M20 7a9 9 0 0 0-16 1M4 17a9 9 0 0 0 16-1',
  search:'M21 21l-6-6M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0',
  clock:'M12 7v5l3 2M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
  check:'m5 12 4 4L19 6', sliders:'M4 7h16M4 17h16M8 4v6M16 14v6', close:'m6 6 12 12M6 18 18 6',
  play:'m9 5 11 7-11 7Z', file:'M6 2h8l5 5v15H5V2ZM14 2v6h5M8 13h8M8 17h6',
  mic:'M12 2a3 3 0 0 1 3 3v6a3 3 0 1 1-6 0V5a3 3 0 0 1 3-3ZM5 11a7 7 0 0 0 14 0M12 18v3M9 21h6',
  cpu:'M6 6h12v12H6ZM9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4'
};
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  for (const [key, value] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':'1.5','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true'})) svg.setAttribute(key, value);
  const path = document.createElementNS(svg.namespaceURI, 'path');
  path.setAttribute('d', ICONS[name] || ICONS.file); svg.append(path); return svg;
}
document.querySelectorAll('[data-icon]').forEach(el => el.append(icon(el.dataset.icon)));
function node(tag, className, text) {
  const el = document.createElement(tag); if (className) el.className = className;
  if (text != null) el.textContent = String(text); return el;
}
function action(label, onClick, className = 'secondary', iconName) {
  const el = node('button', className); el.type = 'button';
  if (iconName) el.append(icon(iconName)); el.append(document.createTextNode(label));
  el.addEventListener('click', () => onClick(el)); return el;
}
function empty(target, title, description, iconName='layers', command) {
  const box=node('div','empty-state'), symbol=node('span','empty-symbol');symbol.append(icon(iconName));
  box.append(symbol,node('h3','',title),node('p','',description));
  if(command) box.append(action('Add some context ↗',()=>compose(command)));
  target.replaceChildren(box);
}
function errorIn(target, error, retry) {
  empty(target,'Couldn’t load this view',error.message || 'Check that Zeno is running, then try again.','refresh');
  if (retry) target.firstChild.append(action('Try again', retry));
}
async function api(path, body, timeout=30000, signal) {
  const controller = new AbortController();
  const relay = () => controller.abort();
  if(signal) {if(signal.aborted) controller.abort(); else signal.addEventListener('abort', relay, {once:true});}
  const timer = setTimeout(()=>controller.abort(), timeout);
  try {
    const options = {signal:controller.signal,cache:'no-store'};
    if(body !== undefined) Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json','X-Zeno-Token':ZENO_TOKEN},body:JSON.stringify(body)});
    const response = await fetch(path,options);
    const result = await response.json();
    if(!response.ok || result.error || (result.ok === false && !result.report)) throw new Error(result.error || result.message || `Request failed (${response.status}). Try again.`);
    return result;
  } catch(error) {
    if(error.name==='AbortError') throw new Error('The request stopped responding. Check Zeno before trying again; an action may still be running.');
    if(error instanceof TypeError) throw new Error('Can’t reach Zeno. Start the local service, then try again.');
    throw error;
  } finally {clearTimeout(timer); if(signal) signal.removeEventListener('abort', relay);}
}
function setError(id, message='') {$(id).textContent=message;$(id).hidden=!message;}
let notifyTimer;
function notify(text) {clearTimeout(notifyTimer);$('notification').textContent=text;$('notification').hidden=false;notifyTimer=setTimeout(()=>$('notification').hidden=true,4500);}
async function busy(button, label, fn) {
  const saved=Array.from(button.childNodes);button.disabled=true;button.setAttribute('aria-busy','true');button.textContent=label;
  try{return await fn();} finally {button.replaceChildren(...saved);button.disabled=false;button.removeAttribute('aria-busy');}
}
const titles={home:'Operations',approvals:'Approvals',memory:'Memory',automation:'Automations',army:'Agent Army',devices:'Devices',settings:'Settings Hub',connections:'Connections',voice:'Voice studio',privacy:'Privacy & activity'};
let activeView='home', chatBusy=false, audio=null, memoryRequest=null;
const viewLoaders={approvals:loadApprovals,memory:loadMemory,automation:loadAutomation,army:loadArmy,devices:loadDevices,settings:()=>loadModels(),connections:()=>{loadKeys();loadServices();},voice:loadVoice,privacy:loadPrivacy};
function closeMenu() {$('sidebar').classList.remove('open');$('menu-toggle').setAttribute('aria-expanded','false');$('menu-toggle').setAttribute('aria-label','Open navigation');}
function route() {
  const [view, params='']=location.hash.slice(1).split('?');activeView=titles[view]?view:'home';
  document.querySelectorAll('.view').forEach(el=>el.hidden=el.id!=='view-'+activeView);
  document.querySelectorAll('[data-view]').forEach(el=>{if(el.dataset.view===activeView)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current');});
  $('view-title').textContent=titles[activeView];document.title=`Zeno · ${titles[activeView]}`;closeMenu();
  if (typeof stopSpectrum === 'function') stopSpectrum();
  if(activeView==='memory') $('memory-query').value=new URLSearchParams(params).get('q')||'';
  if(viewLoaders[activeView]) viewLoaders[activeView]();
}
window.addEventListener('hashchange',()=>{route();$('main').focus({preventScroll:true});window.scrollTo(0,0);});
$('menu-toggle').addEventListener('click',()=>{const open=$('sidebar').classList.toggle('open');$('menu-toggle').setAttribute('aria-expanded',String(open));$('menu-toggle').setAttribute('aria-label',open?'Close navigation':'Open navigation');});
document.addEventListener('click',e=>{if(!e.target.closest('#sidebar,#menu-toggle'))closeMenu();});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('sidebar').classList.contains('open')){closeMenu();$('menu-toggle').focus();}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();openPalette();}});
function compose(text) {
  const focus=()=>requestAnimationFrame(()=>$('q').focus());
  if(location.hash!=='#home'){window.addEventListener('hashchange',focus,{once:true});location.hash='home';}else focus();
  if(text!==undefined)$('q').value=text;
}
$('command-shortcut').addEventListener('click',()=>openPalette());
$('new-chat').addEventListener('click',()=>{if(chatBusy){compose();return;} $('conversation').replaceChildren();$('conversation').hidden=true;$('log-heading').hidden=true;$('welcome').hidden=false;setError('command-error');compose('');});
document.querySelectorAll('[data-compose]').forEach(el=>el.addEventListener('click',()=>compose(el.dataset.compose)));
document.querySelectorAll('[data-command]').forEach(el=>el.addEventListener('click',()=>{if(!chatBusy){compose(el.dataset.command);$('command-form').requestSubmit();}else notify('A command is already running.');}));
$('all-commands').addEventListener('click',()=>compose('help'));
$('today').textContent=new Intl.DateTimeFormat(undefined,{weekday:'long',month:'long',day:'numeric'}).format(new Date());
if(/Mac|iPhone|iPad/.test(navigator.platform)) document.querySelector('.command-shortcut kbd').textContent='⌘ K';
let appConnected=false, pendingApprovals=0, serverWakeActive=false, backendListening=false;
function refreshAppState(){
  const listening = serverWakeActive || backendListening;
  const state = !appConnected ? 'offline' : listening ? 'listening' : chatBusy ? 'thinking' : pendingApprovals > 0 ? 'attention' : 'online';
  document.body.dataset.state = state;
  const label = {offline:'OFFLINE',listening:'LISTENING',thinking:'THINKING',attention:'ATTENTION',online:'ONLINE'}[state];
  const el = $('state-badge-text'); if (el) el.textContent = label;
}
function setConnected(connected) {
  appConnected = connected; refreshAppState();
  $('sidebar-status').textContent=connected?'Connected locally':'Service unavailable';
  for(const id of ['local-dot','connection-dot'])$(id).className='status-dot '+(connected?'online':'offline');
  $('connection-status').textContent=connected?'Zeno is connected':'Connection interrupted';
  $('connection-description').textContent=connected?'The local service is reachable. Provider availability depends on your connections.':'Start the local service or check your connection. This page will try again.';
}
function updateInbox(count) {
  pendingApprovals = count; refreshAppState();
  $('approval-count').textContent=String(count);
  $('review-title').textContent=count?`${count} action${count===1?'':'s'} to review`:'You’re all caught up';
  $('review-description').textContent=count?'Take a look before Zeno carries them out.':'No actions are waiting for your approval.';
}
async function loadStatus() {
  try {
    const status=await api('/api/status');setConnected(true);
    $('facts-count').textContent=new Intl.NumberFormat().format(status.facts||0);
    $('knowledge-count').textContent=new Intl.NumberFormat().format(status.knowledge||0);
    const watchers=status.watchers||[];$('watcher-count').textContent=String(watchers.filter(w=>w.approved).length);
    updateInbox(status.pending_approvals||0);renderWatchers(watchers);renderGauges({memory:{used_pct:null}});loadRailServices();loadScreen();
  } catch(error) {setConnected(false);pendingApprovals=0;refreshAppState();for(const id of ['facts-count','knowledge-count','watcher-count','approval-count'])$(id).textContent='–';$('review-title').textContent='Inbox unavailable';$('review-description').textContent='Reconnect to check pending actions.';}
}
async function loadInsights() {
  try {
    const insights=await api('/api/system'), system=insights.system||{}, used=system.memory?.used_pct;
    renderGauges(system);
    $('memory-used').textContent=used!=null?`${used}%`:'Unavailable';
    $('disk-free').textContent=system.disk_free_gb!=null?`${system.disk_free_gb} GB`:'Unavailable';
    $('memory-bar').style.width=used!=null?`${Math.max(0,Math.min(100,used))}%`:'0%';
    if(used!=null)$('memory-meter').setAttribute('aria-valuenow',used);else $('memory-meter').removeAttribute('aria-valuenow');
    $('system-note').textContent=system.platform?`${system.platform} · Updated ${new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit'}).format(new Date())}`:'System details are unavailable.';
  } catch(error){$('system-note').textContent='System information is unavailable. Refresh the page to retry.';}
}
async function loadBrief(button) {
  const render=async()=>{
    try {
      const result=await api('/api/briefing');const lines=(result.text||'').split('\n').filter(line=>line.startsWith('• '));
      $('brief').replaceChildren();
      if(!lines.length){$('brief').append(node('p','muted','Your briefing is ready when you are. Ask Zeno for a briefing.'));return;}
      for(const line of lines.slice(0,4)) {
        const raw=line.slice(2), split=raw.indexOf(':'), title=split<0?'Update':raw.slice(0,split);
        let detail=split<0?raw:raw.slice(split+1).trim();
        if(title==='Store'&&detail.includes('not reachable'))detail=detail.includes('not configured')?'Connect WooCommerce to include orders and stock in your briefing.':'Your store could not be reached. Check its connection settings.';
        const item=node('div','brief-item'), p=node('p');
        item.append(icon(({Store:'plug',Memory:'layers',Watchers:'flow',Approvals:'inbox','Approvals waiting (1)':'inbox'})[title]||'file'));
        p.append(node('strong','',title),node('span','',detail));item.append(p);$('brief').append(item);
      }
    } catch(error){$('brief').replaceChildren(node('p','muted',error.message));}
  };
  if(button) await busy(button,'Refreshing…',render);else await render();
}
$('refresh-brief').addEventListener('click',e=>loadBrief(e.currentTarget));
function when(timestamp) {if(!timestamp)return 'Not recorded';const date=new Date(Number(timestamp)*1000);return Number.isNaN(date.valueOf())?'Not recorded':new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}).format(date);}
function renderActivity(list, target, limit) {
  target.replaceChildren();
  if(!list.length){target.append(node('p','muted','No activity yet. Your recorded actions will appear here.'));return;}
  for(const entry of list.slice(0,limit)) {
    const row=node('div','activity-item'), body=node('div');row.append(node('span','activity-dot'));body.append(node('strong','',String(entry.action||'Action').replaceAll('_',' ')),node('p','',entry.detail||entry.actor||'Zeno'),node('time','',when(entry.created_at)));row.append(body);target.append(row);
  }
}
async function loadActivity(){try{const {audit=[]}=await api('/api/audit');renderActivity(audit,$('home-activity'),3);}catch(error){$('home-activity').replaceChildren(node('p','muted','Activity is unavailable. Open Privacy & activity to retry.'));}}
async function loadApprovals() {
  try {
    const {approvals=[]}=await api('/api/approvals');updateInbox(approvals.length);$('approvals').replaceChildren();
    if(!approvals.length){empty($('approvals'),'Nothing waiting on you','Important actions will appear here before Zeno carries them out.','check');return;}
    for(const item of approvals) {
      const row=node('article','item-row'),body=node('div','item-body'),actions=node('div','item-actions');
      body.append(node('h3','',String(item.kind).replaceAll('_',' ')),node('p','',item.detail),node('div','item-meta',`Request #${item.id} · ${when(item.created_at)}`));
      for(const approved of [false,true]) actions.append(action(approved?'Approve & execute':'Decline',async button=>{
        Array.from(actions.children).forEach(child=>child.disabled=true);
        try {
          await busy(button,approved?'Executing…':'Declining…',async()=>{
            const result=await api(approved?'/api/approve':'/api/deny',{id:item.id},120000);
            $('approval-result').hidden=false;$('approval-result').textContent=result.reply||'Decision recorded.';
          });await loadApprovals();loadStatus();loadActivity();
        }catch(error){$('approval-result').hidden=false;$('approval-result').textContent=error.message;}
        finally{Array.from(actions.children).forEach(child=>child.disabled=false);}
      },approved?'primary':'secondary'));
      row.append(body,actions);$('approvals').append(row);
    }
  }catch(error){errorIn($('approvals'),error,loadApprovals);}
}
$('refresh-approvals').addEventListener('click',e=>busy(e.currentTarget,'Refreshing…',loadApprovals));
function sourceNode(source) {
  const text=String(source||'Unspecified source');
  try {const url=new URL(text);if(['http:','https:'].includes(url.protocol)){const link=node('a','source-link',text);link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';return link;}}catch(error){}
  return node('span','',text);
}
async function loadMemory() {
  if(memoryRequest)memoryRequest.abort();memoryRequest=new AbortController();const request=memoryRequest;
  try {
    const query=$('memory-query').value.trim(),{facts=[]}=await api('/api/memory?q='+encodeURIComponent(query),undefined,30000,request.signal);
    if(request!==memoryRequest)return;
    $('memory-results').replaceChildren();$('memory-count').textContent=`${facts.length} shown · newest first`;
    if(!facts.length){empty($('memory-results'),query?'No matching facts':'A fresh page','Save something useful with “remember:”, or learn from a source.','bookmark','remember: ');return;}
    for(const fact of facts) {const row=node('article','item-row'),body=node('div','item-body'),meta=node('div','item-meta');body.append(node('p','',fact.text));meta.append(sourceNode(fact.source),node('span','',when(fact.created_at)));if(fact.topic)meta.append(node('span','',fact.topic));body.append(meta);row.append(body);$('memory-results').append(row);}
  } catch(error){if(request===memoryRequest)errorIn($('memory-results'),error,loadMemory);}
}
$('memory-search').addEventListener('submit',e=>{e.preventDefault();const query=$('memory-query').value.trim(), hash='#memory'+(query?'?q='+encodeURIComponent(query):'');if(location.hash===hash)loadMemory();else location.hash=hash;});
function renderWatchers(watchers) {
  $('watchers').replaceChildren();
  if(!watchers.length){empty($('watchers'),'Nothing on watch yet','Add a YouTube or Instagram account. Zeno asks for your approval before watching.','flow','watch youtube ');return;}
  for(const watcher of watchers){const row=node('div','item-row'),body=node('div','item-body');body.append(node('h3','',watcher.platform),node('p','',watcher.target),node('div','item-meta',`${watcher.approved?'Approved':'Awaiting approval'} · Last run: ${watcher.last_run?when(watcher.last_run):'Not run yet'}`));row.append(body);$('watchers').append(row);}
}
async function loadAutomation() {
  loadStatus();
  try{const state=await api('/api/autostart');$('autostart-switch').checked=!!state.registered;$('autostart-status').textContent=state.registered?`Enabled · Starts at your next login (${state.platform}).`:`Disabled · Start Zeno manually (${state.platform||'this machine'}).`;}
  catch(error){setError('autostart-error',error.message);}
}
$('autostart-switch').addEventListener('change',async e=>{const input=e.currentTarget,enabled=input.checked;input.disabled=true;setError('autostart-error');try{await api('/api/autostart/set',{enabled});notify(enabled?'Zeno will start at your next login.':'Startup disabled.');await loadAutomation();}catch(error){input.checked=!enabled;setError('autostart-error',error.message);}finally{input.disabled=false;}});
const providerNames={gemini:'Google Gemini',openai:'OpenAI',claude:'Anthropic Claude',groq:'Groq',deepseek:'DeepSeek',openrouter:'OpenRouter',nvidia:'NVIDIA',opencode:'OpenCode',meta:'Meta / Instagram',custom:'Custom endpoint'};
async function loadKeys() {
  // Keep in-progress key edits intact when navigating within the workspace.
  if($('keys').querySelector('form'))return;
  $('keys').replaceChildren(node('p','muted','Loading providers…'));
  try {
    const result=await api('/api/keys');$('keys').replaceChildren();
    const custom=result.custom||{};
    for(const [provider,masked] of Object.entries(result.status||{})) {
      const row=node('form','provider-row'),symbol=node('span','provider-symbol',(providerNames[provider]||provider).slice(0,1)),info=node('div'),wrap=node('div','provider-input-wrap'),controls=node('div','provider-input'),input=node('input'),label=node('label','',providerNames[provider]||provider),error=node('p','provider-error');
      let hasKey=!!masked&&!String(masked).includes('missing');input.type='password';input.id='key-'+provider;input.name=provider;input.autocomplete='off';input.spellcheck=false;input.placeholder=hasKey?'Replace saved key…':'Paste API key…';label.htmlFor=input.id;error.id=input.id+'-error';error.setAttribute('role','alert');input.setAttribute('aria-describedby',error.id);
      const statusText=provider==='custom'
        ? (hasKey||custom.base_url?`Saved · ${masked} · ${custom.base_url||'no base URL yet'}${custom.model?' · '+custom.model:''} · Not tested`:'No API key saved · add base URL, model and key below')
        : (hasKey?`Saved · ${masked} · Not tested`:'No API key saved');
      info.append(label,node('p','provider-status',statusText));
      const save=node('button','secondary',provider==='custom'?'Save endpoint':'Save key');save.type='submit';controls.append(input,save);wrap.append(controls);
      let urlInput=null,modelInput=null;
      if(provider==='custom'){
        const extra=node('div','provider-input provider-extra');
        urlInput=node('input');urlInput.type='url';urlInput.id='custom-base-url';urlInput.name='custom_base_url';urlInput.autocomplete='off';urlInput.spellcheck=false;urlInput.placeholder='https://api.example.com/v1';urlInput.value=custom.base_url||'';urlInput.setAttribute('aria-label','Custom base URL');
        modelInput=node('input');modelInput.id='custom-model';modelInput.name='custom_model';modelInput.autocomplete='off';modelInput.spellcheck=false;modelInput.placeholder='Model name, e.g. gpt-4o-mini';modelInput.value=custom.model||'';modelInput.setAttribute('aria-label','Custom model name');
        extra.append(urlInput,modelInput);wrap.append(extra);
      }
      wrap.append(error);row.append(symbol,info,wrap);
      row.addEventListener('submit',async e=>{e.preventDefault();error.textContent='';
        const body={provider,key:input.value.trim()};
        if(provider==='custom'){
          body.base_url=urlInput.value.trim();body.model=modelInput.value.trim();
          if(!body.base_url){error.textContent='Add the custom base URL first — e.g. https://api.example.com/v1';urlInput.focus();return;}
          if(!input.value.trim()&&!hasKey){error.textContent='Paste a key, then Save endpoint.';input.focus();return;}
        }else if(!input.value.trim()){error.textContent='Paste a key to save it.';input.focus();return;}
        input.readOnly=true;try{await busy(save,'Saving…',async()=>{const saved=await api('/api/keys',body);if(provider==='custom'){hasKey=true;input.value='';info.lastChild.textContent=`Saved · ${saved.status?.custom||masked} · ${body.base_url}${body.model?' · '+body.model:''} · Not tested`;}else{input.value='';info.lastChild.textContent='Saved on this machine · Not tested';}});notify(provider==='custom'?'Custom endpoint saved. Use “Test saved keys” to connect.':`${providerNames[provider]||provider} key saved.`);}catch(err){error.textContent=err.message;}finally{input.readOnly=false;}});
      $('keys').append(row);
    }
  }catch(error){errorIn($('keys'),error,loadKeys);}
}
$('test-keys').addEventListener('click',async e=>{const output=$('key-result');output.hidden=false;output.textContent='Testing configured keys. Providers may take a moment…';try{await busy(e.currentTarget,'Testing…',async()=>{const result=await api('/api/keys/test',undefined,120000);output.textContent=result.report||'Checks completed.';});}catch(error){output.textContent=error.message;}});
function voiceName(profile){return String(profile).replace(/^zeno_/, '').replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());}
async function loadVoice() {
  try {
    const data=await api('/api/voice');$('selected-voice').textContent=voiceName(data.current||'No voice selected');$('voice-engines').textContent=data.engines||'No engines detected';$('voices').replaceChildren();
    for(const [index,profile] of (data.profiles||[]).entries()) {
      const selected=profile===data.current,row=node('article','item-row voice-row'+(selected?' selected':'')),body=node('div','item-body'),title=node('h3','',voiceName(profile)),actions=node('div','item-actions');
      if(selected)title.append(node('span','selected-label','Selected'));
      body.append(title,node('p','',profile.includes('natural')?'Clean delivery, without the voice effect.':profile.includes('sapi')?'Built-in Windows voice with a deeper tone.':profile.includes('offline')?'Local synthesis with a deeper tone.':'Original voice profile · Engine fallback enabled'));
      actions.append(action('Preview',async button=>{setError('voice-error');if(audio){audio.pause();audio=null;}try{await busy(button,'Preparing…',async()=>{const result=await api('/api/voice/preview',{profile},120000);if(!result.wav_b64)throw new Error('No audio was returned. Check the voice engine setup.');audio=new Audio('data:audio/wav;base64,'+result.wav_b64);try{await audio.play();}catch(error){throw new Error('Playback was blocked. Press Preview again to retry.');}notify('Playing '+voiceName(profile));});}catch(error){setError('voice-error',error.message);}},'secondary','play'));
      if(!selected)actions.append(action('Use voice',async button=>{setError('voice-error');try{await busy(button,'Selecting…',()=>api('/api/voice/set',{profile}));await loadVoice();notify('Voice selected: '+voiceName(profile));}catch(error){setError('voice-error',error.message);}}));
      row.append(node('span','voice-number',String(index+1).padStart(2,'0')),body,actions);$('voices').append(row);
    }
    if(!data.profiles?.length)empty($('voices'),'No voice profiles found','Run voice setup from the terminal to install a voice.','wave');
    loadMicStatus(); loadAudioDevices(); loadCompanion();
  }catch(error){errorIn($('voices'),error,loadVoice);}
}
async function loadAutonomy() {
  const wrap = $('autonomy-controls'); if (!wrap) return;
  try {
    const data = await api('/api/autonomy'), policy = data.autonomy || {};
    wrap.replaceChildren();
    for (const action of ['publish', 'send', 'build', 'deploy', 'trade']) {
      const label = node('label', 'autonomy-field', action[0].toUpperCase() + action.slice(1));
      const select = node('select');
      select.setAttribute('aria-label', action + ' autonomy');
      for (const mode of ['auto', 'approval']) {
        const option = node('option', '', mode === 'auto' ? 'Auto' : 'Approval');
        option.value = mode; select.append(option);
      }
      select.value = policy[action] || 'auto';
      select.addEventListener('change', async () => {
        setError('autonomy-error'); select.disabled = true;
        try {
          const saved = await api('/api/autonomy/set', {action, mode: select.value});
          notify(`${action[0].toUpperCase() + action.slice(1)} autonomy: ${saved.autonomy[action]}`);
        } catch (error) { setError('autonomy-error', error.message); loadAutonomy(); }
        finally { select.disabled = false; }
      });
      label.append(select); wrap.append(label);
    }
  } catch (error) { setError('autonomy-error', error.message); }
}
async function loadArmy() {
  try {
    const data = await api('/api/agents');
    const wrap = $('army-departments'); wrap.replaceChildren();
    for (const dept of data.departments || []) {
      const card = node('article', 'dept-card');
      const head = node('div', 'dept-head');
      head.append(node('span', 'dept-num', dept.number), node('h3', '', dept.name));
      card.append(head);
      if (dept.tagline) card.append(node('p', 'dept-tagline', dept.tagline));
      for (const agent of dept.agents || []) {
        const row = node('div', 'agent-row'), body = node('div', 'item-body');
        const title = node('h3', '');
        title.append(document.createTextNode(agent.name),
                     node('span', 'agent-status ' + agent.status,
                          agent.status === 'idle' ? 'Ready' : agent.status[0].toUpperCase() + agent.status.slice(1)));
        body.append(title, node('p', '', agent.mission),
                    node('div', 'item-meta', (agent.runs || agent.queued || agent.failed)
                      ? `${agent.runs} run(s) · ${agent.queued} queued · ${agent.failed} failed · last ${when(agent.last_run)}`
                      : 'No runs yet'));
        row.append(body, action('Assign', () => compose('objective ')));
        card.append(row);
      }
      wrap.append(card);
    }
    renderSidebarObjectives(data.recent_objectives || []);
    const recent = data.recent_objectives || [], box = $('army-objectives');
    box.replaceChildren();
    loadAutonomy();
    if (recent.length) {
      for (const o of recent) {
        const row = node('div', 'item-row'), body = node('div', 'item-body');
        const tasks = o.tasks || [];
        const done = tasks.filter(t => t.status === 'done').length;
        body.append(node('h3', '', o.objective),
                    node('div', 'item-meta', `${o.status || 'done'} · ${tasks.length ? `${done}/${tasks.length} tasks` : 'recorded'} · ${when(o.at)}`));
        if (tasks.length) {
          const trace = node('details', 'agent-trace');
          const summary = node('summary', '', `Execution trace (${done}/${tasks.length})`);
          trace.append(summary);
          for (const t of tasks) {
            const secs = (t.updated_at && t.created_at) ? Math.max(0, Math.round(t.updated_at - t.created_at)) : null;
            const line = node('div', 'trace-row');
            line.append(node('span', 'trace-status ' + t.status, t.status),
                        node('span', 'trace-title', `${t.agent_id}: ${t.title}`),
                        node('span', 'trace-chip', secs != null ? secs + 's' : ''));
            if (t.output) line.append(node('p', 'trace-output', t.output));
            trace.append(line);
          }
          body.append(trace);
        }
        row.append(body); box.append(row);
      }
    } else empty(box, 'No objectives yet', 'Type objective <goal> in the command bar to put the army to work.', 'cpu');
  } catch (error) { errorIn($('army-departments'), error, loadArmy); }
}
$('refresh-army').addEventListener('click', e => busy(e.currentTarget, 'Refreshing…', loadArmy));
async function loadPrivacy() {
  const results=await Promise.allSettled([api('/api/privacy'),api('/api/audit')]);
  if(results[0].status==='fulfilled') {
    const facts=results[0].value.facts||[];$('privacy').replaceChildren();
    if(!facts.length)empty($('privacy'),'Your memory is clear','Sources will appear here when Zeno saves facts.','shield');
    for(const item of facts) {
      const row=node('div','item-row'),body=node('div','item-body');body.append(sourceNode(item.source),node('p','',`${item.n} fact${item.n===1?'':'s'} · ${item.topic||'General context'}`));
      row.append(body,action('Delete source',async button=>{
        if(!confirm(`Permanently delete all saved facts from “${item.source}”? This cannot be undone.`))return;
        try{await busy(button,'Deleting…',async()=>{const result=await api('/api/privacy/purge',{source:item.source});$('privacy-result').textContent=`Deleted ${result.purged} saved facts.`;});loadPrivacy();loadStatus();}catch(error){$('privacy-result').textContent=error.message;}
      },'danger'));$('privacy').append(row);
    }
  }else errorIn($('privacy'),results[0].reason,loadPrivacy);
  if(results[1].status==='fulfilled'){renderActivity(results[1].value.audit||[],$('audit'),30);renderActivity(results[1].value.audit||[],$('home-activity'),3);}else errorIn($('audit'),results[1].reason,loadPrivacy);
}
$('refresh-privacy').addEventListener('click',e=>busy(e.currentTarget,'Refreshing…',loadPrivacy));
function showLog(){$('conversation').hidden=false;$('log-heading').hidden=false;$('welcome').hidden=true;}
function displayText(t){return String(t).replace(/\*\*/g,'').replace(/`/g,'').replace(/^#{1,6}\s+/gm,'').replace(/^(\s*)[-*•]\s+/gm,'$1• ');}
function setMessageBody(body,text){
  body.replaceChildren();
  if(String(text).startsWith('Objective:')){
    const lines=String(text).split('\n');
    body.append(node('p','',displayText(lines[0])));
    const steps=lines.filter(l=>/^[✓•✗]/.test(l));
    if(steps.length){
      const trace=node('details','agent-trace');
      trace.append(node('summary','','Execution trace'));
      for(const line of steps){
        const row=node('div','trace-row');
        row.append(node('span','trace-status '+(line[0]==='✓'?'done':line[0]==='✗'?'failed':'queued'),line[0]),
                   node('span','trace-title',line.slice(2)));
        trace.append(row);
      }
      body.append(trace);
    }
    const rest=lines.slice(1).filter(l=>!/^[✓•✗]/.test(l)).join('\n').trim();
    if(rest) body.append(node('pre','message-pre',displayText(rest)));
  } else {
    body.append(node('div','',displayText(text)));
  }
}
function message(role,text){
  const el=node('article','message '+role),label=node('div','message-label',role==='user'?'DIRECTIVE':'ZENO'),body=node('div','message-body');
  if(role==='assistant') setMessageBody(body,text); else body.append(node('div','',text));
  el.append(label,body);$('conversation').append(el);return {el,body};
}
function appendExchange(userText,assistantText,failed=false){showLog();message('user',userText);const reply=message('assistant',assistantText);if(failed)reply.el.classList.add('failed');return reply;}
async function runCommand(rawText){
  const text=(rawText||'').trim();if(!text||chatBusy)return false;
  chatBusy=true;refreshAppState();setError('command-error');showLog();
  message('user',text);const reply=message('assistant','Working…');$('q').value='';$('send').disabled=true;$('send').setAttribute('aria-busy','true');
  const longWait=setTimeout(()=>{reply.body.textContent='Still working. This directive is waiting for the local service or a provider.';},10000);
  try{const result=await api('/api/chat',{text},120000);setMessageBody(reply.body,result.reply||'The command returned no response. Check the activity log before trying again.');loadStatus();loadActivity();return true;}
  catch(error){reply.el.classList.add('failed');setMessageBody(reply.body,error.message);setError('command-error','Your directive is kept in the command bar so you can review it before trying again.');$('q').value=text;return false;}
  finally{clearTimeout(longWait);chatBusy=false;refreshAppState();$('send').disabled=false;$('send').removeAttribute('aria-busy');}
}
$('command-form').addEventListener('submit',e=>{e.preventDefault();runCommand($('q').value);});
$('q').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('command-form').requestSubmit();}});

/* Microphone: ONE toggle in the command bar, next to Send.
   ON  = companion ears always listening (say "Hey Zeno", Zeno replies out loud).
   OFF = microphone off; type directives and press Send.
   The Voice Studio "Test system mic" button still does a one-shot listen. */
function setMicStatus(text,mode='ready'){
  refreshAppState();
  $('mic-status-text').textContent=text;
  $('mic-dot').className='status-dot '+((mode==='ready'||mode==='wake')?'online':mode==='error'?'offline':'');
  $('mic-status').classList.toggle('listening',mode==='listening'||mode==='wake');
  $('mic-button').setAttribute('aria-pressed',String(serverWakeActive||mode==='listening'));
}
async function backendListen(){
  if(chatBusy){notify('A directive is already running.');return;}
  backendListening=true;setMicStatus('Listening through the system microphone…','listening');
  $('mic-button').disabled=true;
  try{
    const result=await api('/api/listen',{timeout_s:10,execute:true},60000);
    appendExchange(result.text,result.reply||'Directive received.');
    loadStatus();loadActivity();
  }catch(error){setError('command-error',error.message);setMicStatus('Microphone unavailable','error');}
  finally{backendListening=false;$('mic-button').disabled=false;loadCompanion();}
}
async function toggleMic(){
  setError('command-error');
  const next=!serverWakeActive;
  try{
    await busy($('mic-button'),'Working…',()=>api('/api/companion/set',{always_listening:next}));
    await loadCompanion();
    if(serverWakeActive){setMicStatus('Companion listening · say “Hey Zeno”','wake');notify('Microphone ON — Zeno always listens. Say “Hey Zeno”.');}
    else{setMicStatus('Microphone off · type your directive','ready');notify('Microphone OFF — type your directive and press Send.');}
  }catch(error){setError('command-error',error.message);}
}
$('mic-button').addEventListener('click',toggleMic);
$('top-mic').addEventListener('click',toggleMic);
async function loadMicStatus(){
  try{
    const status=await api('/api/mic/status');
    const parts=[];
    parts.push(status.backend_listen?`system mic (${status.engine}) ready`:'no system mic engine');
    parts.push(status.hotkey?.active?'Ctrl+Space hotkey active':status.hotkey?.available?'Ctrl+Space hotkey available':'Ctrl+Space hotkey needs pynput');
    if($('mic-panel-status'))$('mic-panel-status').textContent=parts.join(' · ');
    if(!backendListening)setMicStatus(serverWakeActive?'Companion listening · say “Hey Zeno”':status.backend_listen?'Microphone ready':'Text ready · No mic engine',serverWakeActive?'wake':'ready');
    const hotkeyButton=$('hotkey-start');
    if(hotkeyButton){hotkeyButton.disabled=!status.hotkey?.available||!!status.hotkey?.active;hotkeyButton.textContent=status.hotkey?.active?'Ctrl+Space hotkey active':'Enable Ctrl+Space hotkey';}
  }catch(error){if($('mic-panel-status'))$('mic-panel-status').textContent='Microphone status unavailable. Check that Zeno is connected.';}
}
$('system-listen').addEventListener('click',()=>{compose();backendListen();});
$('hotkey-start').addEventListener('click',async e=>{setError('mic-panel-error');try{await busy(e.currentTarget,'Enabling…',()=>api('/api/hotkey/start',{combo:'ctrl+space'}));notify('Ctrl+Space voice hotkey active.');loadMicStatus();}catch(error){setError('mic-panel-error',error.message);}});
let companionSettings={always_listening:true,voice_replies:true,followup_seconds:12};
let companionSeenTurns=null;
function syncCompanionButtons(){
  const listen=$('companion-listen'), voice=$('companion-voice'), follow=$('companion-followup');
  if(listen){listen.textContent='Always listening: '+(companionSettings.always_listening?'ON':'OFF');listen.setAttribute('aria-pressed',String(!!companionSettings.always_listening));}
  if(voice){voice.textContent='Spoken replies: '+(companionSettings.voice_replies?'ON':'OFF');voice.setAttribute('aria-pressed',String(!!companionSettings.voice_replies));}
  if(follow){follow.textContent='Follow-up window: '+(companionSettings.followup_seconds||12)+'s';}
}
async function loadCompanion(){
  try{
    const status=await api('/api/companion');
    companionSettings={...companionSettings,...(status.settings||{})};
    serverWakeActive=!!status.active;
    syncCompanionButtons();
    const stream=status.streaming||{};
    if($('companion-status'))$('companion-status').textContent=status.active
      ? (stream.awake?'Listening now — awake and waiting for your directive.':'Listening in the background for “Hey Zeno”.')
      : (companionSettings.always_listening?'Companion is starting or paused. Tap Start background ears.':'Companion listening is off. Turn Always listening on.');
    if($('companion-engine'))$('companion-engine').textContent='Ears: '+(stream.engine&&stream.engine!=='none'?stream.engine:'no speech engine')+(status.mode&&status.mode!=='off'?` · ${status.mode}`:'');
    const heard=stream.last_command||stream.last_text||'';
    if($('companion-heard'))$('companion-heard').textContent=heard
      ? `Last heard: “${heard}”${stream.last_reply?` · Reply: “${stream.last_reply}”`:''}`
      : 'Say “Hey Zeno” followed by a directive.';
    $('mic-button').setAttribute('aria-pressed',String(serverWakeActive));
    refreshAppState();
    const turns=stream.companion_turns||0;
    if(companionSeenTurns===null)companionSeenTurns=turns;
    else if(turns>companionSeenTurns){
      companionSeenTurns=turns;
      if(stream.last_command){appendExchange(stream.last_command,stream.last_reply||'Done, Boss.');loadStatus();loadActivity();}
    }
    if(!backendListening){
      if(serverWakeActive)setMicStatus(stream.awake&&stream.last_text?`Awake — heard: “${stream.last_text.slice(0,60)}”`:'Companion listening · say “Hey Zeno”','wake');
      else if($('mic-status-text').textContent.startsWith('Companion listening'))setMicStatus('Microphone off · type your directive','ready');
    }
  }catch(error){if($('companion-status'))$('companion-status').textContent='Companion status unavailable. Check that Zeno is connected.';}
}
let screenWatching=false;
async function loadScreen(){
  try{
    const st=await api('/api/screen/status');
    screenWatching=!!st.watching;
    const btn=$('screen-watch-toggle');
    if(btn){btn.textContent=st.watching?'Screen watch: ON':'Screen watch: OFF';btn.setAttribute('aria-pressed',String(st.watching));}
    const el=$('screen-now');
    if(el){
      if(st.last_text)el.textContent=`${st.last_title?st.last_title+' · ':''}${st.last_text}`;
      else if(st.watching)el.textContent=st.ocr_available?'Watching your screen — ask “what am i doing?” any time.':'Watching (vision on window change) — ask “what do you see?” any time.';
      else el.textContent='Screen watch is off. Turn it on and ask “what am i doing?” any time.';
    }
  }catch(error){const el=$('screen-now');if(el)el.textContent='Screen awareness unavailable.';}
}
$('screen-look').addEventListener('click',async e=>{setError('screen-error');try{const r=await busy(e.currentTarget,'Looking…',()=>api('/api/screen/look',{},120000));compose();appendExchange('What do you see?',r.text||'I could not read the screen, Boss.');loadScreen();}catch(error){setError('screen-error',error.message);}});
$('screen-watch-toggle').addEventListener('click',async e=>{setError('screen-error');try{await busy(e.currentTarget,'Working…',()=>api('/api/screen/watch',{enabled:!screenWatching}));notify(screenWatching?'Screen watch off.':'Screen watch on.');loadScreen();}catch(error){setError('screen-error',error.message);}});
async function pollMicLive(){
  if(document.hidden||activeView!=='home'||!serverWakeActive||backendListening)return;
  try{
    const s=await api('/api/mic/level');
    const el=$('mic-status-text');if(!el)return;
    if(s.awake)el.textContent=s.last_text?`Awake — heard: “${s.last_text.slice(0,70)}”`:'Zeno is awake — speak your directive';
    else if((s.level||0)>0.015)el.textContent='Listening… I can hear you';
    else if(s.last_text)el.textContent=`Companion listening · last heard: “${s.last_text.slice(0,60)}”`;
    else el.textContent='Companion listening · say “Hey Zeno”';
  }catch(error){/* status text keeps last value */}
}
async function setCompanionPatch(patch,message){
  setError('companion-error');
  try{
    const result=await api('/api/companion/set',patch);
    companionSettings={...companionSettings,...(result.settings||{})};
    serverWakeActive=!!result.active;
    syncCompanionButtons();notify(message);await loadCompanion();
  }catch(error){setError('companion-error',error.message);}
}
async function loadWakeService(){
  const button = $('wake-service-toggle');
  await loadCompanion();
  if (button) button.textContent = serverWakeActive ? 'Background ears ON — tap to stop' : 'Start background ears';
}
async function loadModels(){
  try{
    const data=await api('/api/models');
    const select=$('model-select');if(!select)return;
    select.replaceChildren();
    const models=data.models||[];
    if(!models.length){
      const opt=node('option','','No desktop models found — start OpenCode desktop');opt.value='';select.append(opt);
    }else{
      const groups={};
      for(const id of models){const provider=id.includes('/')?id.split('/')[0]:'opencode';(groups[provider]=groups[provider]||[]).push(id);}
      for(const provider of Object.keys(groups).sort()){
        const group=document.createElement('optgroup');group.label=provider;
        for(const id of groups[provider]){
          const opt=document.createElement('option');opt.value=id;opt.textContent=id.includes('/')?id.slice(id.indexOf('/')+1):id;
          if(id===data.current)opt.selected=true;
          group.append(opt);
        }
        select.append(group);
      }
    }
    $('model-source').textContent=data.source==='opencode-desktop'?'Live from OpenCode desktop':'Desktop service not reachable';
    $('model-current').textContent=data.current||'Not set';
    if(data.source==='opencode-desktop'&&!data.current){
      select.selectedIndex=0;
      $('model-result').textContent='Choose a model and press “Use model”.';
    }
  }catch(error){setError('model-error',error.message);}
}
$('model-save').addEventListener('click',async()=>{
  setError('model-error');const select=$('model-select');
  if(!select||!select.value){setError('model-error','Start OpenCode desktop so Zeno can list models.');return;}
  try{
    await busy($('model-save'),'Saving…',()=>api('/api/models/set',{model:select.value}));
    $('model-current').textContent=select.value;$('model-result').textContent='Saved. New conversations use '+select.value+'.';
    notify('Brain model set to '+select.value);loadModels();
  }catch(error){setError('model-error',error.message);}
});
$('model-test').addEventListener('click',async()=>{
  setError('model-error');$('model-result').textContent='';const select=$('model-select');
  try{
    const result=await busy($('model-test'),'Testing…',()=>api('/api/models/test',{model:select?select.value:''},120000));
    $('model-result').textContent='Model replied: '+(result.reply||'(empty reply)');
  }catch(error){setError('model-error',error.message);}
});
$('companion-listen').addEventListener('click',()=>setCompanionPatch({always_listening:!companionSettings.always_listening},companionSettings.always_listening?'Companion listening paused.':'Companion listening enabled.'));
$('companion-voice').addEventListener('click',()=>setCompanionPatch({voice_replies:!companionSettings.voice_replies},companionSettings.voice_replies?'Spoken replies off.':'Spoken replies on.'));
$('companion-followup').addEventListener('click',()=>{
  const options=[8,12,20,30];const next=options[(options.indexOf(Number(companionSettings.followup_seconds)) + 1) % options.length] || 12;
  setCompanionPatch({followup_seconds:next},'Follow-up window: '+next+'s.');
});
async function loadMicLevel(){
  const bar = $('mic-level-bar'), text = $('mic-level-text');
  if (!bar || !text || activeView !== 'voice') return;
  try {
    const status = await api('/api/mic/level');
    const pct = Math.min(100, Math.round((status.level || 0) * 300));
    bar.style.width = pct + '%';
    text.textContent = status.active
      ? `Microphone level: ${pct}% · ${status.awake ? 'awake — listening for your directive' : pct > 5 ? 'hearing you' : 'streaming, waiting for speech'} · ${status.engine || 'asr'}`
      : (status.available ? 'Microphone level: companion is paused — turn Always listening on' : 'Microphone level: streaming unavailable (install sounddevice)');
    if (status.error) text.textContent = 'Microphone stream error: ' + status.error;
  } catch (error) { text.textContent = 'Microphone level unavailable — check the local service.'; }
}
let spectrumStream = null, spectrumCtx = null, spectrumRAF = 0;
function stopSpectrum() {
  cancelAnimationFrame(spectrumRAF);
  if (spectrumStream) spectrumStream.getTracks().forEach(track => track.stop());
  spectrumStream = null; spectrumCtx = null;
  const button = $('spectrum-toggle');
  if (button) button.textContent = 'Show live spectrum';
}
$('spectrum-toggle').addEventListener('click', async e => {
  if (spectrumStream) { stopSpectrum(); return; }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    spectrumStream = stream;
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    spectrumCtx = ctx;
    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 64;
    source.connect(analyser);
    const canvas = $('spectrum'), g = canvas.getContext('2d');
    const data = new Uint8Array(analyser.frequencyBinCount);
    const draw = () => {
      analyser.getByteFrequencyData(data);
      g.clearRect(0, 0, canvas.width, canvas.height);
      g.fillStyle = '#d9ad76';
      for (let i = 0; i < 9; i++) {
        const v = data[Math.floor(i * data.length / 9)] / 255;
        const h = Math.max(2, v * canvas.height);
        g.fillRect(i * 29 + 2, canvas.height - h, 22, h);
      }
      spectrumRAF = requestAnimationFrame(draw);
    };
    draw();
    e.currentTarget.textContent = 'Hide live spectrum';
  } catch (error) { setError('mic-panel-error', 'Microphone spectrum unavailable: ' + error.message); }
});
$('wake-service-toggle').addEventListener('click', async e => {
  setError('mic-panel-error');
  try {
    await busy(e.currentTarget, 'Working…', () => api(serverWakeActive ? '/api/wake/stop' : '/api/wake/start', {}));
    serverWakeActive=!serverWakeActive;
    notify(serverWakeActive ? 'Background companion ears started.' : 'Background companion ears stopped.');
    await loadCompanion();
  } catch (error) { setError('mic-panel-error', error.message); }
});
function dismissStar(){try{localStorage.setItem('zeno_star_notice','done');}catch(error){}$('starnotice').hidden=true;}
$('dismiss-star').addEventListener('click',dismissStar);$('star-link').addEventListener('click',dismissStar);
try{if(!localStorage.getItem('zeno_star_notice')&&!localStorage.getItem('aurelius_star_notice')){$('starnotice').hidden=false;setTimeout(()=>$('starnotice').hidden=true,10000);}}catch(error){}
window.addEventListener('beforeunload',e=>{if($('q').value.trim()||Array.from(document.querySelectorAll('#keys input')).some(el=>el.value.trim())){e.preventDefault();e.returnValue='';}});
/* ── Brahma-style shell: collapsibles, state badge, palette, devices ── */
function applyCollapsed(){
  const left = localStorage.getItem('zeno_left_collapsed') === '1';
  const right = localStorage.getItem('zeno_right_collapsed') === '1';
  document.body.classList.toggle('collapsed-left', left);
  document.body.classList.toggle('collapsed-right', right);
  $('left-toggle').setAttribute('aria-expanded', String(!left));
  $('right-toggle').setAttribute('aria-expanded', String(!right));
}
$('left-toggle').addEventListener('click', () => {
  const on = document.body.classList.toggle('collapsed-left');
  localStorage.setItem('zeno_left_collapsed', on ? '1' : '0');
  $('left-toggle').setAttribute('aria-expanded', String(!on));
});
$('right-toggle').addEventListener('click', () => {
  const on = document.body.classList.toggle('collapsed-right');
  localStorage.setItem('zeno_right_collapsed', on ? '1' : '0');
  $('right-toggle').setAttribute('aria-expanded', String(!on));
});
document.querySelectorAll('[data-goto]').forEach(btn => btn.addEventListener('click', () => { location.hash = '#' + btn.dataset.goto; }));
const PALETTE_ITEMS = [
  ...['home:Operations', 'approvals:Approvals', 'memory:Memory', 'automation:Automations', 'army:Agent Army', 'devices:Devices', 'settings:Settings Hub', 'connections:Connections', 'voice:Voice Studio', 'privacy:Privacy & Activity'].map(s => {
    const [hash, label] = s.split(':');
    return {label: 'Go to ' + label, hint: 'Page', run: () => { location.hash = '#' + hash; }};
  }),
  {label: 'Morning briefing', hint: 'Command', run: () => { location.hash = 'home'; runCommand('briefing'); }},
  {label: 'System status', hint: 'Command', run: () => { location.hash = 'home'; runCommand('system status'); }},
  {label: 'Proactive check', hint: 'Command', run: () => { location.hash = 'home'; runCommand('proactive'); }},
  {label: 'What do you see?', hint: 'Command', run: () => { location.hash = 'home'; runCommand('what do you see?'); }},
  {label: 'Objective — put the army to work', hint: 'Objective', run: () => compose('objective ')},
  {label: 'Watch video & build same-design website — paste link', hint: 'Build', run: () => compose('watch and build ')},
  {label: 'Watch & learn a video — paste link', hint: 'Learn', run: () => compose('watch and learn ')},
  {label: 'Build a website for…', hint: 'Build', run: () => compose('build a website for ')},
  {label: 'Research a topic and save sources', hint: 'Research', run: () => compose('research ')},
  {label: 'Plan an objective (dry run)', hint: 'Objective', run: () => compose('plan ')},
  {label: 'Circuit advisor', hint: 'Devices', run: () => { location.hash = 'devices'; setTimeout(() => $('circuit-q').focus(), 60); }},
  {label: 'Brain model — choose OpenCode desktop model', hint: 'Settings', run: () => { location.hash = 'settings'; setTimeout(() => { loadModels(); $('model-select').focus(); }, 80); }},
  {label: 'Companion mode — always listening', hint: 'Voice', run: () => { location.hash = 'voice'; }},
  {label: 'Agent roster and status', hint: 'Command', run: () => { location.hash = 'home'; runCommand('agents'); }},
  {label: 'Autonomy policy', hint: 'Army', run: () => { location.hash = 'army'; }},
  {label: 'Commands help', hint: 'Command', run: () => { location.hash = 'home'; runCommand('help'); }},
];
let paletteFiltered = PALETTE_ITEMS, paletteIndex = 0;
function renderPalette(query) {
  const tokens = query.toLowerCase().split(/\s+/).filter(Boolean);
  paletteFiltered = PALETTE_ITEMS.filter(item => tokens.every(t => item.label.toLowerCase().includes(t)));
  paletteIndex = Math.min(paletteIndex, Math.max(0, paletteFiltered.length - 1));
  const list = $('palette-list'); list.replaceChildren();
  if (!paletteFiltered.length) { list.append(node('p', 'muted palette-empty', 'No matches — try “objective”, “circuit” or a page name.')); return; }
  paletteFiltered.forEach((item, i) => {
    const btn = node('button', 'palette-item' + (i === paletteIndex ? ' active' : ''));
    btn.type = 'button'; btn.setAttribute('role', 'option');
    btn.append(document.createTextNode(item.label), node('span', 'palette-hint', item.hint));
    btn.addEventListener('click', () => { closePalette(); item.run(); });
    btn.addEventListener('mouseenter', () => { paletteIndex = i; renderPalette($('palette-input').value); });
    list.append(btn);
  });
}
function openPalette() {
  $('palette-scrim').hidden = false; paletteIndex = 0;
  $('palette-input').value = ''; renderPalette('');
  requestAnimationFrame(() => $('palette-input').focus());
}
function closePalette() { $('palette-scrim').hidden = true; }
$('palette-input').addEventListener('input', e => { paletteIndex = 0; renderPalette(e.target.value); });
$('palette-input').addEventListener('keydown', e => {
  if (e.key === 'ArrowDown') { e.preventDefault(); paletteIndex = Math.min(paletteFiltered.length - 1, paletteIndex + 1); renderPalette(e.target.value); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); paletteIndex = Math.max(0, paletteIndex - 1); renderPalette(e.target.value); }
  else if (e.key === 'Enter') { e.preventDefault(); const item = paletteFiltered[paletteIndex]; if (item) { closePalette(); item.run(); } }
  else if (e.key === 'Escape') { closePalette(); }
});
$('palette-scrim').addEventListener('click', e => { if (e.target === $('palette-scrim')) closePalette(); });
async function pollTopWave() {
  if (document.hidden) return;
  let level = 0, active = false;
  try { const s = await api('/api/mic/level'); level = s.level || 0; active = !!s.active; } catch (e) { /* keep flat */ }
  const now = Date.now() / 180;
  for (const id of ['top-wave']) {
    const canvas = $(id); if (!canvas) continue;
    const g = canvas.getContext('2d');
    g.clearRect(0, 0, canvas.width, canvas.height);
    g.fillStyle = active ? '#d9ad76' : '#3c5263';
    for (let i = 0; i < 12; i++) {
      const vary = 0.6 + 0.4 * Math.abs(Math.sin(now + i * 1.7));
      const h = Math.max(2, Math.min(26, (2 + level * 300 * vary)));
      g.fillRect(i * 10 + 1, canvas.height - h, 6, h);
    }
  }
}
function renderGauges(sys) {
  if (!sys) return;
  const mem = sys.memory?.used_pct;
  if (mem != null) {
    $('gauge-mem-val').textContent = mem + '%';
    $('gauge-mem-bar').style.width = Math.min(100, mem) + '%';
  }
  if (sys.disk_free_gb != null) {
    $('gauge-disk-val').textContent = sys.disk_free_gb + ' GB';
    if (sys.disk_total_gb) $('gauge-disk-bar').style.width = Math.round(sys.disk_free_gb / sys.disk_total_gb * 100) + '%';
  }
  $('gauge-appr-val').textContent = String(pendingApprovals);
  $('gauge-appr-bar').style.width = Math.min(100, pendingApprovals * 25) + '%';
}
async function loadRailServices() {
  const wrap = $('rail-services'); if (!wrap) return;
  try {
    const data = await api('/api/services/status');
    wrap.replaceChildren();
    const labels = {spotify: 'Spotify', smart_home: 'Smart Home', gmail: 'Gmail', broker: 'Broker', discord: 'Discord'};
    for (const [key, label] of Object.entries(labels)) {
      const st = data[key] || {};
      const on = key === 'broker' ? st.configured : key === 'discord' ? st.configured : key === 'spotify' ? !!st.detail?.startsWith('user') || st.configured : st.configured;
      const row = node('div', 'metric-row');
      row.append(node('span', '', label), node('strong', '', on ? 'Connected' : 'Off'));
      wrap.append(row);
    }
  } catch (error) { wrap.replaceChildren(node('p', 'muted', 'Services unavailable')); }
}
function renderSidebarObjectives(recent) {
  const box = $('sidebar-objectives'); if (!box) return;
  box.replaceChildren();
  if (!recent?.length) { box.append(node('p', 'muted', 'No objectives yet')); return; }
  for (const o of recent.slice(0, 3)) {
    const item = node('a', 'sidebar-objective');
    item.href = '#army';
    item.append(node('span', 'sidebar-objective-text', o.objective || ''), node('span', 'sidebar-objective-status', o.status || 'done'));
    box.append(item);
  }
}
async function loadSidebarObjectives() {
  try { const d = await api('/api/agents'); renderSidebarObjectives(d.recent_objectives || []); } catch (e) { /* sidebar is decorative */ }
}
function deviceCard(title, lines) {
  const card = node('article', 'device-card');
  card.append(node('h3', '', title));
  for (const line of lines) card.append(node('p', '', line));
  return card;
}
async function loadDevices() {
  const wrap = $('devices-grid');
  try {
    const d = await api('/api/devices');
    wrap.replaceChildren();
    const homeLines = [d.smart_home?.status?.detail || ''];
    for (const e of d.smart_home?.entities || []) homeLines.push(`${e.entity_id}: ${e.state}`);
    if (d.smart_home?.detail) homeLines.push(d.smart_home.detail);
    wrap.append(deviceCard('Smart Home (Home Assistant)', homeLines.length > 1 ? homeLines : ['No entities reported']));
    wrap.append(deviceCard('Tuya LAN', (d.tuya?.devices || []).map(x => x.id) .length ? d.tuya.devices.map(x => x.id) : ['No Tuya devices configured']));
    const phones = d.phone?.devices || [];
    wrap.append(deviceCard('Phone (ADB)', phones.length ? phones.map(x => `${x.serial || x.id || ''} ${x.model || ''}`.trim()) : ['No Android device connected']));
    wrap.append(deviceCard('Spotify', [d.spotify?.detail || '']));
    wrap.append(deviceCard('Discord', [`installed=${d.discord?.installed} configured=${d.discord?.configured}`]));
    wrap.append(deviceCard('Broker', [`${d.broker?.environment || ''} broker configured=${d.broker?.configured}`]));
  } catch (error) { errorIn(wrap, error, loadDevices); }
}
$('refresh-devices').addEventListener('click', e => busy(e.currentTarget, 'Refreshing…', loadDevices));
function setDeviceLayout(listMode) {
  $('devices-grid').classList.toggle('list', listMode);
  $('devices-grid-btn').setAttribute('aria-pressed', String(!listMode));
  $('devices-list-btn').setAttribute('aria-pressed', String(listMode));
}
$('devices-grid-btn').addEventListener('click', () => setDeviceLayout(false));
$('devices-list-btn').addEventListener('click', () => setDeviceLayout(true));
let circuitUrl = null;
$('circuit-form').addEventListener('submit', async e => {
  e.preventDefault();
  const out = $('circuit-result'); out.replaceChildren(node('p', 'muted', 'Working out the wiring…'));
  try {
    const r = await api('/api/circuit?q=' + encodeURIComponent($('circuit-q').value.trim()));
    out.replaceChildren();
    if (r.diagram_svg) {
      if (circuitUrl) URL.revokeObjectURL(circuitUrl);
      circuitUrl = URL.createObjectURL(new Blob([r.diagram_svg], {type: 'image/svg+xml'}));
      const img = node('img', 'circuit-svg'); img.src = circuitUrl; img.alt = 'Circuit wiring diagram';
      out.append(img);
    }
    const pre = node('pre', '', (r.wiring || []).map(w => `${w.component}.${w.from} -> ${w.to}${w.note ? ' (' + w.note + ')' : ''}`).join('\n')
      + '\n\n' + (r.warnings || []).map(w => 'Warning: ' + w).join('\n')
      + '\n\n' + (r.sketch || r.detail || ''));
    out.append(pre);
  } catch (error) { out.replaceChildren(node('p', 'inline-error', error.message)); }
});
const SERVICE_LABELS = {spotify: 'Spotify', smart_home: 'Smart Home', gmail: 'Gmail', broker: 'Broker (Alpaca)', discord: 'Discord'};
function serviceDetail(key, st) {
  if (!st) return 'Unknown';
  if (key === 'broker') return `${st.environment} broker — ${st.configured ? 'configured' : 'not configured'}`;
  if (key === 'discord') return `installed=${st.installed} configured=${st.configured}`;
  return st.detail || (st.configured ? 'configured' : 'not configured');
}
async function loadServices() {
  const wrap = $('service-cards'); if (!wrap) return;
  try {
    const data = await api('/api/services/status');
    wrap.replaceChildren();
    for (const [key, label] of Object.entries(SERVICE_LABELS)) {
      const card = node('article', 'device-card');
      const result = node('p', 'service-result', serviceDetail(key, data[key]));
      const test = action('Test Connection', async btn => {
        await busy(btn, 'Testing…', async () => {
          const r = await api('/api/services/test', {service: key});
          result.textContent = (r.ok ? 'OK — ' : 'Failed — ') + r.detail;
        });
      });
      card.append(node('h3', '', label), result, test);
      wrap.append(card);
    }
  } catch (error) { errorIn(wrap, error, loadServices); }
}
async function loadAudioDevices() {
  const inSel = $('audio-in'), outSel = $('audio-out');
  if (!inSel || !outSel) return;
  try {
    const d = await api('/api/audio/devices');
    for (const [sel, values] of [[inSel, d.inputs || []], [outSel, d.outputs || []]]) {
      sel.replaceChildren();
      for (const v of values) { const o = node('option', '', v); o.value = v; sel.append(o); }
      if (!values.length) { const o = node('option', '', 'Default'); o.value = 'Default'; sel.append(o); }
    }
    if (d.detail) setError('audio-error', d.detail);
  } catch (error) { setError('audio-error', error.message); }
}
for (const [id, key] of [['audio-in', 'input_device'], ['audio-out', 'output_device']]) {
  $(id).addEventListener('change', async e => {
    setError('audio-error');
    const body = {input_device: $('audio-in').value, output_device: $('audio-out').value};
    try { await api('/api/audio/settings', body); notify('Audio device saved.'); }
    catch (error) { setError('audio-error', error.message); }
  });
}
applyCollapsed();
route();loadStatus();loadBrief();loadActivity();loadInsights();loadMicStatus();loadWakeService();loadSidebarObjectives();
setInterval(()=>{if(!document.hidden)loadStatus();},30000);
setInterval(()=>{if(!document.hidden&&activeView==='army')loadArmy();},5000);
setInterval(()=>{if(!document.hidden&&activeView==='voice')loadMicLevel();},700);
setInterval(()=>{if(!document.hidden)loadCompanion();},3000);
setInterval(pollMicLive,1200);
setInterval(pollTopWave,700);
