let opsLoading=false, opsSaving=false;
const routes={gemini:'Gemini',claude:'Claude',openai:'OpenAI',groq:'Groq',deepseek:'DeepSeek',
  openrouter:'OpenRouter',nvidia:'NVIDIA',opencode:'OpenCode API',custom:'Custom API',
  'opencode-desktop':'OpenCode Desktop','opencode-local':'OpenCode service','ollama-local':'Ollama offline'};
const routeName=key=>routes[key]||key;
function paintOps(data){
  const {routing,ollama,voice,host,interaction}=data;
  const answered=routing.activity.find(item=>item.outcome==='answered'||item.outcome==='partial');
  $('ops-current').textContent=answered?`${routeName(answered.route)} · ${(answered.ms/1000).toFixed(1)} s total`:'Waiting for the first reply.';
  $('ops-model').textContent=answered?.model||'—';
  const paused=Object.entries(routing.cooldowns);
  const order=node('p','ops-order',interaction.prefer_ollama?
    'Everyday chat: Ollama → API or OpenCode':'Everyday chat: API → OpenCode → Ollama');
  $('ops-routes').replaceChildren(order);
  if(!paused.length)$('ops-routes').append(node('p','muted','No active cooldowns'));
  for(const [key,seconds] of paused){
    const row=node('p','ops-paused');row.append(node('span','',routeName(key)),node('strong','',`Cooldown · ${seconds}s`));
    $('ops-routes').append(row);
  }
  $('ops-activity').replaceChildren();
  for(const item of routing.activity){
    const row=node('div','ops-event');
    const mark=node('span','ops-event-state',item.outcome.replaceAll('_',' '));
    mark.dataset.outcome=item.outcome;
    row.append(node('time','',new Date(item.at*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})),
      node('span','ops-event-name',routeName(item.route)),mark,node('span','ops-ms',`${(item.ms/1000).toFixed(1)} s`));
    $('ops-activity').append(row);
  }
  if(!routing.activity.length)$('ops-activity').append(node('p','muted','No model requests in this session.'));
  $('ops-ollama').textContent=ollama.installed?`${ollama.model} · Ready`:ollama.running?'Ollama is running. Install the 0.8B model.':'Start Ollama on this PC to enable offline replies.';
  $('ops-install').hidden=ollama.installed;
  if(!opsSaving){
    $('ops-local').checked=interaction.prefer_ollama;
    $('ops-early').checked=interaction.early_speech;
  }
  $('ops-profile').textContent=`${voiceName(voice.profile)} · ${voice.phase||'idle'}`;
  const ram=host.memory?.used_pct;
  $('ops-ram').textContent=ram==null?'Unavailable':ram+'%';
  $('ops-disk').textContent=host.disk_free_gb==null?'Unavailable':host.disk_free_gb+' GB';
  $('ops-cpu').textContent=host.cpu_count??'Unavailable';
}
async function loadSystemConsole(){
  if(opsLoading)return;
  opsLoading=true;
  try{paintOps(await api('/api/system-console',undefined,8000));setError('ops-error');}
  catch(error){setError('ops-error',error.message);}
  finally{opsLoading=false;}
}
$('ops-refresh').addEventListener('click',loadSystemConsole);
for(const [id,key] of [['ops-local','prefer_ollama'],['ops-early','early_speech']]){
  $(id).addEventListener('change',async event=>{
    const input=event.currentTarget,wanted=input.checked;
    input.disabled=true;opsSaving=true;
    try{
      const result=await api('/api/system-console/settings',{[key]:wanted});
      input.checked=result.interaction[key];
      setError('ops-error');
    }catch(error){input.checked=!wanted;setError('ops-error',error.message);}
    finally{input.disabled=false;opsSaving=false;}
  });
}
setInterval(()=>{if(activeView==='system'&&!document.hidden)loadSystemConsole();},4500);
