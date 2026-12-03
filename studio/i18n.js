'use strict';

const I18N = {
  zh: {
    'brand.name': 'OntoScience', 'brand.studio': 'Studio', 'brand.product': 'OntoScience 制作流程',
    'action.selectProject': '选择项目', 'action.newProject': '新建项目', 'action.tour': '制作向导',
    'action.save': '保存', 'action.export': '导出静态书', 'state.ready': '就绪', 'state.saved': '已保存',
    'state.unsaved': '未保存更改', 'action.refine': '分镜精修', 'action.backToFlow': '返回制作流程',
    'stage.intake': '1 · 理解作品', 'stage.plan': '2 · 故事包', 'stage.visual': '3 · 视觉包', 'stage.animatic': '4 · 粗剪', 'stage.production': '5 · 完整制作', 'stage.review': '6 · 导演审查', 'stage.delivery': '7 · 交付',
    'intake.title': '这次想做什么作品？', 'label.sourceText': '原始内容或创作想法', 'source.add': '添加源文件',
    'source.help': 'PDF / 文字 / 图片 / 音频 · 单个 25 MB', 'label.direction': '制作方向', 'label.format': '作品形式',
    'label.audience': '面向谁', 'label.language': '语言', 'label.voiceSource': '旁白来源', 'label.voice': '旁白声音',
    'label.pacing': '时长与节奏', 'label.interaction': '互动与练习', 'label.cast': '角色与配音要求', 'label.music': '音乐与音效',
    'label.style': '风格与其他要求', 'details.cast': '角色与声音设计', 'action.saveMaterials': '保存材料', 'action.makePlan': '生成制作方案',
    'plan.title': '确认制作方案', 'plan.empty': '尚未生成方案', 'action.addChapter': '添加章节', 'label.planFeedback': '方案修改意见',
    'action.adjust': '调整材料与方向', 'action.savePlan': '保存方案', 'action.regenerate': '重新生成', 'action.approvePlan': '确认方案，制作样片',
    'production.title': '自动制作样片', 'production.stop': '停止任务', 'production.retry': '重试任务', 'production.review': '审阅样片',
    'review.title': '审阅与修改', 'review.empty': '样片完成后在这里审阅', 'label.reviewFeedback': '修改意见', 'review.attachImage': '附加参考图片', 'review.imageLimit': '最多 4 张，每张不超过 8 MB', 'review.removeImage': '移除图片 {name}',
    'action.revise': '按意见修改', 'action.verify': '重新验收已有文件', 'action.approve': '确认成品', 'action.continue': '按方案制作其余章节',
    'context.title': '制作状态', 'context.project': '当前项目', 'context.runner': '执行环境', 'context.job': '当前任务', 'context.approval': '审阅状态',
    'context.log': '执行记录', 'context.noLog': '暂无任务记录', 'context.checking': '正在检查…',
    'editor.chapter': '分镜', 'editor.addScene': '添加分镜', 'editor.library': '素材库', 'editor.localAssets': '素材存于本机项目目录',
    'editor.preview': '作品预览', 'editor.refresh': '刷新预览', 'editor.sequence': '播放顺序', 'editor.timeline': '时间线',
    'editor.settings': '分镜设置', 'editor.empty': '选择一个分镜开始编辑', 'label.sceneTitle': '分镜标题', 'label.visualText': '画面文字',
    'label.sceneAsset': '画面素材', 'image.empty': '尚未添加图片', 'action.uploadImage': '上传图片', 'action.remove': '移除',
    'label.motion': '画面动效', 'label.narration': '旁白文稿', 'label.audioSource': '音频来源', 'action.uploadAudio': '上传录音',
    'action.generateNarration': '生成旁白', 'audio.empty': '未生成音频', 'action.deleteScene': '删除分镜',
    'welcome.title': 'OntoScience 制作工作台', 'action.createProject': '创建项目', 'dialog.newProject': '新建项目',
    'label.workTitle': '作品名称', 'action.cancel': '取消', 'tour.skip': '跳过', 'tour.previous': '上一步', 'tour.next': '下一步',
    'placeholder.source': '粘贴故事、教材内容，或写下你想讲述的主题…', 'placeholder.audience': '例如：6–9 岁儿童',
    'placeholder.voice': '留空由 OntoScience 推荐，如 zh-CN-XiaoxiaoNeural', 'placeholder.pacing': '留空按内容安排',
    'placeholder.cast': '角色、性格、声音；留空由方案推荐', 'placeholder.music': '留空由方案推荐，可指定上传的音乐或录音',
    'placeholder.style': '例如：温柔的剪纸风格，保留故事结尾，用上传的录音作为旁白', 'placeholder.planFeedback': '写下需要调整的内容，OntoScience 会据此修改方案',
    'placeholder.reviewFeedback': '例如：第一幕节奏慢一点，把小船改成红色…', 'placeholder.sceneTitle': '给分镜命名',
    'placeholder.visual': '出现在画面中的文字', 'placeholder.narration': '输入这一幕的旁白', 'placeholder.newTitle': '例如：海边的故事',
    'locale.label': '界面语言', 'locale.zh': '中文', 'locale.en': 'English'
  },
  en: {
    'brand.name': 'OntoScience', 'brand.studio': 'Studio', 'brand.product': 'OntoScience production flow',
    'action.selectProject': 'Select project', 'action.newProject': 'New project', 'action.tour': 'Guided tour',
    'action.save': 'Save', 'action.export': 'Export static book', 'state.ready': 'Ready', 'state.saved': 'Saved',
    'state.unsaved': 'Unsaved changes', 'action.refine': 'Refine storyboard', 'action.backToFlow': 'Back to production flow',
    'stage.intake': '1 · Understand', 'stage.plan': '2 · Story package', 'stage.visual': '3 · Visual package', 'stage.animatic': '4 · Animatic', 'stage.production': '5 · Full production', 'stage.review': '6 · Director review', 'stage.delivery': '7 · Delivery',
    'intake.title': 'What would you like to make?', 'label.sourceText': 'Source material or idea', 'source.add': 'Add source file',
    'source.help': 'PDF / text / images / audio · 25 MB each', 'label.direction': 'Production direction', 'label.format': 'Format',
    'label.audience': 'Audience', 'label.language': 'Language', 'label.voiceSource': 'Narration source', 'label.voice': 'Voice',
    'label.pacing': 'Length and pacing', 'label.interaction': 'Interaction and practice', 'label.cast': 'Characters and voice direction', 'label.music': 'Music and sound effects',
    'label.style': 'Style and other requirements', 'details.cast': 'Characters and sound design', 'action.saveMaterials': 'Save materials', 'action.makePlan': 'Generate production plan',
    'plan.title': 'Confirm production plan', 'plan.empty': 'No plan generated yet', 'action.addChapter': 'Add chapter', 'label.planFeedback': 'Plan feedback',
    'action.adjust': 'Adjust materials and direction', 'action.savePlan': 'Save plan', 'action.regenerate': 'Regenerate', 'action.approvePlan': 'Confirm plan & make pilot',
    'production.title': 'Produce pilot', 'production.stop': 'Stop task', 'production.retry': 'Retry task', 'production.review': 'Review pilot',
    'review.title': 'Review and revise', 'review.empty': 'The pilot will appear here when it is ready', 'label.reviewFeedback': 'Revision notes', 'review.attachImage': 'Attach reference images', 'review.imageLimit': 'Up to 4 images, 8 MB each', 'review.removeImage': 'Remove image {name}',
    'action.revise': 'Revise from notes', 'action.verify': 'Recheck existing book', 'action.approve': 'Approve final', 'action.continue': 'Make remaining chapters',
    'context.title': 'Production status', 'context.project': 'Current project', 'context.runner': 'Execution', 'context.job': 'Current task', 'context.approval': 'Review status',
    'context.log': 'Execution log', 'context.noLog': 'No task log yet', 'context.checking': 'Checking…',
    'editor.chapter': 'Storyboard', 'editor.addScene': 'Add scene', 'editor.library': 'Asset library', 'editor.localAssets': 'Assets are stored in the local project folder',
    'editor.preview': 'Preview', 'editor.refresh': 'Refresh preview', 'editor.sequence': 'Playback order', 'editor.timeline': 'Timeline',
    'editor.settings': 'Scene settings', 'editor.empty': 'Select a scene to start editing', 'label.sceneTitle': 'Scene title', 'label.visualText': 'On-screen text',
    'label.sceneAsset': 'Scene asset', 'image.empty': 'No image added', 'action.uploadImage': 'Upload image', 'action.remove': 'Remove',
    'label.motion': 'Motion', 'label.narration': 'Narration script', 'label.audioSource': 'Audio source', 'action.uploadAudio': 'Upload recording',
    'action.generateNarration': 'Generate narration', 'audio.empty': 'No audio generated', 'action.deleteScene': 'Delete scene',
    'welcome.title': 'OntoScience Studio', 'action.createProject': 'Create project', 'dialog.newProject': 'New project',
    'label.workTitle': 'Work title', 'action.cancel': 'Cancel', 'tour.skip': 'Skip', 'tour.previous': 'Back', 'tour.next': 'Next',
    'placeholder.source': 'Paste a story, lesson, or the topic you want to explore…', 'placeholder.audience': 'For example: children aged 6–9',
    'placeholder.voice': 'Leave blank for an OntoScience recommendation, such as zh-CN-XiaoxiaoNeural', 'placeholder.pacing': 'Leave blank to let the plan set the pace',
    'placeholder.cast': 'Characters, personality, voice; leave blank for a recommendation', 'placeholder.music': 'Leave blank for a recommendation, or specify uploaded music or recordings',
    'placeholder.style': 'For example: a gentle paper-cut style, keep the ending, use the uploaded recording as narration', 'placeholder.planFeedback': 'Describe what should change and OntoScience will revise the plan',
    'placeholder.reviewFeedback': 'For example: slow down scene one and make the boat red…', 'placeholder.sceneTitle': 'Name this scene',
    'placeholder.visual': 'Text shown in the scene', 'placeholder.narration': 'Enter narration for this scene', 'placeholder.newTitle': 'For example: A story by the sea',
    'locale.label': 'Interface language', 'locale.zh': '中文', 'locale.en': 'English'
  }
};

