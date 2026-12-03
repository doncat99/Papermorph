'use strict';
let workflow = null;
let workflowDirty = false;
let editorMode = false;
let flowStage = 'intake';
let pollTimer;
let runner = null;
let planDraft = null;
let planDirty = false;
let renderedPlan = null;
let revisionImages = [];
let visualEditMode = false;
let visualTab = 'style';
let visualDraft = null;
let visualTabProject = null;
let visualConfirmed = new Set();
let visualSetIndex = 0;
const visualTabs = [
  {key:'style', label:'visual.style'},
  {key:'characters', label:'visual.characters'},
  {key:'sets', label:'visual.sets'},
  {key:'props', label:'visual.props'},
  {key:'cameraRules', label:'visual.camera'},
  {key:'sound', label:'visual.sound'}
];
const VISUAL_OPTIONS = {
  style: ['Paper cut theatre','Layered paper collage','Soft watercolor storybook','Bold flat shapes','Hand drawn pencil and ink'],
  sound: [
    {value:'Narration leads the mix',image:'assets/visual-sound/narration-leads.webp',title:'visual.sound.voice.title',description:'visual.sound.voice.description'},
    {value:'Narration with gentle music',image:'assets/visual-sound/gentle-music.webp',title:'visual.sound.gentle.title',description:'visual.sound.gentle.description'},
    {value:'Narration with playful effects',image:'assets/visual-sound/playful-effects.webp',title:'visual.sound.effects.title',description:'visual.sound.effects.description'},
    {value:'Music-led with quiet narration',image:'assets/visual-sound/music-leads.webp',title:'visual.sound.music.title',description:'visual.sound.music.description'},
    {value:'No music; voice and effects only',image:'assets/visual-sound/voice-effects-only.webp',title:'visual.sound.dry.title',description:'visual.sound.dry.description'}
  ],
  design: [
    {value:'Clear silhouette with warm paper texture',image:'assets/visual-character-design/warm-paper.webp',title:'visual.design.warm.title',description:'visual.design.warm.description'},
    {value:'Rounded friendly shapes',image:'assets/visual-character-design/rounded-friendly.webp',title:'visual.design.round.title',description:'visual.design.round.description'},
    {value:'Graphic geometric shapes',image:'assets/visual-character-design/geometric.webp',title:'visual.design.geometric.title',description:'visual.design.geometric.description'},
    {value:'Hand drawn organic shapes',image:'assets/visual-character-design/organic-ink.webp',title:'visual.design.ink.title',description:'visual.design.ink.description'},
    {value:'High contrast theatrical cut-outs',image:'assets/visual-character-design/theatrical-cutouts.webp',title:'visual.design.cutouts.title',description:'visual.design.cutouts.description'}
  ],
  continuity: [
    {value:'Keep scale, colors and costume identical between shots',image:'assets/visual-continuity/scale-colors.webp',title:'visual.continuity.scale.title',description:'visual.continuity.scale.description'},
    {value:'Keep silhouette and key props identical between shots',image:'assets/visual-continuity/silhouette-props.webp',title:'visual.continuity.props.title',description:'visual.continuity.props.description'},
    {value:'Allow pose changes only; preserve identity details',image:'assets/visual-continuity/pose-identity.webp',title:'visual.continuity.pose.title',description:'visual.continuity.pose.description'}
  ],
  occlusion: [
    {value:'Characters remain behind foreground props',title:'visual.set.occlusion.behind.title',description:'visual.set.occlusion.behind.description',illustration:'behind'},
    {value:'Characters remain in front of set layers',title:'visual.set.occlusion.front.title',description:'visual.set.occlusion.front.description',illustration:'front'},
    {value:'Use explicit crossings only when the shot calls for them',title:'visual.set.occlusion.cross.title',description:'visual.set.occlusion.cross.description',illustration:'cross'}
  ],
  rule: [
    {value:'Use only props required by the approved scene',illustration:'prop-essential',title:'visual.props.essential.title',description:'visual.props.essential.description'},
    {value:'Keep prop position and handedness between adjacent shots',illustration:'prop-continuity',title:'visual.props.continuity.title',description:'visual.props.continuity.description'},
    {value:'Introduce props only on a narration beat',illustration:'prop-cue',title:'visual.props.cue.title',description:'visual.props.cue.description'}
  ],
  framing: [
    {value:'Wide establishing shot',image:'assets/visual-camera/camera-wide.webp',title:'visual.camera.wide.title',description:'visual.camera.wide.description'},
    {value:'Medium wide by default',image:'assets/visual-camera/camera-medium-wide.webp',title:'visual.camera.mediumWide.title',description:'visual.camera.mediumWide.description'},
    {value:'Medium character shot',image:'assets/visual-camera/camera-medium.webp',title:'visual.camera.medium.title',description:'visual.camera.medium.description'},
    {value:'Close-up for emotion',image:'assets/visual-camera/camera-close.webp',title:'visual.camera.close.title',description:'visual.camera.close.description'},
    {value:'Overhead table view',image:'assets/visual-camera/camera-overhead.webp',title:'visual.camera.overhead.title',description:'visual.camera.overhead.description'}
  ],
  transition: [
    {value:'Cut only on a narration beat',image:'assets/visual-camera/transition-cut.webp',title:'visual.camera.cut.title',description:'visual.camera.cut.description'},
    {value:'Gentle dissolve between scenes',image:'assets/visual-camera/transition-dissolve.webp',title:'visual.camera.dissolve.title',description:'visual.camera.dissolve.description'},
    {value:'Match cut on a repeated action',image:'assets/visual-camera/transition-match.webp',title:'visual.camera.match.title',description:'visual.camera.match.description'},
    {value:'Hold the frame until the sentence ends',image:'assets/visual-camera/transition-hold.webp',title:'visual.camera.hold.title',description:'visual.camera.hold.description'}
  ],
  safeArea: [
    {value:'Keep faces, captions and key props inside the central 80 percent',image:'assets/visual-camera/safe-80.webp',title:'visual.camera.safe80.title',description:'visual.camera.safe80.description'},
    {value:'Keep all important action inside the central 70 percent',image:'assets/visual-camera/safe-70.webp',title:'visual.camera.safe70.title',description:'visual.camera.safe70.description'},
    {value:'Reserve the lower 20 percent for captions',image:'assets/visual-camera/safe-captions.webp',title:'visual.camera.captions.title',description:'visual.camera.captions.description'}
  ]
};
const LAYER_OPTIONS = ['background','far environment','midground','foreground','characters','effects'];
// Shared static style references; never generated from project content.
const STYLE_OPTIONS = [
  {value:'Paper cut theatre', image:'assets/visual-styles/paper-cut-theatre.webp', title:'visual.style.paperCut.title', description:'visual.style.paperCut.description'},
  {value:'Layered paper collage', image:'assets/visual-styles/layered-collage.webp', title:'visual.style.collage.title', description:'visual.style.collage.description'},
  {value:'Soft watercolor storybook', image:'assets/visual-styles/watercolor-storybook.webp', title:'visual.style.watercolor.title', description:'visual.style.watercolor.description'},
  {value:'Bold flat shapes', image:'assets/visual-styles/bold-flat-shapes.webp', title:'visual.style.flat.title', description:'visual.style.flat.description'},
  {value:'Hand drawn pencil and ink', image:'assets/visual-styles/pencil-ink.webp', title:'visual.style.pencil.title', description:'visual.style.pencil.description'}
];
function visualChoices(key, current) {
  return [...(VISUAL_OPTIONS[key]||[])];
}
function visualChoiceControl(value, key, field, multiple=false) {
  const wrap=document.createElement('div'); wrap.className='visual-choice-control';
  if(key==='style'||key==='design'||key==='continuity') wrap.classList.add('visual-choice-grid');
  if(multiple) wrap.dataset.multiple='true';
  if(multiple){
    const selected=new Set(Array.isArray(value)?value:[]);
    LAYER_OPTIONS.forEach(option=>{
      const label=document.createElement('label'); label.className='visual-choice-check'; const input=document.createElement('input'); input.type='checkbox'; input.value=option; input.checked=selected.has(option); input.dataset.visualField=field; input.dataset.visualChoice='true'; label.append(input,document.createTextNode(option)); wrap.append(label);
    });
  } else {
    const group=`visual-${field}-${Math.random().toString(36).slice(2)}`;
    const choices=key==='style' ? STYLE_OPTIONS : visualChoices(key,value).map(option=>typeof option==='string'?{value:option}:option);
      if(choices.some(option=>option.image||option.illustration)) wrap.classList.add('visual-choice-grid');
      if(key==='sound') {
        const legend=document.createElement('p'); legend.className='visual-sound-legend'; legend.textContent=t('visual.sound.legend'); wrap.append(legend);
      }
      let selectedValue=key==='style' && !STYLE_OPTIONS.some(option=>option.value===value) ? STYLE_OPTIONS[0].value : (selectedVisualChoice(key,value)?.value || value);
      if(key==='occlusion' && !choices.some(option=>option.value===value)) {
        const current=String(value||'').toLowerCase();
        selectedValue=current.includes('behind foreground') ? choices[0]?.value : current.includes('in front') ? choices[1]?.value : current.includes('cross') ? choices[2]?.value : '';
      }
    choices.forEach((option,index)=>{
      const label=document.createElement('label'); label.className='visual-choice-check visual-choice-radio';
      const input=document.createElement('input'); input.type='radio'; input.name=group; input.value=option.value; input.checked=option.value===selectedValue; input.dataset.visualField=field; input.dataset.visualChoice='true';
      const hasImage=Boolean(key==='style'||option.image||option.illustration);
      if(hasImage) {
        label.classList.add('visual-choice-card');
        if(option.illustration) label.append(visualChoiceIllustration(option.illustration));
        else { const image=document.createElement('img'); image.src=option.image; image.alt=t(option.title); image.loading='lazy'; image.onerror=()=>{image.hidden=true; label.classList.add('no-image');}; label.append(image); }
      }
      if(hasImage) {
        const copy=document.createElement('span'); copy.className='visual-choice-copy';
        const title=document.createElement('strong'); title.textContent=t(option.title);
        const description=document.createElement('small'); description.textContent=t(option.description);
        const selection=document.createElement('span'); selection.className='visual-choice-selection'; selection.append(input,title);
        copy.append(selection,description); label.append(copy);
      } else {
        const title=document.createElement('span'); title.className='visual-choice-title'; title.textContent=option.value;
        label.append(input,title);
      }
      wrap.append(label);
    });
  }
  return wrap;
}
function visualOverlapIllustration(mode) {
  const art=document.createElement('span'); art.className=`set-overlap-art ${mode}`; art.setAttribute('aria-hidden','true');
  const sky=document.createElement('i'); sky.className='art-sky';
  const house=document.createElement('i'); house.className='art-house';
  const person=document.createElement('i'); person.className='art-person';
  const tree=document.createElement('i'); tree.className='art-tree';
  const ground=document.createElement('i'); ground.className='art-ground';
  art.append(sky,house,person,tree,ground); return art;
}
function visualChoiceIllustration(mode) {
  if(['behind','front','cross'].includes(mode)) return visualOverlapIllustration(mode);
  const art=document.createElement('span');art.className=`visual-option-art ${mode}`;art.setAttribute('aria-hidden','true');
  ['frame','subject','detail','caption','wave','beat'].forEach(name=>{const part=document.createElement('i');part.className=`art-${name}`;art.append(part);});
  return art;
}
const intakeFields = {source:'source-text', audience:'flow-audience', direction:'flow-direction', tier:'flow-tier', language:'flow-language', engine:'flow-engine', voice:'flow-voice', pacing:'flow-pacing', cast:'flow-cast', music:'flow-music', interaction:'flow-interaction'};
const jobLabels = {running:'job.running', succeeded:'job.succeeded', failed:'job.failed', interrupted:'job.interrupted', cancelled:'job.cancelled'};

