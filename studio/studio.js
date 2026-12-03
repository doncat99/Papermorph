'use strict';
const $ = id => document.getElementById(id);
let project = null;
let selected = null;
let status = {};
let assets = [];
let dirty = false;
let busy = false;
let mode = 'edge';
let toastTimer;

async function api(path, data) {
  let response;
  try {response = await fetch(path, data === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});}
  catch {throw new Error(t('network.unavailable'));}
  if (!response.ok) {
    let message = t('network.failed');
    try { message = (await response.json()).error || message; } catch {}
    throw new Error(message);
  }
  return response.headers.get('Content-Type')?.includes('application/json') ? response.json() : response.blob();
}
function notify(message, error=false) {
  const el=$('toast'); el.textContent=message; el.className=error?'error':''; el.hidden=false;
  clearTimeout(toastTimer); toastTimer=setTimeout(()=>el.hidden=true,4500);
}
function setDirty(value) { dirty=value; $('save-state').textContent=t(value?'state.unsaved':'state.saved'); $('save').disabled=!project||!value||busy; }
function scene() { return project?.scenes.find(item=>item.id===selected); }
function markChanged() { setDirty(true); }
function uniqueSceneId() { let id; do { id='s'+Math.random().toString(36).slice(2,10); } while(project.scenes.some(s=>s.id===id)); return id; }
function pictureUrl(name) { return `/asset/${project.id}/${name}`; }
function render() {
  $('workspace').hidden=!project||!editorMode; $('welcome').hidden=!!project;
  $('pipeline').hidden=!project||editorMode; $('editor-toolbar').hidden=!project||!editorMode;
  $('save').hidden=!editorMode; $('export').hidden=!editorMode;
  if (!project) return;
  renderWorkflow();
  $('project-title').textContent=project.title;
  $('scene-count').textContent=t('scene.count',{count:project.scenes.length});
  $('export').disabled=busy||!project.scenes.length;
  $('preview').disabled=busy||!project.scenes.length;
  $('scene-list').replaceChildren(); $('timeline').replaceChildren();
  for (const [index,item] of project.scenes.entries()) {
    const li=document.createElement('li');
    const button=document.createElement('button'); button.type='button'; button.className='scene-item'+(item.id===selected?' active':'');
    button.innerHTML=`<span class="scene-number">${String(index+1).padStart(2,'0')}</span><span class="scene-copy"><strong></strong><small></small></span><span class="scene-dot${status[item.id]?' ready':''}"></span>`;
    button.querySelector('strong').textContent=item.title||t('scene.untitled');
    button.querySelector('small').textContent=t(status[item.id]?'scene.audioReady':item.narration?'scene.audioPending':'scene.silent');
    button.onclick=()=>selectScene(item.id); li.append(button); $('scene-list').append(li);
    const tile=document.createElement('button'); tile.type='button'; tile.className='timeline-item'+(item.id===selected?' active':'');
    const num=document.createElement('small'); num.textContent=`${t('editor.chapter').toUpperCase()} ${String(index+1).padStart(2,'0')}`;
    const title=document.createElement('span'); title.textContent=item.title||t('scene.untitled');
    tile.append(num,title); tile.onclick=()=>selectScene(item.id); $('timeline').append(tile);
  }
  if (!project.scenes.length) { const empty=document.createElement('div');empty.className='timeline-empty';empty.textContent=t('scene.empty');$('timeline').append(empty); }
  renderAssets();
  renderInspector();
}
function renderAssets() {
  $('asset-count').textContent=t('asset.count',{count:assets.length});
  $('asset-list').replaceChildren();
  if (!assets.length) {const empty=document.createElement('span');empty.className='empty';empty.textContent=t('asset.empty');$('asset-list').append(empty);return;}
  for (const name of assets) {const button=document.createElement('button');button.type='button';button.title=t('asset.use');button.disabled=!scene();const img=document.createElement('img');img.src=pictureUrl(name);img.alt=t('asset.imported');button.append(img);button.onclick=()=>{scene().image=name;markChanged();renderInspector();};$('asset-list').append(button);}
}
function renderInspector() {
  const s=scene(); $('inspector-empty').hidden=!!s; $('inspector-fields').hidden=!s;
  if (!s) return;
  $('scene-title').value=s.title; $('scene-visual').value=s.visual; $('scene-narration').value=s.narration;
  $('scene-motion').value=s.motion||'still';
  $('image-preview').replaceChildren();
  if (s.image) {const img=document.createElement('img');img.src=pictureUrl(s.image);img.alt=t('asset.current');$('image-preview').append(img);}
  else {const hint=document.createElement('span');hint.textContent=t('image.empty');$('image-preview').append(hint);}
  $('remove-image').disabled=!s.image;
  const index=project.scenes.findIndex(item=>item.id===s.id);
  $('move-up').disabled=index===0; $('move-down').disabled=index===project.scenes.length-1;
  $('audio-state').textContent=t(status[s.id]?'audio.ready':s.narration?'audio.pending':'audio.silent');
  $('audio-state').className='audio-state'+(status[s.id]?' ready':'');
}
function selectScene(id) { selected=id; render(); }
async function refreshProjects() {
  const projects=await api('/api/projects'); const select=$('projects'); select.replaceChildren(new Option(t('action.selectProject'),''));
  for (const item of projects) select.add(new Option(item.error?t('project.damaged',{id:item.id}):item.title,item.id));
  if (project) select.value=project.id;
}
async function openProject(id) {
  if (!id) return;
  project=await api('/api/project/'+id); status=await api('/api/status/'+id); assets=await api('/api/assets/'+id);
  workflow=await api('/api/workflow/'+id); editorMode=false; workflowDirty=false;
  loadIntake(); flowStage=defaultStage(); schedulePoll();
  selected=project.scenes[0]?.id||null; localStorage.setItem('papermorph-studio-project',id);
  setDirty(false); render(); $('player').hidden=true; $('preview-empty').hidden=false;
  await refreshProjects();
  if (!localStorage.getItem('papermorph-studio-tour-v2')) startTour();
}
async function save() {
  if (!project || !dirty) return;
  await api('/api/save',{projectId:project.id,project}); setDirty(false); await refreshProjects();
}
async function withBusy(work) {
  if (busy) return;
  busy=true; $('save').disabled=true; $('export').disabled=true; $('preview').disabled=true; $('generate').disabled=true;
  renderWorkflow();
  try { await work(); } catch(error) {notify(error.message,true);$('save-state').textContent=t(dirty?'state.unsaved':'state.failed');}
  finally {busy=false; $('generate').disabled=false; render(); setDirty(dirty);}
}
async function fileData(file) {
  if (file.size>25_000_000) throw new Error(t('file.tooLarge'));
  return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(new Error(t('file.readFailed')));reader.readAsDataURL(file);});
}
async function upload(file) { return api('/api/upload',{projectId:project.id,name:file.name,data:await fileData(file)}); }
async function preview() {
  await withBusy(async()=>{await save();$('save-state').textContent=t('state.previewing');const result=await api('/api/preview',{projectId:project.id});$('player').src=result.url+'?beat='+Math.max(0,project.scenes.findIndex(s=>s.id===selected))+'&v='+Date.now();$('player').hidden=false;$('preview-empty').hidden=true;$('save-state').textContent=t('state.previewReady');});
}
async function exportBook() {
  await withBusy(async()=>{await save();$('save-state').textContent=t('state.exporting');const blob=await api('/api/export',{projectId:project.id});const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=(project.title.replace(/[^\p{L}\p{N}-]+/gu,'-')||'ontoscience')+'.zip';link.click();setTimeout(()=>URL.revokeObjectURL(url),60000);notify(t('state.exported'));});
}
function setMode(value) {
  mode=value;
  for (const button of document.querySelectorAll('[data-mode]')) button.classList.toggle('active',button.dataset.mode===value);
  $('voice-controls').hidden=value==='upload';$('upload-controls').hidden=value!=='upload';
  const voice=$('voice'), previous=voice.value; voice.replaceChildren();
  const options=value==='kokoro'?[['af_heart','voice.heart'],['am_michael','voice.michael'],['bf_emma','voice.emma'],['bm_george','voice.george']]:[['zh-CN-XiaoxiaoNeural','voice.xiaoxiao'],['zh-CN-YunxiNeural','voice.yunxi'],['en-US-JennyNeural','voice.jenny'],['en-US-GuyNeural','voice.guy']];
  for(const [id,key] of options) voice.add(new Option(t(key),id));
  if(options.some(([id])=>id===previous)) voice.value=previous;
}
function bind() {
  bindWorkflow();
  const newProject=()=>withBusy(async()=>{await save();await savePlan();if(workflowDirty)await saveIntake();$('new-title').value='';$('new-dialog').showModal();$('new-title').focus();});
  $('new-project').onclick=newProject; $('welcome-new').onclick=newProject;
  $('cancel-new').onclick=()=>$('new-dialog').close();
  $('new-form').onsubmit=event=>{event.preventDefault();const title=$('new-title').value.trim();if(!title)return;$('new-dialog').close();withBusy(async()=>{const created=await api('/api/projects',{title});await openProject(created.id);notify(t('project.created'));});};
  $('projects').onchange=event=>withBusy(async()=>{if(dirty)await save();await savePlan();if(workflowDirty)await saveIntake();await openProject(event.target.value);});
  $('save').onclick=()=>withBusy(async()=>{await save();notify(t('project.saved'));});
  $('preview').onclick=preview; $('export').onclick=exportBook;
  $('add-scene').onclick=()=>{const id=uniqueSceneId();project.scenes.push({id,title:t('scene.new',{count:project.scenes.length+1}),visual:'',narration:'',image:'',motion:'still'});selected=id;markChanged();render();$('scene-title').focus();};
  for (const [id,key] of [['scene-title','title'],['scene-visual','visual'],['scene-narration','narration']]) {
    $(id).addEventListener('input',event=>{const s=scene();s[key]=event.target.value;if(key==='narration') status[s.id]=false;markChanged();if(key==='title'){document.querySelector('.scene-item.active strong').textContent=s.title||t('scene.untitled');document.querySelector('.timeline-item.active span').textContent=s.title||t('scene.untitled');}else if(key==='narration'){$('audio-state').textContent=t('audio.changed');$('audio-state').className='audio-state error';}});
  }
  $('pick-image').onclick=()=>$('image-file').click();
  $('image-file').onchange=event=>withBusy(async()=>{const file=event.target.files[0];if(!file)return;const id=selected;const result=await upload(file);assets=await api('/api/assets/'+project.id);const s=project.scenes.find(item=>item.id===id);if(s){s.image=result.name;markChanged();render();}event.target.value='';});
  $('remove-image').onclick=()=>{scene().image='';markChanged();renderInspector();};
  $('scene-motion').onchange=event=>{scene().motion=event.target.value;markChanged();};
  for (const button of document.querySelectorAll('[data-mode]')) button.onclick=()=>setMode(button.dataset.mode);
  $('generate').onclick=()=>withBusy(async()=>{if(!scene().narration.trim())throw new Error(t('audio.required'));await save();const id=selected;$('audio-state').textContent=t('audio.working');$('save-state').textContent=t('state.generatingAudio');await api('/api/voice',{projectId:project.id,sceneId:id,engine:mode,voice:$('voice').value,language:'en'});status[id]=true;try{workflow=await api('/api/workflow/'+project.id);if(workflow.contract?.artifacts?.visualPackage?.status==='approved'){workflow=await api('/api/workflow',{projectId:project.id,action:'sound-aligned',alignment:'aligned',method:mode==='upload'?'whisper':mode});}}catch(error){notify(error.message,true);}notify(t('audio.generated'));});
  $('pick-audio').onclick=()=>$('audio-file').click();
  $('audio-file').onchange=event=>withBusy(async()=>{const file=event.target.files[0];if(!file)return;const id=selected;await save();const uploaded=await upload(file);await api('/api/upload-audio',{projectId:project.id,sceneId:id,name:uploaded.name});status[id]=true;try{workflow=await api('/api/workflow/'+project.id);if(workflow.contract?.artifacts?.visualPackage?.status==='approved'){workflow=await api('/api/workflow',{projectId:project.id,action:'sound-aligned',alignment:'aligned',method:'whisper'});}}catch(error){notify(error.message,true);}notify(t('audio.uploaded'));event.target.value='';});
  $('delete-scene').onclick=()=>{const index=project.scenes.findIndex(item=>item.id===selected);project.scenes.splice(index,1);selected=project.scenes[Math.min(index,project.scenes.length-1)]?.id||null;markChanged();render();};
  const move=step=>{const index=project.scenes.findIndex(item=>item.id===selected);const next=index+step;if(next<0||next>=project.scenes.length)return;[project.scenes[index],project.scenes[next]]=[project.scenes[next],project.scenes[index]];markChanged();render();};
  $('move-up').onclick=()=>move(-1);$('move-down').onclick=()=>move(1);
  addEventListener('beforeunload',event=>{if(dirty||workflowDirty||planDirty){event.preventDefault();event.returnValue='';}});
}
bind();
const tourSteps = [
  {target:'source-text', stage:'intake', title:'tour.title1', text:'tour.text1'},
  {target:'flow-tier', stage:'intake', title:'tour.title2', text:'tour.text2'},
  {target:'plan-start', stage:'intake', title:'tour.title3', text:'tour.text3'},
  {target:'flow-nav', stage:'plan', title:'tour.title4', text:'tour.text4', next:'tour.begin'}
];
let tourIndex = -1;
let tourAnchor = null;
let tourReturnFocus = null;
let tourFrame;
function tourTarget() {
  if (!project) return $('new-project');
  const target=tourSteps[tourIndex]?.target;
  return target?.startsWith('.') ? document.querySelector(target) : $(target);
}
function positionTour() {
  if (tourIndex<0) return;
  const target=tourTarget();
  if (!target || !target.getClientRects().length) { finishTour(); return; }
  const box=target.getBoundingClientRect(), spot=$('tour-spotlight'), card=$('tour-card');
  const pad=6, margin=12, gap=16;
  const left=Math.max(4,box.left-pad), top=Math.max(4,box.top-pad);
  const right=Math.min(innerWidth-4,box.right+pad), bottom=Math.min(innerHeight-4,box.bottom+pad);
  Object.assign(spot.style,{left:left+'px',top:top+'px',width:Math.max(0,right-left)+'px',height:Math.max(0,bottom-top)+'px'});
  const width=card.offsetWidth, height=card.offsetHeight;
  let x=left, y=bottom+gap;
  if (y+height>innerHeight-margin) {
    if (top-height-gap>=margin) y=top-height-gap;
    else if (left-width-gap>=margin) { x=left-width-gap; y=top; }
    else { x=right+gap; y=top; }
  }
  x=Math.max(margin,Math.min(x,innerWidth-width-margin));
  y=Math.max(margin,Math.min(y,innerHeight-height-margin));
  Object.assign(card.style,{left:x+'px',top:y+'px'});
}
function showTourStep() {
  const step=project?tourSteps[tourIndex]:{title:'tour.createTitle',text:'tour.createText',next:'tour.create'};
  if(project){editorMode=false;flowStage=step.stage;render();}
  $('tour').hidden=false;
  $('tour-title').textContent=t(step.title);
  $('tour-description').textContent=t(step.text);
  $('tour-progress').textContent=project?t('tour.progress',{current:tourIndex+1,total:tourSteps.length}):t('action.tour');
  $('tour-back').disabled=!project||tourIndex===0;
  $('tour-next').textContent=t(step.next||'tour.next');
  tourAnchor=tourTarget();
  tourAnchor?.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});
  positionTour();
  $('tour-card').focus({preventScroll:true});
}
function startTour() {
  tourReturnFocus=document.activeElement;
  tourIndex=0;
  showTourStep();
}
function finishTour() {
  tourIndex=-1;
  $('tour').hidden=true;
  localStorage.setItem('papermorph-studio-tour-v2','done');
  if(project){flowStage=defaultStage();renderWorkflow();}
  if(tourReturnFocus?.isConnected) tourReturnFocus.focus({preventScroll:true});
}
$('start-tour').onclick=startTour;
$('tour-close').onclick=finishTour;
$('tour-back').onclick=()=>{tourIndex--;showTourStep();};
$('tour-next').onclick=()=>{
  if (!project) { $('tour').hidden=true; tourIndex=-1; $('new-project').click(); return; }
  if(tourIndex===tourSteps.length-1) finishTour();
  else {tourIndex++;showTourStep();}
};
document.addEventListener('click',event=>{
  if(tourIndex<0||!tourAnchor?.contains(event.target)) return;
  if(!project) {$('tour').hidden=true;tourIndex=-1;}
});
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&tourIndex>=0){finishTour();event.preventDefault();}});
function scheduleTourPosition() {cancelAnimationFrame(tourFrame);tourFrame=requestAnimationFrame(positionTour);}
addEventListener('resize',scheduleTourPosition);
document.addEventListener('scroll',scheduleTourPosition,true);
new ResizeObserver(entries=>{const box=entries[0].contentRect;$('preview-frame').style.setProperty('--player-scale',Math.min(box.width/1600,box.height/960));}).observe($('preview-frame'));
refreshProjects().then(async()=>{const id=localStorage.getItem('papermorph-studio-project');if(id)try{await openProject(id);}catch(error){notify(error.message,true);}if(!project&&!localStorage.getItem('papermorph-studio-tour-v2'))startTour();}).catch(error=>notify(error.message,true));
window.addEventListener('localechange',()=>{
  setMode(mode);
  if(project) render();
  refreshProjects().catch(error=>notify(error.message,true));
  if(tourIndex>=0) showTourStep();
  $('save-state').textContent=t(!project?'state.ready':dirty?'state.unsaved':planDirty?'plan.unsaved':workflowDirty?'intake.unsaved':'state.saved');
});
