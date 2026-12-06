# OntoScience Studio

OntoScience Studio is a local interface to the Papermorph Agent + Skill + scripts workflow: **source materials → direction → generated pilot plan → approval → production → review and revision → export**. The user supplies sources and decisions; the agent authors the script, storyboards and animation. The Studio interface supports Chinese and English; choose the language in the top bar. Project content and generated books retain their own language.

## Run

```bash
uv run --with pillow python studio/server.py --port 8768
```

Open <http://127.0.0.1:8768/>. Projects, source files, job logs, private authoring state and generated books live under `~/.papermorph-studio/projects/`, outside the repository. The service binds to localhost. Save materials before leaving; unsaved changes trigger a browser warning. A spotlight tour is available from **制作向导**.

Requirements: Python 3.9+, Node (static checks), `uv`, `ffmpeg`/`ffprobe`, Chromium and Firefox for Playwright 1.58.0, and an authenticated Codex CLI. Install the browser once with `uv run --with playwright==1.58.0 playwright install chromium firefox`. The runner uses `codex` from PATH, falling back to the bundled macOS CLI, with the existing model/provider configuration. The status panel reports executable discovery; authentication and connectivity are checked when a task runs. Credentials never enter browser JavaScript. Starting generation sends source material to the configured model provider.

## Workflow

1. Create a project. Paste text or a brief, or upload PDF, TXT, Markdown, images or audio (25 MB per file, up to 30 files). Choose format, audience, language and voice engine. The agent reads sources and must report unreadable files in its plan.
2. Generate a concrete book plan (the first chapter is the pilot; there is no fixed 12-chapter cap). Edit the summary, titles, narration and storyboards directly; add or remove chapters. Save edits or submit planning feedback to regenerate with the current draft as context. Failed regeneration preserves the prior draft. Approval saves current edits before production. Changing source material, direction or the plan invalidates approval and marks the previous artifact stale.
3. The service starts a detached worker for each Codex job. The output slug comes from the one generated `site/<slug>/index.html`; the same slug is used for `books/`, `content/`, and `tools/`. It copies the existing skill and engine. Paid image/video/voice providers are not authorized; code visuals and supplied assets are used by default. Jobs use the workspace-write sandbox with network access and a shared runtime cache.
4. Jobs persist logs, status and errors. Reloading or restarting the service reconnects to a live worker. A missing worker is marked interrupted. Stop waits for the old worker to exit before another job can start. Production has no arbitrary five-minute whole-step cap; host checks keep their own bounded timeouts. The shared production kit is checkpointed as design, cast slicing, set baking and validation, so a failure does not restart completed shared work. Each model invocation records its request-contract hash, context-source summary, usage, duration and changed files; each pipeline step records elapsed time, failure category, output delta and its reuse decision. A retry may resume the same Codex session and restore files, but that alone does not establish token savings. Compare invocation usage before and after to verify any cost reduction. Failure receipts distinguish model-service errors, timeouts, executor startup, artifact validation and artistic acceptance. Continuation jobs retain the approved pilot's job ID so a failed, interrupted or cancelled continuation can retry without approving the pilot again. Older jobs recover that receipt only from a matching saved snapshot; stale or replaced artifacts still require approval. This receipt does not approve the new output or bypass production checks. Revisions copy the previous successful workspace and apply feedback.
5. Production must pass Papermorph static checks, native `check.py` in Chromium and Firefox, and supplemental Studio safety checks before it can succeed. For beat-based books the host also runs upstream `strip.py`, `shot.py --cuts`, `still.py --hold-cam`, `playlog.py` and `perf.py` unchanged. Their logs, continuous-frame strips, cut sheets, sound/caption playback frames and performance reports are saved under `native-review/chNN/` and supplied to the independent director. Still stretches are review evidence, not automatic artistic failures. Missing browsers or tool timeouts fail explicitly without asking a production model to repair the environment. The browser check loads desktop and mobile pages, runs each engine beat, checks the baked set manifest, narration timing/clips, language, placeholder text, script/resource failures and horizontal overflow. Evidence is saved as `runtime-check.json` beside the job logs. Browser unavailability fails the job. **重新验收已有文件** reruns checks without invoking the model when the saved request still matches the approved direction and plan.
6. Review the actual book in a sandboxed iframe. Submit feedback for revision, or confirm the artifact and export its exact static directory as ZIP. Approval and export compare a SHA256 fingerprint of the current book against the verified book; edits invalidate acceptance. For a multi-chapter plan, confirming the pilot enables **按方案制作其余章节**. Only the current confirmed artifact is exportable. Unzip and serve over HTTP, for example `python3 -m http.server 9000 -d <directory>`.