Object.assign(I18N.zh, {
  'production.step1':'读取已确认的方案与素材','production.step2':'制作脚本、分镜、画面与动画','production.step3':'生成旁白与时间信息','production.step4':'构建静态书，运行检查',
  'preview.empty':'添加分镜后预览作品','motion.still':'静止','motion.fade':'淡入','motion.push':'轻推镜头','action.uploadAudioFormats':'上传 MP3 / WAV / M4A','audio.alignment':'上传录音会按已写好的旁白文本生成逐词时间；可使用本地或外部对齐器。','scene.moveUp':'上移分镜','scene.moveDown':'下移分镜',
  'format.picture':'故事绘本','format.lesson':'动画课程','format.documentary':'讲述纪录片','format.shorts':'竖屏短片','format.scroll':'滚动叙事','format.explore':'交互探索','engine.edge':'Edge · 在线免费','engine.kokoro':'Kokoro · 本地英文',
  'nav.stages':'制作阶段','review.player':'自动生成的 OntoScience 样片','review.report':'制作报告与检查结果','voice.label':'声音','source.file':'添加源文件',
  'state.failed':'操作失败','state.previewing':'正在构建预览…','state.previewReady':'预览已更新','state.exporting':'正在打包作品…','state.exported':'静态书已导出','state.generatingAudio':'正在生成音频…','state.uploading':'正在上传…','state.uploaded':'已上传 {count}/{total} 个文件',
  'scene.count':'{count} 个分镜','scene.untitled':'未命名分镜','scene.new':'分镜 {count}','scene.audioReady':'音频就绪','scene.audioPending':'待生成音频','scene.silent':'静音分镜','scene.empty':'添加分镜以开始编排','asset.count':'{count} 张','asset.empty':'暂无图片','asset.use':'用于当前分镜','asset.imported':'导入的图片素材','asset.current':'当前分镜图片',
  'audio.ready':'音频与逐词时间已就绪','audio.pending':'旁白需要生成或上传','audio.silent':'无旁白，按静音分镜预览','audio.changed':'旁白已修改，需要重新生成或上传','audio.working':'正在生成音频，首次使用可能需要下载依赖…','audio.generated':'旁白及引擎逐词时间已生成','audio.uploaded':'录音已导入，并按旁白文本完成逐词对齐','audio.required':'请先输入旁白',
  'project.damaged':'损坏项目 · {id}','project.created':'项目已创建','project.saved':'项目已保存','file.tooLarge':'文件不能超过 25 MB','file.readFailed':'读取文件失败','file.invalid':'{name}：文件为空或超过 25 MB','network.unavailable':'无法连接本地制作服务，请确认服务正在运行后重试','network.failed':'请求失败',
  'voice.xiaoxiao':'晓晓 · 中文女声','voice.yunxi':'云希 · 中文男声','voice.jenny':'Jenny · 英文女声','voice.guy':'Guy · 英文男声','voice.heart':'Heart · 英文女声','voice.michael':'Michael · 英文男声','voice.emma':'Emma · 英文女声','voice.george':'George · 英文男声',
  'tour.title1':'第一步：提供原始材料','tour.text1':'粘贴故事、教材或主题，也可以添加 PDF、图片和录音。这里不需要你写分镜，OntoScience 会据此起草。','tour.title2':'第二步：确认制作方向','tour.text2':'选择作品形式、受众、语言和旁白来源。已有的图片或录音要求可以写在风格要求里。','tour.title3':'第三步：生成方案','tour.text3':'点击“生成制作方案”，由 Agent 读取材料并起草样片方案。你确认后才会进入实际制作。','tour.title4':'第四步：审阅方案与样片','tour.text4':'在“确认方案”查看拟定内容；确认后自动制作。完成后到“审阅与导出”播放、提出修改意见，确认成品再导出。','tour.begin':'开始制作','tour.createTitle':'先创建你的作品','tour.createText':'点击“新建项目”，为作品命名。接下来先提供材料和方向，再由 OntoScience 制作。','tour.create':'创建项目','tour.progress':'{current} / {total} · 制作向导',
  'plan.unsaved':'方案有未保存更改','plan.approved':'方案已确认','plan.savedWaiting':'方案已保存，等待确认','plan.saved':'方案已保存','plan.summary':'方案概要','plan.pilot':'样片章节','plan.later':'后续章节','plan.remove':'移除章节','plan.chapterTitle':'章节标题','plan.narration':'旁白草稿','plan.visual':'分镜、动画与互动','plan.revise':'按意见修改方案','plan.newChapter':'新章节',
  'job.running':'正在执行','job.succeeded':'已完成','job.failed':'执行失败','job.interrupted':'已中断','job.cancelled':'已停止','job.notStarted':'未开始','job.plan':'方案','job.produce':'制作','job.revise':'修改','job.continue':'后续章节','job.verify':'验收','job.approvalStale':'方案已变更，需重新制作','job.artifactApproved':'成品已确认','job.awaitReview':'样片待审阅','job.planPending':'方案待确认','job.planNeeded':'待生成方案','job.runnerReady':'Codex · 已发现本机执行器','job.runnerMissing':'未找到 Codex CLI','job.planWorking':'Agent 正在读取材料并起草方案…','job.produceWorking':'Agent 正在按已确认方案制作…','job.planDone':'方案已生成，请前往确认方案。','job.produceDone':'样片已通过宿主浏览器验收，等待你审阅。','job.awaitStart':'确认方案后开始制作','job.planHeading':'生成制作方案','job.preparing':'正在准备执行环境…','job.reconnecting':'连接中断，正在重试…','job.planGenerated':'制作方案已生成','job.pilotGenerated':'样片已通过验收，请审阅',
  'intake.unsaved':'材料有未保存更改','intake.saved':'材料已保存','intake.savedNotice':'材料与方向已保存','source.saved':'源文件已保存','review.feedbackRequired':'请先填写修改意见','review.approvedNotice':'成品已确认，可以导出','review.imageLimitError':'每次修改最多附加 4 张图片','review.invalidImage':'图片格式不支持或超过 8 MB：{name}','source.removeNamed':'移除 {name}',
  'interaction.lesson.label':'互动与练习','interaction.lesson.hint':'例如：每章的随堂问题、可拖动图形与课后练习','interaction.picture.label':'故事互动','interaction.picture.hint':'例如：听一听找一找、角色点击回应','interaction.documentary.label':'讲述角度与观众参与','interaction.documentary.hint':'例如：保留哪些论据，观众在哪一幕参与选择','interaction.shorts.label':'短片重点与平台','interaction.shorts.hint':'例如：一个核心观点，YouTube Shorts / TikTok','interaction.scroll.label':'滚动叙事节点','interaction.scroll.hint':'例如：随滚动变化的地图、图表与关键数字','interaction.explore.label':'探索方式','interaction.explore.hint':'例如：可点击的地图、年份滑块、人物路径',
  'delivery.formats':'交付格式','delivery.static':'静态书 ZIP','delivery.items':'题库 Item bank','delivery.export':'导出交付包','delivery.exported':'交付包已导出','delivery.ready':'交付包已生成','delivery.chooseOne':'至少选择一种交付格式'
});
Object.assign(I18N.en, {
  'production.step1':'Read approved plan and assets','production.step2':'Create script, storyboard, visuals and animation','production.step3':'Generate narration and timing','production.step4':'Build and validate static book',
  'preview.empty':'Add a scene to preview your work','motion.still':'Still','motion.fade':'Fade in','motion.push':'Gentle camera push','action.uploadAudioFormats':'Upload MP3 / WAV / M4A','audio.alignment':'Uploaded recordings are aligned word by word to the narration text; use a local or external aligner.','scene.moveUp':'Move scene up','scene.moveDown':'Move scene down',
  'format.picture':'Picture story','format.lesson':'Animated lesson','format.documentary':'Narrated documentary','format.shorts':'Vertical short','format.scroll':'Scroll story','format.explore':'Interactive exploration','engine.edge':'Edge · Free online','engine.kokoro':'Kokoro · Local English',
  'nav.stages':'Production stages','review.player':'Generated OntoScience pilot','review.report':'Production report and checks','voice.label':'Voice','source.file':'Add source file',
  'state.failed':'Operation failed','state.previewing':'Building preview…','state.previewReady':'Preview updated','state.exporting':'Packaging work…','state.exported':'Static book exported','state.generatingAudio':'Generating audio…','state.uploading':'Uploading…','state.uploaded':'Uploaded {count}/{total} files',
  'scene.count':'{count} scenes','scene.untitled':'Untitled scene','scene.new':'Scene {count}','scene.audioReady':'Audio ready','scene.audioPending':'Audio pending','scene.silent':'Silent scene','scene.empty':'Add scenes to begin sequencing','asset.count':'{count} images','asset.empty':'No images','asset.use':'Use in current scene','asset.imported':'Imported image asset','asset.current':'Current scene image',
  'audio.ready':'Audio and word timings ready','audio.pending':'Narration needs generation or upload','audio.silent':'No narration; preview as a silent scene','audio.changed':'Narration changed; generate or upload audio again','audio.working':'Generating audio; first use may need to download dependencies…','audio.generated':'Narration and engine word timings generated','audio.uploaded':'Recording imported and aligned to the narration text','audio.required':'Enter narration first',
  'project.damaged':'Damaged project · {id}','project.created':'Project created','project.saved':'Project saved','file.tooLarge':'Files must be 25 MB or less','file.readFailed':'Could not read file','file.invalid':'{name}: file is empty or exceeds 25 MB','network.unavailable':'Could not connect to the local Studio service. Check that it is running and try again.','network.failed':'Request failed',
  'voice.xiaoxiao':'Xiaoxiao · Chinese female','voice.yunxi':'Yunxi · Chinese male','voice.jenny':'Jenny · English female','voice.guy':'Guy · English male','voice.heart':'Heart · English female','voice.michael':'Michael · English male','voice.emma':'Emma · English female','voice.george':'George · English male',
  'tour.title1':'Step 1: Provide source materials','tour.text1':'Paste a story, lesson or topic, or add a PDF, images and recordings. OntoScience will draft the storyboard for you.','tour.title2':'Step 2: Set the direction','tour.text2':'Choose a format, audience, language and narration source. Describe any image or recording requirements in the style field.','tour.title3':'Step 3: Generate a plan','tour.text3':'Generate a production plan. The Agent will read your materials and draft a pilot plan for your approval.','tour.title4':'Step 4: Review the plan and pilot','tour.text4':'Review the plan, then approve production. Play the pilot, request changes and approve the finished work before export.','tour.begin':'Start creating','tour.createTitle':'Create your first work','tour.createText':'Create and name a project. Then provide materials and direction for OntoScience to produce it.','tour.create':'Create project','tour.progress':'{current} / {total} · Guided tour',
  'plan.unsaved':'Unsaved plan changes','plan.approved':'Plan approved','plan.savedWaiting':'Plan saved; awaiting approval','plan.saved':'Plan saved','plan.summary':'Plan summary','plan.pilot':'Pilot chapter','plan.later':'Later chapter','plan.remove':'Remove chapter','plan.chapterTitle':'Chapter title','plan.narration':'Narration draft','plan.visual':'Storyboard, animation and interaction','plan.revise':'Revise plan from notes','plan.newChapter':'New chapter',
  'job.running':'Running','job.succeeded':'Completed','job.failed':'Failed','job.interrupted':'Interrupted','job.cancelled':'Stopped','job.notStarted':'Not started','job.plan':'Plan','job.visual':'Visual package','job.produce':'Production','job.revise':'Revision','job.continue':'Remaining chapters','job.verify':'Verification','job.approvalStale':'Plan changed; production required again','job.artifactApproved':'Final approved','job.awaitReview':'Pilot awaiting review','job.planPending':'Plan awaiting approval','job.planNeeded':'Plan not generated','job.runnerReady':'Codex · Local runner available','job.runnerMissing':'Codex CLI not found','job.planWorking':'Agent is reading materials and drafting a plan…','job.produceWorking':'Agent is producing from the approved plan…','job.planDone':'Plan generated; review it now.','job.produceDone':'Pilot passed host browser checks; ready for review.','job.awaitStart':'Approve the plan to begin production','job.planHeading':'Generate production plan','job.preparing':'Preparing execution environment…','job.reconnecting':'Connection lost; retrying…','job.planGenerated':'Production plan generated','job.visualGenerated':'Visual package generated; review and approve it','job.pilotGenerated':'Pilot passed checks; please review',
  'intake.unsaved':'Unsaved material changes','intake.saved':'Materials saved','intake.savedNotice':'Materials and direction saved','source.saved':'Source files saved','review.feedbackRequired':'Enter revision notes first','review.approvedNotice':'Final approved; ready to export','review.imageLimitError':'Attach up to 4 images per revision','review.invalidImage':'Unsupported image or over 8 MB: {name}','source.removeNamed':'Remove {name}',
  'interaction.lesson.label':'Interaction and practice','interaction.lesson.hint':'For example: chapter questions, draggable diagrams and exercises','interaction.picture.label':'Story interaction','interaction.picture.hint':'For example: listen and find, tap characters for a response','interaction.documentary.label':'Narrative angle and participation','interaction.documentary.hint':'For example: which evidence to keep and when viewers make a choice','interaction.shorts.label':'Short focus and platform','interaction.shorts.hint':'For example: one core idea, YouTube Shorts / TikTok','interaction.scroll.label':'Scroll story points','interaction.scroll.hint':'For example: maps, charts and key figures that change on scroll','interaction.explore.label':'Exploration mode','interaction.explore.hint':'For example: clickable maps, year sliders and character paths',
  'delivery.formats':'Delivery formats','delivery.static':'Static book ZIP','delivery.items':'Item bank','delivery.export':'Export delivery bundle','delivery.exported':'Delivery bundle exported','delivery.ready':'Delivery bundle ready','delivery.chooseOne':'Select at least one delivery format'
});

