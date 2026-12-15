let studioRequest=0;
const studioNote=message=>{$('studio-msg').textContent=message;};
function studioItems(container, items, emptyText, makeRow){
  const list=$(container);
  list.replaceChildren();
  if(!items.length)list.append(node('p','muted',emptyText));
  else for(const item of items)list.append(makeRow(item));
}
function studioRow(title){
  const row=node('article','studio-row');
  row.append(node('strong','',title));
  return row;
}
async function studioPost(button, name, body, onResult){
  try{
    const result=await busy(button,'Working…',()=>api('/api/studio/'+name,body));
    if(result.message)studioNote(result.message);
    if(onResult)await onResult(result);
  }catch(error){studioNote(error.message);}
}
function studioRemove(kind,id,label='Remove'){
  return action(label,button=>studioPost(button,'remove',{kind,id},loadStudio));
}
function studioTab(name){
  for(const button of document.querySelectorAll('[data-studio-tab]')){
    button.setAttribute('aria-pressed',String(button.dataset.studioTab===name));
  }
  for(const panel of document.querySelectorAll('[data-studio-panel]'))panel.hidden=panel.dataset.studioPanel!==name;
  if(name!=='desktop'){clearStudioPreview();stopGesture();}
  if(name!=='sync')$('sync-password').value='';
}
for(const tab of document.querySelectorAll('[data-studio-tab]'))tab.addEventListener('click',()=>studioTab(tab.dataset.studioTab));
function editStudioSequence(item){
  const form=$('studio-sequence-form');
  form.reset();
  form.elements.namedItem('id').value=item?.id||'';
  form.elements.namedItem('name').value=item?.name||'';
  form.elements.namedItem('value').value=item?.value||'';
  $('studio-sequence-heading').textContent=item?'Edit sequence':'Build a sequence';
  form.elements.namedItem('name').focus();
}
async function loadStudio(){
  const request=++studioRequest;
  try{
    const data=await api('/api/studio');
    if(request!==studioRequest||activeView!=='studio')return;
    $('studio-pending').textContent=data.pending;
    $('studio-due').textContent=data.due;
    const target=$('studio-targets'), current=target.value;
    target.replaceChildren(...data.targets.map(value=>{
      const option=node('option','',value);option.value=value;return option;
    }));
    if(data.targets.includes(current))target.value=current;
    studioItems('studio-projects',data.projects,'No project folders yet.',item=>{
      const row=studioRow(item.name);
      const controls=node('div','studio-actions');
      controls.append(action('Open folder',button=>studioPost(button,'project-open',{id:item.id})),
        action('Show files',button=>studioPost(button,'project-files',{id:item.id},result=>{
          $('studio-project-preview').hidden=false;
          $('studio-project-path').textContent=result.path;
          $('studio-project-tools').replaceChildren(
            action('Prepare code summary',()=>compose('code summary '+result.path)),
            action('Prepare Git status',()=>compose('git check '+result.path)));

          const files=$('studio-project-files');
          files.replaceChildren(...result.files.map(file=>node('li','',file.name+(file.directory?'/':''))));
          if(!result.files.length)files.append(node('li','','This folder is empty.'));
          if(result.more)files.append(node('li','muted','Open the folder to see more files.'));
        })),studioRemove('project',item.id,'Unlink'));
      row.append(node('p','muted',item.value),controls);
      return row;
    });
    studioItems('studio-sequences',data.sequences,'No sequences saved.',item=>{
      const row=studioRow(item.name), controls=node('div','studio-actions');
      const at=node('input');at.type='time';at.value=data.sequence_times[item.id]||'';at.setAttribute('aria-label','Daily time for '+item.name);
      controls.append(action('Request run',button=>studioPost(button,'sequence-run',{id:item.id},async()=>{
        await loadStudio(); loadStatus();
      }),'primary'),action('Edit',()=>editStudioSequence(item)),action('Export',()=>exportStudioSequence(item)),studioRemove('sequence',item.id));
      row.append(node('pre','',item.value),controls);
      const schedule=node('div','studio-actions');
      schedule.append(at,action('Schedule daily',button=>studioPost(button,'sequence-schedule',{id:item.id,value:at.value},loadStudio)));
      if(data.sequence_times[item.id])schedule.append(action('Remove schedule',button=>studioPost(button,'sequence-unschedule',{id:item.id},loadStudio)));
      row.append(schedule);
      return row;
    });
    $('studio-templates').replaceChildren(...data.templates.map(template=>
      action('Use '+template.name,button=>studioPost(button,'template',{id:template.id},async result=>{
        await loadStudio();editStudioSequence(result.item);
      }))
    ));
    studioItems('studio-aliases',data.aliases,'No app shortcuts yet.',item=>{
      const row=studioRow(item.name), controls=node('div','studio-actions');
      controls.append(action('Open '+item.value,button=>studioPost(button,'alias-open',{id:item.id})),studioRemove('alias',item.id));
      row.append(controls);
      return row;
    });
    studioItems('plugin-list',data.plugins||[],'No registered plugins.',item=>{
      const row=studioRow(item.name);
      const controls=node('div','studio-actions');
      controls.append(action('Request run',button=>studioPost(button,'plugin-run',{id:item.id},loadStatus)),
        studioRemove('plugin',item.id,'Unregister'));
      row.append(node('p','muted',item.value),controls);
      return row;
    });
    studioItems('studio-clips',data.clips,'No saved clips.',item=>{
      const row=studioRow(item.name), controls=node('div','studio-actions');
      controls.append(action('Copy',button=>studioPost(button,'clip-copy',{id:item.id})),studioRemove('clip',item.id));
      row.append(node('pre','',item.value),controls);
      return row;
    });
  }catch(error){if(activeView==='studio')studioNote(error.message);}
}
for(const [formId, actionId] of Object.entries({
  'studio-project-form':'project','studio-sequence-form':'sequence',
  'studio-alias-form':'alias','studio-browser-form':'browser-open'
})){
  $(formId).addEventListener('submit',event=>{
    event.preventDefault();
    const form=event.currentTarget;
    studioPost(event.submitter,actionId,Object.fromEntries(new FormData(form)),async()=>{
      form.reset();
      if(actionId==='sequence')editStudioSequence();
      if(actionId!=='browser-open'){studioNote('Saved.');await loadStudio();}
    });
  });
}
$('studio-sequence-new').addEventListener('click',()=>editStudioSequence());
$('studio-capture-clip').addEventListener('click',event=>studioPost(event.currentTarget,'clip-save',{},async()=>{
  studioNote('Clipboard text saved.');await loadStudio();
}));
$('studio-window').addEventListener('click',event=>studioPost(event.currentTarget,'foreground',{},result=>{
  $('studio-window-title').textContent=result.title||result.detail;
}));
$('studio-screen').addEventListener('click',event=>studioPost(event.currentTarget,'capture',{},result=>{
  if(activeView!=='studio'||document.querySelector('[data-studio-panel="desktop"]').hidden)return;
  $('studio-image').src='data:image/jpeg;base64,'+result.preview;
  $('studio-preview').hidden=false;
}));
function clearStudioPreview(){
  $('studio-preview').hidden=true;
  $('studio-image').removeAttribute('src');
}
$('studio-screen-clear').addEventListener('click',clearStudioPreview);
$('open-dock').addEventListener('click',async()=>{
  if(window.pywebview?.api?.show_compact){
    try{if(!(await window.pywebview.api.show_compact()))throw new Error("The compact dock is unavailable.");}catch(error){notify(error.message);}
  }else{location.hash='dock';}
});
$('dock-main').addEventListener('click',async()=>{
  if(window.pywebview?.api?.show_main){
    try{await window.pywebview.api.show_main();}catch(error){notify(error.message);}
  }else{location.hash='studio';}
});
$('dock-form').addEventListener('submit',async event=>{
  event.preventDefault();
  const input=$('dock-ask'), text=input.value.trim();
  if(!text)return;
  $('dock-reply').textContent='Waiting for Zeno…';
  try{
    const result=await busy(event.submitter,'Sending…',async()=>{
      const {id}=await api('/api/threads/active');
      return api('/api/chat',{text,thread_id:id},120000);
    });
    input.value='';$('dock-reply').textContent=result.reply;
  }catch(error){$('dock-reply').textContent=error.message;}
});

