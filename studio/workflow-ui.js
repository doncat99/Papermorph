'use strict';
let workflow = null;
let jobActivity = null;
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
let castGeneratingCharacter = '';
let animaticEngineChoice = '';
let animaticEngineProject = null;
let animaticReplaceAll = false;
let animaticPanel = 'storyboard';
let storyboardDraft = null;
let sceneAudioProgress = null;
let sceneSoundPollTimer;
let storyboardEditMode = false;
const visualTabs = [
  {key:'style', label:'visual.style'},
  {key:'characters', label:'visual.characters'},
  {key:'sets', label:'visual.sets'},
  {key:'props', label:'visual.props'},
  {key:'cameraRules', label:'visual.camera'},
  {key:'sound', label:'visual.sound'}
];
function tabsForVisualStage() { return workflow?.intake?.tier==='picture' ? visualTabs.filter(tab=>tab.key!=='characters') : visualTabs; }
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
    {value:'Use only props required by the approved scene',image:'assets/visual-continuity/prop-essential.webp',title:'visual.props.essential.title',description:'visual.props.essential.description'},
    {value:'Keep prop position and handedness between adjacent shots',image:'assets/visual-continuity/prop-continuity.webp',title:'visual.props.continuity.title',description:'visual.props.continuity.description'},
    {value:'Introduce props only on a narration beat',image:'assets/visual-continuity/prop-cue.webp',title:'visual.props.cue.title',description:'visual.props.cue.description'}
  ],
  motion: [
    {value:'AI decides per shot',title:'visual.camera.auto.title',description:'visual.camera.auto.description'},
    {value:'Prefer static holds',title:'visual.camera.static.title',description:'visual.camera.static.description'},
    {value:'Prefer gentle push-ins and pull-outs',title:'visual.camera.zoom.title',description:'visual.camera.zoom.description'},
    {value:'Prefer following the action',title:'visual.camera.follow.title',description:'visual.camera.follow.description'}
  ],
  framing: [
    {value:'AI decides per shot',title:'visual.camera.auto.title',description:'visual.camera.auto.description'},
    {value:'Wide establishing shot',image:'assets/visual-camera/camera-wide.webp',title:'visual.camera.wide.title',description:'visual.camera.wide.description'},
    {value:'Medium wide by default',image:'assets/visual-camera/camera-medium-wide.webp',title:'visual.camera.mediumWide.title',description:'visual.camera.mediumWide.description'},
    {value:'Medium character shot',image:'assets/visual-camera/camera-medium.webp',title:'visual.camera.medium.title',description:'visual.camera.medium.description'},
    {value:'Close-up for emotion',image:'assets/visual-camera/camera-close.webp',title:'visual.camera.close.title',description:'visual.camera.close.description'},
    {value:'Overhead table view',image:'assets/visual-camera/camera-overhead.webp',title:'visual.camera.overhead.title',description:'visual.camera.overhead.description'}
  ],
  transition: [
    {value:'AI decides per shot',title:'visual.camera.auto.title',description:'visual.camera.auto.description'},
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
        const title=document.createElement('span'); title.className='visual-choice-title'; title.textContent=option.title?t(option.title):option.value;
        label.append(input,title);
        if(option.description){const description=document.createElement('small');description.textContent=t(option.description);label.append(description);}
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
  const activeJob=['running','failed','interrupted','cancelled'].includes(job.status);
  if(job.returnStage==='cast'&&job.kind==='visual') return 'cast';
  if(job.kind==='cast-designs') return 'cast';
  if(job.returnStage==='animatic'&&job.kind==='storyboard') return 'animatic';
  if(activeJob&&job.kind==='cast') return 'cast';
  if(activeJob&&job.kind==='plan') return 'plan';
  if(activeJob&&job.kind==='visual') return 'visual';
  if(activeJob) return 'production';
  const contractStage=workflow?.contract?.stage;
  if(contractStage==='delivery') return 'delivery';
  if(contractStage==='review') return 'review';
  if(contractStage==='production') return 'production';
  if(contractStage==='scene-sound') return 'animatic';
  if(contractStage==='animatic') return 'animatic';
  if(contractStage==='visual') return workflow?.planApproved&&workflow.intake?.tier==='picture'&&artifactStatus('visualPackage').status!=='approved'?'cast':'visual';
  if(contractStage==='story') return workflow?.planApproved?'cast':'plan';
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
        $('plan-content').append(section);
      });
    }
    renderedPlan=version;
  }
  $('plan-content').querySelectorAll('textarea,button').forEach(el=>el.disabled=running||busy||(el.dataset.characterRemove==='true'&&planDraft?.characters.length===1)||(el.dataset.chapterRemove==='true'&&planDraft?.chapters.length===1));
  $('plan-tools').hidden=!planDraft;
  $('plan-save-state').textContent=t(planDirty?'plan.unsaved':workflow.planApproved?'plan.approved':'plan.savedWaiting');
  $('save-plan').disabled=!planDraft||!planDirty||running||busy;
  $('add-chapter').disabled=running||busy||!planDraft||planDraft.chapters.length>=12;
  $('plan-feedback').disabled=running||busy;
  $('retry-plan').textContent=t($('plan-feedback').value.trim()?'plan.revise':'action.regenerate');
}
function renderCast(running) {
  const root=$('cast-content'), visual=artifactStatus('visualPackage');
  // Interaction state belongs in the render key.  Without it, the busy
  // render disables the card once, and the completed render is skipped as
  // "unchanged", leaving every control disabled until a full page reload.
  const version=()=>JSON.stringify([running,busy,planDraft?.characters,planDraft?.chapters?.map(chapter=>[chapter.title,chapter.visual]),visual.status,visual.error,visual.package,workflow?.job?.status,workflow?.job?.kind,workflow?.job?.error,workflow?.artifact?.jobId]);
  if(root.dataset.version===version())return;
  root.dataset.version=version();root.replaceChildren();
  if(!planDraft){const empty=document.createElement('p');empty.className='flow-empty';empty.textContent=t('plan.empty');root.append(empty);return;}
  planDraft.characters ||= [];
  const designCharacters=visual.package?.characters||[];
  const designPackageReady=castDesignPackageReady();
  const field=(parent,label,value,change,rows=2)=>{const el=document.createElement('label'),input=document.createElement('textarea');el.textContent=t(label);input.value=value||'';input.rows=rows;input.maxLength=20000;input.disabled=running||busy;input.oninput=()=>{change(input.value);root.dataset.version=version();updatePlanDraft();};el.append(input);parent.append(el);};
  const cast=document.createElement('section');cast.className='plan-cast';
  const heading=document.createElement('div');heading.className='plan-section-head';
  const title=document.createElement('h3');title.textContent=t('cast.people');
  const hint=document.createElement('p');hint.className='help';hint.textContent=t('cast.peopleHint');heading.append(title,hint);cast.append(heading);
  if(workflow.intake?.tier==='picture'&&!planDraft.characters.length){
    const repair=document.createElement('aside');repair.className='plan-cast-repair';repair.setAttribute('role','status');
    const message=document.createElement('p');message.textContent=t('cast.castMissing');
    const recover=document.createElement('button');recover.type='button';recover.className='quiet';recover.textContent=t('cast.recover');recover.disabled=running||busy||!workflow.plan;
    recover.onclick=()=>flowWork(async()=>{await savePlan();await startJob('cast');});repair.append(message,recover);cast.append(repair);
  }
  const designs=designPackageReady?designCharacters:[];
  const castDesignRunning=running&&workflow.job?.kind==='cast-designs';
  const castControlsLocked=(running&&!castDesignRunning)||busy;
  const productionState=workflow.artifact&&!workflow.artifactStale?t('cast.productionDone'):['produce','revise','continue'].includes(workflow.job?.kind)&&workflow.job.status==='running'?t('cast.productionRunning'):t('cast.productionWaiting');
  if(designPackageReady&&visual.recovery==='story_cast'){
    const recovered=document.createElement('aside');recovered.className='cast-design-setup';recovered.setAttribute('role','status');
    const message=document.createElement('p');message.textContent=t('cast.designPackageRecovered');recovered.append(message);cast.append(recovered);
  }
  if(workflow.intake?.tier==='picture'&&!designPackageReady){
    const setup=document.createElement('aside');setup.className='cast-design-setup';setup.setAttribute('role',visual.status==='failed'?'alert':'status');
    const designJob=workflow.job?.kind==='cast-designs';
    const designRunning=running&&designJob;
    const designFailed=designJob&&['failed','interrupted','cancelled'].includes(workflow.job?.status);
    const message=document.createElement('p');
    message.textContent=designFailed?(workflow.job?.failureCode==='upstream_error'?t('cast.designSetupUpstreamFailed'):t('cast.designSetupFailed')):designRunning?t('cast.designSetupRunning'):visual.package?t('cast.designSetupOutOfSync'):t('cast.designSetupNeeded');
    setup.append(message);
    const progress=workflow.visualGeneration||{};
    if(designRunning){
      const line=document.createElement('p');line.className='cast-design-progress';
      const completed=Number(progress.completed||workflow.job?.progress?.completed||0),total=Number(progress.total||workflow.job?.progress?.total||planDraft.characters.length);
      const name=progress.currentCharacter||workflow.job?.progress?.character||'';
      line.textContent=t('cast.designProgress',{completed,total,name});setup.append(line);
      const bar=document.createElement('progress');bar.max=Math.max(1,total);bar.value=Math.min(completed,total);bar.setAttribute('aria-label',t('cast.designProgressLabel'));setup.append(bar);
    } else if(designFailed&&workflow.job?.error){
      const detail=document.createElement('details');detail.className='cast-design-error-details';const summary=document.createElement('summary');summary.textContent=t('cast.designErrorDetails');const text=document.createElement('p');text.textContent=workflow.job.error;detail.append(summary,text);setup.append(detail);
    }
    if(designFailed){const retry=document.createElement('button');retry.type='button';retry.className='button secondary';retry.textContent=t('cast.retryDesignSetup');retry.disabled=busy||running;retry.dataset.retryCastDesigns='true';setup.append(retry);}
    cast.append(setup);
  }
  planDraft.characters.forEach((character,index)=>{
    const design=designs.find(item=>item.name===character.name)||{};
    const card=document.createElement('article');card.className='plan-character cast-character-card';card.dataset.characterName=character.name;
    const head=document.createElement('div');head.className='plan-chapter-head';
    const name=document.createElement('h4');name.textContent=`${index+1}. ${character.name}`;
    const badges=document.createElement('div');badges.className='cast-status-group';
    const status=document.createElement('span');status.className=`cast-status cast-status-${design.designStatus||'pending'}`;status.textContent=t(`cast.designStatus.${design.designStatus||'pending'}`);
    const production=document.createElement('span');production.className='cast-status cast-production-status';production.textContent=productionState;badges.append(status,production);head.append(name,badges);card.append(head);
    const role=document.createElement('p');role.className='plan-character-identity';role.textContent=character.role;card.append(role);
    const cues=document.createElement('p');cues.className='help';cues.textContent=character.visualCues||'';card.append(cues);
    if(workflow.intake?.tier==='picture'){
      if(design.name){
        const details=document.createElement('dl');details.className='cast-design-details';
        for(const [label,key] of [['cast.designDirection','design'],['cast.appearance','appearance'],['cast.frontView','frontView'],['cast.sideView','sideView'],['cast.palette','palette'],['cast.costume','costume']]){if(!design[key])continue;const row=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=t(label);dd.textContent=design[key];row.append(dt,dd);details.append(row);}
        card.append(details);
      }
      const typeTitle=document.createElement('strong');typeTitle.className='cast-control-label';typeTitle.textContent=t('visual.puppetTypes');card.append(typeTitle);
      const typeGrid=document.createElement('div');typeGrid.className='puppet-type-grid cast-puppet-type-grid';
      for(const type of ['figurePuppet','kidPuppet','beast','bitmap','lifted']){
        const option=document.createElement('label');option.className='puppet-type-option'+((design.puppetType||'figurePuppet')===type?' selected':'');
        const radio=document.createElement('input');radio.type='radio';radio.name=`cast-puppet-${index}`;radio.value=type;radio.checked=(design.puppetType||'figurePuppet')===type;radio.disabled=castControlsLocked||!designPackageReady;radio.dataset.castPuppet=type;
        const mark=document.createElement('span');mark.className=`puppet-type-mark ${type}`;mark.setAttribute('aria-hidden','true');
        const copy=document.createElement('span');copy.className='puppet-type-copy';const typeName=document.createElement('strong'),description=document.createElement('small');typeName.textContent=t(`visual.puppet.${type}.title`);description.textContent=t(`visual.puppet.${type}.description`);copy.append(typeName,description);option.append(radio,mark,copy);typeGrid.append(option);
      }
      card.append(typeGrid);
      const concepts=document.createElement('section');concepts.className='character-concepts cast-character-concepts';
      const conceptHeading=document.createElement('div');conceptHeading.className='character-concepts-heading';const conceptTitle=document.createElement('strong');conceptTitle.textContent=t('cast.modelSheet');const conceptHint=document.createElement('span');conceptHint.textContent=t(design.conceptCandidates?.length?'cast.modelSheetHint':'cast.modelSheetEmpty');conceptHeading.append(conceptTitle,conceptHint);concepts.append(conceptHeading);
      if(design.selectedConcept){const selected=document.createElement('figure');selected.className='cast-selected-model';const image=document.createElement('img');image.src=`/api/workflow-concept/${project.id}/${design.selectedConcept}`;image.alt=t('visual.characterConceptAlt',{name:character.name});image.loading='lazy';const caption=document.createElement('figcaption');caption.textContent=t('cast.currentModel');selected.append(image,caption);concepts.append(selected);}
      const candidates=document.createElement('div');candidates.className='character-concept-grid';
      for(const imageId of design.conceptCandidates||[]){const label=document.createElement('label');label.className='character-concept-option'+(design.selectedConcept===imageId?' selected':'');const image=document.createElement('img');image.src=`/api/workflow-concept/${project.id}/${imageId}`;image.alt=t('visual.characterConceptAlt',{name:character.name});image.loading='lazy';const radio=document.createElement('input');radio.type='radio';radio.name=`cast-concept-${index}`;radio.value=imageId;radio.checked=design.selectedConcept===imageId;radio.dataset.castConcept=imageId;radio.disabled=castControlsLocked;const caption=document.createElement('span');caption.textContent=design.selectedConcept===imageId?t('visual.characterSelected'):t('visual.characterChoose');label.append(image,radio,caption);candidates.append(label);}
      if(candidates.children.length)concepts.append(candidates);
      const feedback=document.createElement('label');feedback.className='cast-feedback-label';feedback.textContent=t('cast.feedbackLabel');const feedbackInput=document.createElement('textarea');feedbackInput.rows=3;feedbackInput.maxLength=5000;feedbackInput.placeholder=t('cast.feedbackPlaceholder');feedbackInput.value=design.designFeedback||'';feedbackInput.dataset.castFeedback='true';feedbackInput.disabled=castControlsLocked||!designPackageReady;feedback.append(feedbackInput);concepts.append(feedback);
      const actions=document.createElement('div');actions.className='character-image-actions';const generate=document.createElement('button');generate.type='button';generate.className='button secondary';generate.dataset.castGenerate='true';generate.textContent=castGeneratingCharacter===character.name?t('cast.generatingDesign'):t(design.conceptCandidates?.length?'visual.characterRegenerate':'visual.characterGenerate');generate.disabled=running||busy||!designPackageReady;
      const upload=document.createElement('button');upload.type='button';upload.className='button secondary';upload.textContent=t('visual.characterUpload');upload.disabled=castControlsLocked||!designPackageReady;const uploadInput=document.createElement('input');uploadInput.type='file';uploadInput.accept='image/png,image/jpeg,image/webp';uploadInput.hidden=true;uploadInput.setAttribute('aria-label',t('visual.characterUploadLabel',{name:character.name}));upload.onclick=()=>uploadInput.click();
      const confirm=document.createElement('button');confirm.type='button';confirm.className='button primary';confirm.dataset.castConfirmCharacter='true';confirm.textContent=t(design.designStatus==='approved'?'cast.designConfirmed':'cast.confirmDesign');confirm.disabled=castControlsLocked||!designPackageReady||!design.selectedConcept||design.designStatus==='approved';actions.append(generate,upload,uploadInput,confirm);concepts.append(actions);
      uploadInput.onchange=event=>{const file=event.target.files?.[0];if(!file)return;flowWork(async()=>{if(file.size>15_000_000)throw new Error(t('visual.characterUploadTooLarge'));workflow=await api('/api/character-image',{projectId:project.id,characterName:character.name,name:file.name,data:await fileData(file)});notify(t('visual.characterUploaded',{name:character.name}));}).finally(()=>{uploadInput.value='';});};
      card.append(concepts);
    }
    cast.append(card);
  });
  const guidance=document.createElement('p');guidance.className='help';guidance.textContent=t('cast.storyAuthority');cast.append(guidance);root.append(cast);
  const scenes=document.createElement('section');scenes.className='plan-cast-scenes';
  const scenesTitle=document.createElement('h3');scenesTitle.textContent=t('cast.scenes');
  const scenesHint=document.createElement('p');scenesHint.className='help';scenesHint.textContent=t('cast.scenesHint');scenes.append(scenesTitle,scenesHint);
  planDraft.chapters.forEach((chapter,index)=>{const article=document.createElement('article');article.className='plan-chapter';const head=document.createElement('div');head.className='plan-chapter-head';const h=document.createElement('h3');h.textContent=`${index+1} · ${chapter.title||t('plan.newChapter')}`;head.append(h);article.append(head);field(article,'plan.visual',chapter.visual,value=>chapter.visual=value,4);scenes.append(article);});
  root.append(scenes);
}
async function savePlan() {
  if(!planDirty)return;
  const next=await api('/api/workflow',{projectId:project.id,action:'plan',plan:planDraft});
  workflow=next;planDirty=false;renderedPlan=null;renderWorkflow();$('save-state').textContent=t('plan.saved');
}
function showStage(stage) {
  // A picture-book visual package is built from the approved story cast. Do
  // not let the stage navigation bypass that contract and show a misleading
  // generic "Narrative subjects" placeholder.
  const tier=workflow?.intake?.tier;
  const characters=workflow?.plan?.characters;
  if(stage==='cast'&&!workflow?.plan) {flowStage='plan';renderWorkflow();notify(t('cast.planRequired'),true);return;}
  if(stage==='cast'&&workflow?.plan&&!workflow.planApproved) {flowStage='plan';renderWorkflow();notify(t('cast.storyApprovalRequired'),true);return;}
  if(['visual','animatic','production','review','delivery'].includes(stage)) {
    if(!workflow?.plan || !workflow.planApproved || (tier==='picture' && (!Array.isArray(characters)||!characters.length))) {
      flowStage='cast';
      renderWorkflow();
      notify(t('cast.requiredBeforeVisual'),true);
      return;
    }
    if(tier==='picture'&&Array.isArray(characters)&&characters.length){
      const designs=artifactStatus('visualPackage').package?.characters||[];
      if(designs.length!==characters.length||designs.some(item=>item.designStatus!=='approved')){flowStage='cast';renderWorkflow();notify(t('cast.confirmAllBeforeVisual'),true);return;}
    }
  }
  if(['animatic','production','review','delivery'].includes(stage) && artifactStatus('visualPackage').status!=='approved') {
    flowStage='visual';
    renderWorkflow();
    notify(t('visual.approvalRequiredBeforeNext'),true);
    return;
  }
  flowStage=stage;renderWorkflow();
}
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
  if(['framing','motion','transition'].includes(key)) return null;
  const words=String(value||'').toLowerCase().split(/[^a-z0-9]+/).filter(word=>word.length>3);
  const scored=options.map(option=>({option,score:words.reduce((score,word)=>score+(String(option.value).toLowerCase().includes(word)?1:0),0)})).sort((a,b)=>b.score-a.score);
  return scored[0]?.option || options[0];
}
function renderSelectedVisualChoice(target, key, value) {
  const option=selectedVisualChoice(key,value);
  if(!option) return;
  if(!option.image && !option.illustration){const title=document.createElement('strong');title.textContent=t(option.title);const hint=document.createElement('small');hint.textContent=t(option.description);target.replaceChildren(title,hint);target.classList.add('visual-camera-text-choice');return;}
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
function renderVisualCollection(value, kind, editable=false, running=false) {
  const wrapper=document.createElement('div'); wrapper.className='visual-card-grid';
  const items=Array.isArray(value) ? value : value && typeof value==='object' ? [value] : [];
  const visibleItems=editable&&kind==='sets'&&items.length ? [items[Math.min(visualSetIndex,items.length-1)]] : items;
  const offset=editable&&kind==='sets' ? Math.min(visualSetIndex,Math.max(0,items.length-1)) : 0;
  visibleItems.forEach((item,index)=>{
    const actualIndex=index+offset;
    if(typeof item !== 'object' || item === null){wrapper.append(visualItem(`${t(`visual.${kind}`)} ${index+1}`, [['visual.value',item]]));return;}
    if(editable&&kind==='sets') wrapper.append(renderVisualSceneContext(item,actualIndex));
    const title=kind==='camera'&&item.scope==='per-shot'?t('visual.camera.projectTitle'):item.name || item.shot || item.id || `${t(`visual.${kind}`)} ${actualIndex+1}`;
    const fields=Object.entries(item).filter(([key])=>!['name','shot','id','layers','conceptCandidates','selectedConcept','imageReference','puppetType','scope',...(editable&&kind==='sets'?['occlusion']:[])].includes(key)).map(([key,val])=>[kind==='camera'&&['framing','transition'].includes(key)?t(`visual.camera.${key}Label`):visualFieldLabel(key),val]);
    const card=visualItem(title,fields);
    // Every editable list item must own its index. Without this binding,
    // collectVisualPackage() silently drops character design and puppet-type
    // edits because only set cards used to be tagged with their list path.
    if(editable) {
      card.dataset.visualKind=kind;
      card.dataset.visualIndex=String(actualIndex);
    }
    card.querySelectorAll('.visual-field dd').forEach((detail, fieldIndex)=>{ const key=Object.keys(item).filter(key=>!['name','shot','id','layers','conceptCandidates','selectedConcept','imageReference','puppetType','scope'].includes(key))[fieldIndex]; detail.dataset.visualKey=key; });
    card.querySelectorAll('.visual-field dd').forEach(detail=>{
      const key=detail.dataset.visualKey;
      if(VISUAL_OPTIONS[key]) renderSelectedVisualChoice(detail,key,item[key]);
    });
    if(kind==='characters') {
      const storyCharacter=(workflow?.plan?.characters||[]).find(character=>character.name===item.name)||{};
      const context=document.createElement('p');context.className='visual-character-context';
      context.textContent=[storyCharacter.role,storyCharacter.visualCues].filter(Boolean).join(' · ');
      if(context.textContent) card.insertBefore(context,card.querySelector('.visual-fields'));
      card.classList.add('visual-character-editor');
      const typeSection=document.createElement('section');typeSection.className='character-puppet-types';
      const typeHeading=document.createElement('div');typeHeading.className='character-concepts-heading';
      const typeTitle=document.createElement('strong');typeTitle.textContent=t('visual.puppetTypes');
      const typeHint=document.createElement('span');typeHint.textContent=t('visual.puppetTypesHint');typeHeading.append(typeTitle,typeHint);typeSection.append(typeHeading);
      const typeGrid=document.createElement('div');typeGrid.className='puppet-type-grid';
      for(const type of ['figurePuppet','kidPuppet','beast','bitmap','lifted']) {
        const option=document.createElement('label');option.className='puppet-type-option'+(item.puppetType===type?' selected':'');
        const radio=document.createElement('input');radio.type='radio';radio.name=`puppet-type-${actualIndex}`;radio.value=type;radio.checked=(item.puppetType||'figurePuppet')===type;radio.disabled=!editable||running||busy;radio.dataset.visualField='puppetType';
        const mark=document.createElement('span');mark.className=`puppet-type-mark ${type}`;mark.setAttribute('aria-hidden','true');
        const copy=document.createElement('span');copy.className='puppet-type-copy';
        const name=document.createElement('strong');name.textContent=t(`visual.puppet.${type}.title`);
        const description=document.createElement('small');description.textContent=t(`visual.puppet.${type}.description`);
        copy.append(name,description);option.append(radio,mark,copy);typeGrid.append(option);
      }
      typeSection.append(typeGrid);card.insertBefore(typeSection,card.querySelector('.visual-fields'));
      const concepts=document.createElement('section');concepts.className='character-concepts';
      const conceptsHeading=document.createElement('div');conceptsHeading.className='character-concepts-heading';
      const conceptsTitle=document.createElement('strong');conceptsTitle.textContent=t('visual.characterConcepts');
      const conceptsHint=document.createElement('span');conceptsHint.textContent=t(item.conceptCandidates?.length?'visual.characterConceptsHint':'visual.characterConceptsEmpty');
      conceptsHeading.append(conceptsTitle,conceptsHint);concepts.append(conceptsHeading);
      const candidates=document.createElement('div');candidates.className='character-concept-grid';
      for(const imageId of item.conceptCandidates||[]) {
        const label=document.createElement('label');label.className='character-concept-option'+(item.selectedConcept===imageId?' selected':'');
        const image=document.createElement('img');image.src=`/api/workflow-concept/${project.id}/${imageId}`;image.alt=t('visual.characterConceptAlt',{name:item.name});image.loading='lazy';
        const radio=document.createElement('input');radio.type='radio';radio.name=`character-concept-${actualIndex}`;radio.value=imageId;radio.checked=item.selectedConcept===imageId;radio.dataset.characterConcept=item.name;radio.dataset.conceptId=imageId;radio.disabled=running||busy;
        const caption=document.createElement('span');caption.textContent=item.selectedConcept===imageId?t('visual.characterSelected'):t('visual.characterChoose');
        label.append(image,radio,caption);candidates.append(label);
      }
      concepts.append(candidates);
      const generate=document.createElement('button');generate.type='button';generate.className='button secondary character-concept-generate';generate.dataset.generateCharacterConcept=item.name;generate.disabled=running||busy||!artifactStatus('visualPackage').package;
      generate.textContent=t(item.conceptCandidates?.length?'visual.characterRegenerate':'visual.characterGenerate');concepts.append(generate);
      const upload=document.createElement('button');upload.type='button';upload.className='button secondary character-image-upload';upload.textContent=t('visual.characterUpload');upload.disabled=running||busy;upload.onclick=()=>uploadInput.click();
      const uploadInput=document.createElement('input');uploadInput.type='file';uploadInput.accept='image/png,image/jpeg,image/webp';uploadInput.hidden=true;uploadInput.setAttribute('aria-label',t('visual.characterUploadLabel',{name:item.name}));
      uploadInput.onchange=event=>{const file=event.target.files?.[0];if(!file)return;flowWork(async()=>{if(file.size>15_000_000)throw new Error(t('visual.characterUploadTooLarge'));if(visualEditMode){const visualPackage=collectVisualPackage();workflow=await api('/api/workflow',{projectId:project.id,action:'visual-edit',visualPackage});visualDraft=visualPackage;}workflow=await api('/api/character-image',{projectId:project.id,characterName:item.name,name:file.name,data:await fileData(file)});visualDraft=visualEditMode?structuredClone(artifactStatus('visualPackage').package):null;notify(t('visual.characterUploaded',{name:item.name}));}).finally(()=>{uploadInput.value='';});};
      const controls=document.createElement('div');controls.className='character-image-actions';controls.append(upload,uploadInput);concepts.append(controls);
      card.insertBefore(concepts,card.querySelector('.visual-fields'));
    }
    if(editable&&kind==='characters') {
      card.querySelectorAll('.visual-field dd').forEach(detail=>{
        const key=detail.dataset.visualKey;
        if(!['appearance','frontView','sideView','palette','costume','continuity'].includes(key)) return;
        const input=document.createElement('textarea');input.className='visual-editable-field';input.rows=key==='appearance'||key==='continuity'?3:2;
        input.value=typeof item[key]==='string'?item[key]:'';input.maxLength=3000;input.dataset.visualField=key;
        detail.replaceWith(input);
      });
    }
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
function renderVisualSection(title, value, kind, editable=false, running=false) {
  const card=document.createElement('article'); card.className=`package-card visual-package-card visual-package-${kind}`;
  const heading=document.createElement('h3'); heading.textContent=title; card.append(heading);
  if(kind==='style') {
    const hint=document.createElement('p'); hint.className='help'; hint.textContent=t('visual.style.referenceHint'); card.append(hint);
  }
  if(kind==='cameraRules') {
    const guide=document.createElement('aside');guide.className='visual-set-guide';
    const title=document.createElement('strong');title.textContent=t('visual.camera.projectTitle');
    const copy=document.createElement('p');copy.textContent=t('visual.camera.scopeHint');
    const terms=document.createElement('small');terms.textContent=t('visual.camera.terms');guide.append(title,copy,terms);card.append(guide);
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
  else if(kind==='cameraRules') card.append(renderVisualCollection(value,'camera',editable,running));
  else {
    if(editable&&kind==='sets'&&Array.isArray(value)&&value.length>1){
      const selector=document.createElement('div'); selector.className='visual-scene-selector';
      value.forEach((item,index)=>{const active=index===Math.min(visualSetIndex,value.length-1);const button=document.createElement('button');button.type='button';button.className='visual-scene-tab'+(active?' active':'');button.setAttribute('aria-current',active?'step':'false');button.setAttribute('aria-pressed',String(active));button.textContent=`${String(index+1).padStart(2,'0')} · ${item.name||item.shot||t('visual.set.scene')+' '+(index+1)}`;button.onclick=()=>{const scroller=document.scrollingElement;const pageY=scroller?.scrollTop||0;const previousSelector=$('visual-content').querySelector('.visual-scene-selector');const horizontalPosition=previousSelector?.scrollLeft||0;visualDraft=collectVisualPackage();visualSetIndex=index;renderWorkflow();requestAnimationFrame(()=>requestAnimationFrame(()=>{const nextSelector=$('visual-content').querySelector('.visual-scene-selector');const selected=nextSelector?.querySelector('.visual-scene-tab.active');if(nextSelector&&selected){nextSelector.scrollLeft=horizontalPosition;const selectorRect=nextSelector.getBoundingClientRect();const selectedRect=selected.getBoundingClientRect();if(selectedRect.left<selectorRect.left+4)nextSelector.scrollLeft-=selectorRect.left+4-selectedRect.left;else if(selectedRect.right>selectorRect.right-4)nextSelector.scrollLeft+=selectedRect.right-(selectorRect.right-4);selected.focus({preventScroll:true});}if(scroller)scroller.scrollTop=pageY;}));};selector.append(button);});
      card.append(selector);
    }
    card.append(renderVisualCollection(value,kind,editable,running));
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
function castDesignPackageReady() {
  const artifact=artifactStatus('visualPackage'), expected=(workflow?.plan?.characters||[]).map(item=>String(item.name||'').trim().toLocaleLowerCase()), actual=(artifact.package?.characters||[]).map(item=>String(item.name||'').trim().toLocaleLowerCase());
  return ['ready','approved'].includes(artifact.status)&&expected.length>0&&actual.length===expected.length&&expected.every(name=>actual.includes(name));
}
function renderVisualStage(running) {
  const artifact=artifactStatus('visualPackage'), state=$('visual-state'), content=$('visual-content');
  content.replaceChildren();
  if(project?.id && visualTabProject!==project.id){visualTabProject=project.id;visualTab=localStorage.getItem(`ontoscience-visual-tab:${project.id}`)||'style';visualSetIndex=0;}
  const tabsForStage=tabsForVisualStage();
  if(!tabsForStage.some(tab=>tab.key===visualTab)) visualTab=tabsForStage[0].key;
  const packageData=artifact.package;
  if(running && ['visual','plan'].includes(workflow.job?.kind)){ state.textContent=t('visual.running'); state.className='stage-state loading'; }
  else if(running){ state.textContent=t('visual.otherJob'); state.className='stage-state'; }
  else if(artifact.status==='approved'){ state.textContent=t('visual.approved'); state.className='stage-state ready'; }
  else if(artifact.status==='ready'){ state.textContent=t('visual.ready'); state.className='stage-state ready'; }
  else if(artifact.status==='failed'){ state.textContent=(t('visual.failed')+' · '+(artifact.error||workflow.job?.error||'')); state.className='stage-state error'; }
  else { state.textContent=t('visual.waiting'); state.className='stage-state'; }
  const plan=workflow.plan;
  const castMissing=workflow.intake?.tier==='picture' && (!Array.isArray(plan?.characters)||!plan.characters.length);
  if(castMissing) {
    const block=document.createElement('aside');
    block.className='stage-blocker visual-cast-blocker';
    block.setAttribute('role','alert');
    const title=document.createElement('strong');title.textContent=t('visual.castRequiredTitle');
    const copy=document.createElement('p');copy.textContent=t('visual.castRequiredCopy');
    const back=document.createElement('button');back.type='button';back.className='button primary';back.textContent=t('visual.castRequiredAction');
    back.onclick=()=>{flowStage='plan';renderWorkflow();};
    block.append(title,copy,back);content.append(block);
    $('visual-approve').disabled=true;$('visual-edit').disabled=true;$('visual-generate').disabled=true;
    $('visual-retry').hidden=true;$('visual-request').disabled=true;$('visual-feedback').disabled=true;$('visual-feedback-scope').disabled=true;
    $('visual-review-panel').hidden=true;
    return;
  }
  const fallback=plan?.summary ? t('visual.fromPlan') : t('visual.noPlan');
  const values=visualDraft || packageData || {};
  const editable=visualEditMode && !!packageData && !running;
  const tabs=$('visual-tabs'); tabs.replaceChildren();
  tabsForStage.forEach((tab,index)=>{
    const button=document.createElement('button'); button.type='button'; button.className='visual-tab'+(visualTab===tab.key?' active':'')+(visualConfirmed.has(tab.key)?' confirmed':'');
    button.setAttribute('role','tab'); button.setAttribute('aria-selected',String(visualTab===tab.key)); button.textContent=`${visualConfirmed.has(tab.key)?'✓ ':''}${index+1}. ${t(tab.label)}`;
    button.onclick=()=>{ if(visualEditMode) visualDraft=collectVisualPackage(); visualTab=tab.key; if(project?.id)localStorage.setItem(`ontoscience-visual-tab:${project.id}`,visualTab); renderWorkflow(); };
    tabs.append(button);
  });
  const currentIndex=tabsForStage.findIndex(tab=>tab.key===visualTab);
  $('visual-step-meta').textContent=t('visual.step',{current:currentIndex+1,total:tabsForStage.length,title:t(tabsForStage[currentIndex].label)});
  const tab=tabsForStage[currentIndex];
  const value=tab.key==='style' ? (values.style || fallback) : tab.key==='sound' ? (values.sound || workflow.intake?.music) : values[tab.key];
  content.append(renderVisualSection(t(tab.label), value, tab.key, editable, running));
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
  const characterWrap=$('visual-feedback-character-wrap'), characterSelect=$('visual-feedback-character');
  const characters=packageData?.characters||[];
  const previousCharacter=characterSelect.value;
  characterSelect.replaceChildren(...characters.map(character=>{const option=document.createElement('option');option.value=character.name;option.textContent=character.name;return option;}));
  if(characters.some(character=>character.name===previousCharacter))characterSelect.value=previousCharacter;
  characterWrap.hidden=$('visual-feedback-scope').value!=='characters'||!characters.length;
  characterSelect.hidden=characterWrap.hidden;characterSelect.disabled=running||busy||!packageData;
  $('visual-edit').textContent=t(visualEditMode?'visual.cancelEdit':'visual.editPackage');
  $('visual-save').hidden=!visualEditMode;
  $('visual-previous').hidden=currentIndex<=0;
  $('visual-next').hidden=currentIndex===tabsForStage.length-1;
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
  if(animaticEngineProject!==project?.id){animaticEngineProject=project?.id;animaticEngineChoice='';animaticReplaceAll=false;}
  const sound=artifactStatus('soundPackage'), animatic=artifactStatus('animatic');
  const state=$('animatic-state'), blockers=$('animatic-blockers'), content=$('animatic-content'), batch=$('animatic-batch'); content.replaceChildren(); batch.replaceChildren(); blockers.hidden=true;
  const readerPaced=['scroll','explore'].includes(workflow.intake?.tier);
  const preview=$('animatic-preview'), approve=$('animatic-approve');
  preview.hidden=readerPaced;
  approve.textContent=readerPaced
    ? (workflow.intake?.language==='zh'?'确认阅读稿，进入完整制作':'Approve reader draft · enter production')
    : t('animatic.approve');
  if(readerPaced) {
    state.textContent=animatic.status==='approved'
      ? (workflow.intake?.language==='zh'?'阅读稿已确认':'Reader draft approved')
      : (workflow.intake?.language==='zh'?'这是读者控制节奏的作品；检查卡片内容后即可进入制作':'Reader-paced work: review the cards, then continue to production');
    state.className='stage-state '+(animatic.status==='approved'?'ready':'');
    const chapters=workflow.plan?.chapters||[];
    if(!chapters.length){const empty=document.createElement('div');empty.className='flow-empty';empty.textContent=t('animatic.noScenes');content.append(empty);}
    chapters.forEach((chapter,index)=>{
      const card=document.createElement('article');card.className='animatic-row reader-card';
      const number=document.createElement('span');number.className='animatic-number';number.textContent=String(index+1).padStart(2,'0');
      const copy=document.createElement('div');const title=document.createElement('h3');title.textContent=chapter.title;
      const visual=document.createElement('p');visual.textContent=chapter.visual;copy.append(title,visual);card.append(number,copy);content.append(card);
    });
    approve.disabled=running||busy||!chapters.length;
    return;
  }
  preview.hidden=false;
  const pictureTier=workflow.intake?.tier==='picture';
  if(pictureTier) {
    const storyboard=workflow.approvedStoryboard||{};
    if(!storyboardDraft || storyboardDraft.fingerprint!==storyboard.fingerprint) storyboardDraft=structuredClone(storyboard);
    const tabs=document.createElement('nav');tabs.className='animatic-subtabs';tabs.setAttribute('aria-label',t('animatic.sections'));
    [['storyboard','animatic.storyboardTab'],['sceneSound','animatic.sceneSoundTab'],['narration','animatic.narrationTab']].forEach(([key,label])=>{
      const button=document.createElement('button');button.type='button';button.className=animaticPanel===key?'active':'';button.textContent=t(label);button.setAttribute('aria-current',animaticPanel===key?'page':'false');
      button.onclick=()=>{animaticPanel=key;renderAnimaticStage(running);};tabs.append(button);
    });content.append(tabs);
    if(animaticPanel==='storyboard') {
      const panel=document.createElement('section');panel.className='animatic-panel';
      const intro=document.createElement('p');intro.className='help';intro.textContent=t('animatic.storyboardHelp');panel.append(intro);
        const approved=storyboard.status==='approved'&&storyboard.fingerprint;
      const stateLine=document.createElement('p');stateLine.className='stage-state '+(approved?'ready':'');stateLine.textContent=approved?t('animatic.storyboardApproved'):storyboard.scenes?.length?t('animatic.storyboardDraft'):t('animatic.storyboardMissing');panel.append(stateLine);
      if(!storyboard.scenes?.length) {
        const generate=document.createElement('button');generate.type='button';generate.className='primary';generate.textContent=t('animatic.generateStoryboard');generate.disabled=running||busy||!workflow.planApproved;
        generate.onclick=()=>flowWork(async()=>{await startJob('storyboard','','animatic');});panel.append(generate);
      } else {
        storyboardDraft.scenes.forEach((scene,sceneIndex)=>{
          const card=document.createElement('article');card.className='storyboard-scene';
          const heading=document.createElement('h3');heading.textContent=`${String(scene.chapter).padStart(2,'0')} · ${scene.title||scene.sceneId}`;card.append(heading);
          // Scene lines are the canonical screenplay consumed by the native
          // TTS/join pipeline. Keep them visible and editable beside the shot
          // fields so changing a shot's dialogue cannot leave stale audio text.
          const linesWrap=document.createElement('div');linesWrap.className='storyboard-lines';
          const linesLabel=document.createElement('p');linesLabel.className='storyboard-lines-label';linesLabel.textContent=t('animatic.sceneLines');linesWrap.append(linesLabel);
          (scene.lines||[]).forEach((line,lineIndex)=>{
            const row=document.createElement('label');row.className='storyboard-line';
            const speaker=document.createElement('span');speaker.textContent=line.speakerId||t('animatic.narrator');
            const input=document.createElement('textarea');input.rows=1;input.value=line.text||'';input.disabled=running||busy||(approved&&!storyboardEditMode);
            input.oninput=()=>{line.text=input.value;const shot=scene.shots?.[lineIndex];if(shot)shot.speakerText=input.value;};
            row.append(speaker,input);linesWrap.append(row);
          });
          card.append(linesWrap);
          (scene.shots||[]).forEach((shot,shotIndex)=>{
            const shotCard=document.createElement('section');shotCard.className='storyboard-shot';shotCard.dataset.sceneId=scene.sceneId;shotCard.dataset.shotId=shot.shotId||`${scene.sceneId}-${shotIndex+1}`;
            const shotTitle=document.createElement('h4');shotTitle.textContent=`${shot.shotId||`${scene.sceneId}-${shotIndex+1}`} · ${shot.start??0}s–${shot.end??0}s`;shotCard.append(shotTitle);
            const fields=[['visual','animatic.shotVisual'],['speakerText','animatic.shotDialogue'],['cast','animatic.shotCast'],['set','animatic.shotSet'],['props','animatic.shotProps'],['framing','animatic.shotFraming'],['motion','animatic.shotMotion'],['transition','animatic.shotTransition'],['motivation','animatic.shotMotivation']];
            fields.forEach(([key,label])=>{const wrap=document.createElement('label');wrap.className='storyboard-field';wrap.textContent=t(label);const input=document.createElement('textarea');input.rows=key==='visual'||key==='motivation'?2:1;input.value=Array.isArray(shot[key])?shot[key].join(', '):(shot[key]??'');input.disabled=running||busy||(approved&&!storyboardEditMode);input.oninput=()=>{shot[key]=['cast','props'].includes(key)?input.value.split(',').map(value=>value.trim()).filter(Boolean):input.value;if(key==='speakerText'&&scene.lines?.[shotIndex])scene.lines[shotIndex].text=input.value;};wrap.append(input);shotCard.append(wrap);});
            [['start','animatic.shotStart'],['end','animatic.shotEnd']].forEach(([key,label])=>{const wrap=document.createElement('label');wrap.className='storyboard-time';wrap.textContent=t(label);const input=document.createElement('input');input.type='number';input.min='0';input.step='0.1';input.value=shot[key]??0;input.disabled=running||busy||(approved&&!storyboardEditMode);input.oninput=()=>shot[key]=Number(input.value);wrap.append(input);shotCard.append(wrap);});
            card.append(shotCard);
          });panel.append(card);
        });
        const actions=document.createElement('div');actions.className='animatic-controls';
        if(approved){const revise=document.createElement('button');revise.type='button';revise.className='quiet';revise.textContent=t(storyboardEditMode?'animatic.cancelStoryboardEdit':'animatic.editStoryboard');revise.disabled=running||busy;revise.onclick=()=>{storyboardEditMode=!storyboardEditMode;storyboardDraft=structuredClone(storyboard);renderAnimaticStage(running);};actions.append(revise);}
        const save=document.createElement('button');save.type='button';save.className='quiet';save.textContent=t('animatic.saveStoryboard');save.disabled=running||busy||approved;
        save.onclick=()=>flowWork(async()=>{workflow=await flowAction('save-storyboard',{storyboard:{scenes:storyboardDraft.scenes}});storyboardDraft=structuredClone(workflow.approvedStoryboard||{});notify(t('animatic.storyboardSaved'));});
        save.disabled=running||busy||(approved&&!storyboardEditMode);
        const approveButton=document.createElement('button');approveButton.type='button';approveButton.className='primary';approveButton.textContent=t('animatic.approveStoryboard');approveButton.disabled=running||busy||approved||!storyboard.scenes?.length;
        approveButton.onclick=()=>flowWork(async()=>{if(JSON.stringify(storyboardDraft.scenes)!==JSON.stringify(storyboard.scenes))await flowAction('save-storyboard',{storyboard:{scenes:storyboardDraft.scenes}});workflow=await flowAction('approve-storyboard');notify(t('animatic.storyboardApproved'));});
        const regenerate=document.createElement('button');regenerate.type='button';regenerate.className='quiet';regenerate.textContent=t('animatic.regenerateStoryboard');regenerate.disabled=running||busy;
        regenerate.onclick=()=>flowWork(async()=>{await startJob('storyboard','','animatic');});actions.append(save,approveButton,regenerate);panel.append(actions);
      }
      content.append(panel);return;
    } else if(animaticPanel==='sceneSound') {
      const panel=document.createElement('section');panel.className='animatic-panel';
      const approved=storyboard.status==='approved'&&storyboard.fingerprint;
      const intro=document.createElement('p');intro.className='help';intro.textContent=t('animatic.sceneSoundHelp');panel.append(intro);
      const engine=document.createElement('select');engine.className='animatic-engine';engine.setAttribute('aria-label',t('animatic.engineLabel'));
      [['edge',t('animatic.edge')],['kokoro',t('animatic.kokoro')]].forEach(([value,label])=>{const option=document.createElement('option');option.value=value;option.textContent=label;option.disabled=value==='kokoro'&&(workflow.intake?.language||'en')!=='en';engine.append(option);});engine.value=animaticEngineChoice||'edge';engine.onchange=()=>{animaticEngineChoice=engine.value;};
      const scenes=storyboard.scenes||[];const statuses=sceneAudioProgress?.scenes||workflow.sceneSoundProgress?.scenes||[];
      const progress=document.createElement('p');progress.className='stage-state';progress.setAttribute('role','status');progress.textContent=t('animatic.sceneSoundProgress',{completed:sceneAudioProgress?.completed||0,total:sceneAudioProgress?.total||scenes.length});panel.append(progress);
      scenes.forEach(scene=>{const row=document.createElement('article');row.className='scene-sound-row';row.dataset.sceneId=scene.sceneId;const copy=document.createElement('div');const title=document.createElement('h3');title.textContent=`${String(scene.chapter).padStart(2,'0')} · ${scene.title||scene.sceneId}`;const status=statuses.find(item=>item.sceneId===scene.sceneId&&item.chapter===scene.chapter);const detail=document.createElement('p');detail.textContent=status?.status==='complete'?t('animatic.sceneAudioReady'):status?.status==='running'?t('animatic.sceneAudioRunning',{stage:status.stage||'',completed:status.completedLines||0,total:status.totalLines||0}):status?.status==='failed'?t('animatic.sceneAudioFailed',{error:status.error||''}):t('animatic.sceneAudioPending');copy.append(title,detail);const generate=document.createElement('button');generate.type='button';generate.className='quiet';generate.textContent=t(status?.status==='complete'?'animatic.regenerateSceneAudio':'animatic.generateSceneAudio');generate.disabled=running||busy||!approved||status?.status==='running';generate.onclick=()=>flowWork(async()=>{const result=await api('/api/workflow-scene-audio',{projectId:project.id,chapter:scene.chapter,sceneId:scene.sceneId,engine:engine.value});sceneAudioProgress=result.progress||null;if(result.workflow)workflow=result.workflow;renderWorkflow();});row.append(copy,generate);panel.append(row);});
      if(approved&&(!sceneAudioProgress||sceneAudioProgress.status==='running'||sceneAudioProgress.running)){clearTimeout(sceneSoundPollTimer);sceneSoundPollTimer=setTimeout(async()=>{try{sceneAudioProgress=await api(`/api/workflow-scene-audio/${project.id}`);renderAnimaticStage(running);}catch{}},2500);}
      content.append(panel);return;
    } else {
      // Chapter narration remains a reference/preview lane. Production audio is
      // generated against approved scene lines in the scene-sound panel.
    }
  }
  const narrationRequired=!['scroll','explore'].includes(workflow.intake?.tier);
  const chapterAudioReady=(workflow.plan?.chapters||[]).every((chapter,index)=>
    !chapter.narration?.trim() || workflow.chapterAudioStatus?.[index]?.audio);
  const manifestStatus=workflow.sceneSoundManifestStatus||sound.manifestStatus||'missing';
  const referenceOnly=pictureTier
    ?sound.status!=='aligned'||sound.status==='scene-audio-required'||manifestStatus!=='aligned'
    :narrationRequired&&!chapterAudioReady;
  if(running && workflow.job?.kind==='animatic'){state.textContent=t('animatic.running');state.className='stage-state loading';}
  else if(running){state.textContent=t('animatic.otherJob');state.className='stage-state';}
  else if(animatic.status==='approved'){state.textContent=t('animatic.approved');state.className='stage-state ready';}
  else if((!narrationRequired||!referenceOnly)){state.textContent=t('animatic.ready');state.className='stage-state ready';}
  else {state.textContent=t('animatic.waiting');state.className='stage-state';blockers.hidden=false;blockers.textContent=t('animatic.blockedAlignment');}
  if(pictureTier && animaticPanel==='narration') {
    const soundSummary=document.createElement('section');soundSummary.className='stage-callout';soundSummary.setAttribute('aria-live','polite');
    const soundTitle=document.createElement('h3');soundTitle.textContent=t('animatic.sceneSoundTitle');
    const soundCopy=document.createElement('p');soundCopy.textContent=referenceOnly
      ?t('animatic.sceneSoundMissing',{status:t(`animatic.manifest.${manifestStatus}`)})
      :t('animatic.sceneSoundReady',{count:sound.alignedScenes||workflow.sceneSoundManifest?.scenes?.length||0});
    soundSummary.append(soundTitle,soundCopy);content.append(soundSummary);
  }
  const chapters=workflow.plan?.chapters||[];
  if(!chapters.length){const empty=document.createElement('div');empty.className='flow-empty';empty.textContent=t('animatic.noScenes');content.append(empty);}
  const language=workflow.intake?.language||'en';
  if(language!=='en'&&animaticEngineChoice==='kokoro')animaticEngineChoice='';
  const engine=document.createElement('select');engine.className='animatic-engine';engine.setAttribute('aria-label',t('animatic.engineLabel'));
  const placeholder=document.createElement('option');placeholder.value='';placeholder.textContent=t('animatic.chooseEngine');engine.append(placeholder);
  [['edge',t('animatic.edge')],['kokoro',t('animatic.kokoro')]].forEach(([value,label])=>{const option=document.createElement('option');option.value=value;option.textContent=label;engine.append(option);});
  if(language!=='en')engine.querySelector('option[value="kokoro"]').disabled=true;
  engine.value=animaticEngineChoice;
  engine.onchange=()=>{animaticEngineChoice=engine.value;renderAnimaticStage(running);};
  const scopeLabel=document.createElement('label');scopeLabel.className='animatic-batch-scope';
  const replaceAll=document.createElement('input');replaceAll.type='checkbox';replaceAll.checked=animaticReplaceAll;
  replaceAll.onchange=()=>{animaticReplaceAll=replaceAll.checked;renderAnimaticStage(running);};
  const scopeCopy=document.createElement('span');scopeCopy.textContent=t('animatic.applyWholeBook');scopeLabel.append(replaceAll,scopeCopy);
  const generateAll=document.createElement('button');generateAll.type='button';generateAll.className='primary';generateAll.textContent=t('animatic.generateAll');
  const pendingCount=chapters.reduce((count,chapter,index)=>count+(chapter.narration?.trim()&&!workflow.chapterAudioStatus?.[index]?.audio?1:0),0);
  const allNarratedCount=chapters.filter(chapter=>chapter.narration?.trim()).length;
  const batchCount=animaticReplaceAll?allNarratedCount:pendingCount;
  generateAll.textContent=t(animaticReplaceAll?'animatic.regenerateAll':'animatic.generateAll',{count:batchCount});
  generateAll.disabled=running||busy||!engine.value||batchCount===0;
  const batchStatus=document.createElement('span');batchStatus.id='animatic-batch-status';batchStatus.className='animatic-batch-status';batchStatus.setAttribute('role','status');
  generateAll.onclick=()=>flowWork(async()=>{
    $('animatic-batch-status').textContent=t('animatic.batchStarting',{count:batchCount});
    workflow=await api('/api/workflow-audio-batch',{projectId:project.id,engine:animaticEngineChoice,replaceCompleted:animaticReplaceAll});
    notify(t('animatic.batchDone',{count:batchCount}));
  });
  batch.append(engine,scopeLabel,generateAll,batchStatus);
  chapters.forEach((chapter,index)=>{
    const row=document.createElement('article');row.className='animatic-row';
    const number=document.createElement('span');number.className='animatic-number';number.textContent=String(index+1).padStart(2,'0');
    const copy=document.createElement('div');const title=document.createElement('h3');title.textContent=chapter.title;const narration=document.createElement('p');narration.textContent=chapter.narration;copy.append(title,narration);
    const chapterStatus=workflow.chapterAudioStatus?.[index]||{};
    const chapterReferenceOnly=referenceOnly;
    const controls=document.createElement('div');controls.className='animatic-controls';
    const generate=document.createElement('button');generate.type='button';generate.className='quiet';generate.textContent=t('animatic.generate');generate.disabled=running||busy||!chapter.narration?.trim();
    generate.disabled=generate.disabled||!animaticEngineChoice;
    generate.onclick=()=>flowWork(async()=>{workflow=await api('/api/workflow-audio',{projectId:project.id,chapterIndex:index,engine:animaticEngineChoice});notify(t('animatic.generated',{chapter:index+1}));});
    const upload=document.createElement('button');upload.type='button';upload.className='quiet';upload.textContent=t('animatic.upload');upload.disabled=running||busy||!chapter.narration?.trim();
    const input=document.createElement('input');input.type='file';input.accept='.mp3,.wav,.m4a,audio/mpeg,audio/wav,audio/mp4';input.hidden=true;input.setAttribute('aria-label',t('animatic.uploadLabel',{chapter:index+1}));
    upload.onclick=()=>input.click();
    input.onchange=event=>{const file=event.target.files?.[0];if(!file)return;flowWork(async()=>{workflow=await api('/api/workflow-audio',{projectId:project.id,chapterIndex:index,name:file.name,data:await fileData(file)});notify(t('animatic.uploaded',{chapter:index+1}));}).finally(()=>{input.value='';});};
    controls.append(generate,upload,input);
    const badges=document.createElement('div');badges.className='animatic-badges';
    ['audio','captions','timing'].forEach(key=>{const badge=document.createElement('span');badge.className='status-badge '+(chapterStatus[key]?'ready':'pending');badge.textContent=t(chapterReferenceOnly?'animatic.reference.'+key:'animatic.'+key)+(chapterStatus[key]?' · '+t(chapterReferenceOnly?'animatic.referenceReady':'animatic.complete'):' · '+t('animatic.notStarted'));badges.append(badge);});
    const statusLine=document.createElement('div');statusLine.className='animatic-row-status';statusLine.append(badges);
    if(chapterStatus.audio){const player=document.createElement('audio');player.controls=true;player.preload='none';player.src=`/api/workflow-audio/${project.id}/${String(index+1).padStart(2,'0')}.mp3?v=${encodeURIComponent(chapterStatus.wordCount||0)}`;player.setAttribute('aria-label',t('animatic.listen',{chapter:index+1}));statusLine.append(player);}
    row.append(number,copy,controls,statusLine);content.append(row);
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
  const tier=workflow.intake?.tier;
  const formats=[['static',t('delivery.static')],['mp4','MP4'],['srt','SRT'],['scorm','SCORM 2004'],['item-bank',t('delivery.items')]];
  const allowed=tier==='lesson'?new Set(['static','mp4','srt','scorm','item-bank']):['scroll','explore'].includes(tier)?new Set(['static']):new Set(['static','mp4','srt']);
  for(const input of document.querySelectorAll('input[name="delivery-format"]')) {
    const label=input.closest('label');
    const available=allowed.has(input.value);
    if(label)label.hidden=!available;
    input.disabled=!available;
    if(!available)input.checked=false;
  }
  const visibleFormats=formats.filter(([key])=>allowed.has(key));
  const selected=delivery.formats||{};
  visibleFormats.forEach(([key,label])=>{const status=selected[key]||'not-generated';content.append(stageCard(label,status==='ready'?t('delivery.formatReady'):review.status==='approved'?t('delivery.formatAvailable'):t('delivery.formatBlocked')));});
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
  const activityElement=$('context-activity'), errorElement=$('context-error');
  const age=value=>{const seconds=Math.max(0,Math.floor(value||0));return seconds<60?`${seconds}s`:`${Math.floor(seconds/60)}m ${seconds%60}s`;};
  const usageLabel=summary=>{
    const status=summary?.status||'unknown';
    if(status==='available'||status==='partial') {
      const values=summary.usage||{}, number=value=>new Intl.NumberFormat().format(value||0);
      const totals=t('production.usageAvailable',{input:number(values.input_tokens),cached:number(values.cached_input_tokens),
        output:number(values.output_tokens),reasoning:number(values.reasoning_output_tokens),turns:number(values.turns||0)});
      const cacheWrite=values.cache_write_input_tokens?` · ${t('production.usageCacheWrite',{count:number(values.cache_write_input_tokens)})}`:'';
      return `${totals}${cacheWrite}${status==='partial'?' · '+t('production.usagePartial'):''}`;
    }
    return t(`production.usage${({pending:'Pending',unavailable:'Unavailable',not_called:'NotCalled',not_measured:'NotMeasured',not_started:'NotStarted'})[status]||'Unknown'}`);
  };
  const activity=jobActivity||{};
  const elapsed=activity.elapsedSeconds??(job.started?Math.max(0,Math.floor(Date.now()/1000-job.started)):0);
  const taskPhase={plan:'plan',cast:'cast',visual:'visual',produce:'production',revise:'production',continue:'production',verify:'verify'}[job.kind]||'working';
  const idle=activity.idleSeconds;
  const stale=running&&(idle==null||idle>=60);
  activityElement.dataset.state=job.status||'idle';
  activityElement.dataset.stale=String(stale);
  if(running) {
    let detail=t('context.elapsed',{time:age(elapsed)});
    if(idle==null) detail+=` · ${t('context.waitingActivity')}`;
    else if(idle>=300) detail+=` · ${t('context.stalled',{time:age(idle)})}`;
    else detail+=` · ${t('context.lastActivity',{time:age(idle)})}`;
    activityElement.textContent=`${t('context.phase.'+taskPhase)} · ${detail}`;
  } else if(job.status==='succeeded') {
    activityElement.textContent=t('context.completed',{time:age(elapsed)});
  } else if(job.status==='failed') {
    activityElement.textContent=t('context.failed',{time:age(elapsed)});
  } else if(job.status==='interrupted'||job.status==='cancelled') {
    activityElement.textContent=t('context.stopped',{status:t(jobLabels[job.status])});
  } else activityElement.textContent=t('context.noActiveJob');
  errorElement.hidden=!(job.status==='failed'&&job.error);
  errorElement.textContent=job.error||'';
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
  renderCast(running);
  $('approve-plan').disabled=!workflow.plan||running||busy||workflowDirty;
  const castDesigns=artifactStatus('visualPackage').package?.characters||[], castPackageReady=castDesignPackageReady();
  const castAllConfirmed=castPackageReady&&castDesigns.every(item=>item.designStatus==='approved'&&item.selectedConcept);
  $('cast-confirm').textContent=workflow.intake?.tier==='picture'?t(!castPackageReady?(workflow.job?.kind==='cast-designs'&&['failed','interrupted','cancelled'].includes(workflow.job?.status)?'cast.retryDesignSetup':'cast.prepareDesigns'):castAllConfirmed?'cast.continueToVisual':'cast.confirmEachDesign'):t('cast.confirm');
  $('cast-confirm').disabled=!planDraft||running||busy||workflowDirty||planDirty||(workflow.intake?.tier==='picture'&&castPackageReady&&!castAllConfirmed)|| (workflow.intake?.tier==='picture'&&!workflow.planApproved);
  $('retry-plan').disabled=running||busy||!Object.keys(workflow.intake).length;
  $('edit-direction').disabled=running||busy;
  $('production-status').textContent=t(running?(job.kind==='plan'?'job.planWorking':'job.produceWorking'):job.status==='succeeded'?(job.kind==='plan'?'job.planDone':'job.produceDone'):(jobLabels[job.status]||'job.awaitStart'));
  $('production-heading').textContent=t(job.kind==='plan'?'job.planHeading':job.kind==='continue'?'job.continue':job.kind==='revise'?'job.revise':job.kind==='verify'?'job.verify':'production.title');
  const stepList=document.querySelector('.production-steps');
  const pipeline=jobActivity?.pipeline;
  stepList.hidden=!pipeline;
  stepList.replaceChildren();
  if(pipeline) for(const step of pipeline.steps||[]) {
    const item=document.createElement('li');
    const label=t(`production.phase.${step.phase||step.label}`);
    const resumed=step.resumeMode==='session'?'production.sessionResume':step.resumeMode==='files'?'production.fileResume':'';
    const heading=document.createElement('span');
    heading.textContent=(step.chapter?t('production.chapter',{number:step.chapter})+' · ':'')+label+' · '+t(`production.state.${step.status}`)+(step.reusedFrom?' · '+t('production.reused'):resumed?' · '+t(resumed):'');
    const tokens=document.createElement('small');
    tokens.className='production-step-usage';
    tokens.textContent=usageLabel(step.tokenUsage);
    item.append(heading,tokens);
    item.dataset.state=step.status==='succeeded'?'done':step.status==='running'?'active':'failed';
    if(step.status==='running') item.setAttribute('aria-current','step');
    stepList.append(item);
  }
  const usageBox=$('production-usage'), usageSummary=jobActivity?.tokenUsage;
  usageBox.hidden=!job.id||!usageSummary;
  if(!usageBox.hidden) usageBox.textContent=`${t('production.usageTitle')} · ${usageLabel(usageSummary)}`;
  const workflowBreakdown=$('usage-breakdown'), workflowUsageList=$('workflow-usage-steps');
  const workflowStages=['plan','cast','cast-designs','visual','storyboard','produce','revise','continue','audio','verify'];
  workflowUsageList.replaceChildren();
  workflowBreakdown.hidden=!job.id;
  for(const stage of workflowStages) {
    const summary=jobActivity?.workflowUsage?.[stage]||{status:stage==='audio'?'not_started':'not_called',usage:{},runs:0};
    const item=document.createElement('li'), name=document.createElement('span'), value=document.createElement('span');
    name.textContent=t(`production.usageStage.${stage}`);
    value.textContent=`${usageLabel(summary)}${summary.detail?' · '+summary.detail:''}${summary.runs>1?' · '+t('production.usageRuns',{count:summary.runs}):''}`;
    item.append(name,value);
    item.dataset.usageStatus=summary.status;
    workflowUsageList.append(item);
    if(['produce','revise','continue'].includes(stage)&&summary.steps?.length) for(const step of summary.steps) {
      const detail=document.createElement('li'), detailName=document.createElement('span'), detailValue=document.createElement('span');
      const stepLabel=t(`production.phase.${step.phase||'working'}`);
      detailName.textContent=(step.chapter?t('production.chapter',{number:step.chapter})+' · ':'')+stepLabel;
      detailValue.textContent=usageLabel(step.tokenUsage);
      detail.append(detailName,detailValue);
      detail.dataset.usageStatus=step.tokenUsage?.status||'not_called';
      detail.className='usage-breakdown-step';
      workflowUsageList.append(detail);
    }
  }
  const activityBox=$('production-activity');
  const tracksProduction=['produce','revise','continue'].includes(job.kind);
  const completed=job.status==='succeeded', failed=job.status==='failed';
  activityBox.hidden=!(tracksProduction&&(running||completed||failed));
  if(tracksProduction&&(running||completed||failed)) {
    const activity=jobActivity||{};
    const idle=activity.idleSeconds;
    const stale=running&&(idle==null||idle>=60);
    const phase=activity.phase||'working';
    const elapsed=age(activity.elapsedSeconds);
    const detail=completed?t('production.completedIn',{time:elapsed}):failed?t('production.failedAfter',{time:elapsed}):idle==null?t('production.waitingLog'):idle>=300?t('production.stalled',{time:age(idle)}):idle>=60?t('production.noActivity',{time:age(idle)}):t('production.lastActivity',{time:age(idle)});
    const count=pipeline?t('production.chapterCount',{done:pipeline.completedChapters?.length||0,total:pipeline.totalChapters||0})+' · ':'';
    activityBox.textContent=count+(completed||failed?detail:`${t(`production.phase.${phase}`)} · ${t('production.elapsed',{time:elapsed})}. ${detail}`);
    activityBox.dataset.stale=String(stale);
  } else activityBox.removeAttribute('data-stale');
  $('job-error').hidden=!job.error;$('job-error').textContent=job.error||'';
  $('cancel-job').hidden=!running;$('cancel-job').disabled=busy;
  $('retry-job').hidden=!['failed','interrupted','cancelled'].includes(job.status);$('retry-job').disabled=busy;
  $('verify-existing').hidden=!['failed','interrupted','cancelled'].includes(job.status)||job.kind==='plan'||!!pipeline;$('verify-existing').disabled=busy||workflow.artifactStale;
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
  $('approve-artifact').disabled=running||busy||job.status!=='succeeded'||!workflow.planApproved||workflowDirty||planDirty||workflow.artifactStale||!verified||workflow.artifact?.directorReport?.passed===false;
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
  busy=true;
  try {
    // Rendering is part of the guarded operation.  A render exception must
    // never strand the whole workflow in the disabled/busy state.
    renderWorkflow();
    await fn();
  } catch(error) {
    notify(error.message || t('network.failed'),true);
  } finally {
    busy=false;
    try { renderWorkflow(); }
    catch(error) { notify(error.message || t('network.failed'),true); }
  }
}
async function startJob(kind,feedback='',returnStage=null) {
  const feedbackImages=kind==='revise'?await Promise.all(revisionImages.map(async image=>({name:image.name,data:await fileData(image.file)}))):[];
  workflow=await api('/api/job',{projectId:project.id,kind,feedback,feedbackImages,returnStage});
  if(kind==='revise'){revisionImages.forEach(image=>URL.revokeObjectURL(image.url));revisionImages=[];$('review-feedback').value='';}
  flowStage=returnStage|| (kind==='visual'?'visual':kind==='cast'||kind==='cast-designs'?'cast':kind==='plan'?'plan':'production');renderWorkflow();schedulePoll();
}
async function prepareStoryCharacterDesigns({automatic=false}={}) {
  if(!project||!workflow||workflow.intake?.tier!=='picture'||!workflow.planApproved||!workflow.plan?.characters?.length||castDesignPackageReady())return false;
  const job=workflow.job||{};
  if(job.status==='running'||(job.kind==='cast-designs'&&['failed','interrupted','cancelled'].includes(job.status)))return false;
  if(automatic&&!['concepts_pending','character_concepts'].includes(workflow.visualGeneration?.mode)&&workflow.visualGeneration?.status!=='queued')return false;
  await startJob('cast-designs','', 'cast');
  return true;
}
function maybePrepareStoryCharacterDesigns() {
  if(!project||!workflow||window.__castDesignAutoStartProject===project.id)return;
  const projectId=project.id;
  window.__castDesignAutoStartProject=projectId;
  prepareStoryCharacterDesigns({automatic:true}).catch(error=>notify(error.message,true));
}
function schedulePoll() {
  clearTimeout(pollTimer);
  if(!workflow?.job?.id)return;
  const id=project.id;
  const poll=async()=>{
    try {
      const [next,log]=await Promise.all([api('/api/workflow/'+id),api('/api/job-log/'+id)]);
      if(project?.id!==id)return;
      workflow=next;jobActivity=log.activity||null;$('job-log').textContent=log.log||t('job.preparing');
      if(workflow.job.status==='succeeded') {
        flowStage=workflow.job.returnStage|| (workflow.job.kind==='plan'?'plan':workflow.job.kind==='cast'||workflow.job.kind==='cast-designs'?'cast':workflow.job.kind==='visual'?'visual':'review');
        const message=workflow.job.kind==='plan'?'job.planGenerated':workflow.job.kind==='cast'?'cast.generated':workflow.job.kind==='cast-designs'?'cast.designPackageReady':workflow.job.kind==='visual'?(workflow.job.returnStage==='cast'?'cast.designPackageReady':'visual.generated'):workflow.job.kind==='storyboard'?'animatic.storyboardGenerated':'job.pilotGenerated';
        notify(t(message));
      }
      renderWorkflow();if(workflow.job.status==='running')schedulePoll();
    } catch(error) {
      if(project?.id!==id)return;
      $('context-status').textContent=t('job.reconnecting');
      pollTimer=setTimeout(poll,5000);
    }
  };
  if(workflow.job.status==='running')pollTimer=setTimeout(poll,2200);
  else poll();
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
  $('add-chapter').onclick=()=>{planDraft.chapters.push({title:t('plan.newChapter'),narration:'',visual:''});renderedPlan=null;$('cast-content').dataset.version='';updatePlanDraft();};
  $('plan-feedback').oninput=()=>{$('retry-plan').textContent=t($('plan-feedback').value.trim()?'plan.revise':'action.regenerate');};
  $('retry-plan').onclick=()=>flowWork(async()=>{if(workflowDirty)await saveIntake();await savePlan();await startJob('plan',$('plan-feedback').value.trim());});
  $('approve-plan').onclick=()=>flowWork(async()=>{await savePlan();await flowAction('approve-plan');showStage('cast');if(workflow.intake?.tier==='picture')await prepareStoryCharacterDesigns();});
  $('cast-back').onclick=()=>showStage('plan');
  $('cast-confirm').onclick=()=>flowWork(async()=>{await savePlan();if(!workflow.planApproved)await flowAction('approve-plan');if(workflow.intake?.tier==='picture'&&!castDesignPackageReady()){await prepareStoryCharacterDesigns();return;}const designs=artifactStatus('visualPackage').package?.characters||[];if(workflow.intake?.tier==='picture'&&designs.some(item=>item.designStatus!=='approved'||!item.selectedConcept)){notify(t('cast.confirmAllBeforeVisual'),true);return;}showStage('visual');if(!artifactStatus('visualPackage').package)await startJob('visual');});
  $('cast-content').addEventListener('click',event=>{if(event.target.closest('[data-retry-cast-designs]'))flowWork(async()=>{await startJob('cast-designs','','cast');});});
  $('cast-content').addEventListener('change',event=>{
    const card=event.target.closest('.cast-character-card');if(!card)return;const name=card.dataset.characterName;
    if(event.target.matches('[data-cast-concept]'))flowWork(async()=>{workflow=await flowAction('select-character-design',{characterName:name,conceptId:event.target.value});notify(t('visual.characterSelectedNotice',{name}));});
    if(event.target.matches('[data-cast-puppet]'))flowWork(async()=>{const visualPackage=structuredClone(artifactStatus('visualPackage').package||{}),target=visualPackage.characters?.find(item=>item.name===name);if(!target)throw new Error(t('visual.characterMissing'));target.puppetType=event.target.value;target.designStatus='pending';workflow=await flowAction('visual-edit',{visualPackage});});
  });
  $('cast-content').addEventListener('click',event=>{
    const card=event.target.closest('.cast-character-card');if(!card)return;const name=card.dataset.characterName;
    if(event.target.closest('[data-cast-confirm-character]'))flowWork(async()=>{workflow=await flowAction('confirm-character-design',{characterName:name});notify(t('cast.designConfirmedNotice',{name}));});
    if(event.target.closest('[data-cast-generate]')){const feedback=card.querySelector('[data-cast-feedback]')?.value.trim()||'';castGeneratingCharacter=name;flowWork(async()=>{workflow=await api('/api/character-concepts',{projectId:project.id,characterName:name,feedback});notify(t(feedback?'cast.designRegenerated':'visual.characterGenerated',{name}));}).finally(()=>{castGeneratingCharacter='';renderWorkflow();});}
  });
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
  $('visual-previous').onclick=()=>{if(visualEditMode)visualDraft=collectVisualPackage();const tabs=tabsForVisualStage(),index=tabs.findIndex(tab=>tab.key===visualTab);if(index>0){visualTab=tabs[index-1].key;if(project?.id)localStorage.setItem(`ontoscience-visual-tab:${project.id}`,visualTab);renderWorkflow();}};
  $('visual-next').onclick=()=>{const tabs=tabsForVisualStage();if(visualEditMode){const visualPackage=collectVisualPackage();visualDraft=visualPackage;flowWork(async()=>{await flowAction('visual-edit',{visualPackage});visualEditMode=false;visualDraft=null;visualConfirmed.add(visualTab);const index=tabs.findIndex(tab=>tab.key===visualTab);visualTab=tabs[Math.min(index+1,tabs.length-1)].key;if(project?.id)localStorage.setItem(`ontoscience-visual-tab:${project.id}`,visualTab);notify(t('visual.saved'));});}else{visualConfirmed.add(visualTab);const index=tabs.findIndex(tab=>tab.key===visualTab);if(index<tabs.length-1){visualTab=tabs[index+1].key;if(project?.id)localStorage.setItem(`ontoscience-visual-tab:${project.id}`,visualTab);renderWorkflow();}}};
  $('visual-feedback-scope').onchange=()=>renderWorkflow();
  $('visual-content').addEventListener('change',event=>{
    const radio=event.target.closest('[data-character-concept]');if(!radio?.checked)return;
    flowWork(async()=>{
      const visualPackage=collectVisualPackage();
      const target=visualPackage.characters?.find(character=>character.name===radio.dataset.characterConcept);
      if(!target)throw new Error(t('visual.characterMissing'));
      target.selectedConcept=radio.dataset.conceptId;
      workflow=await api('/api/workflow',{projectId:project.id,action:'visual-edit',visualPackage});
      visualDraft=visualEditMode?visualPackage:null;
      notify(t('visual.characterSelectedNotice',{name:target.name}));
    });
  });
  $('visual-content').addEventListener('click',event=>{
    const button=event.target.closest('[data-generate-character-concept]');if(!button)return;
    const characterName=button.dataset.generateCharacterConcept;
    flowWork(async()=>{
      if(visualEditMode){const visualPackage=collectVisualPackage();workflow=await api('/api/workflow',{projectId:project.id,action:'visual-edit',visualPackage});visualDraft=visualPackage;}
      workflow=await api('/api/character-concepts',{projectId:project.id,characterName});
      visualDraft=visualEditMode?structuredClone(artifactStatus('visualPackage').package):null;
      notify(t('visual.characterGenerated',{name:characterName}));
    });
  });
  $('visual-request').onclick=()=>flowWork(async()=>{const feedback=$('visual-feedback').value.trim();if(!feedback)throw new Error(t('visual.feedbackRequired'));const scope=$('visual-feedback-scope').value;const characterName=scope==='characters'?$('visual-feedback-character').value:'';await flowAction('visual-review',{feedback,scope,characterName});await startJob('visual',feedback);});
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
