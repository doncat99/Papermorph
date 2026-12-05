"""Host-owned serial production: scoped jobs, validated checkpoints, resumable retries."""
import copy
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path


VERSION = 1


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def codex_session_id(log_path):
    try:
        for line in log_path.read_text(encoding='utf-8', errors='replace').splitlines():
            # Older Codex CLI versions write a human-readable startup header;
            # newer versions emit JSON events. Accept both formats so retry can
            # resume the original session instead of silently starting over.
            match = re.search(r'\bsession id:\s*([0-9a-fA-F-]{36})\b', line)
            if match:
                return match.group(1)
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get('type') == 'thread.started':
                value = event.get('thread_id') or event.get('session_id')
                if isinstance(value, str) and re.fullmatch(r'[0-9a-fA-F-]{36}', value):
                    return value
    except OSError:
        pass
    return None


def codex_session_history(job_folder, step_id, max_hops=16):
    """Find a resumable session in this job or an earlier retry in its chain."""
    jobs_root = job_folder.parent.resolve()
    current = job_folder
    visited = set()
    for _ in range(max_hops):
        if current.name in visited or current.name in ('', '.', '..'):
            break
        visited.add(current.name)
        try:
            if current.is_symlink() or not current.resolve().is_relative_to(jobs_root):
                break
            manifest = json.loads((current / 'pipeline.json').read_text(encoding='utf-8'))
            steps = manifest.get('steps', []) if isinstance(manifest, dict) else []
            step = next((item for item in steps if isinstance(item, dict) and item.get('id') == step_id), {})
            session_id = step.get('sessionId') or codex_session_id(current / 'steps' / step_id / 'agent.log')
            session_cwd = step.get('sessionCwd') or str((current / 'steps' / step_id / 'work').resolve())
            if (isinstance(session_id, str) and re.fullmatch(r'[0-9a-fA-F-]{36}', session_id)
                    and Path(session_cwd).is_dir() and not Path(session_cwd).is_symlink()):
                return session_id, session_cwd
        except (OSError, ValueError, TypeError):
            pass
        try:
            snapshot = json.loads((current / 'snapshot.json').read_text(encoding='utf-8'))
            job = snapshot.get('job', {}) if isinstance(snapshot, dict) else {}
            parent_id = job.get('resumeJobId') if isinstance(job, dict) else None
            if not isinstance(parent_id, str) or Path(parent_id).name != parent_id:
                break
            current = jobs_root / parent_id
        except (OSError, ValueError, TypeError):
            break
    return None, None