Object.assign(I18N.zh, {
  'stage.notGenerated':'尚未生成', 'visual.kicker':'阶段 3 · 视觉包','visual.title':'确认视觉包','visual.intro':'把角色、场景、道具和镜头规则固定下来，后续每个镜头都按这套设定制作。','visual.edit':'返回故事包','visual.generate':'生成视觉包','visual.retry':'重试 / 重新生成','visual.approve':'确认视觉包，进入粗剪','visual.running':'视觉包正在生成…','visual.otherJob':'其他任务正在运行，视觉包尚未单独生成','visual.approved':'视觉包已确认','visual.ready':'视觉包已生成，等待确认','visual.failed':'视觉包生成失败','visual.waiting':'视觉包尚未生成','visual.fromPlan':'将从已确认的故事包生成','visual.noPlan':'请先生成并确认故事包','visual.style':'视觉方向','visual.characters':'角色设定','visual.charactersMissing':'尚未生成角色设定','visual.sets':'场景设定','visual.setsMissing':'尚未生成场景设定','visual.props':'道具与层级','visual.propsMissing':'尚未生成道具与层级','visual.camera':'镜头规则','visual.cameraMissing':'尚未生成镜头规则','visual.sound':'声音方案','visual.soundMissing':'尚未生成声音方案',
  'animatic.kicker':'阶段 4 · 粗剪','animatic.title':'审阅粗剪与字幕','animatic.intro':'先确认节奏、旁白、字幕和镜头因果，再投入完整美术制作。','animatic.preview':'打开粗剪预览','animatic.approve':'确认粗剪，进入完整制作','animatic.running':'粗剪正在准备…','animatic.otherJob':'完整制作任务正在运行，粗剪需先完成音频逐词对齐','animatic.approved':'粗剪已确认','animatic.ready':'旁白已对齐，可以审阅粗剪','animatic.waiting':'粗剪尚未就绪','animatic.blockedAlignment':'粗剪需要逐词时间：Edge / Kokoro 使用生成时返回的时间；上传录音则按旁白文本运行已配置的对齐器。','animatic.noScenes':'故事包尚未生成镜头','animatic.audio':'旁白','animatic.captions':'字幕','animatic.timing':'时间对齐',
  'delivery.kicker':'阶段 7 · 交付','delivery.title':'准备交付','delivery.intro':'所有格式会从同一份已审阅作品生成，先确认导演审查通过。','delivery.review':'返回导演审查','delivery.running':'交付包正在准备…','delivery.otherJob':'完整制作任务正在运行，交付包尚未生成','delivery.readyToExport':'导演审查已通过，可以导出','delivery.blocked':'尚不能交付','delivery.formatReady':'已生成','delivery.formatAvailable':'可生成','delivery.formatBlocked':'等待导演审查','delivery.directorRequired':'完成制作后，请在“导演审查”确认成品，再回来导出。',
  'captions.toggle':'显示字幕', 'captions.idle':'尚未加载预览', 'captions.loading':'正在读取字幕状态…',
  'captions.unknown':'无法读取字幕状态，请重新加载预览', 'captions.unsupported':'当前页面没有可控制的字幕播放器',
  'captions.missing':'暂无字幕数据，请生成旁白或检查作品字幕', 'captions.currentMissing':'本段暂无字幕，其他片段有字幕',
  'captions.on':'字幕已开启', 'captions.off':'字幕已关闭',
  'visual.reviewTab':'审阅与确认','visual.confirmAndContinue':'确认并继续','visual.previous':'上一步','visual.next':'下一步','visual.saveAndContinue':'保存并继续','visual.step':'第 {current} / {total} 项 · {title}','visual.rawData':'查看原始数据（开发调试）','visual.layers':'图层顺序','visual.value':'说明','visual.editPackage':'编辑视觉包','visual.cancelEdit':'取消编辑','visual.save':'保存视觉包修改','visual.reviewTitle':'先审阅，再决定','visual.reviewInstructions':'你可以直接改写视觉设定，或告诉 OntoScience 哪些地方需要重做。','visual.reviewPending':'等待你的审阅','visual.changesRequested':'已记录修改建议，正在重做','visual.feedbackLabel':'修改建议','visual.feedbackPlaceholder':'例如：小红帽始终保持在房子前景层后面；森林颜色更明亮','visual.scopeLabel':'建议范围','visual.scopeAll':'整个视觉包','visual.scopeCharacters':'角色设定','visual.scopeSets':'场景与图层','visual.scopeCamera':'镜头规则','visual.scopeSound':'声音方向','visual.requestChanges':'提交建议并重新生成','visual.feedbackRequired':'请先写下视觉修改建议','visual.saved':'视觉包修改已保存',
  'visual.field.design':'造型选择','visual.field.continuity':'连续性规则','visual.field.occlusion':'遮挡规则','visual.field.rule':'使用规则','visual.field.framing':'景别与构图','visual.field.transition':'转场规则','visual.field.safeArea':'安全区','visual.field.shot':'镜头','visual.field.name':'名称','visual.field.style':'视觉风格','visual.field.sound':'声音方向','visual.choose':'请选择一项','visual.selectLayers':'选择并保留图层顺序','visual.selected':'已选择','visual.projectDirection':'当前项目设定','visual.style.referenceHint':'通用风格示意，所有项目共用；不代表当前作品的角色或场景。','visual.style.paperCut.title':'纸片剧场','visual.style.paperCut.description':'分层纸片、清晰剪影、戏剧灯光。','visual.style.collage.title':'层叠拼贴','visual.style.collage.description':'丰富纹理、拼贴边缘、手工纸张感。','visual.style.watercolor.title':'柔和水彩绘本','visual.style.watercolor.description':'透明水彩、柔软笔触、安静的页面气氛。','visual.style.flat.title':'明快平面形状','visual.style.flat.description':'大色块、强轮廓、适合快速读图。','visual.style.pencil.title':'铅笔与墨线','visual.style.pencil.description':'可见线稿、自然抖动、手绘草图感。'
});
Object.assign(I18N.en, {
  'stage.notGenerated':'Not generated yet', 'visual.kicker':'Stage 3 · Visual package','visual.title':'Review the visual package','visual.intro':'Lock characters, sets, props and camera rules so every shot follows the same visual language.','visual.edit':'Back to story package','visual.generate':'Generate visual package','visual.retry':'Retry / regenerate','visual.approve':'Approve visual package · enter animatic','visual.running':'Visual package is being generated…','visual.otherJob':'Another task is running; the visual package has not been generated separately','visual.approved':'Visual package approved','visual.ready':'Visual package generated; awaiting approval','visual.failed':'Visual package generation failed','visual.waiting':'Visual package not generated','visual.fromPlan':'Will be generated from the approved story package','visual.noPlan':'Generate and approve the story package first','visual.style':'Visual direction','visual.characters':'Character design','visual.charactersMissing':'Character design not generated','visual.sets':'Set design','visual.setsMissing':'Set design not generated','visual.props':'Props and layers','visual.propsMissing':'Props and layers not generated','visual.camera':'Camera rules','visual.cameraMissing':'Camera rules not generated','visual.sound':'Sound direction','visual.soundMissing':'Sound direction not generated',
  'animatic.kicker':'Stage 4 · Animatic','animatic.title':'Review the animatic and captions','animatic.intro':'Confirm pacing, narration, captions and shot causality before full art production.','animatic.preview':'Open animatic preview','animatic.approve':'Approve animatic · enter production','animatic.running':'Preparing animatic…','animatic.otherJob':'Full production is running; the animatic requires word-level audio alignment first','animatic.approved':'Animatic approved','animatic.ready':'Narration is aligned; animatic is ready','animatic.waiting':'Animatic is not ready','animatic.blockedAlignment':'Word timings are required: Edge / Kokoro use timings returned during synthesis; uploaded recordings use the configured aligner against the narration text.','animatic.noScenes':'The story package has no shots yet','animatic.audio':'Narration','animatic.captions':'Captions','animatic.timing':'Timing',
  'delivery.kicker':'Stage 7 · Delivery','delivery.title':'Prepare delivery','delivery.intro':'All formats are generated from the same reviewed work. Director approval is required first.','delivery.review':'Back to director review','delivery.running':'Preparing delivery bundle…','delivery.otherJob':'Full production is running; the delivery bundle has not been generated','delivery.readyToExport':'Director review passed; ready to export','delivery.blocked':'Delivery is blocked','delivery.formatReady':'Generated','delivery.formatAvailable':'Available to generate','delivery.formatBlocked':'Waiting for director review','delivery.directorRequired':'After production, approve the final work in Director review, then return here to export.',
  'captions.toggle':'Show captions', 'captions.idle':'Preview not loaded', 'captions.loading':'Reading caption status…',
  'captions.unknown':'Caption status unavailable; reload the preview', 'captions.unsupported':'No controllable caption player on this page',
  'captions.missing':'No caption data; generate narration or check the work', 'captions.currentMissing':'No captions in this segment; other segments have captions',
  'captions.on':'Captions on', 'captions.off':'Captions off',
  'visual.reviewTab':'Review & approve','visual.confirmAndContinue':'Confirm & continue','visual.previous':'Previous','visual.next':'Next','visual.saveAndContinue':'Save & continue','visual.step':'Step {current} of {total} · {title}','visual.rawData':'View raw data (developer debugging)','visual.layers':'Layer order','visual.value':'Description','visual.editPackage':'Edit visual package','visual.cancelEdit':'Cancel editing','visual.save':'Save visual changes','visual.reviewTitle':'Review before deciding','visual.reviewInstructions':'Edit the visual direction directly, or tell OntoScience what should be regenerated.','visual.reviewPending':'Waiting for your review','visual.changesRequested':'Changes recorded; regenerating','visual.feedbackLabel':'What should change?','visual.feedbackPlaceholder':'For example: keep Little Red behind the house foreground layer; make the forest brighter','visual.scopeLabel':'Apply feedback to','visual.scopeAll':'Entire visual package','visual.scopeCharacters':'Character design','visual.scopeSets':'Sets and layers','visual.scopeCamera':'Camera rules','visual.scopeSound':'Sound direction','visual.requestChanges':'Request changes & regenerate','visual.feedbackRequired':'Enter visual revision notes first','visual.saved':'Visual package changes saved',
  'visual.field.design':'Design choice','visual.field.continuity':'Continuity rule','visual.field.occlusion':'Occlusion rule','visual.field.rule':'Usage rule','visual.field.framing':'Framing','visual.field.transition':'Transition','visual.field.safeArea':'Safe area','visual.field.shot':'Shot','visual.field.name':'Name','visual.field.style':'Visual style','visual.field.sound':'Sound direction','visual.choose':'Choose one','visual.selectLayers':'Select layers and keep their order','visual.selected':'Selected','visual.projectDirection':'Current project direction','visual.style.referenceHint':'Shared style examples for all projects; these do not depict your project’s characters or scenes.','visual.style.paperCut.title':'Paper cut theatre','visual.style.paperCut.description':'Layered paper pieces, clear silhouettes and theatrical light.','visual.style.collage.title':'Layered paper collage','visual.style.collage.description':'Rich texture, torn edges and handmade paper depth.','visual.style.watercolor.title':'Soft watercolor storybook','visual.style.watercolor.description':'Transparent washes, soft brushwork and a quiet page.','visual.style.flat.title':'Bold flat shapes','visual.style.flat.description':'Large color fields, strong contours and quick readability.','visual.style.pencil.title':'Hand drawn pencil and ink','visual.style.pencil.description':'Visible linework, organic marks and sketchbook energy.'
});
Object.assign(I18N.zh, {
  'visual.adjustPackage':'需要调整视觉包？',
  'visual.reviewInstructions':'写下需要修改的内容和影响范围，系统会据此重新生成视觉包。'
});
Object.assign(I18N.en, {
  'visual.adjustPackage':'Need changes to the visual package?',
  'visual.reviewInstructions':'Describe what should change and where. The visual package will be regenerated from your notes.'
});
Object.assign(I18N.zh, {
  'visual.design.warm.title':'暖纸剪影','visual.design.warm.description':'像剪纸一样轮廓清楚，带暖色纸张质感。',
  'visual.design.round.title':'圆润亲和','visual.design.round.description':'圆角、柔和比例，感觉友善可爱。',
  'visual.design.geometric.title':'几何造型','visual.design.geometric.description':'用三角形、圆形和大色块组成角色。',
  'visual.design.ink.title':'手绘线条','visual.design.ink.description':'保留铅笔和墨线的自然笔触。',
  'visual.design.cutouts.title':'舞台剪影','visual.design.cutouts.description':'明暗反差强，像舞台上的剪纸人物。',
  'visual.continuity.scale.title':'每幕保持同一造型','visual.continuity.scale.description':'身高比例、衣服颜色和服装都不变。',
  'visual.continuity.props.title':'保持轮廓和关键道具','visual.continuity.props.description':'姿势可以变，但外形和手中重要物件要接得上。',
  'visual.continuity.pose.title':'动作可变，身份不变','visual.continuity.pose.description':'可以走、坐、挥手；脸、头发和服装保持一致。'
});
Object.assign(I18N.zh, {
  'visual.set.whatYouDecide':'这一步要决定什么？','visual.set.whatYouDecideCopy':'当人物和树、门或房屋重叠时，决定画面里谁在前面、谁会被挡住。先看下面这幕故事，再选最符合分镜的效果。','visual.set.scope':'每个场景单独设置，不会改动其他场景。',
  'visual.set.sceneContext':'故事场景 · 第 {current} 幕，共 {total} 幕','visual.set.shotCue':'这幕画面要发生：','visual.set.ruleQuestion':'这幕画面里，人物和前景物件谁在前面？','visual.set.storyFit':'符合这幕分镜','visual.set.recommendation':'根据这幕分镜，建议：','visual.set.reason.behind':'人物会走到前景树后并消失。选这个效果，树就会挡住人物。','visual.set.reason.front':'分镜没有要求人物被挡住。选这个效果，人物会始终清楚可见。','visual.set.reason.cross':'分镜写了人物穿过门或绕过物件。选这个效果，只在动作发生时改变前后位置。','visual.set.reason.default':'分镜没有明确说明遮挡动作。可以先保留默认选择，之后随时调整。','visual.set.occlusion.behind.title':'人物走到前景后面','visual.set.occlusion.behind.description':'人物会被树、门框等前景物件挡住。','visual.set.occlusion.front.title':'人物始终清楚可见','visual.set.occlusion.front.description':'人物保持在所有场景物件前面，不会被挡住。','visual.set.occlusion.cross.title':'只在动作时改变前后','visual.set.occlusion.cross.description':'人物穿门或绕过物件时，才切换到前后层。',
  'visual.set.layerTitle':'画面前后顺序（可选调整）','visual.set.layerHint':'从后到前：列表越靠下的内容越靠近观众，可能挡住上面的内容。用箭头调整；通常保持默认即可。这里只影响当前场景。',
});
Object.assign(I18N.en, {
  'visual.set.whatYouDecide':'What are you deciding here?','visual.set.whatYouDecideCopy':'When a character overlaps a tree, doorway or house, choose what appears in front and what gets covered. Read the story beat below, then pick the picture that matches the storyboard.','visual.set.scope':'Each scene has its own setting. Your choice will not change other scenes.',
  'visual.set.sceneContext':'Story scene · {current} of {total}','visual.set.shotCue':'What happens in this shot:','visual.set.ruleQuestion':'In this shot, which should appear in front: the character or the foreground object?','visual.set.storyFit':'Matches this storyboard beat','visual.set.recommendation':'Recommended for this scene:','visual.set.reason.behind':'The character disappears behind a foreground tree. Choose this to let the tree cover the character.','visual.set.reason.front':'The storyboard does not call for the character to be covered. Choose this to keep the character clearly visible.','visual.set.reason.cross':'The storyboard says the character crosses a doorway or passes an object. Choose this to change layer order only during that action.','visual.set.reason.default':'The storyboard does not specify an overlap. Keep the current default for now; you can change it later.','visual.set.occlusion.behind.title':'Character moves behind foreground objects','visual.set.occlusion.behind.description':'Trees and doorframes can cover the character.','visual.set.occlusion.front.title':'Keep the character visible','visual.set.occlusion.front.description':'The character stays in front of every set object.','visual.set.occlusion.cross.title':'Change layers only during an action','visual.set.occlusion.cross.description':'Switch front and back only when crossing a doorway or passing an object.',
  'visual.set.layerTitle':'Front-to-back order (optional)','visual.set.layerHint':'Back to front: items lower in this list appear closer to the viewer and may cover items above. Use the arrows to adjust; the default is usually right. This affects this scene only.',
});
Object.assign(I18N.en, {
  'visual.design.warm.title':'Warm paper silhouette','visual.design.warm.description':'Clear cut-paper shapes with a warm handmade texture.',
  'visual.design.round.title':'Rounded and friendly','visual.design.round.description':'Soft proportions and rounded shapes feel welcoming.',
  'visual.design.geometric.title':'Geometric shapes','visual.design.geometric.description':'Build characters from bold circles, triangles and color blocks.',
  'visual.design.ink.title':'Hand-drawn lines','visual.design.ink.description':'Keep the natural marks of pencil and ink.',
  'visual.design.cutouts.title':'Theatrical silhouettes','visual.design.cutouts.description':'Strong light and shadow, like figures on a paper stage.',
  'visual.continuity.scale.title':'Keep the look the same','visual.continuity.scale.description':'Keep size, clothing colors and costume unchanged in every shot.',
  'visual.continuity.props.title':'Keep the shape and key props','visual.continuity.props.description':'The pose may change; the silhouette and important objects stay consistent.',
  'visual.continuity.pose.title':'Change the pose, keep the identity','visual.continuity.pose.description':'The character can walk, sit or wave while face, hair and clothes stay the same.'
});
Object.assign(I18N.zh, {
  'visual.props.essential.title':'只保留必要道具','visual.props.essential.description':'画面只出现分镜明确需要的物件，避免杂乱。',
  'visual.props.continuity.title':'相邻镜头保持一致','visual.props.continuity.description':'道具位置、朝向和由谁拿着都能接得上。',
  'visual.props.cue.title':'跟着旁白出现','visual.props.cue.description':'旁白提到或动作需要时，道具才进入画面。',
  'visual.camera.referenceHint':'以下是通用教学示例，不是当前作品的成片。相同人物与花盆用于比较取景；转场图从左往右看；白框表示安全范围。',
  'visual.camera.wide.title':'远景 · 先看环境','visual.camera.wide.description':'看见全身、树和长椅，先交代人物在哪里。',
  'visual.camera.mediumWide.title':'中远景 · 人和环境兼顾','visual.camera.mediumWide.description':'从膝部以上取景，兼顾人物动作和周围环境。',
  'visual.camera.medium.title':'中景 · 看清人物动作','visual.camera.medium.description':'从腰部以上取景，看清双手捧花盆的动作。',
  'visual.camera.close.title':'近景 · 看表情细节','visual.camera.close.description':'拉近到头部和肩膀，让观众看清表情。',
  'visual.camera.overhead.title':'俯拍 · 从上方看','visual.camera.overhead.description':'从正上方往下看，看到头顶、花盆和地面的关系。',
  'visual.camera.cut.title':'直接切镜','visual.camera.cut.description':'从左往右看：花园直接变成室内，中间没有混合画面。',
  'visual.camera.dissolve.title':'柔和叠化','visual.camera.dissolve.description':'从左往右看：中间一格同时看见花园和室内，再过渡到室内。',
  'visual.camera.match.title':'动作匹配','visual.camera.match.description':'圆圈标出衔接点：切换地点时，捧花盆的姿势和位置保持对应。',
  'visual.camera.hold.title':'停留到句子结束','visual.camera.hold.description':'0、2、4 秒保持同一画面，等旁白说完再切镜。',
  'visual.camera.safe80.title':'中央 80% 安全区','visual.camera.safe80.description':'白框内宽、高各为画面的 80%；脸和花盆留在框内。',
  'visual.camera.safe70.title':'中央 70% 安全区','visual.camera.safe70.description':'白框内宽、高各为画面的 70%；边缘留白更多，保护关键动作。',
  'visual.camera.captions.title':'底部预留字幕区','visual.camera.captions.description':'下方 20% 留给字幕；脸、双手和花盆放在字幕带上方。',
  'visual.sound.legend':'话筒表示旁白，音符表示背景音乐，橙色纸片表示动作音效；图中视觉主次代表混音中的突出程度。',
  'visual.sound.voice.title':'旁白最清楚','visual.sound.voice.description':'人声在最前面，音乐和音效只轻轻衬托。',
  'visual.sound.gentle.title':'旁白配轻柔音乐','visual.sound.gentle.description':'旁白保持清楚，背景音乐安静铺底。',
  'visual.sound.effects.title':'旁白配趣味音效','visual.sound.effects.description':'重点动作配短音效，音乐保持克制。',
  'visual.sound.music.title':'音乐更突出','visual.sound.music.description':'音乐带动情绪，旁白仍需听得清。',
  'visual.sound.dry.title':'只留人声和音效','visual.sound.dry.description':'不加背景音乐，保留旁白及必要动作声。'
});
Object.assign(I18N.en, {
  'visual.props.essential.title':'Only essential props','visual.props.essential.description':'Show only objects the storyboard needs, so the frame stays clear.',
  'visual.props.continuity.title':'Keep props consistent','visual.props.continuity.description':'Match each prop’s position, direction and holder across adjacent shots.',
  'visual.props.cue.title':'Bring props in on a cue','visual.props.cue.description':'Show an object when the narration or action calls for it.',
  'visual.camera.referenceHint':'Shared teaching examples, not frames from your project. Compare the same person and pot; read transitions left to right; white borders mark safe areas.',
  'visual.camera.wide.title':'Wide · establish the place','visual.camera.wide.description':'Show the full body, tree and bench to establish the place.',
  'visual.camera.mediumWide.title':'Medium wide · people and place','visual.camera.mediumWide.description':'Frame from the knees up, keeping action and surroundings visible.',
  'visual.camera.medium.title':'Medium · read the action','visual.camera.medium.description':'Frame from the waist up to show the hands holding the pot.',
  'visual.camera.close.title':'Close-up · read the emotion','visual.camera.close.description':'Frame the head and shoulders so the expression is easy to read.',
  'visual.camera.overhead.title':'Overhead · look from above','visual.camera.overhead.description':'Look straight down at the head, plant pot and ground.',
  'visual.camera.cut.title':'Direct cut','visual.camera.cut.description':'Read left to right: the garden changes instantly to the room, without blending.',
  'visual.camera.dissolve.title':'Gentle dissolve','visual.camera.dissolve.description':'Read left to right: the middle frame blends garden and room before the room takes over.',
  'visual.camera.match.title':'Match the action','visual.camera.match.description':'Circles mark the match: keep the pot and holding pose aligned when the location changes.',
  'visual.camera.hold.title':'Hold until the sentence ends','visual.camera.hold.description':'The same picture at 0, 2 and 4 seconds; wait for the narration to finish.',
  'visual.camera.safe80.title':'Keep to the central 80%','visual.camera.safe80.description':'The white box is 80% of frame width and height; keep the face and pot inside.',
  'visual.camera.safe70.title':'Keep to the central 70%','visual.camera.safe70.description':'The white box is 70% of frame width and height, giving key action more edge protection.',
  'visual.camera.captions.title':'Leave room for captions','visual.camera.captions.description':'Reserve the bottom 20% for captions; keep the face, hands and pot above it.',
  'visual.sound.legend':'The microphone is narration, notes are background music, and amber paper shapes are action effects. Their visual prominence shows which layer leads the mix.',
  'visual.sound.voice.title':'Narration stays clear','visual.sound.voice.description':'Keep the voice up front; music and effects stay subtle.',
  'visual.sound.gentle.title':'Narration with gentle music','visual.sound.gentle.description':'Keep the voice clear over a quiet musical bed.',
  'visual.sound.effects.title':'Narration with playful effects','visual.sound.effects.description':'Use brief effects for key actions and restrained music.',
  'visual.sound.music.title':'Let the music lead','visual.sound.music.description':'Music carries the mood while narration remains easy to hear.',
  'visual.sound.dry.title':'Voice and effects only','visual.sound.dry.description':'No background music; keep narration and necessary action sounds.'
});
let locale = localStorage.getItem('ontoscience-studio-locale') || (navigator.language?.toLowerCase().startsWith('zh') ? 'zh' : 'en');
function t(key, values={}) { return (I18N[locale]?.[key] || I18N.zh[key] || key).replace(/\{(\w+)\}/g, (_, name) => values[name] ?? `{${name}}`); }
function applyTranslations() {
  document.documentElement.lang = locale === 'zh' ? 'zh-CN' : 'en';
  document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  document.querySelectorAll('[data-i18n-title]').forEach(el => { el.title = t(el.dataset.i18nTitle); });
  document.querySelectorAll('[data-i18n-aria]').forEach(el => { el.setAttribute('aria-label', t(el.dataset.i18nAria)); });
  document.querySelectorAll('[data-i18n-option]').forEach(el => { el.textContent = t(el.dataset.i18nOption); });
  const picker = document.querySelector('#ui-language'); if (picker) picker.value = locale;
}
function setLocale(next) {
  locale = next === 'en' ? 'en' : 'zh';
  localStorage.setItem('ontoscience-studio-locale', locale);
  applyTranslations();
  window.dispatchEvent(new CustomEvent('localechange', {detail:{locale}}));
}
window.t = t; window.setLocale = setLocale;
window.addEventListener('DOMContentLoaded', () => {
  const picker = document.querySelector('#ui-language');
  picker?.addEventListener('change', event => setLocale(event.target.value));
  applyTranslations();
});