function exportStudioSequence(item){
  const json=JSON.stringify({format:'zeno-sequence-v1',name:item.name,steps:item.value.split('\n')},null,2);
  const url=URL.createObjectURL(new Blob([json],{type:'application/json'}));
  const link=node('a');link.href=url;link.download='zeno-sequence.json';link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
$('studio-pack').addEventListener('change',async event=>{
  const picker=event.currentTarget,file=picker.files[0];
  picker.value='';
  if(!file)return;
  try{
    if(file.size>6000)throw new Error('Choose a sequence pack under 6 KB.');
    const item=(await api('/api/studio/pack-import',{value:await file.text()})).item;
    await loadStudio();
    editStudioSequence(item);
    studioNote('Sequence imported. Review the steps before requesting a run.');
  }catch(error){studioNote(error.message);}
});
function applyStudioTheme(theme){
  document.documentElement.dataset.palette=theme;
  $('studio-theme').value=theme;
}
$('studio-theme').addEventListener('change',async event=>{
  const picker=event.currentTarget;
  try{
    picker.disabled=true;
    const result=await api('/api/studio/appearance',{value:picker.value});
    applyStudioTheme(result.theme);
  }catch(error){applyStudioTheme(document.documentElement.dataset.palette||'original');notify(error.message);}
  finally{picker.disabled=false;}
});
api('/api/studio/appearance').then(({theme})=>applyStudioTheme(theme)).catch(()=>{});

$('kasa-form').addEventListener('submit',async event=>{
  event.preventDefault();
  const button=event.submitter, action=button?.value||'check';
  const value=event.currentTarget.elements.namedItem('value').value.trim();
  const status=$('kasa-status');
  status.textContent='Checking…';
  try{
    const endpoint=action==='check'?'kasa-contact':'kasa-prepare';
    const result=await busy(button,'Working…',()=>api('/api/studio/'+endpoint,{value,on:action==='on'}));
    status.textContent=result.message||result.name+' · '+(result.on?'On':'Off');
    if(result.approval_id)loadStatus();
  }catch(error){status.textContent=error.message;}
});
$('plugin-form').addEventListener('submit',event=>{
  event.preventDefault();
  const form=event.currentTarget;
  studioPost(event.submitter,'plugin-install',Object.fromEntries(new FormData(form)),async()=>{
    form.reset();studioNote('Plugin registered. Request approval before running it.');await loadStudio();
  });
});
const syncCodec=new TextEncoder();
const syncContext=syncCodec.encode('Zeno workspace snapshot v1');
function as64(bytes){
  let value='';
  for(let offset=0;offset<bytes.length;offset+=8192)value+=String.fromCharCode(...bytes.subarray(offset,offset+8192));
  return btoa(value);
}
function from64(text){return Uint8Array.from(atob(text),c=>c.charCodeAt(0));}
async function syncKey(salt){
  const password=$('sync-password').value;
  if(password.length<12)throw new Error('Use a passphrase of at least 12 characters.');
  if(!crypto.subtle)throw new Error('Open Zeno in its local desktop window to encrypt snapshots.');
  const secret=await crypto.subtle.importKey('raw',syncCodec.encode(password),'PBKDF2',false,['deriveKey']);
  return crypto.subtle.deriveKey({name:'PBKDF2',salt,iterations:600000,hash:'SHA-256'},secret,
    {name:'AES-GCM',length:256},false,['encrypt','decrypt']);
}
const syncFolder=()=>$('sync-folder').value.trim();
async function listSyncFiles(){
  const folder=syncFolder(), {files}=await api('/api/studio/sync/list',{folder});
  studioItems('sync-files',files,'No synced Zeno snapshots found.',file=>{
    const row=studioRow(new Date(file.modified*1000).toLocaleString());
    row.append(action('Restore missing items',async button=>{
      try{
        const report=await busy(button,'Restoring…',async()=>{
          const envelope=await api('/api/studio/sync/read',{folder,name:file.name});
          const key=await syncKey(from64(envelope.salt));
          let plain;
          try{
            plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:from64(envelope.iv),additionalData:syncContext},key,from64(envelope.ciphertext));
          }catch(error){throw new Error('The passphrase is incorrect or the snapshot is damaged.');}
          return api('/api/studio/sync/merge',{snapshot:JSON.parse(new TextDecoder().decode(plain))});
        });
        studioNote(`Restored ${report.added} items. Kept ${report.skipped} existing items.`);
        await loadStudio();
      }catch(error){studioNote(error.message);}
    }));
    return row;
  });
}
$('sync-list').addEventListener('click',async event=>{
  try{await busy(event.currentTarget,'Checking…',listSyncFiles);}catch(error){studioNote(error.message);}
});
$('sync-save').addEventListener('click',async event=>{
  try{
    await busy(event.currentTarget,'Encrypting…',async()=>{
      const folder=syncFolder(), salt=crypto.getRandomValues(new Uint8Array(16));
      const iv=crypto.getRandomValues(new Uint8Array(12)),key=await syncKey(salt);
      const body=await api('/api/studio/sync/export',{profile:$('sync-profile').checked});
      const sealed=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:syncContext},key,syncCodec.encode(JSON.stringify(body)));
      const envelope={version:1,salt:as64(salt),iv:as64(iv),ciphertext:as64(new Uint8Array(sealed))};
      await api('/api/studio/sync/write',{folder,envelope});
      await listSyncFiles();
    });
    studioNote('Encrypted snapshot written to the cloud folder.');
  }catch(error){studioNote(error.message);}
});