def files(root):
    result = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError('制作目录不允许符号链接: ' + str(path))
        if path.is_file():
            result[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def checkpoint_files(work):
    return {name: files(work / name) for name in ('site', 'books', 'content', 'tools')}


def copy_output(source, target):
    for name in ('site', 'books', 'content', 'tools'):
        dest = target / name
        if dest.exists():
            shutil.rmtree(dest)
        if (source / name).exists():
            shutil.copytree(source / name, dest)


def safe_tree(root):
    """Refuse recovery copies that could follow a link outside the job."""
    if root.is_symlink() or not root.is_dir():
        return False
    return not any(path.is_symlink() for path in root.rglob('*'))


def resume_digest(inputs, previous_output):
    # Tool source hashes invalidate completed receipts, but should not discard
    # useful partial work when the approved user inputs and prior output match.
    stable = {key: value for key, value in inputs.items() if key != 'tools'}
    return digest({'version': VERSION, 'inputs': stable, 'previousOutput': previous_output})


def visual_asset_hashes(work, package):
    result = {}
    root = work.resolve()
    for character in package.get('characters', []):
        reference = character.get('imageReference')
        if reference:
            path = work / reference
            resolved = path.resolve()
            result[reference] = hashlib.sha256(path.read_bytes()).hexdigest() if resolved.is_relative_to(root) and path.is_file() and not path.is_symlink() else None
    return result


def protected(work, chapter, tier):
    """Shared assets and previously accepted chapters are immutable during chapter jobs."""
    result = {}
    for name, value in files(work / 'site').items():
        parts = Path(name).parts
        if tier in ('scroll', 'explore'):
            protect = 'lib' in parts or 'img' in parts
        else:
            protect = len(parts) < 2 or parts[1] != chapter
        if protect:
            result[name] = value
    return result


class Production:
    def __init__(self, flow, pid, state, folder, brief, prompt):
        self.flow, self.pid, self.state = flow, pid, state
        self.folder, self.work, self.brief, self.prompt = folder, folder / 'work', brief, prompt
        self.path = folder / 'pipeline.json'
        self.data = {'version': VERSION, 'jobId': state['job']['id'], 'steps': [], 'completedChapters': [], 'updatedAt': time.time()}
        self.previous = None
        self.rebuild_pilot = False
        resume = state['job'].get('resumeJobId', '')
        if resume and Path(resume).name == resume:
            candidate = folder.parent / resume
            try:
                manifest = json.loads((candidate / 'pipeline.json').read_text())
                if manifest.get('version') == VERSION:
                    self.previous = (candidate, manifest)
            except (OSError, ValueError):
                pass

    def save(self):
        from workflow import atomic_json
        self.data['updatedAt'] = time.time()
        atomic_json(self.path, self.data)

    def merge_runtime_metadata(self, record):
        try:
            saved = json.loads(self.path.read_text(encoding='utf-8'))
            runtime = next(item for item in saved['steps'] if item.get('id') == record['id'])
        except (OSError, ValueError, KeyError, StopIteration):
            return
        for key in ('sessionId', 'sessionCwd'):
            if runtime.get(key):
                record[key] = runtime[key]

    def alive(self):
        job = self.flow.read(self.pid)['job']
        if job['id'] != self.state['job']['id'] or job['status'] != 'running':
            raise ValueError('制作已停止，已验收断点保留')

    def step(self, key, label, inputs, action, chapter=None):
        self.alive()
        base_output = checkpoint_files(self.work)
        token = digest({'version': VERSION, 'inputs': inputs, 'previousOutput': base_output})
        resume_inputs = {**inputs, 'title': self.brief.get('title'),
                         'visualAssetHashes': visual_asset_hashes(self.work, self.brief.get('visualPackage', {}))}
        resume_token = resume_digest(resume_inputs, base_output)
        record = {'id': key, 'label': label, 'chapter': chapter, 'status': 'running', 'startedAt': time.time(),
                  'inputKey': token, 'resumeKey': resume_token, 'baseOutput': base_output}
        self.data['steps'].append(record)
        self.data['activeStep'] = key
        self.save()
        destination = self.folder / 'steps' / key
        destination.mkdir(parents=True, exist_ok=True)
        try:
            if self.previous:
                prior_folder, manifest = self.previous
                prior = next((s for s in manifest['steps'] if s['id'] == key and s.get('inputKey') == token and s['status'] == 'succeeded'), None)
                prior_work = prior_folder / 'steps' / key / 'work'
                try:
                    reusable = prior and prior.get('output') == checkpoint_files(prior_work) and any(prior['output'].values())
                except (OSError, ValueError):
                    reusable = False
                if reusable:
                    copy_output(prior_work, self.work)
                    shutil.copytree(prior_work, destination / 'work')
                    record.update(status='succeeded', reusedFrom=manifest['jobId'], output=prior['output'], finishedAt=time.time())
                    if chapter:
                        self.data['completedChapters'].append(chapter)
                    self.save()
                    return
                failed = next((s for s in reversed(manifest['steps']) if s['id'] == key and s.get('status') in ('failed', 'running')), None)
                failed_work = prior_folder / 'steps' / key / 'work'
                can_resume = bool(failed and safe_tree(failed_work))
                if can_resume and failed.get('resumeKey'):
                    can_resume = failed['resumeKey'] == resume_token
                elif can_resume:
                    # Older receipts predate resumeKey. Require the job snapshot and
                    # every relevant user-owned input recorded in it to be unchanged.
                    try:
                        old_state = json.loads((prior_folder / 'snapshot.json').read_text())
                        old_request = json.loads((failed_work / 'request.json').read_text())
                        old_visual = old_state.get('contract', {}).get('artifacts', {}).get('visualPackage', {}).get('package')
                        new_visual = self.state.get('contract', {}).get('artifacts', {}).get('visualPackage', {}).get('package')
                        can_resume = all(old_state.get(field) == self.state.get(field)
                                         for field in ('plan', 'intake', 'sources', 'chapterAudioStatus'))
                        can_resume = can_resume and old_visual == new_visual
                        can_resume = can_resume and all(old_request.get(field) == self.brief.get(field)
                                                        for field in ('title', 'tier', 'language', 'visualPackage', 'feedback'))
                        old_job = old_state.get('job', {})
                        current_job = self.state.get('job', {})
                        can_resume = can_resume and old_job.get('feedback', '') == self.brief.get('feedback', '')
                        can_resume = can_resume and old_job.get('feedbackImages', []) == current_job.get('feedbackImages', [])
                        for asset in old_request.get('narrationAssets', []):
                            for field in ('audio', 'timing'):
                                old_file, new_file = failed_work / asset[field], self.work / asset[field]
                                if not old_file.is_file() or not new_file.is_file() or new_file.is_symlink() or hashlib.sha256(old_file.read_bytes()).digest() != hashlib.sha256(new_file.read_bytes()).digest():
                                    can_resume = False
                        for character in self.brief.get('visualPackage', {}).get('characters', []):
                            reference = character.get('imageReference')
                            if reference:
                                old_file, new_file = failed_work / reference, self.work / reference
                                if not old_file.is_file() or not new_file.is_file() or hashlib.sha256(old_file.read_bytes()).digest() != hashlib.sha256(new_file.read_bytes()).digest():
                                    can_resume = False
                        old_feedback = failed_work / 'revision-feedback/images'
                        new_feedback = self.work / 'revision-feedback/images'
                        can_resume = can_resume and files(old_feedback) == files(new_feedback) if old_feedback.exists() or new_feedback.exists() else can_resume
                    except (OSError, ValueError, TypeError):
                        can_resume = False
                if can_resume and failed.get('baseOutput') is not None:
                    can_resume = failed['baseOutput'] == base_output
                if can_resume:
                    # The failed candidate is isolated from accepted work. Resume it
                    # in a new job directory, retaining generated files and request context.
                    shutil.copytree(failed_work, destination / 'work')
                    session_id = failed.get('sessionId')
                    session_cwd = failed.get('sessionCwd')
                    if not session_id:
                        session_id, session_cwd = codex_session_history(prior_folder, key)
                    elif not session_cwd:
                        session_cwd = str(failed_work.resolve())
                    record.update(resumedFrom=manifest['jobId'],
                                  resumeMode='session' if session_id and session_cwd else 'files')
                    if session_id and session_cwd:
                        record.update(sessionId=session_id, sessionCwd=session_cwd)
                    else:
                        record['resumeReason'] = '此断点没有可恢复的 Codex 会话，只恢复了已写入文件。'
                    self.save()
                else:
                    shutil.copytree(self.work, destination / 'work', ignore=shutil.ignore_patterns('.git', '__pycache__', '.venv', 'node_modules'))
            else:
                # Candidate changes are isolated. A failed chapter cannot corrupt a checkpoint.
                shutil.copytree(self.work, destination / 'work', ignore=shutil.ignore_patterns('.git', '__pycache__', '.venv', 'node_modules'))
            action(destination)
            self.alive()
            record['output'] = checkpoint_files(destination / 'work')
            copy_output(destination / 'work', self.work)
            self.merge_runtime_metadata(record)
            record.update(status='succeeded', finishedAt=time.time())
            if chapter:
                self.data['completedChapters'].append(chapter)
            self.save()
        except Exception as exc:
            self.merge_runtime_metadata(record)
            record.update(status='failed', error=str(exc), finishedAt=time.time())
            self.save()
            raise

    def agent(self, destination, request, instructions, seconds):
        from workflow import atomic_json
        atomic_json(destination / 'work' / 'request.json', request)
        resumed = self.data['steps'][-1].get('resumeMode') == 'session'
        if resumed:
            prompt = ('Continue this same failed production step from the existing conversation and files. Do not reread source material, repeat completed analysis, or recreate completed outputs. Verify only the outputs needed for this step and finish what remains.\n\n'
                      'CURRENT HOST STEP (only this scope):\n' + instructions)
        else:
            prompt = self.prompt + '\n\nCURRENT HOST STEP (only this scope):\n' + instructions
        self.flow.production_agent(self.pid, self.state, destination, prompt, seconds)

    def preflight(self):
        missing = [name for name in ('uv', 'node', 'ffprobe', 'ffmpeg') if not shutil.which(name)]
        if missing:
            raise ValueError('制作环境缺少: ' + ', '.join(missing))
        command = ['uv', 'run', '--with', 'playwright==1.58.0', 'python', '-c',
                   'from playwright.sync_api import sync_playwright\nwith sync_playwright() as p:\n b=p.chromium.launch(); b.close()']
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
        if result.returncode:
            raise ValueError('宿主 Chromium 启动失败，制作尚未开始: ' + result.stderr[-1200:])

    def shared_design(self, dest):
        request = copy.deepcopy(self.brief)
        # Cast and sets need the locations/visual needs, not every narration or source PDF.
        request['plan'] = {'characters': self.brief['plan'].get('characters', []),
                           'chapters': [{'title': c['title'], 'visual': c['visual']} for c in self.brief['plan']['chapters']]}
        request['rebuildPilot'] = self.rebuild_pilot
        request.pop('narrationAssets', None)
        request.pop('sources', None)
        self.agent(dest, request, 'Prepare ONLY the reusable design declarations for every planned chapter. Create one book scaffold, books/<slug>/art/cast-recipe.json, books/<slug>/art/sets.js and books/<slug>/shared-kit.md. The cast recipe must cut the supplied selected character references into named articulated parts for cast_assets.py; use the exact cast IDs and imageReference files from request.json. sets.js contains only deterministic set drawing functions; the host will bake it. Name exact rig IDs, set names, layer order, props and audio filenames in shared-kit.md. Do not run bake_sets.py or cast_assets.py, do not produce chapters, narration or audio, do not launch browsers, and do not explore tools. Keep accepted chapters byte-identical unless request.rebuildPilot is true. Replace cover template metadata with the actual title. This step must finish with only these small, reviewable declarations.', 300)

    def cast(self, dest):
        from workflow import output_book
        from cast_assets import bake
        book = output_book(dest / 'work')
        recipe = dest / 'work' / 'books' / book.name / 'art' / 'cast-recipe.json'
        package = self.brief.get('visualPackage', {})
        selected = [c for c in package.get('characters', []) if c.get('imageReference')]
        if not selected:
            return
        if not recipe.is_file():
            raise ValueError('共享设计缺少角色切片配方 cast-recipe.json')
        sources = {}
        for character in selected:
            image = dest / 'work' / character['imageReference']
            if not image.is_file():
                raise ValueError('角色造型参考图缺失: ' + character['imageReference'])
            sources[character['castAssetId']] = {'path': image, 'concept': character['selectedConcept'], 'name': character['name']}
        out = book / 'img' / 'cut'
        if out.exists():
            shutil.rmtree(out)
        bindings = bake(json.loads(recipe.read_text()), sources, out)
        (out / 'recipe.json').write_text(recipe.read_text(), encoding='utf-8')
        (out / 'bindings.json').write_text(json.dumps(bindings, ensure_ascii=False, indent=2), encoding='utf-8')

    def shared_validate(self, dest, original, manifests):
        if self.brief['task'] == 'continue' and not self.rebuild_pilot:
            updated = files(dest / 'work' / 'site')
            for name, value in original.items():
                if name in manifests:
                    current = json.loads((dest / 'work' / 'site' / name).read_text().split('=', 1)[1].strip().rstrip(';'))
                    if any(current.get(k) != v for k, v in manifests[name].items()):
                        raise ValueError('共享包改动了已确认的场景层级')
                elif updated.get(name) != value:
                    raise ValueError('共享包改动了已确认的样片素材: ' + name)
        from workflow import output_book
        from cast_assets import validate
        book = output_book(dest / 'work')
        validate(book, self.brief.get('visualPackage', {}), self.flow.folder(self.pid))
        if not (dest / 'work' / 'books' / book.name / 'shared-kit.md').is_file():
            raise ValueError('共享制作包缺少角色、场景和素材清单')

    def shared_snapshot(self):
        original = files(self.work / 'site')
        sketches = {p.relative_to(self.work): p.read_bytes() for p in (self.work / 'books').glob('*/art/sets.js')}
        manifests = {}
        for name in original:
            if name.endswith('/img/sets/sets.js'):
                manifests[name] = json.loads((self.work / 'site' / name).read_text().split('=', 1)[1].strip().rstrip(';'))
        return original, sketches, manifests

    def bake(self, dest, original_sketches=None):
        from workflow import SKILL, output_book
        book = output_book(dest / 'work')
        sets = dest / 'work' / 'books' / book.name / 'art/sets.js'
        if sets.is_file():
            command = ['uv', 'run', '--with', 'playwright==1.58.0', '--with', 'pillow', 'python', str(SKILL / 'scripts/bake_sets.py'), str(sets), str(book)]
            previous = (original_sketches or {}).get(sets.relative_to(dest / 'work'))
            if previous is not None and previous != sets.read_bytes() and (self.brief['task'] != 'continue' or self.rebuild_pilot):
                # The native baker skips existing sets by default. Changed sketches in
                # a revision must explicitly rebake them rather than show stale art.
                script = "const fs=require('fs'),vm=require('vm'),c={window:{}};vm.createContext(c);vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),c,{timeout:1000});process.stdout.write(JSON.stringify(Object.keys(c.window.SETS)));"
                names = subprocess.run(['node', '-e', script, str(sets)], capture_output=True, text=True, timeout=10, check=True)
                command.extend(json.loads(names.stdout))
            result = subprocess.run(command, cwd=dest / 'work', capture_output=True, text=True, timeout=180)
            (dest / 'bake.log').write_text(result.stdout + result.stderr)
            if result.returncode:
                raise ValueError('宿主场景烘焙失败: ' + result.stderr[-1000:])

    def chapter(self, number, dest):
        chapter_id = f'ch{number:02d}'
        request = copy.deepcopy(self.brief)
        request['chapterNumber'] = number
        request['plan'] = {'summary': self.brief['plan'].get('summary', ''), 'characters': self.brief['plan'].get('characters', []),
                           'chapters': [self.brief['plan']['chapters'][number - 1]]}
        request['narrationAssets'] = [self.brief['narrationAssets'][number - 1]]
        request.pop('sources', None)
        plan_dir = dest / 'work' / 'shot-plans'
        plan_dir.mkdir(exist_ok=True)
        shot_file = plan_dir / (chapter_id + '.json')
        plan_before = checkpoint_files(dest / 'work')
        self.data['steps'][-1]['phase'] = 'shotplan'
        self.save()
        self.agent(dest, request, f'Plan ONLY chapter {number}, not the rest of the book. Read the shared-kit.md. Write shot-plans/{chapter_id}.json as an array of objects with scene, shot, framing, motion, transition, motivation, start, end; times are seconds in this chapter audio. Cover the full narration duration, specify action and causal continuity, select existing sets/cast IDs. Do not change any site/, books/, content/ or tools/ files in this planning step. No browser or audio generation.', 240)
        if checkpoint_files(dest / 'work') != plan_before:
            raise ValueError('分镜规划步骤修改了制作文件，未保存此版本')
        if not shot_file.is_file():
            raise ValueError(f'第 {number} 章未写入逐镜头计划')
        shots = json.loads(shot_file.read_text())
        timing = json.loads((dest / 'work' / request['narrationAssets'][0]['timing']).read_text())
        duration = timing.get('dur', timing.get('duration'))
        if not isinstance(shots, list) or not shots:
            raise ValueError('逐镜头计划为空')
        end = 0
        for shot in shots:
            if not isinstance(shot, dict) or any(not shot.get(k) for k in ('scene', 'shot', 'framing', 'motion', 'transition', 'motivation')):
                raise ValueError('逐镜头计划缺少镜头、动作或叙事依据')
            start, stop = shot.get('start'), shot.get('end')
            if type(start) not in (float, int) or type(stop) not in (float, int) or not math.isfinite(start) or not math.isfinite(stop) or abs(start - end) > .25 or stop <= start:
                raise ValueError('逐镜头时间线不连续')
            end = stop
        if duration and abs(end - duration) > .6:
            raise ValueError('分镜总时长与已对齐旁白不一致')
        self.data['steps'][-1]['phase'] = 'authoring'
        self.save()
        before = protected(dest / 'work', chapter_id, self.brief['tier'])
        self.agent(dest, request, f'Implement ONLY chapter {number} ({chapter_id}), from shot-plans/{chapter_id}.json and shared-kit.md. Read only the relevant tier reference and relevant engine API. Use the supplied chapter audio and timings exactly; no TTS regeneration. Reuse the baked shared cast/sets/audio; shared site assets and ALL other chapter pages are immutable. For scroll/explore increment the single page with only this chapter/section; preserve earlier sections. Do not modify cover/navigation here. Do not run browser tools; the host independently runs lint and Chromium after this step. Write a chapter report; do not implement any other chapter.', 900)
        if protected(dest / 'work', chapter_id, self.brief['tier']) != before:
            raise ValueError(f'第 {number} 章修改了共享素材或其他已确认章节，未保存此版本')
        self.data['steps'][-1]['phase'] = 'checks'
        self.save()
        (dest / 'result.txt').write_text(f'第 {number} 章制作与验收')
        def progress(phase):
            self.data['steps'][-1]['phase'] = phase
            self.save()
        for attempt in range(2):
            self.data['steps'][-1]['validationAttempt'] = attempt + 1
            self.save()
            try:
                self.flow.check_artifact(self.pid, self.state, dest, chapter=chapter_id, progress=progress)
                break
            except ValueError as exc:
                if attempt:
                    raise
                request['acceptanceFailure'] = str(exc)[-3000:]
                progress('repair')
                self.agent(dest, request, f'Host acceptance rejected ONLY chapter {number}. Read request.json.acceptanceFailure and fix this chapter only. The shared kit, all other chapters and cover/navigation remain immutable. No browser tools; the host will rerun acceptance. Do not regenerate audio or change approved narration.', 420)
                if protected(dest / 'work', chapter_id, self.brief['tier']) != before:
                    raise ValueError('修复步骤改动了共享素材或其他章节，未保存此版本')

    def director(self, dest):
        evidence = dest / 'work/review-evidence'
        evidence.mkdir(exist_ok=True)
        for path in sorted(self.folder.glob('*.png')):
            shutil.copyfile(path, evidence / path.name)
        shutil.copyfile(self.folder / 'runtime-check.json', evidence / 'runtime-check.json')
        from workflow import atomic_json
        request = {'title': self.brief['title'], 'language': self.brief['language'], 'tier': self.brief['tier'],
                   'plan': {**self.brief['plan'], 'chapters': self.brief['plan']['chapters'][:self.data['totalChapters']]},
                   'visualPackage': self.brief['visualPackage'], 'evidenceDirectory': 'review-evidence', 'feedback': self.brief['feedback']}
        before = checkpoint_files(dest / 'work')
        self.agent(dest, request, 'Act as the independent director reviewing the delivered candidate, not as its author. Do not alter production files. Read ONLY request.json, the relevant core/review.md guidance, review-evidence/runtime-check.json, and inspect actual screenshot images in review-evidence. Compare selected character reference images, scene composition, prop occlusion, shot-to-shot causal continuity, narration/storyboard and verified timing. Review this produced scope only. Technical checks alone are not director approval. Write director-review.json as {"passed":boolean,"summary":string,"findings":[{"chapter":integer,"shot":string,"severity":"blocking"|"suggestion","description":string}]}. Each finding must cite a concrete visible frame or exact shot/code evidence. No invented defects. passed must be false if any blocking issue exists. State limits of sampled-frame review in summary. Do not launch browsers or produce new art/audio/chapters.', 300)
        if checkpoint_files(dest / 'work') != before:
            raise ValueError('导演审查改动了制作文件，审查结果无效')
        path = dest / 'work/director-review.json'
        if not path.is_file():
            raise ValueError('导演审查没有生成结构化审查报告')
        report = json.loads(path.read_text())
        if type(report.get('passed')) is not bool or not isinstance(report.get('summary'), str) or not report['summary'].strip() or not isinstance(report.get('findings'), list):
            raise ValueError('导演审查报告格式无效')
        for finding in report['findings']:
            if (not isinstance(finding, dict) or finding.get('severity') not in ('blocking', 'suggestion')
                    or type(finding.get('chapter')) is not int or not 1 <= finding['chapter'] <= self.data['totalChapters']
                    or not isinstance(finding.get('description'), str) or not finding['description'].strip()):
                raise ValueError('导演审查问题缺少章节或具体证据')
            finding['status'] = 'open'
        if any(f['severity'] == 'blocking' for f in report['findings']):
            report['passed'] = False
        atomic_json(path, report)

    def run(self):
        from workflow import atomic_json
        self.data['totalChapters'] = len(self.brief['plan']['chapters']) if self.brief['task'] == 'continue' or (self.brief['task'] == 'revise' and self.state.get('artifact', {}).get('scope') == 'complete') else 1
        self.save()
        record = {'id': 'preflight', 'label': 'preflight', 'status': 'running', 'startedAt': time.time()}
        self.data['steps'].append(record)
        self.data['activeStep'] = 'preflight'
        self.save()
        try:
            self.preflight()
            record.update(status='succeeded', finishedAt=time.time())
        except Exception as exc:
            record.update(status='failed', error=str(exc), finishedAt=time.time())
            self.save()
            raise
        self.save()
        # Tool/code changes invalidate receipts just like changed user inputs do.
        from workflow import ROOT, SKILL
        tools = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in [ROOT / 'studio/production.py', ROOT / 'studio/runtime_check.py', ROOT / 'studio/cast_assets.py', ROOT / 'studio/workflow.py', *sorted((ROOT / 'engine').rglob('*.js')), *sorted((SKILL / 'scripts').glob('*.py'))]}
        shared_inputs = {'title': self.brief['title'], 'visual': self.brief['visualPackage'], 'tier': self.brief['tier'], 'language': self.brief['language'], 'tools': tools}
        if self.brief['task'] == 'continue':
            try:
                self.step('pilot', 'pilot', {**shared_inputs, 'artifact': self.state['artifact']['verification']},
                          lambda dest: self.flow.check_artifact(self.pid, self.state, dest, chapter='ch01'), chapter=1)
            except ValueError as exc:
                if '宿主浏览器验收不可用' in str(exc) or '未写入验收证据' in str(exc):
                    raise
                self.alive()
                # Legacy approvals do not prove today's selected-cast/runtime contract.
                # Build a new candidate; never overwrite the original approved job.
                self.rebuild_pilot = True
                self.data['rebuildPilot'] = True
                self.data['steps'][-1]['status'] = 'needs-rebuild'
                self.save()
        shared_inputs = {**shared_inputs, 'locations': [c['visual'] for c in self.brief['plan']['chapters']], 'feedback': self.brief['feedback'], 'rebuildPilot': self.rebuild_pilot}
        original, original_sketches, manifests = self.shared_snapshot()
        self.step('shared-design', 'shared_design', shared_inputs, self.shared_design)
        self.step('shared-cast', 'shared_cast', {'visual': self.brief['visualPackage']}, self.cast)
        self.step('shared-bake', 'shared_bake', {'sets': files(self.work / 'books')}, lambda dest: self.bake(dest, original_sketches))
        self.step('shared-validate', 'shared_validate', {'visual': self.brief['visualPackage'], 'task': self.brief['task'], 'rebuildPilot': self.rebuild_pilot}, lambda dest: self.shared_validate(dest, original, manifests))
        first = 2 if self.brief['task'] == 'continue' and not self.rebuild_pilot else 1
        for number in range(first, self.data['totalChapters'] + 1):
            asset = self.brief['narrationAssets'][number - 1]
            inputs = {**shared_inputs, 'chapter': self.brief['plan']['chapters'][number - 1], 'number': number,
                      'feedback': self.brief['feedback'], 'feedbackImages': files(self.work / 'revision-feedback'),
                      'audio': hashlib.sha256((self.work / asset['audio']).read_bytes()).hexdigest(),
                      'timing': json.loads((self.work / asset['timing']).read_text())}
            self.step(f'ch{number:02d}', 'chapter', inputs, lambda dest, n=number: self.chapter(n, dest), chapter=number)
        def assemble(dest):
            before = files(dest / 'work' / 'site')
            request = {k: v for k, v in self.brief.items() if k not in ('sources', 'narrationAssets', 'visualPackage')}
            request['plan'] = {'chapters': [{'title': c['title']} for c in self.brief['plan']['chapters'][:self.data['totalChapters']]]}
            self.agent(dest, request, 'Assemble cover and contents/navigation ONLY for the completed chapters. Preserve all chapter HTML, scripts, audio, images and shared engine files byte-identical. Update books/<slug>/chapters.md and final credits. Do not author new scenes, audio or animation. No browser tools.', 240)
            after = files(dest / 'work' / 'site')
            for name in set(before) | set(after):
                parts = Path(name).parts
                # Covers, contents and navigation pages at book root may change.
                if len(parts) > 2 and before.get(name) != after.get(name):
                    raise ValueError('整书装配修改了已验收的章节或共享素材: ' + name)
        self.step('assembly', 'assembly', {'chapters': self.data['totalChapters']}, assemble)
        self.data['activeStep'] = 'acceptance'
        final = {'id': 'acceptance', 'label': 'acceptance', 'status': 'running', 'startedAt': time.time()}
        self.data['steps'].append(final)
        self.save()
        try:
            (self.folder / 'result.txt').write_text(('旧样片不符合当前验收，已保留原版并重建新候选版本。\n' if self.rebuild_pilot else '') + '已逐章制作并通过宿主验收；完成章节: ' + ', '.join(map(str, self.data['completedChapters'])))
            result = self.flow.check_artifact(self.pid, self.state, self.folder)
            final.update(status='succeeded', finishedAt=time.time())
            self.save()
        except Exception as exc:
            final.update(status='failed', error=str(exc), finishedAt=time.time())
            self.save()
            raise
        self.step('director', 'director', {'technicalEvidence': json.loads((self.folder / 'runtime-check.json').read_text())}, self.director)
        report = json.loads((self.folder / 'steps/director/work/director-review.json').read_text())
        report['artifactFingerprint'] = result['artifact']['verification']['fingerprint']
        atomic_json(self.folder / 'director-review.json', report)
        result['artifact']['directorReport'] = report
        result['artifact']['report'] += '\n\n' + report['summary']
        for finding in report['findings']:
            result['artifact']['report'] += f"\n第 {finding['chapter']} 章: {finding['description']}"
        contract = copy.deepcopy(self.state['contract'])
        contract['artifacts']['directorReview'].update(status='ready' if report['passed'] else 'needs-revision', report=report, findings=report['findings'], updatedAt=time.time())
        contract['artifacts']['revisionFindings'].update(status='ready' if report['passed'] else 'needs-revision', items=report['findings'])
        result['contract'] = contract
        return result