The first production job makes one pilot chapter. Its duration follows the source, tier and approved plan; there is no studio-wide 60-second limit. Production is a host-owned pipeline, not a single full-book model invocation. Picture books use one isolated worker per scene with bounded concurrency, then assemble scenes before episode-wide acceptance and review; other tiers use their declared adapter unit. The browser and scene baking run on the host, never by probing browsers in the model sandbox. The host check prevents known broken outputs from being accepted but is not an artistic review, a full listening test, or a proof of every animation frame. Generation quality depends on the configured agent and its available tools. There is no cloud collaboration or studio account system.

## Upstream capability mapping

The six format values are defined in `.claude/skills/papermorph/SKILL.md` under **Which tier**, not invented by Studio. The approval and pilot-to-book flow follows `references/core/style.md`. Studio is a new UI adapter; being present in the Skill does not mean a feature has been verified through the UI.

| Capability | Studio integration | Verification boundary |
|---|---|---|
| Sources, direction, six tiers | Local uploads, tier-specific interaction intent, audience, pacing, voice, cast and sound requirements | Upload/reload and edit/save browser checks; PDF extraction is performed by the agent |
| Script/storyboard collaboration | Editable persisted chapter plan, feedback-based regeneration, explicit approval | Contract and browser checks; agent regeneration depends on model access |
| Pilot, review, revision, full-book continuation | Separate persisted jobs; approved workspace reused as anchor | One real Edge pilot verified; full-book continuation and revision still need a real generation acceptance run |
| Tier-specific visuals and interaction | Agent reads original references and scripts, receives approved storyboard and user choices | Each generated result requires visual review; selecting a tier alone is not proof of support |
| Narration | Edge, local English Kokoro, uploaded source recordings; optional voice selection | Edge/Kokoro use timings returned by `tts.py`; uploads are aligned against the supplied narration text through a replaceable adapter |
| Static delivery | Sandbox preview, host checks, ZIP of generated static directory | Real sample verified |
| MP4/SRT, SCORM/item banks/citations | Delivery page invokes the original Papermorph exporters and records per-format status in `manifest.json` | MP4/SRT require `uv`, Playwright, Chromium, numpy and ffmpeg; item bank is `not_applicable` when the approved book has no native item-bank source |
| Paid images, ElevenLabs, generated video | Original adapters remain in the Skill | Studio jobs prohibit paid calls; provider/budget/quote controls not implemented |
| Per-step models and parallel teams | Picture-book scenes run in isolated bounded workers; other tiers use their adapter unit | No per-role model selector; concurrency is capped by `PAPERMORPH_MAX_WORKERS` |
| Blender assets, frame annotations | Available in upstream references | No dedicated Studio controls or acceptance run |

Free form requests reach the planning agent but do not replace missing adapter implementations or acceptance checks.

Audio options:

- **Edge TTS** uses the existing `tts.py` pipeline and needs network access. It emits audio, duration, caption cues, and word marks.
- **Kokoro** uses the same pipeline locally. Its first run downloads model data; this studio offers English voices because Kokoro word timing in the existing pipeline is English only.
- **Upload recording**: the known narration text is aligned to the recording through a replaceable local or third-party adapter. Set `PAPERMORPH_AUDIO_ALIGNER=command` and `PAPERMORPH_AUDIO_ALIGNER_COMMAND` in the repository `.env` to use your forced aligner/service; the command receives JSON on stdin (`audioPath`, `text`, `duration`) and returns JSON on stdout containing `words`, either as `{ "words": [{"start": 0.0, "word": "..."}] }` or `[time, word]` pairs. When no command is configured, the optional Whisper compatibility adapter is used if installed. Whisper is not required for generated Edge/Kokoro audio, which already returns word timings. The Studio validates and normalizes alignment before allowing the animatic. Upload still requires successful word alignment; a full-line caption is not sufficient. The manual editor accepts MP3/WAV/M4A, transcodes with `ffmpeg` and reads duration with `ffprobe`.