function defaultStage() {
  const job=workflow?.job||{};
  if(job.status==='running'||['failed','interrupted','cancelled'].includes(job.status)) return 'production';
  const contractStage=workflow?.contract?.stage;
  if(contractStage==='delivery') return 'delivery';
  if(contractStage==='review') return 'review';
  if(contractStage==='production') return 'production';
  if(contractStage==='animatic') return 'animatic';
  if(contractStage==='visual') return 'visual';
  if(contractStage==='story') return 'plan';
  if(workflow?.artifact && job.kind!=='plan') return 'review';
  return workflow?.plan?'plan':'intake';
}
function loadIntake() {
  const defaults={source:'',audience:'',direction:'',tier:'picture',language:'zh',engine:'edge'};
  for(const [key,id] of Object.entries(intakeFields)) $(id).value=workflow.intake[key]||defaults[key]||'';
  $('review-feedback').value='';$('job-log').textContent=t('context.noLog');$('job-details').open=false;
  planDraft=null;planDirty=false;renderedPlan=null;$('plan-feedback').value='';
}
function updatePlanDraft() {
  planDirty=true;$('save-state').textContent=t('plan.unsaved');renderWorkflow();
}
function renderPlan(running) {
  const version=JSON.stringify(workflow.plan);
  if(!planDirty&&renderedPlan!==version){planDraft=workflow.plan?structuredClone(workflow.plan):null;renderedPlan=null;}
  if(renderedPlan!==version){
    $('plan-content').replaceChildren();
    const field=(parent,label,value,change,rows=3)=>{const el=document.createElement('label'),input=document.createElement('textarea');el.textContent=t(label);input.value=value;input.rows=rows;input.maxLength=20000;input.oninput=()=>{change(input.value);updatePlanDraft();};el.append(input);parent.append(el);};
    if(planDraft){
      field($('plan-content'),'plan.summary',planDraft.summary,value=>planDraft.summary=value);
      planDraft.chapters.forEach((chapter,i)=>{
        const section=document.createElement('article');section.className='plan-chapter';
        const heading=document.createElement('h3');heading.textContent=`${i+1} · ${t(i===0?'plan.pilot':'plan.later')}`;
        const remove=document.createElement('button');remove.type='button';remove.className='text-button';remove.textContent=t('plan.remove');remove.disabled=planDraft.chapters.length===1;remove.onclick=()=>{planDraft.chapters.splice(i,1);renderedPlan=null;updatePlanDraft();};
        const header=document.createElement('div');header.className='plan-chapter-head';header.append(heading,remove);section.append(header);
        field(section,'plan.chapterTitle',chapter.title,value=>chapter.title=value,1);
        field(section,'plan.narration',chapter.narration,value=>chapter.narration=value,5);
        field(section,'plan.visual',chapter.visual,value=>chapter.visual=value,5);
        $('plan-content').append(section);
      });
    }
    renderedPlan=version;
  }
  $('plan-content').querySelectorAll('textarea,button').forEach(el=>el.disabled=running||busy||(el.tagName==='BUTTON'&&planDraft?.chapters.length===1));
  $('plan-tools').hidden=!planDraft;
  $('plan-save-state').textContent=t(planDirty?'plan.unsaved':workflow.planApproved?'plan.approved':'plan.savedWaiting');
  $('save-plan').disabled=!planDraft||!planDirty||running||busy;
  $('add-chapter').disabled=running||busy||!planDraft||planDraft.chapters.length>=12;
  $('plan-feedback').disabled=running||busy;
  $('retry-plan').textContent=t($('plan-feedback').value.trim()?'plan.revise':'action.regenerate');
}
async function savePlan() {
  if(!planDirty)return;
  const next=await api('/api/workflow',{projectId:project.id,action:'plan',plan:planDraft});
  workflow=next;planDirty=false;renderedPlan=null;renderWorkflow();$('save-state').textContent=t('plan.saved');
}
function showStage(stage) {flowStage=stage;renderWorkflow();}
function displayValue(value) {
  if(value == null || value === '') return '';
  if(typeof value === 'string') return value;
  try { return JSON.stringify(value, null, 2); } catch { return String(value); }
}
function stageCard(title, value, meta='') {
  const card=document.createElement('article'); card.className='package-card';
  const h=document.createElement('h3'); h.textContent=title; card.append(h);
  const body=document.createElement('p'); body.textContent=displayValue(value) || t('stage.notGenerated'); card.append(body);
  if(meta){const small=document.createElement('small'); small.textContent=meta; card.append(small);}
  return card;
}
function readableText(value, fallback='') {
  if(value == null || value === '') return fallback;
  if(typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') return String(value);
  return Array.isArray(value) ? value.map(item=>readableText(item)).filter(Boolean).join(' · ') : Object.values(value).map(item=>readableText(item)).filter(Boolean).join(' · ');
}
function visualField(label, value) {
  const field=document.createElement('div'); field.className='visual-field';
  const name=document.createElement('dt'); name.textContent=label;
  const detail=document.createElement('dd'); detail.textContent=readableText(value, t('stage.notGenerated'));
  field.append(name, detail); return field;
}
function visualItem(title, fields, className='visual-item') {
  const item=document.createElement('article'); item.className=className;
  const heading=document.createElement('h4'); heading.textContent=readableText(title, t('stage.notGenerated')); item.append(heading);
  const list=document.createElement('dl'); list.className='visual-fields';
  fields.filter(([,value])=>value != null && value !== '').forEach(([label,value])=>list.append(visualField(label,value)));
  if(!list.children.length){const empty=document.createElement('p');empty.className='visual-muted';empty.textContent=t('stage.notGenerated');item.append(empty);} else item.append(list);
  return item;
}
function visualFieldLabel(key) {
  const translated=t(`visual.field.${key}`);
  if(translated!==`visual.field.${key}`) return translated;
  return key.replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[-_]/g,' ').replace(/^./,letter=>letter.toUpperCase());
}
function selectedVisualChoice(key, value) {
  const source=key==='style' ? STYLE_OPTIONS : visualChoices(key, value);
  const options=source.map(option=>typeof option==='string'?{value:option}:option);
  if(!options.length) return null;
  const exact=options.find(option=>option.value===value);
  if(exact) return exact;
  const words=String(value||'').toLowerCase().split(/[^a-z0-9]+/).filter(word=>word.length>3);
  const scored=options.map(option=>({option,score:words.reduce((score,word)=>score+(String(option.value).toLowerCase().includes(word)?1:0),0)})).sort((a,b)=>b.score-a.score);
  return scored[0]?.option || options[0];
}
function renderSelectedVisualChoice(target, key, value) {
  const option=selectedVisualChoice(key,value);
  if(!option || (!option.image && !option.illustration)) return;
  target.classList.add('visual-selected-choice');
  const image=option.illustration ? visualChoiceIllustration(option.illustration) : document.createElement('img');
  if(option.image){image.src=option.image;image.alt=t(option.title);image.loading='lazy';image.onerror=()=>{image.hidden=true;};}
  const copy=document.createElement('span'); copy.className='visual-selected-choice-copy';
  const title=document.createElement('strong'); title.textContent=t(option.title);
  const description=document.createElement('small'); description.textContent=t(option.description);
  copy.append(title,description);
  if(key==='sound') { const legend=document.createElement('small'); legend.className='visual-sound-legend-copy'; legend.textContent=t('visual.sound.legend'); copy.append(legend); target.classList.add('visual-selected-sound'); }
  target.replaceChildren(image,copy);
  if(value && value!==option.value) {
    const source=document.createElement('small'); source.className='visual-selected-source'; source.textContent=readableText(value);
    copy.append(source);
  }
}
function visualSceneContext(item, index) {
  const chapters=workflow?.plan?.chapters||[];
  const name=String(item?.name||item?.shot||'').toLowerCase();
  const byTitle=name ? chapters.find(chapter=>String(chapter.title||'').toLowerCase()===name || String(chapter.title||'').toLowerCase().includes(name) || name.includes(String(chapter.title||'').toLowerCase())) : null;
  return byTitle || chapters[index] || null;
}
function sceneActionCue(chapter,item) {
  const source=String(chapter?.visual||item?.description||'').replace(/\s+/g,' ').trim();
  if(!source) return '';
  const sentences=source.match(/[^.!?。！？]+[.!?。！？]?/g)||[source];
  const cue=sentences.find(sentence=>/behind|in front|foreground|overlap|overlapping|enter(?:s|ing)? (?:the )?(?:door|house|room)|walk(?:s|ing)? (?:behind|through|past)|disappear(?:s|ing)? behind|挡住|遮挡|走进|穿过|躲到|消失在/i.test(sentence));
  return (cue||'').trim();
}
function sceneOcclusionFit(chapter,item) {
  const source=`${chapter?.visual||''} ${chapter?.narration||''} ${item?.description||''}`.toLowerCase();
  if(/disappear\w* behind|go\w* behind|walk\w* behind|behind (?:a |the )?(?:tree|door|house|foreground)|behind foreground|躲到|消失在.*后|走到.*后面/.test(source)) return 'behind';
  if(/stay\w* in front|clearly visible|never (?:be )?covered|始终.*前|保持.*可见/.test(source)) return 'front';
  if(/enter\w* (?:a |the )?(?:door|house|room)|cross\w* (?:the )?(?:door|threshold|layer)|move\w* through|walk\w* past|走进|穿过|绕过/.test(source)) return 'cross';
  return '';
}
function renderVisualSceneContext(item,index) {
  const chapter=visualSceneContext(item,index);
  const aside=document.createElement('aside'); aside.className='visual-scene-context';
  const eyebrow=document.createElement('span'); eyebrow.className='visual-context-eyebrow'; eyebrow.textContent=t('visual.set.sceneContext',{current:index+1,total:(visualDraft||artifactStatus('visualPackage').package||{}).sets?.length||1});
  const title=document.createElement('strong'); title.textContent=chapter?.title || item?.name || item?.shot || `${t('visual.set.scene')} ${index+1}`;
  const narration=document.createElement('p'); narration.className='visual-scene-narration'; narration.textContent=chapter?.narration || t('visual.set.noSceneContext');
  aside.append(eyebrow,title,narration);
  const cue=sceneActionCue(chapter,item);
  if(cue){const visual=document.createElement('div');visual.className='visual-scene-action';const label=document.createElement('span');label.textContent=t('visual.set.shotCue');const copy=document.createElement('strong');copy.textContent=cue;visual.append(label,copy);aside.append(visual);}
  return aside;
}
function readableLayer(layer) {
  const key=String(layer||'').toLowerCase().replace(/\s+/g,'-');
  const title=t(`visual.layer.${key}.title`); const description=t(`visual.layer.${key}.description`);
  return {title:title===`visual.layer.${key}.title`?String(layer):title,description:description===`visual.layer.${key}.description`?'':description};
}
function visualLayerIllustration(layer) {
  const key=String(layer||'').toLowerCase().replace(/\s+/g,'-');
  const art=document.createElement('span');art.className=`visual-layer-art layer-${key}`;art.setAttribute('aria-hidden','true');
  for(let index=0;index<3;index++){const plane=document.createElement('i');plane.className=`layer-plane plane-${index+1}`;art.append(plane);}
  const subject=document.createElement('i');subject.className='layer-subject';art.append(subject);return art;
}
function refreshLayerEditor(list) {
  [...list.children].forEach((step,index)=>{
    step.querySelector('.layer-index').textContent=String(index+1);
    const up=step.querySelector('[data-layer-move="up"]'), down=step.querySelector('[data-layer-move="down"]');
    if(up) up.disabled=index===0; if(down) down.disabled=index===list.children.length-1;
  });
}
function renderLayerEditor(layers, editable=false) {
  const list=document.createElement('ol'); list.className='layer-sequence'+(editable?' editable':'');
  const source=Array.isArray(layers)&&layers.length?layers:LAYER_OPTIONS;
  source.forEach((layer,index)=>{
    const step=document.createElement('li'); step.className='layer-step';
    const number=document.createElement('span'); number.className='layer-index'; number.textContent=String(index+1);
    const copy=document.createElement('span'); copy.className='layer-copy';
    step.append(visualLayerIllustration(layer));
    const info=readableLayer(layer); const label=document.createElement('strong'); label.textContent=info.title; copy.append(label);
    if(info.description){const desc=document.createElement('small'); desc.textContent=info.description; copy.append(desc);}
    step.append(number,copy);
    if(editable){
      const hidden=document.createElement('input'); hidden.type='hidden'; hidden.value=layer; hidden.dataset.visualField='layers'; step.append(hidden);
      const actions=document.createElement('span'); actions.className='layer-actions';
      [['up','↑'],['down','↓']].forEach(([direction,glyph])=>{const button=document.createElement('button');button.type='button';button.className='layer-move';button.dataset.layerMove=direction;button.setAttribute('aria-label',t(`visual.layer.move${direction==='up'?'Up':'Down'}`));button.textContent=glyph;button.onclick=()=>{const sibling=direction==='up'?step.previousElementSibling:step.nextElementSibling;if(!sibling)return;list.insertBefore(direction==='up'?step:sibling,direction==='up'?sibling:step);refreshLayerEditor(list);};actions.append(button);});
      step.append(actions);
    }
    list.append(step);
  });
  refreshLayerEditor(list); return list;
}
function renderVisualCollection(value, kind, editable=false) {
  const wrapper=document.createElement('div'); wrapper.className='visual-card-grid';
  const items=Array.isArray(value) ? value : value && typeof value==='object' ? [value] : [];
  const visibleItems=editable&&kind==='sets'&&items.length ? [items[Math.min(visualSetIndex,items.length-1)]] : items;
  const offset=editable&&kind==='sets' ? Math.min(visualSetIndex,Math.max(0,items.length-1)) : 0;
  visibleItems.forEach((item,index)=>{
    const actualIndex=index+offset;
    if(typeof item !== 'object' || item === null){wrapper.append(visualItem(`${t(`visual.${kind}`)} ${index+1}`, [['visual.value',item]]));return;}
    if(editable&&kind==='sets') wrapper.append(renderVisualSceneContext(item,actualIndex));
    const title=item.name || item.shot || item.id || `${t(`visual.${kind}`)} ${actualIndex+1}`;
    const fields=Object.entries(item).filter(([key])=>!['name','shot','id','layers',...(editable&&kind==='sets'?['occlusion']:[])].includes(key)).map(([key,val])=>[visualFieldLabel(key),val]);
    const card=visualItem(title,fields);
    card.querySelectorAll('.visual-field dd').forEach((detail, fieldIndex)=>{ const key=Object.keys(item).filter(key=>!['name','shot','id','layers'].includes(key))[fieldIndex]; detail.dataset.visualKey=key; });
    card.querySelectorAll('.visual-field dd').forEach(detail=>{
      const key=detail.dataset.visualKey;
      if(VISUAL_OPTIONS[key]) renderSelectedVisualChoice(detail,key,item[key]);
    });
    if(editable&&kind==='sets') {
      card.classList.add('visual-set-editor');
      card.querySelector('h4')?.remove();
      card.querySelector('.visual-muted')?.remove();
      const fit=sceneOcclusionFit(visualSceneContext(item,actualIndex),item);
      const recommendation=document.createElement('div');recommendation.className='visual-set-recommendation';
      const label=document.createElement('span');label.textContent=t('visual.set.recommendation');
      const reason=document.createElement('strong');reason.textContent=t(`visual.set.reason.${fit||'default'}`);
      recommendation.append(label,reason);card.append(recommendation);
      const field=document.createElement('div');field.className='visual-field visual-set-choice-field';
      const question=document.createElement('div');question.className='visual-field-label';question.textContent=t('visual.set.ruleQuestion');
      const control=visualChoiceControl(typeof item.occlusion==='string'?item.occlusion:'','occlusion','occlusion');
      field.append(question,control);card.append(field);
      if(fit){const option=control.querySelector(`input[value*="${fit==='behind'?'behind':fit==='front'?'in front':'cross'}"]`)?.closest('label');if(option){const badge=document.createElement('span');badge.className='visual-fit-badge';badge.textContent=t('visual.set.storyFit');option.querySelector('.visual-choice-copy')?.append(badge);}}
      card.dataset.visualKind=kind;card.dataset.visualIndex=String(actualIndex);
    }
    if(editable&&kind==='sets'){
      const details=document.createElement('details');details.className='visual-layer-details';
      const summary=document.createElement('summary');summary.textContent=t('visual.set.layerTitle');
      const hint=document.createElement('small');hint.className='layer-order-hint';hint.textContent=t('visual.set.layerHint');
      details.append(summary,hint,renderLayerEditor(item.layers,true));card.append(details);
    } else if(Array.isArray(item.layers)){
      const layerLabel=document.createElement('div'); layerLabel.className='visual-field-label'; layerLabel.textContent=t('visual.layers');
      card.append(layerLabel,renderLayerEditor(item.layers,editable));
    }
    if(editable&&kind==='sets') card.dataset.visualIndex=String(actualIndex);
    wrapper.append(card);
  });
  if(!items.length){const empty=document.createElement('p');empty.className='visual-muted';empty.textContent=t(`visual.${kind}Missing`);wrapper.append(empty);}
  return wrapper;
}
function renderVisualSection(title, value, kind, editable=false) {
  const card=document.createElement('article'); card.className=`package-card visual-package-card visual-package-${kind}`;
  const heading=document.createElement('h3'); heading.textContent=title; card.append(heading);
  if(kind==='style') {
    const hint=document.createElement('p'); hint.className='help'; hint.textContent=t('visual.style.referenceHint'); card.append(hint);
  }
  if(kind==='cameraRules') {
    const hint=document.createElement('p');hint.className='help';hint.textContent=t('visual.camera.referenceHint');card.append(hint);
  }
  if(kind==='sets' && editable) {
    const guide=document.createElement('aside');guide.className='visual-set-guide';
    const title=document.createElement('strong');title.textContent=t('visual.set.whatYouDecide');
    const copy=document.createElement('p');copy.textContent=t('visual.set.whatYouDecideCopy');
    const scope=document.createElement('small');scope.textContent=t('visual.set.scope');
    guide.append(title,copy,scope);card.append(guide);
  }
  if(editable && (kind==='style' || kind==='sound')) {
    const field=document.createElement('div'); field.className='visual-selection-field';
    const label=document.createElement('span'); label.className='visual-field-label'; label.textContent=visualFieldLabel(kind); field.append(label);
    field.append(visualChoiceControl(typeof value==='string'?value:'',kind,kind));
    field.querySelectorAll('[data-visual-field]').forEach(control=>{control.dataset.visualPath=kind;});
    card.append(field);
    if(kind==='style' && typeof value==='string' && !STYLE_OPTIONS.some(option=>option.value===value)) {
      const direction=document.createElement('aside'); direction.className='visual-project-direction';
      const directionTitle=document.createElement('strong'); directionTitle.textContent=t('visual.projectDirection');
      const directionCopy=document.createElement('p'); directionCopy.textContent=value;
      direction.append(directionTitle,directionCopy); card.insertBefore(direction,field);
    }
  }
  else if(kind==='style' || kind==='sound') {
    if(kind==='style') {
      const selected=document.createElement('div'); selected.className='visual-copy';
      renderSelectedVisualChoice(selected, 'style', value);
      if(!selected.classList.contains('visual-selected-choice')) selected.textContent=readableText(value,t('stage.notGenerated'));
      card.append(selected);
    } else {
      const selected=document.createElement('div');selected.className='visual-copy';
      renderSelectedVisualChoice(selected,'sound',value);
      if(!selected.classList.contains('visual-selected-choice')) selected.textContent=readableText(value,t('stage.notGenerated'));
      card.append(selected);
    }
  }
  else if(kind==='cameraRules') card.append(renderVisualCollection(value,'camera',editable));
  else {
    if(editable&&kind==='sets'&&Array.isArray(value)&&value.length>1){
      const selector=document.createElement('div'); selector.className='visual-scene-selector';
      value.forEach((item,index)=>{const active=index===Math.min(visualSetIndex,value.length-1);const button=document.createElement('button');button.type='button';button.className='visual-scene-tab'+(active?' active':'');button.setAttribute('aria-current',active?'step':'false');button.setAttribute('aria-pressed',String(active));button.textContent=`${String(index+1).padStart(2,'0')} · ${item.name||item.shot||t('visual.set.scene')+' '+(index+1)}`;button.onclick=()=>{const scroller=document.scrollingElement;const pageY=scroller?.scrollTop||0;const previousSelector=$('visual-content').querySelector('.visual-scene-selector');const horizontalPosition=previousSelector?.scrollLeft||0;visualDraft=collectVisualPackage();visualSetIndex=index;renderWorkflow();requestAnimationFrame(()=>requestAnimationFrame(()=>{const nextSelector=$('visual-content').querySelector('.visual-scene-selector');const selected=nextSelector?.querySelector('.visual-scene-tab.active');if(nextSelector&&selected){nextSelector.scrollLeft=horizontalPosition;const selectorRect=nextSelector.getBoundingClientRect();const selectedRect=selected.getBoundingClientRect();if(selectedRect.left<selectorRect.left+4)nextSelector.scrollLeft-=selectorRect.left+4-selectedRect.left;else if(selectedRect.right>selectorRect.right-4)nextSelector.scrollLeft+=selectedRect.right-(selectorRect.right-4);selected.focus({preventScroll:true});}if(scroller)scroller.scrollTop=pageY;}));};selector.append(button);});
      card.append(selector);
    }
    card.append(renderVisualCollection(value,kind,editable));
  }
  if(editable && kind!=='style' && kind!=='sound') {
    const sourceItems=Array.isArray(value)?value:[];
    card.querySelectorAll('.visual-item').forEach((item,index)=>{
      const visualIndex=item.dataset.visualIndex==null?index:Number(item.dataset.visualIndex);
      const original=sourceItems[visualIndex]||{};
      item.dataset.visualKind=kind; item.dataset.visualIndex=String(visualIndex);
      item.querySelectorAll('.visual-field dd').forEach(dd=>{
        const key=dd.dataset.visualKey;
        const controlKey=kind==='characters'&&key==='design'?'design':key;
        if(!VISUAL_OPTIONS[controlKey]) return;
        const control=visualChoiceControl(typeof original[key]==='string'?original[key]:'',controlKey,key);
        dd.replaceWith(control);
        if(kind==='sets'&&key==='occlusion') {
          const field=control.closest('.visual-field');
          const label=field?.querySelector('dt'); if(label) label.textContent=t('visual.set.ruleQuestion');
          const fit=sceneOcclusionFit(visualSceneContext(original,Number(item.dataset.visualIndex)),original);
          if(fit){const option=control.querySelector(`input[value*="${fit==='behind'?'behind':fit==='front'?'in front':'cross'}"]`)?.closest('label');if(option){const badge=document.createElement('span');badge.className='visual-fit-badge';badge.textContent=t('visual.set.storyFit');option.querySelector('.visual-choice-copy')?.append(badge);}}
        }
      });
    });
  }
  return card;
}
function appendRawVisualData(content, values) {
  const details=document.createElement('details'); details.className='raw-data';
  const summary=document.createElement('summary'); summary.textContent=t('visual.rawData');
  const pre=document.createElement('pre'); pre.textContent=displayValue(values); details.append(summary,pre); content.append(details);
}
function artifactStatus(name) { return workflow?.contract?.artifacts?.[name] || {status:'missing'}; }
function renderVisualStage(running) {
  const artifact=artifactStatus('visualPackage'), state=$('visual-state'), content=$('visual-content');
  content.replaceChildren();
  if(project?.id && visualTabProject!==project.id){visualTabProject=project.id;visualTab=localStorage.getItem(`ontoscience-visual-tab:${project.id}`)||'style';visualSetIndex=0;}
  if(!visualTabs.some(tab=>tab.key===visualTab)) visualTab=visualTabs[visualTabs.length-1].key;
  const packageData=artifact.package;
  if(running && ['visual','plan'].includes(workflow.job?.kind)){ state.textContent=t('visual.running'); state.className='stage-state loading'; }
  else if(running){ state.textContent=t('visual.otherJob'); state.className='stage-state'; }
  else if(artifact.status==='approved'){ state.textContent=t('visual.approved'); state.className='stage-state ready'; }
  else if(artifact.status==='ready'){ state.textContent=t('visual.ready'); state.className='stage-state ready'; }
  else if(artifact.status==='failed'){ state.textContent=(t('visual.failed')+' · '+(artifact.error||workflow.job?.error||'')); state.className='stage-state error'; }
  else { state.textContent=t('visual.waiting'); state.className='stage-state'; }
  const plan=workflow.plan;
  const fallback=plan?.summary ? t('visual.fromPlan') : t('visual.noPlan');
  const values=visualDraft || packageData || {};
  const editable=visualEditMode && !!packageData && !running;
  const tabs=$('visual-tabs'); tabs.replaceChildren();
  visualTabs.forEach((tab,index)=>{
    const button=document.createElement('button'); button.type='button'; button.className='visual-tab'+(visualTab===tab.key?' active':'')+(visualConfirmed.has(tab.key)?' confirmed':'');
    button.setAttribute('role','tab'); button.setAttribute('aria-selected',String(visualTab===tab.key)); button.textContent=`${visualConfirmed.has(tab.key)?'✓ ':''}${index+1}. ${t(tab.label)}`;
    button.onclick=()=>{ if(visualEditMode) visualDraft=collectVisualPackage(); visualTab=tab.key; if(project?.id)localStorage.setItem(`ontoscience-visual-tab:${project.id}`,visualTab); renderWorkflow(); };
    tabs.append(button);
  });
  const currentIndex=visualTabs.findIndex(tab=>tab.key===visualTab);
  $('visual-step-meta').textContent=t('visual.step',{current:currentIndex+1,total:visualTabs.length,title:t(visualTabs[currentIndex].label)});
  const tab=visualTabs[currentIndex];
  const value=tab.key==='style' ? (values.style || fallback) : tab.key==='sound' ? (values.sound || workflow.intake?.music) : values[tab.key];
  content.append(renderVisualSection(t(tab.label), value, tab.key, editable));
  // A restored project can already contain an approved package while its
  // explicit stage still says visual. Keep the CTA usable so the user can
  // advance the workflow; the server handles this action idempotently.
  $('visual-approve').disabled=running||busy||visualEditMode||!['ready','approved'].includes(artifact.status);
  $('visual-edit').disabled=running||busy||!packageData;
  $('visual-generate').disabled=running||busy||!workflow.planApproved;
  $('visual-retry').hidden=!['failed','interrupted','cancelled'].includes(workflow.job?.status) && artifact.status!=='failed';
  $('visual-retry').disabled=running||busy||!workflow.planApproved;
  $('visual-request').disabled=running||busy||!packageData;
  $('visual-feedback').disabled=running||busy||!packageData;
  $('visual-feedback-scope').disabled=running||busy||!packageData;
  $('visual-edit').textContent=t(visualEditMode?'visual.cancelEdit':'visual.editPackage');
  $('visual-save').hidden=!visualEditMode;
  $('visual-previous').hidden=currentIndex<=0;
  $('visual-next').hidden=currentIndex===visualTabs.length-1;
  $('visual-next').disabled=running||busy||!packageData;
  $('visual-next').textContent=t(visualEditMode?'visual.saveAndContinue':'visual.confirmAndContinue');
  $('visual-review-panel').hidden=visualEditMode||!packageData;
  $('visual-review-state').textContent=artifact.reviewStatus==='changes_requested'?t('visual.changesRequested'):t('visual.reviewPending');
}