async function refreshOverlay(){
  try{
    const status=await api('/api/status');
    $('overlay-state').textContent=`${status.pending_approvals} approvals waiting · ${status.facts} saved facts`;
    $('overlay-watch').textContent=`${(status.watchers||[]).filter(watcher=>watcher.approved).length} approved watchers`;
  }catch(error){$('overlay-state').textContent=error.message;}
}
$('open-overlay').addEventListener('click',async()=>{
  try{
    if(window.pywebview?.api?.show_overlay){
      if(!(await window.pywebview.api.show_overlay()))throw new Error('Could not open the overlay.');
    }else{location.hash='overlay';}
  }catch(error){studioNote(error.message);}
});
$('overlay-main').addEventListener('click',()=>{
  if(window.pywebview?.api?.show_main)window.pywebview.api.show_main();
  else location.hash='studio';
});
setInterval(()=>{if(activeView==='overlay'&&!document.hidden)refreshOverlay();},4000);

let gestureStream=null, gestureFrame=0, gestureEpoch=0, gestureLast=0, gestureArmed=false, cursorPending=false;
let smoothGesture=null;
function stopGesture(){
  gestureEpoch++;
  cancelAnimationFrame(gestureFrame);
  if(gestureStream)for(const track of gestureStream.getTracks())track.stop();
  gestureStream=null;
  $('gesture-video').srcObject=null;
  $('gesture-pane').hidden=true;
  $('gesture-stop').hidden=true;
  $('gesture-start').disabled=false;
  gestureArmed=false;smoothGesture=null;
  if(window.pywebview?.api?.enable_cursor)window.pywebview.api.enable_cursor(false).catch(()=>{});
}
function scanMarker(now){
  if(!gestureStream)return;
  gestureFrame=requestAnimationFrame(scanMarker);
  const video=$('gesture-video');
  if(now-gestureLast<80||video.readyState<2)return;
  gestureLast=now;
  const canvas=$('gesture-canvas'),w=canvas.width,h=canvas.height,ctx=canvas.getContext('2d',{willReadFrequently:true});
  ctx.setTransform(-1,0,0,1,w,0);ctx.drawImage(video,0,0,w,h);ctx.resetTransform();
  const data=ctx.getImageData(0,0,w,h).data;
  let hits=0,sx=0,sy=0;
  for(let y=0;y<h;y+=2)for(let x=0;x<w;x+=2){
    const i=(y*w+x)*4,r=data[i],g=data[i+1],b=data[i+2];
    if(g>115&&g>r*1.35&&g>b*1.3){
      sx+=x;sy+=y;hits++;
    }
  }
  const status=$('gesture-status');
  if(hits<12||hits>650){smoothGesture=null;status.textContent='Looking for the green marker.';return;}
  const target={x:sx/hits/w,y:sy/hits/h};
  smoothGesture=smoothGesture?{x:(smoothGesture.x+target.x)/2,y:(smoothGesture.y+target.y)/2}:target;
  ctx.beginPath();ctx.arc(smoothGesture.x*w,smoothGesture.y*h,9,0,Math.PI*2);ctx.strokeStyle='#aaffbb';ctx.lineWidth=3;ctx.stroke();
  status.textContent=gestureArmed?'Marker tracked · F8 releases Windows cursor control.':'Marker tracked · Preview only.';
  if(gestureArmed&&!cursorPending){
    cursorPending=true;
    window.pywebview.api.move_cursor(smoothGesture.x,smoothGesture.y).then(active=>{
      if(!active)gestureArmed=false;
    }).catch(()=>{gestureArmed=false;}).finally(()=>{cursorPending=false;});
  }
}
$('gesture-start').addEventListener('click',async()=>{
  const epoch=++gestureEpoch;
  $('gesture-start').disabled=true;
  try{
    const stream=await navigator.mediaDevices.getUserMedia({audio:false,video:{width:320,height:240}});
    if(epoch!==gestureEpoch){for(const track of stream.getTracks())track.stop();return;}
    gestureStream=stream;$('gesture-video').srcObject=stream;
    await $('gesture-video').play();
    $('gesture-pane').hidden=false;$('gesture-stop').hidden=false;
    $('gesture-arm').hidden=!window.pywebview?.api?.enable_cursor;
    gestureFrame=requestAnimationFrame(scanMarker);
  }catch(error){stopGesture();$('gesture-status').textContent='Camera unavailable. Check Windows camera permissions.';}
});
$('gesture-arm').addEventListener('click',async()=>{
  if(gestureStream)gestureArmed=await window.pywebview.api.enable_cursor(true);
});
$('gesture-stop').addEventListener('click',()=>{stopGesture();$('gesture-status').textContent='Camera stopped.';});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&gestureStream)stopGesture();});
window.addEventListener('pagehide',stopGesture);