Kokoro has not yet completed a successful runtime verification on this machine; dependency downloads previously timed out.

## Existing Manual Projects

Existing projects and media are preserved. **分镜精修** opens the previous editor for projects with manual scenes. It edits one chapter of image/text scenes, with still/fade/push motion, TTS or uploaded audio, preview and ZIP export. Generated canonical books are not flattened into this limited schema; use feedback-based revision for them. The player remains sourced from `engine/`.

Run focused checks with `python3 -m unittest discover -s studio -v`, `node --check studio/studio.js`, and `node --check studio/workflow-ui.js`.

### Camera direction

New visual packages use one book-wide `cameraRules` policy with `scope: per-shot`.
Framing, camera motion and transitions default to `AI decides per shot`. Optional
choices are preferences, not one fixed setup per chapter. Safe areas are mandatory.
The existing illustrated framing, transition and safe-area references are retained.
Legacy chapter rules remain readable as preferences; in camera edit mode a single
action replaces them with AI shot planning for the whole book. Save to persist.
Production requests include `cameraPolicy`; the production agent must record the
framing, motion (including static holds), transition, motivation and timing for
each shot in `books/<slug>/storyboard.md`, then implement it with the tier engine.
This is a generation contract, not an automatic visual-quality certification.

## Selected cast artwork binding

Selected character images are production assets, not prompt-only inspiration. The production worker receives `cast_assets.py` and [the cast preparation guide](cast-assets.md); it cuts coloured articulated parts from the selected views and uses native `cutPuppet`. The host independently reconstructs those parts from current project-owned originals, compares the images and manifest, then collects sampled artwork visibility in Chromium as evidence. Sampled transform counts never certify or reject acting; the upstream motion and sound evidence goes to director review. Asset provenance checks still reject substituted artwork. No paid image API is needed for this extraction. Pillow is required by the Studio host.

Pixel provenance and sampled joint motion do not replace director review: silhouette edges, joint gaps, story actions and occlusion still need visual review. An already-running worker retains its old code; these checks apply to newly started workers and current approval/export requests after the server reloads.


### Production checkpoints and recovery

`jobs/<id>/pipeline.json` is the durable source for the progress list and verified
chapter count. The UI does not infer completion from agent log keywords. Each
step has an isolated `steps/<step>/work`, input and resume keys, timestamps, logs,
and an output fingerprint. The original pilot and last accepted workspace remain
intact on failure or cancellation. Retry reuses completed steps when the approved
input contract, dependency output and checkpoint file hashes still match. Host
tool fingerprints are scoped to the deterministic step that consumes them; a
changed host validator reruns acceptance without forcing completed model-generation
steps to run again. A cached chapter whose host tool fingerprint changed must pass
current chapter acceptance before reuse. Retry searches the full retry ancestry,
so an intermediate cancelled job does not hide earlier successful checkpoints. It
can also continue the failed step from its saved candidate when approved inputs and
the prior output match; this partial work is revalidated before it is promoted.
Older failed jobs without resume keys require a matching job snapshot and safe
working tree. Changed inputs or symlinks discard partial recovery and start a clean
candidate. Old jobs without success receipts are not adopted as completed work.

Shared cast, sets, props and sound assets are prepared once. Chapters receive only
their own script and already aligned audio, plus the approved visual contract.
Host guards reject changes to other chapters or shared assets. An acceptance
failure gets one bounded repair using the actual error; upstream transport errors
get one retry of the current model step. Only validated output is promoted.
The assembly step can edit book-root cover/navigation and private documentation,
not accepted chapters or shared media.

After full technical acceptance, a separate director invocation inspects sampled
beat screenshots and the approved story/visual contract. Findings are displayed
with the candidate report; blocking findings prevent approval and export and can
be addressed through the existing image/text revision flow. Sampled screenshots
are not exhaustive frame-by-frame or listening evidence. Picture books use the
scene scheduler; scroll/explore increment and recheck their single page per
chapter, while the other tiers retain their declared adapter unit. Selected artwork is validated independently of acting. No requirement forces every
character or body part to move in each chapter; the director judges actions against
the storyboard using the native review evidence. Scene repairs rerun affected
scene evidence first, followed by the necessary assembled acceptance checks.