function collectVisualPackage() {
  const current=structuredClone(visualDraft || artifactStatus('visualPackage').package||{});
  document.querySelectorAll('[data-visual-path]').forEach(input=>{
    if((input.type==='radio'||input.type==='checkbox')&&!input.checked)return;
    current[input.dataset.visualPath]=input.value.trim();
  });
  document.querySelectorAll('[data-visual-kind]').forEach(item=>{
    const list=current[item.dataset.visualKind]||[]; const target=list[Number(item.dataset.visualIndex)]; if(!target)return;
    item.querySelectorAll('[data-visual-field]').forEach(input=>{
      const field=input.dataset.visualField;
      if(field==='layers') {
        if(input.type==='checkbox') {
          const checked=[...item.querySelectorAll('[data-visual-field="layers"]:checked')].map(el=>el.value);
          target.layers=checked;
        } else if(input.type==='hidden') target.layers=[...item.querySelectorAll('[data-visual-field="layers"]')].map(el=>el.value);
      } else if(input.type==='radio') {
        if(input.checked) target[field]=input.value.trim();
      } else if(input.type!=='checkbox') target[field]=input.value.trim();
    });
  });
  return current;
}
function renderAnimaticStage(running) {
  const sound=artifactStatus('soundPackage'), animatic=artifactStatus('animatic');
  const state=$('animatic-state'), blockers=$('animatic-blockers'), content=$('animatic-content'); content.replaceChildren(); blockers.hidden=true;
  if(running && workflow.job?.kind==='animatic'){state.textContent=t('animatic.running');state.className='stage-state loading';}
  else if(running){state.textContent=t('animatic.otherJob');state.className='stage-state';}
  else if(animatic.status==='approved'){state.textContent=t('animatic.approved');state.className='stage-state ready';}
  else if(sound.status==='aligned'){state.textContent=t('animatic.ready');state.className='stage-state ready';}
  else {state.textContent=t('animatic.waiting');state.className='stage-state';blockers.hidden=false;blockers.textContent=t('animatic.blockedAlignment');}
  const chapters=workflow.plan?.chapters||[];
  if(!chapters.length){const empty=document.createElement('div');empty.className='flow-empty';empty.textContent=t('animatic.noScenes');content.append(empty);}
  chapters.forEach((chapter,index)=>{
    const row=document.createElement('article');row.className='animatic-row';
    const number=document.createElement('span');number.className='animatic-number';number.textContent=String(index+1).padStart(2,'0');
    const copy=document.createElement('div');const title=document.createElement('h3');title.textContent=chapter.title;const narration=document.createElement('p');narration.textContent=chapter.narration;copy.append(title,narration);
    const badges=document.createElement('div');badges.className='animatic-badges';['audio','captions','timing'].forEach(key=>{const badge=document.createElement('span');badge.className='status-badge '+(sound.status==='aligned'?'ready':'blocked');badge.textContent=t('animatic.'+key);badges.append(badge);});
    row.append(number,copy,badges);content.append(row);
  });
  $('animatic-preview').disabled=running||busy||sound.status!=='aligned'; $('animatic-approve').disabled=running||busy||sound.status!=='aligned';
}
function renderDeliveryStage(running) {
  const review=artifactStatus('directorReview'), delivery=artifactStatus('delivery'), state=$('delivery-state'), content=$('delivery-content'); content.replaceChildren();
  if(running && workflow.job?.kind==='delivery'){state.textContent=t('delivery.running');state.className='stage-state loading';}
  else if(running){state.textContent=t('delivery.otherJob');state.className='stage-state';}
  else if(delivery.status==='ready'){state.textContent=t('delivery.ready');state.className='stage-state ready';}
  else if(review.status==='approved'){state.textContent=t('delivery.readyToExport');state.className='stage-state ready';}
  else {state.textContent=t('delivery.blocked');state.className='stage-state';}
  const formats=[['static',t('delivery.static')],['mp4','MP4'],['srt','SRT'],['scorm','SCORM 2004'],['item-bank',t('delivery.items')]];
  const selected=delivery.formats||{};
  formats.forEach(([key,label])=>{const status=selected[key]||'not-generated';content.append(stageCard(label,status==='ready'?t('delivery.formatReady'):review.status==='approved'?t('delivery.formatAvailable'):t('delivery.formatBlocked')));});
  if(review.status!=='approved'){const note=document.createElement('p');note.className='help';note.textContent=t('delivery.directorRequired');content.append(note);}
  $('delivery-export-action').disabled=running||busy||review.status!=='approved';
}
function renderWorkflow() {
  if(!project||!workflow)return;
  const job=workflow.job||{}, running=job.status==='running';
  $('projects').disabled=busy;$('new-project').disabled=busy;
  $('flow-title').textContent=project.title;
  $('context-title').textContent=project.title;
  $('context-status').textContent=(job.kind?t('job.'+job.kind)+' · ':'')+t(jobLabels[job.status]||'job.notStarted');
  $('context-approval').textContent=t(planDirty?'plan.unsaved':workflow.artifactStale&&workflow.artifact?'job.approvalStale':workflow.artifactApproved?'job.artifactApproved':workflow.artifact?'job.awaitReview':workflow.planApproved?'plan.approved':workflow.plan?'job.planPending':'job.planNeeded');
  $('runner-state').textContent=t(runner?(runner.available?'job.runnerReady':'job.runnerMissing'):'context.checking');
  $('runner-state').className=runner&&!runner.available?'error':'';
  $('open-editor').hidden=!project.scenes.length;
  const activeStage=flowStage==='production'&&job.kind==='plan'&&running?'plan':flowStage;
  for(const button of document.querySelectorAll('[data-stage]')) {const active=button.dataset.stage===activeStage;button.classList.toggle('active',active);if(active)button.setAttribute('aria-current','step');else button.removeAttribute('aria-current');}
  for(const panel of document.querySelectorAll('[data-panel]')) panel.hidden=panel.dataset.panel!==flowStage;
  $('source-list').replaceChildren();
  for(const source of workflow.sources) {
    const li=document.createElement('li'), text=document.createElement('span'), remove=document.createElement('button');
    text.textContent=`${source.name} · ${Math.ceil(source.size/1024)} KB`;
    remove.type='button';remove.className='text-button';remove.textContent=t('action.remove');remove.disabled=running||busy;remove.setAttribute('aria-label',t('source.removeNamed',{name:source.name}));
    remove.onclick=()=>flowWork(async()=>{await flowAction('remove-source',{file:source.file});});
    li.append(text,remove);$('source-list').append(li);
  }
  $('intake-form').querySelectorAll('input,textarea,select,button').forEach(el=>el.disabled=running||busy);
  $('source-files').disabled=running||busy;
  $('add-source').classList.toggle('disabled',running||busy);
  $('add-source').setAttribute('aria-disabled',String(running||busy));
  $('add-source').textContent=t(busy?'state.uploading':'source.add');
  const tier=$('flow-tier').value in {lesson:1,picture:1,documentary:1,shorts:1,scroll:1,explore:1}?$('flow-tier').value:'picture';
  $('interaction-label').textContent=t(`interaction.${tier}.label`);$('flow-interaction').placeholder=t(`interaction.${tier}.hint`);
  $('plan-empty').hidden=!!workflow.plan;
  renderPlan(running);
  $('approve-plan').disabled=!workflow.plan||running||busy||workflowDirty;
  $('retry-plan').disabled=running||busy||!Object.keys(workflow.intake).length;
  $('edit-direction').disabled=running||busy;
  $('production-status').textContent=t(running?(job.kind==='plan'?'job.planWorking':'job.produceWorking'):job.status==='succeeded'?(job.kind==='plan'?'job.planDone':'job.produceDone'):(jobLabels[job.status]||'job.awaitStart'));
  $('production-heading').textContent=t(job.kind==='plan'?'job.planHeading':'production.title');
  document.querySelector('.production-steps').hidden=job.kind==='plan';
  $('job-error').hidden=!job.error;$('job-error').textContent=job.error||'';
  $('cancel-job').hidden=!running;$('cancel-job').disabled=busy;
  $('retry-job').hidden=!['failed','interrupted','cancelled'].includes(job.status);$('retry-job').disabled=busy;
  $('verify-existing').hidden=!['failed','interrupted','cancelled'].includes(job.status)||job.kind==='plan';$('verify-existing').disabled=busy||workflow.artifactStale;
  $('go-review').hidden=!workflow.artifact;$('go-review').disabled=busy;
  $('review-empty').hidden=!!workflow.artifact;$('review-content').hidden=!workflow.artifact;
  if(workflow.artifact) {
    const url=workflow.artifact.url+'?v='+workflow.artifact.jobId;
    if($('generated-player').getAttribute('src')!==url)$('generated-player').src=url;
    $('artifact-report').textContent=workflow.artifact.report;
    $('artifact-checks').textContent=workflow.artifact.checks;
  } else $('generated-player').removeAttribute('src');
  $('revise').disabled=running||busy||!workflow.planApproved||workflowDirty;
  const verified=workflow.artifact?.verification?.version===1&&workflow.artifact.verification.passed;
  $('verify-artifact').hidden=!workflow.artifact;$('verify-artifact').disabled=running||busy||workflowDirty||planDirty||workflow.artifactStale;
  $('approve-artifact').disabled=running||busy||job.status!=='succeeded'||!workflow.planApproved||workflowDirty||planDirty||workflow.artifactStale||!verified;
  $('approve-artifact').textContent=t(workflow.artifactApproved?'job.artifactApproved':'action.approve');
  $('generated-export').disabled=!workflow.artifactApproved||running||busy||workflowDirty||planDirty;
  const delivery = workflow.contract?.artifacts?.delivery;
  $('delivery-status').textContent = delivery?.status === 'ready' ? t('delivery.ready') : '';
  $('continue-book').hidden=!workflow.artifact||workflow.artifact.scope==='complete'||(workflow.plan?.chapters.length||0)<2;
  $('continue-book').disabled=!workflow.artifactApproved||running||busy||workflowDirty||planDirty;
  $('review-feedback').disabled=running||busy;
  $('attach-review-image').disabled=running||busy||revisionImages.length>=4;
  $('review-image-files').disabled=running||busy||revisionImages.length>=4;
  $('review-image-list').replaceChildren();
  revisionImages.forEach((image,index)=>{
    const item=document.createElement('figure'),preview=document.createElement('img'),caption=document.createElement('figcaption'),remove=document.createElement('button');
    preview.src=image.url;preview.alt=image.name;caption.textContent=`${image.name} · ${Math.ceil(image.size/1024)} KB`;
    remove.type='button';remove.className='text-button';remove.textContent=t('action.remove');remove.disabled=running||busy;remove.setAttribute('aria-label',t('review.removeImage',{name:image.name}));remove.onclick=()=>{URL.revokeObjectURL(image.url);revisionImages.splice(index,1);renderWorkflow();};
    item.append(preview,caption,remove);$('review-image-list').append(item);
  });
  renderVisualStage(running); renderAnimaticStage(running); renderDeliveryStage(running);
}
async function flowAction(action,data={}) {
  workflow=await api('/api/workflow',{projectId:project.id,action,...data});renderWorkflow();return workflow;
}
async function saveIntake() {
  await savePlan();
  const intake={};for(const [key,id] of Object.entries(intakeFields))intake[key]=$(id).value;
  await flowAction('intake',{intake});workflowDirty=false;
  $('save-state').textContent=t('intake.saved');
}
async function flowWork(fn) {
  if(busy)return;
  busy=true;renderWorkflow();
  try{await fn();}catch(error){notify(error.message,true);}
  finally{busy=false;renderWorkflow();}
}
async function startJob(kind,feedback='') {
  const feedbackImages=kind==='revise'?await Promise.all(revisionImages.map(async image=>({name:image.name,data:await fileData(image.file)}))):[];
  workflow=await api('/api/job',{projectId:project.id,kind,feedback,feedbackImages});
  if(kind==='revise'){revisionImages.forEach(image=>URL.revokeObjectURL(image.url));revisionImages=[];$('review-feedback').value='';}
  flowStage=kind==='visual'?'visual':'production';renderWorkflow();schedulePoll();
}
function schedulePoll() {
  clearTimeout(pollTimer);
  if(workflow?.job?.status!=='running')return;
  const id=project.id;
  pollTimer=setTimeout(async()=>{
    try {
      const [next,log]=await Promise.all([api('/api/workflow/'+id),api('/api/job-log/'+id)]);
      if(project?.id!==id)return;
      workflow=next;$('job-log').textContent=log.log||t('job.preparing');
      if(workflow.job.status==='succeeded') {flowStage=workflow.job.kind==='plan'?'plan':workflow.job.kind==='visual'?'visual':'review';notify(t(workflow.job.kind==='plan'?'job.planGenerated':workflow.job.kind==='visual'?'visual.generated':'job.pilotGenerated'));}
      renderWorkflow();schedulePoll();
    } catch(error) {
      if(project?.id!==id)return;
      $('context-status').textContent=t('job.reconnecting');
      schedulePoll();
    }
  },2200);
}
function bindWorkflow() {
  api('/api/runner').then(value=>{runner=value;renderWorkflow();}).catch(error=>notify(error.message,true));
  for(const button of document.querySelectorAll('[data-stage]'))button.onclick=()=>showStage(button.dataset.stage);
  for(const id of Object.values(intakeFields))$(id).addEventListener('input',()=>{workflowDirty=true;$('save-state').textContent=t('intake.unsaved');renderWorkflow();});
  $('open-editor').onclick=()=>{editorMode=true;render();};
  $('back-pipeline').onclick=()=>flowWork(async()=>{await save();editorMode=false;render();});
  $('save-intake').onclick=()=>flowWork(async()=>{await saveIntake();$('save-state').textContent=t('intake.saved');notify(t('intake.savedNotice'));});
  $('intake-form').onsubmit=event=>{event.preventDefault();flowWork(async()=>{await saveIntake();await startJob('plan');});};
  $('add-source').onclick=()=>{if(!$('source-files').disabled)$('source-files').click();};
  $('source-files').onchange=event=>{const files=Array.from(event.target.files),input=event.target;if(!files.length)return;flowWork(async()=>{try{for(const file of files)if(!file.size||file.size>25000000)throw new Error(t('file.invalid',{name:file.name}));await saveIntake();let count=0;for(const file of files){await flowAction('source',{name:file.name,data:await fileData(file)});count++;$('save-state').textContent=t('state.uploaded',{count,total:files.length});}notify(t('source.saved'));}finally{input.value='';}});};
  $('edit-direction').onclick=()=>showStage('intake');
  $('save-plan').onclick=()=>flowWork(async()=>{await savePlan();notify(t('plan.saved'));});
  $('add-chapter').onclick=()=>{planDraft.chapters.push({title:t('plan.newChapter'),narration:'',visual:''});renderedPlan=null;updatePlanDraft();};
  $('plan-feedback').oninput=()=>{$('retry-plan').textContent=t($('plan-feedback').value.trim()?'plan.revise':'action.regenerate');};
  $('retry-plan').onclick=()=>flowWork(async()=>{if(workflowDirty)await saveIntake();await savePlan();await startJob('plan',$('plan-feedback').value.trim());});
  $('approve-plan').onclick=()=>flowWork(async()=>{await savePlan();await flowAction('approve-plan');showStage('visual');await startJob('visual');});
  $('continue-book').onclick=()=>flowWork(async()=>{await startJob('continue');});
  $('cancel-job').onclick=()=>flowWork(async()=>{await flowAction('cancel');clearTimeout(pollTimer);});
  $('retry-job').onclick=()=>flowWork(async()=>{const kind=workflow.job.kind==='verify'?workflow.job.sourceKind:workflow.job.kind;await startJob(kind,workflow.job.feedback||'');});
  $('verify-existing').onclick=()=>flowWork(async()=>{await startJob('verify');});
  $('go-review').onclick=()=>showStage('review');
  $('visual-edit').onclick=()=>{visualEditMode=!visualEditMode;visualDraft=visualEditMode?structuredClone(artifactStatus('visualPackage').package||{}):null;renderWorkflow();};
  $('visual-save').onclick=()=>{
    // Capture the draft before flowWork marks the UI busy. renderWorkflow()
    // intentionally disables and redraws fields while a request is running;
    // collecting after that redraw would silently submit the old package.
    const visualPackage=collectVisualPackage();
    visualDraft=visualPackage;
    flowWork(async()=>{await flowAction('visual-edit',{visualPackage});visualEditMode=false;visualDraft=null;notify(t('visual.saved'));});
  };
  $('visual-previous').onclick=()=>{if(visualEditMode)visualDraft=collectVisualPackage();const index=visualTabs.findIndex(tab=>tab.key===visualTab);if(index>0){visualTab=visualTabs[index-1].key;if(project?.id)localStorage.setItem(`ontoscience-visual-tab:${project.id}`,visualTab);renderWorkflow();}};
  $('visual-next').onclick=()=>{if(visualEditMode){const visualPackage=collectVisualPackage();visualDraft=visualPackage;flowWork(async()=>{await flowAction('visual-edit',{visualPackage});visualEditMode=false;visualDraft=null;visualConfirmed.add(visualTab);const index=visualTabs.findIndex(tab=>tab.key===visualTab);visualTab=visualTabs[Math.min(index+1,visualTabs.length-1)].key;if(project?.id)localStorage.setItem(`ontoscience-visual-tab:${project.id}`,visualTab);notify(t('visual.saved'));});}else{visualConfirmed.add(visualTab);const index=visualTabs.findIndex(tab=>tab.key===visualTab);if(index<visualTabs.length-1){visualTab=visualTabs[index+1].key;if(project?.id)localStorage.setItem(`ontoscience-visual-tab:${project.id}`,visualTab);renderWorkflow();}}};
  $('visual-request').onclick=()=>flowWork(async()=>{const feedback=$('visual-feedback').value.trim();if(!feedback)throw new Error(t('visual.feedbackRequired'));await flowAction('visual-review',{feedback,scope:$('visual-feedback-scope').value});await startJob('visual',feedback);});
  $('visual-generate').onclick=()=>flowWork(async()=>{await startJob('visual');});
  $('visual-retry').onclick=()=>flowWork(async()=>{await startJob('visual',workflow.job?.feedback||'');});
  $('visual-approve').onclick=()=>flowWork(async()=>{await flowAction('approve-visual');showStage('animatic');});
  $('animatic-preview').onclick=()=>showStage('review');
  $('animatic-approve').onclick=()=>flowWork(async()=>{await flowAction('approve-animatic');await startJob('produce');});
  $('delivery-review').onclick=()=>showStage('review');
  $('delivery-export-action').onclick=()=>$('generated-export').click();
  $('revise').onclick=()=>flowWork(async()=>{const feedback=$('review-feedback').value.trim();if(!feedback)throw new Error(t('review.feedbackRequired'));await startJob('revise',feedback);});
  $('attach-review-image').onclick=()=>$('review-image-files').click();
  const addRevisionImages=files=>{
    const incoming=Array.from(files||[]);if(revisionImages.length+incoming.length>4){notify(t('review.imageLimitError'),true);return;}
    for(const file of incoming){if(!/^image\/(png|jpeg|webp)$/.test(file.type)||!file.size||file.size>8000000){notify(t('review.invalidImage',{name:file.name}),true);continue;}revisionImages.push({file,name:file.name,size:file.size,url:URL.createObjectURL(file)});}
    renderWorkflow();
  };
  $('review-image-files').onchange=event=>{addRevisionImages(event.target.files);event.target.value='';};
  $('review-feedback').addEventListener('paste',event=>addRevisionImages(Array.from(event.clipboardData?.items||[]).filter(item=>item.type.startsWith('image/')).map(item=>item.getAsFile()).filter(Boolean)));
  $('review-feedback').addEventListener('dragover',event=>{if(Array.from(event.dataTransfer?.items||[]).some(item=>item.type.startsWith('image/'))){event.preventDefault();$('review-feedback').closest('.revision-composer').classList.add('drag-target');}});
  $('review-feedback').addEventListener('dragleave',()=>$('review-feedback').closest('.revision-composer').classList.remove('drag-target'));
  $('review-feedback').addEventListener('drop',event=>{const images=Array.from(event.dataTransfer?.files||[]).filter(file=>file.type.startsWith('image/'));if(!images.length)return;event.preventDefault();event.stopPropagation();$('review-feedback').closest('.revision-composer').classList.remove('drag-target');addRevisionImages(images);});
  $('verify-artifact').onclick=()=>flowWork(async()=>{await startJob('verify');});
  $('approve-artifact').onclick=()=>flowWork(async()=>{await flowAction('approve-artifact');notify(t('review.approvedNotice'));});
  $('generated-export').onclick=()=>flowWork(async()=>{
    const formats=Array.from(document.querySelectorAll('input[name="delivery-format"]:checked')).map(input=>input.value);
    if(!formats.length)throw new Error(t('delivery.chooseOne'));
    const blob=await api('/api/generated-export',{projectId:project.id,formats}),url=URL.createObjectURL(blob),link=document.createElement('a');
    link.href=url;link.download=(project.title.replace(/[^\p{L}\p{N}-]+/gu,'-')||'ontoscience')+'-delivery.zip';link.click();setTimeout(()=>URL.revokeObjectURL(url),60000);notify(t('delivery.exported'));
  });
  $('job-details').ontoggle=async()=>{if($('job-details').open&&project)try{const result=await api('/api/job-log/'+project.id);$('job-log').textContent=result.log||t('context.noLog');}catch(error){notify(error.message,true);}};
}
window.addEventListener('localechange',()=>{renderedPlan=null;});
