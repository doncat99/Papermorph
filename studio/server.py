"""Run the local Papermorph authoring studio."""
import argparse
import base64
import hashlib
import html
import json
import mimetypes
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import urllib.parse
import zipfile
import threading
from http.server import SimpleHTTPRequestHandler
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

def load_project_env():
    """Load the local Studio environment without adding a dotenv dependency."""
    env_file = ROOT / '.env'
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key, value = key.strip(), value.strip()
        if key and value and key not in os.environ:
            os.environ[key] = value.strip('"\'')

load_project_env()

from projects import ProjectStore
from workflow import Workflow
from workflow_contract import set_artifact, validate_visual_package
from audio_alignment import align_audio
from character_concepts import concept_mime, concept_path, generate_character_concepts, save_character_image

STORE = ProjectStore(Path.home() / '.papermorph-studio' / 'projects')
FLOW = Workflow(STORE)
UPLOAD = re.compile(r'^[0-9a-f]{24}\.(?:png|jpg|jpeg|webp|mp3|wav|m4a)$')
_SCENE_AUDIO_LOCKS = {}
_SCENE_AUDIO_LOCKS_GUARD = threading.Lock()
_SCENE_AUDIO_STATUS_LOCK = threading.RLock()


def _scene_audio_lock(project_id, fingerprint, scene_key):
    key = (project_id, fingerprint, scene_key)
    with _SCENE_AUDIO_LOCKS_GUARD:
        return _SCENE_AUDIO_LOCKS.setdefault(key, threading.Lock())


def _scene_audio_progress(project_id, state):
    storyboard = state.get('approvedStoryboard')
    if not isinstance(storyboard, dict) or not isinstance(storyboard.get('scenes'), list):
        return {'status': 'missing', 'storyboardFingerprint': None, 'completed': 0, 'total': 0, 'scenes': []}
    fingerprint = hashlib.sha256(str(storyboard.get('content', '')).encode('utf-8')).hexdigest()
    if storyboard.get('fingerprint') != fingerprint or not (storyboard.get('approvedAt') or storyboard.get('status') == 'approved'):
        return {'status': 'blocked', 'storyboardFingerprint': fingerprint, 'completed': 0,
                'total': len(storyboard['scenes']), 'scenes': [], 'error': '正式分镜尚未批准或已变化'}
    records = _load_scene_audio_status(project_id, fingerprint)
    scenes = []
    for scene in storyboard['scenes']:
        if not isinstance(scene, dict):
            continue
        key = f"{scene.get('chapter')}:{scene.get('sceneId')}"
        record = records.get(key) if isinstance(records.get(key), dict) else {}
        scenes.append({'chapter': scene.get('chapter'), 'sceneId': scene.get('sceneId'),
                       'title': scene.get('title', ''), 'status': record.get('status', 'pending'),
                       'stage': record.get('stage', ''), 'completedLines': record.get('completedLines', 0),
                       'totalLines': record.get('totalLines', len(scene.get('lines') or [])),
                       'error': record.get('error', ''), 'duration': record.get('duration'),
                       'audio': record.get('audio'), 'timing': record.get('timing'),
                       'updatedAt': record.get('updatedAt')})
    completed = sum(item['status'] == 'complete' for item in scenes)
    failed = sum(item['status'] == 'failed' for item in scenes)
    running = sum(item['status'] == 'running' for item in scenes)
    manifest = state.get('sceneSoundManifest') or {}
    ready = (manifest.get('storyboardFingerprint') == fingerprint
             and state.get('sceneSoundManifestStatus') == 'aligned')
    status = 'aligned' if ready else 'failed' if failed else 'running' if running else 'partial' if completed else 'pending'
    return {'status': status, 'storyboardFingerprint': fingerprint, 'completed': completed,
            'failed': failed, 'running': running, 'total': len(scenes), 'scenes': scenes,
            'manifestStatus': state.get('sceneSoundManifestStatus', 'missing')}


def require_cast_design_package(state):
    """Return a usable cast package only when it matches the approved story."""
    if not state.get('planApproved'):
        raise ValueError('请先确认故事包，再生成或上传角色定型图')
    plan = state.get('plan') or {}
    characters = plan.get('characters') or []
    if not characters:
        raise ValueError('当前故事没有已确认的人物，无法制作人物定型图')
    artifact = (state.get('contract') or {}).get('artifacts', {}).get('visualPackage') or {}
    package = artifact.get('package')
    if artifact.get('status') not in ('ready', 'approved') or not isinstance(package, dict):
        raise ValueError('当前故事还没有可审阅的角色设定，请先生成角色造型基础')
    try:
        return validate_visual_package(package, characters)
    except (TypeError, ValueError) as exc:
        raise ValueError('角色设定与当前故事不一致，请重新生成角色造型基础：' + str(exc)) from exc


def workflow_tts_workspace(project_id, language):
    """Keep Papermorph's per-beat TTS cache across failed Studio requests."""
    folder = FLOW.folder(project_id) / '.tts-work'
    output = folder / 'audio'
    output.mkdir(parents=True, exist_ok=True)
    return folder / f'narration.{language}.json', output


def _atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temp, path)


def _approved_storyboard(state):
    storyboard = state.get('approvedStoryboard')
    if not isinstance(storyboard, dict) or not isinstance(storyboard.get('content'), str):
        raise ValueError('正式分镜尚未生成并批准，不能制作逐场声音')
    fingerprint = hashlib.sha256(storyboard['content'].encode('utf-8')).hexdigest()
    if storyboard.get('fingerprint') != fingerprint or not (storyboard.get('approvedAt') or storyboard.get('status') == 'approved'):
        raise ValueError('正式分镜尚未批准或指纹已失效，不能制作逐场声音')
    scenes = storyboard.get('scenes')
    if not isinstance(scenes, list) or not scenes:
        raise ValueError('已批准分镜缺少可制作的 scene/line 数据')
    return storyboard


def _scene_audio_status_path(project_id, fingerprint):
    return FLOW.folder(project_id) / 'narration' / 'scenes' / '.status' / f'{fingerprint}.json'


def _load_scene_audio_status(project_id, fingerprint):
    path = _scene_audio_status_path(project_id, fingerprint)
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _update_scene_audio_status(project_id, fingerprint, key, replacement=None, **updates):
    """Atomically merge one scene receipt without losing another scene's update."""
    with _SCENE_AUDIO_STATUS_LOCK:
        path = _scene_audio_status_path(project_id, fingerprint)
        statuses = _load_scene_audio_status(project_id, fingerprint)
        current = dict(statuses.get(key) or {})
        if replacement is not None:
            current = dict(replacement)
        current.update(updates)
        statuses[key] = current
        _atomic_json(path, statuses)
        return current


def _native_scene_audio(project_id, state, scene, engine, voice, voice_map=None):
    """Run Papermorph's native line TTS -> mouths.py -> join.py --words chain.

    Work files are durable and keyed by approved storyboard fingerprint so tts.py's
    per-line cache survives retries. Final scene assets are only replaced after all
    native steps and duration/timing checks have succeeded.
    """
    storyboard = _approved_storyboard(state)
    fingerprint = storyboard['fingerprint']
    chapter = scene.get('chapter')
    scene_id = scene.get('sceneId')
    lines = scene.get('lines')
    if type(chapter) is not int or chapter < 1 or not isinstance(scene_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', scene_id):
        raise ValueError('批准分镜中的章节或 scene ID 无效')
    if not isinstance(lines, list) or not lines:
        raise ValueError(f'{scene_id} 没有正式台词行，不能生成 scene audio')
    clean_lines = []
    seen = set()
    for line in lines:
        if (not isinstance(line, dict) or not isinstance(line.get('lineId'), str)
                or not re.fullmatch(r'[A-Za-z0-9_-]+', line['lineId']) or line['lineId'] in seen
                or not isinstance(line.get('text'), str) or not line['text'].strip()):
            raise ValueError(f'{scene_id} 的台词必须有唯一 line ID 和非空文本')
        speaker = line.get('speakerId')
        if speaker is not None and (not isinstance(speaker, str) or not re.fullmatch(r'cast-\d{2}', speaker)):
            raise ValueError(f'{scene_id}/{line["lineId"]} 的 speaker ID 必须是稳定角色 ID')
        seen.add(line['lineId'])
        clean_lines.append({'lineId': line['lineId'], 'speakerId': speaker, 'text': line['text'].strip()})

    language = state.get('intake', {}).get('language', 'en')
    if engine not in ('edge', 'kokoro'):
        raise ValueError('逐场 TTS 请选择 Edge 或 Kokoro')
    if engine == 'kokoro' and language != 'en':
        raise ValueError('Kokoro 逐词时间目前仅支持英文，请选择 Edge')
    if not isinstance(voice, str) or not voice.strip():
        raise ValueError('缺少有效的 TTS 声音')
    selected_voices = voice_map if isinstance(voice_map, dict) else {}
    speaker_ids = {line['speakerId'] for line in clean_lines if line['speakerId']}
    voices = {speaker_id: str(selected_voices.get(speaker_id) or voice).strip() for speaker_id in speaker_ids}
    beats = {}
    for line in clean_lines:
        beat = line['lineId']
        beats[beat] = ({'speaker': line['speakerId'], 'text': line['text']}
                       if line['speakerId'] else line['text'])

    project_root = FLOW.folder(project_id)
    work = project_root / '.scene-audio-work' / fingerprint / f'ch{chapter:02d}' / scene_id
    work.mkdir(parents=True, exist_ok=True)
    source = work / f'narration.{language}.json'
    output = work / 'audio'
    output.mkdir(exist_ok=True)
    spec = {'engine': engine, 'voice': voice, 'rate': '+0%', 'beats': beats}
    if voices:
        spec['voices'] = {speaker: {'voice': value, 'rate': '+0%'} for speaker, value in voices.items()}
    _atomic_json(source, spec)

    status_path = _scene_audio_status_path(project_id, fingerprint)
    key = f'{chapter}:{scene_id}'
    with _SCENE_AUDIO_STATUS_LOCK:
        record = dict((_load_scene_audio_status(project_id, fingerprint).get(key) or {}))
    input_hash = hashlib.sha256(json.dumps({'lines': clean_lines, 'engine': engine, 'voices': voices or {'default': voice}},
                                           ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    final_root = project_root / 'narration' / 'scenes' / f'ch{chapter:02d}' / scene_id
    final_audio = final_root / f'{scene_id}.mp3'
    final_timing = final_root / f'{scene_id}.json'
    if (record.get('status') == 'complete' and record.get('inputHash') == input_hash
            and record.get('storyboardFingerprint') == fingerprint and final_audio.is_file() and final_timing.is_file()):
        try:
            timing = json.loads(final_timing.read_text(encoding='utf-8'))
            if timing.get('alignment') == 'aligned' and timing.get('storyboardFingerprint') == fingerprint:
                return record
        except (OSError, ValueError):
            pass

    _update_scene_audio_status(project_id, fingerprint, key, {
        'chapter': chapter, 'sceneId': scene_id, 'status': 'running', 'stage': 'tts',
        'completedLines': 0, 'totalLines': len(clean_lines), 'storyboardFingerprint': fingerprint,
        'inputHash': input_hash, 'updatedAt': __import__('time').time()})
    command_prefix = ['uv', 'run'] + (['--python', '3.12', '--with', 'kokoro'] if engine == 'kokoro' else ['--with', 'edge-tts'])
    try:
        commands = [
            ('tts', command_prefix + ['python', str(ROOT / '.claude/skills/papermorph/scripts/tts.py'), str(source), str(output)]),
            ('mouths', ['uv', 'run', 'python', str(ROOT / '.claude/skills/papermorph/scripts/mouths.py'), str(source), str(output)]),
            ('join', ['uv', 'run', 'python', str(ROOT / '.claude/skills/papermorph/scripts/join.py'), str(output),
                      f'{scene_id}=' + ','.join(line['lineId'] for line in clean_lines), '--words', str(source)]),
        ]
        for stage, command in commands:
            _update_scene_audio_status(project_id, fingerprint, key,
                                       stage=stage, updatedAt=__import__('time').time())
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=3600)
            if result.returncode:
                raise ValueError((result.stderr or result.stdout).strip()[-3000:] or f'原生 {stage} 失败')
            if stage == 'tts':
                cache_path = source.with_suffix('.timings.json')
                cache = json.loads(cache_path.read_text(encoding='utf-8')) if cache_path.is_file() else {}
                if any(not (output / f"{line['lineId']}.mp3").is_file() or not (cache.get(line['lineId']) or {}).get('words') for line in clean_lines):
                    raise ValueError('Papermorph TTS 未为每条正式台词生成音频和逐词时间')
                _update_scene_audio_status(project_id, fingerprint, key,
                                           completedLines=len(clean_lines), updatedAt=__import__('time').time())

        cache = json.loads(source.with_suffix('.timings.json').read_text(encoding='utf-8'))
        shots_text = (output / 'shots.js').read_text(encoding='utf-8')
        match = re.search(rf'^TIMINGS\.{re.escape(scene_id)} = (\{{.*\}});$', shots_text, re.MULTILINE)
        if not match:
            raise ValueError('Papermorph join.py 未写出 scene timing')
        joined = json.loads(match.group(1))
        words = []
        parts = joined.get('parts') or {}
        for line in clean_lines:
            entry = cache.get(line['lineId']) or {}
            part_start = parts.get(line['lineId'])
            if type(part_start) not in (int, float):
                raise ValueError(f"join.py timing 缺少台词 {line['lineId']} 的 scene 起点")
            lag = entry.get('lag', 0.12 if engine == 'edge' else 0)
            for at, word in entry.get('words') or []:
                words.append({'time': round(part_start + at + lag, 3), 'word': str(word)})
        words.sort(key=lambda item: item['time'])
        if not words:
            raise ValueError('Papermorph join.py 没有可用的逐词时间')
        if re.sub(r'\s+', ' ', ''.join(w['word'] for w in words)).casefold() == '':
            raise ValueError('Papermorph join.py 的逐词时间为空')
        joined_audio = output / f'{scene_id}.mp3'
        probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(joined_audio)],
                               capture_output=True, text=True, timeout=30)
        if probe.returncode or not joined_audio.is_file() or joined_audio.stat().st_size == 0:
            raise ValueError('Papermorph join.py 未生成有效 joined scene audio')
        duration = float(probe.stdout.strip())
        if duration <= 0 or abs(duration - float(joined.get('dur', 0))) > 0.08:
            raise ValueError('joined audio 实际时长与 Papermorph scene timing 不一致')
        final_root.mkdir(parents=True, exist_ok=True)
        staged_audio = final_audio.with_suffix('.mp3.tmp')
        staged_timing = final_timing.with_suffix('.json.tmp')
        shutil.copyfile(joined_audio, staged_audio)
        timing_payload = {'version': 1, 'alignment': 'aligned', 'method': f'papermorph:{engine}',
                          'storyboardFingerprint': fingerprint, 'duration': duration,
                          'timing': {'alignment': 'aligned', 'method': f'papermorph:{engine}', 'dur': duration,
                                     'words': words, 'parts': parts, 'cues': joined.get('cues', []),
                                     'mouthsFile': str((output / 'mouths.js').relative_to(work))}}
        # The workflow validator reads `timing` as this object and checks exact line text.
        _atomic_json(staged_timing, timing_payload)
        os.replace(staged_audio, final_audio)
        os.replace(staged_timing, final_timing)
        record = {'chapter': chapter, 'sceneId': scene_id, 'status': 'complete', 'stage': 'complete',
                  'completedLines': len(clean_lines), 'totalLines': len(clean_lines),
                  'storyboardFingerprint': fingerprint, 'inputHash': input_hash,
                  'audio': final_audio.relative_to(project_root / 'narration' / 'scenes').as_posix(),
                  'timing': final_timing.relative_to(project_root / 'narration' / 'scenes').as_posix(),
                  'duration': duration, 'audioBytes': final_audio.stat().st_size, 'updatedAt': __import__('time').time()}
        _update_scene_audio_status(project_id, fingerprint, key, replacement=record)
        return record
    except Exception as exc:
        _update_scene_audio_status(project_id, fingerprint, key,
                                   status='failed', stage=record.get('stage', 'unknown'),
                                   error=str(exc), updatedAt=__import__('time').time())
        raise


def _start_scene_audio(project_id, state, scene, engine, voice, voices, lock):
    """Run one native scene job off the request thread; progress is durable."""
    def worker():
        try:
            _native_scene_audio(project_id, state, scene, engine, voice, voices)
            current = FLOW.read(project_id)
            storyboard = _approved_storyboard(current)
            fingerprint = storyboard['fingerprint']
            statuses = _load_scene_audio_status(project_id, fingerprint)
            if all((statuses.get(f"{item.get('chapter')}:{item.get('sceneId')}") or {}).get('status') == 'complete'
                   for item in storyboard['scenes'] if isinstance(item, dict)):
                manifest_scenes = []
                for item in storyboard['scenes']:
                    entry = statuses[f"{item['chapter']}:{item['sceneId']}"]
                    manifest_scenes.append({'chapter': item['chapter'], 'sceneId': item['sceneId'],
                                            'lines': item['lines'], 'audio': entry['audio'], 'timing': entry['timing']})
                FLOW.update(project_id, 'scene-sound-manifest', {
                    'manifest': {'version': 2, 'storyboardFingerprint': fingerprint, 'scenes': manifest_scenes}})
        except Exception:
            # _native_scene_audio persists the concrete failure receipt.
            pass
        finally:
            lock.release()
    threading.Thread(target=worker, name=f'papermorph-scene-audio-{scene.get("sceneId")}', daemon=True).start()


def _zip_tree(root, archive, prefix='', exclude=None):
    root = Path(root).resolve()
    excluded = {Path(item).resolve() for item in (exclude or ())}
    for file in sorted(root.rglob('*')):
        if file.is_symlink():
            raise ValueError('交付目录包含符号链接')
        if file.is_file() and file.resolve() not in excluded:
            archive.write(file, Path(prefix) / file.relative_to(root))


def _run_native(command, label, timeout=1800):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f'{label}执行失败: {exc}') from exc
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()[-2000:]
        raise ValueError(f'{label}执行失败: {detail}')
    return result


DELIVERY_FORMATS_BY_TIER = {
    # Reader-paced pages are validated and delivered by their native kits;
    # they have no engine clock or chapter export bridge.
    'scroll': frozenset({'static'}),
    'explore': frozenset({'static'}),
    # Engine-backed tiers can use Papermorph's native renderer/exporter.
    'picture': frozenset({'static', 'mp4', 'srt'}),
    'documentary': frozenset({'static', 'mp4', 'srt'}),
    'shorts': frozenset({'static', 'mp4', 'srt'}),
    # Learning packaging is a course capability, not a universal book export.
    'lesson': frozenset({'static', 'mp4', 'srt', 'scorm', 'item-bank'}),
}


def delivery_formats_for_tier(tier):
    """Return only delivery formats supported by the native tier contract."""
    return DELIVERY_FORMATS_BY_TIER.get(tier, frozenset())


def build_delivery_bundle(project, state, formats):
    """Build a truthful, self-describing delivery archive using Papermorph tools."""
    if not isinstance(formats, list) or not formats:
        formats = ['static']
    # Unknown/legacy tiers fail closed; never infer course capabilities and
    # accidentally offer SCORM or item banks to an unrelated book type.
    tier = (state.get('intake') or {}).get('tier')
    allowed = delivery_formats_for_tier(tier)
    if not allowed:
        raise ValueError('作品类型缺失或不受支持，无法确定可用交付格式')
    unknown = [item for item in formats if item not in allowed]
    if unknown:
        raise ValueError('不支持的交付格式（当前作品类型不支持）: ' + ', '.join(unknown))
    formats = list(dict.fromkeys(formats))
    base = FLOW.require_verified(project['id'], state)
    book = base.resolve()
    site_root = book.parent
    work_root = book.parent.parent
    slug = book.name
    delivery = Path(tempfile.mkdtemp(prefix='papermorph-delivery-'))
    statuses = {}
    try:
        if 'static' in formats:
            static = delivery / 'static-book.zip'
            with zipfile.ZipFile(static, 'w', zipfile.ZIP_DEFLATED) as archive:
                _zip_tree(book, archive)
            statuses['static'] = {'status': 'ready', 'file': static.name, 'bytes': static.stat().st_size}

        chapters = sorted(p.parent.name for p in book.glob('ch[0-9][0-9]/index.html'))
        if ('mp4' in formats or 'srt' in formats) and not chapters:
            raise ValueError('成品没有可导出的章节')
        if 'mp4' in formats or 'srt' in formats:
            export_dir = delivery / 'video'
            export_dir.mkdir()
            class QuietHandler(SimpleHTTPRequestHandler):
                def log_message(self, *_args):
                    pass
            http = ThreadingHTTPServer(('127.0.0.1', 0), lambda *args, **kwargs: QuietHandler(*args, directory=str(site_root), **kwargs))
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                url = f'http://127.0.0.1:{http.server_port}/'
                for chapter in chapters:
                    _run_native(['uv', 'run', '--with', 'playwright==1.58.0', '--with', 'numpy', 'python',
                                 str(ROOT / '.claude/skills/papermorph/scripts/export.py'), chapter,
                                 '--url', url + slug + '/', '--out', str(export_dir), '--captions'],
                                f'{chapter} MP4/SRT ', timeout=1800)
            finally:
                http.shutdown()
                thread.join(timeout=5)
            for chapter in chapters:
                mp4 = export_dir / f'{chapter}.mp4'
                srt = export_dir / f'{chapter}.srt'
                if 'mp4' in formats and not mp4.is_file():
                    raise ValueError(f'{chapter} MP4 未生成')
                if 'srt' in formats and not srt.is_file():
                    raise ValueError(f'{chapter} SRT 未生成')
            if 'mp4' in formats:
                statuses['mp4'] = {'status': 'ready', 'files': [f'video/{c}.mp4' for c in chapters]}
            if 'srt' in formats:
                statuses['srt'] = {'status': 'ready', 'files': [f'video/{c}.srt' for c in chapters]}

        if 'scorm' in formats:
            scorm_dir = delivery / 'scorm'
            scorm_dir.mkdir()
            _run_native([sys.executable, str(ROOT / '.claude/skills/papermorph/scripts/scorm.py'), str(book),
                         '--version', '2004', '--title', project['title'], '--out', str(scorm_dir)], 'SCORM ', timeout=600)
            files = sorted(scorm_dir.glob('*.zip'))
            if not files:
                raise ValueError('SCORM 未生成 ZIP')
            _run_native(['uv', 'run', '--with', 'playwright==1.58.0', 'python',
                         str(ROOT / '.claude/skills/papermorph/assets/scorm/test/check_scorm.py'), str(files[0])],
                        'SCORM 模拟 LMS 验收 ', timeout=600)
            statuses['scorm'] = {'status': 'ready', 'file': f'scorm/{files[0].name}',
                                 'validation': 'mock-lms-session-completion-resume'}

        if 'item-bank' in formats:
            banks = sorted((work_root / 'books' / slug / 'items').glob('ch*.items.json'))
            if not banks:
                statuses['item-bank'] = {'status': 'not_applicable', 'reason': '成品没有经过审核的 items/chNN.items.json 题库'}
            else:
                item_dir = delivery / 'item-bank'
                item_dir.mkdir()
                outputs = []
                for bank in banks:
                    out = item_dir / (bank.stem + '.js')
                    _run_native([sys.executable, str(ROOT / '.claude/skills/papermorph/scripts/items.py'), str(bank), str(out)], f'{bank.name} item bank ')
                    shutil.copy2(bank, item_dir / bank.name)
                    outputs.append(f'item-bank/{out.name}')
                statuses['item-bank'] = {'status': 'ready', 'files': outputs}

        manifest = {'version': 1, 'projectId': project['id'], 'title': project['title'], 'slug': slug,
                    'sourceFingerprint': state['artifact']['verification']['fingerprint'], 'formats': statuses}
        (delivery / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        total = delivery / 'delivery.zip'
        with zipfile.ZipFile(total, 'w', zipfile.ZIP_DEFLATED) as archive:
            # The archive is created inside the staging directory; exclude it
            # from its own input so delivery remains finite and reproducible.
            _zip_tree(delivery, archive, exclude=(total,))
        return total.read_bytes(), manifest
    finally:
        shutil.rmtree(delivery, ignore_errors=True)


def build(project, destination, allow_missing_audio=False):
    scenes = project['scenes']
    if not scenes:
        raise ValueError('请至少添加一个分镜')
    dest = Path(destination)
    (dest / 'ch01' / 'audio' / 'en').mkdir(parents=True)
    shutil.copytree(ROOT / 'engine', dest / 'lib', dirs_exist_ok=True)
    assets = STORE.path(project['id']).parent / 'assets'
    (dest / 'ch01' / 'img').mkdir()
    beats = []
    timings = {}
    for scene in scenes:
        sid = scene['id']
        if not sid.isalnum():
            raise ValueError('无效分镜 ID')
        image = scene.get('image', '')
        if image:
            source = assets / image
            if not UPLOAD.fullmatch(image) or not source.is_file():
                raise ValueError('缺少图片素材: ' + image)
            shutil.copyfile(source, dest / 'ch01' / 'img' / image)
        audio = assets / (sid + '.mp3')
        meta = assets / (sid + '.json')
        if scene.get('narration', '').strip() and audio.exists() and meta.exists():
            data = json.loads(meta.read_text())
            if data.get('text') != scene.get('narration', ''):
                if not allow_missing_audio:
                    raise ValueError('旁白已修改，请重新生成音频: ' + scene.get('title', sid))
                timings[sid] = {'dur': 4, 'marks': {}, 'cues': [], 'silent': True}
            else:
                if data.get('timing', {}).get('alignment') != 'aligned' and not allow_missing_audio:
                    raise ValueError('旁白尚未完成逐词对齐: ' + scene.get('title', sid))
                shutil.copyfile(audio, dest / 'ch01' / 'audio' / 'en' / (sid + '.mp3'))
                timings[sid] = data['timing']
        elif scene.get('narration', '').strip() and not allow_missing_audio:
            raise ValueError('缺少旁白音频: ' + scene.get('title', sid))
        else:
            timings[sid] = {'dur': 4, 'marks': {}, 'cues': [], 'silent': True}
        beats.append({'id': sid, 'title': scene.get('title', ''), 'image': image, 'text': scene.get('visual', ''), 'motion': scene.get('motion', 'still')})
    safe = lambda value: json.dumps(value, ensure_ascii=False).replace('<', '\\u003c')
    (dest / 'ch01' / 'audio' / 'en' / 'timings.js').write_text('window.TIMINGS = ' + safe(timings) + ';', encoding='utf-8')
    page = '''<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BOOK</title><link rel="stylesheet" href="../lib/engine.css"><link rel="expect" href="#bar" blocking="render"></head><body><script src="../lib/engine.js"></script><script src="audio/en/timings.js"></script><script>const CHAPTER={number:1,title:TITLE,language:'en',film:true,lead:false}; const data=DATA; const BEATS=data.map(b=>({id:b.id,title:b.title,run:(m,D)=>{const p=panel(0); if(b.image){const g=G(p,{x:800,y:375,o:b.motion==='fade'?0:1});mk('image',{href:'img/'+b.image,x:-560,y:-325,width:1120,height:650,preserveAspectRatio:'xMidYMid meet'},g);if(b.motion==='fade')show(g,0,.7);if(b.motion==='push')tw(g,{s:1.07},0,Math.max(D,.8));} if(b.text) {const lines=b.text.match(/.{1,42}/gu)||[]; lines.slice(0,3).forEach((line,i)=>T(p,line,{x:800,y:745+i*48,size:36,anchor:'middle'}));}}})); boot();</script></body></html>'''
    page = page.replace('BOOK', html.escape(project['title'])).replace('TITLE', safe(project['title'])).replace('DATA', safe(beats))
    (dest / 'ch01' / 'index.html').write_text(page, encoding='utf-8')
    (dest / 'index.html').write_text('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=ch01/">', encoding='utf-8')


class Handler(BaseHTTPRequestHandler):
    def local_request(self):
        host = self.headers.get('Host', '')
        origin = self.headers.get('Origin')
        allowed = (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')
        return host in allowed and (not origin or origin in tuple('http://' + item for item in allowed))

    def respond(self, status, data, content_type='application/json'):
        if isinstance(data, (dict, list)):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        # Sandboxed books have an opaque origin; expose only their static files.
        if status == 200 and self.path.startswith('/generated/'):
            self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        size = int(self.headers.get('Content-Length', 0))
        if size < 1 or size > 40_000_000:
            raise ValueError('请求为空或文件超过 40 MB')
        return json.loads(self.rfile.read(size))

    def do_GET(self):
        try:
            path = urllib.parse.urlsplit(self.path).path
            isolated_asset = (path.startswith('/generated/') and self.headers.get('Origin') == 'null'
                              and self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'))
            if not self.local_request() and not isolated_asset:
                return self.respond(403, {'error': '无效来源'})
            if path == '/api/projects':
                return self.respond(200, STORE.list())
            if path == '/api/runner':
                return self.respond(200, FLOW.available())
            if path.startswith('/api/workflow/'):
                return self.respond(200, FLOW.read(path.rsplit('/', 1)[-1]))
            scene_audio_match = re.fullmatch(r'/api/workflow-scene-audio/([0-9a-f]{32})', path)
            if scene_audio_match:
                project_id = scene_audio_match.group(1)
                state = FLOW.read(project_id)
                return self.respond(200, _scene_audio_progress(project_id, state))
            concept_match = re.fullmatch(r'/api/workflow-concept/([0-9a-f]{32})/([0-9a-f]{32})(?:\.(?:png|jpe?g|webp))?', path)
            if concept_match:
                project_id, image_id = concept_match.groups()
                FLOW.read(project_id)
                image = concept_path(FLOW.folder(project_id), image_id)
                return self.respond(200, image.read_bytes(), concept_mime(image))
            workflow_audio_match = re.fullmatch(r'/api/workflow-audio/([0-9a-f]{32})/(\d{2})\.mp3', path)
            if workflow_audio_match:
                project_id, chapter_number = workflow_audio_match.groups()
                state = FLOW.read(project_id)
                index = int(chapter_number) - 1
                statuses = state.get('chapterAudioStatus') or []
                if index < 0 or index >= len(statuses) or not statuses[index].get('audio'):
                    raise ValueError('本章旁白尚未生成或对齐')
                audio = FLOW.folder(project_id) / 'narration' / f'chapter-{chapter_number}.mp3'
                return self.respond(200, audio.read_bytes(), 'audio/mpeg')
            if path.startswith('/api/job-log/'):
                project_id = path.rsplit('/', 1)[-1]
                return self.respond(200, {'log': FLOW.log(project_id), 'activity': FLOW.activity(project_id)})
            if path.startswith('/api/assets/'):
                assets = STORE.path(path.rsplit('/', 1)[-1]).parent / 'assets'
                return self.respond(200, sorted(p.name for p in assets.glob('*') if p.is_file() and p.suffix in ('.png', '.jpg', '.jpeg', '.webp') and UPLOAD.fullmatch(p.name)))
            if path.startswith('/api/status/'):
                project = STORE.load(path.rsplit('/', 1)[-1])
                assets = STORE.path(project['id']).parent / 'assets'
                statuses = {}
                for scene in project['scenes']:
                    meta = assets / (scene['id'] + '.json')
                    audio = assets / (scene['id'] + '.mp3')
                    try:
                        data = json.loads(meta.read_text()) if audio.is_file() else {}
                        statuses[scene['id']] = data.get('text') == scene['narration'] and audio.is_file()
                    except (OSError, ValueError):
                        statuses[scene['id']] = False
                return self.respond(200, statuses)
            if path.startswith('/api/project/'):
                return self.respond(200, STORE.load(path.rsplit('/', 1)[-1]))
            if path.startswith('/generated/'):
                parts = path.split('/')
                base = FLOW.artifact(parts[2]).resolve()
                target = (base / '/'.join(parts[3:])).resolve()
                if not target.is_relative_to(base):
                    raise ValueError('无效路径')
                if target.is_dir():
                    target /= 'index.html'
            elif path.startswith('/asset/'):
                parts = path.split('/')
                if len(parts) != 4 or not UPLOAD.fullmatch(parts[3]):
                    raise ValueError('无效素材路径')
                target = STORE.path(parts[2]).parent / 'assets' / parts[3]
            elif path.startswith('/preview/'):
                parts = path.split('/')
                project_id = parts[2]
                base = STORE.path(project_id).parent / 'preview'
                target = (base / '/'.join(parts[3:])).resolve()
                if not target.is_relative_to(base.resolve()):
                    raise ValueError('无效路径')
                if target.is_dir():
                    target /= 'index.html'
            else:
                static = {'/': 'index.html', '/index.html': 'index.html', '/studio.css': 'studio.css', '/studio.js': 'studio.js', '/workflow-ui.js': 'workflow-ui.js', '/i18n.js': 'i18n.js', '/branding/ontoscience-symbol.svg': 'branding/ontoscience-symbol.svg', '/branding/ontoscience-lockup-horizontal.svg': 'branding/ontoscience-lockup-horizontal.svg', '/branding/ontoscience-lockup-vertical.svg': 'branding/ontoscience-lockup-vertical.svg'}
                static['/branding/ontoscience-logo.png'] = 'branding/ontoscience-logo.png'
                static['/captions.js'] = 'captions.js'
                asset_match = re.fullmatch(r'/assets/(visual-styles|visual-character-design|visual-continuity|visual-sound|visual-camera)/([a-z0-9-]+\.(?:svg|webp))', path)
                if asset_match:
                    static[path] = f'assets/{asset_match.group(1)}/{asset_match.group(2)}'
                if path not in static:
                    raise ValueError('未知页面')
                target = HERE / static[path]
                target = target.resolve()
                if not target.is_relative_to(HERE):
                    raise ValueError('无效路径')
            content = target.read_bytes()
            if path.startswith(('/generated/', '/preview/')) and target.suffix == '.html':
                bridge = '<script>' + (HERE / 'caption-bridge.js').read_text() + '</script>'
                content += bridge.encode('utf-8')
            self.respond(200, content, mimetypes.guess_type(target.name)[0] or 'application/octet-stream')
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            self.respond(404, {'error': str(exc)})

    def do_POST(self):
        try:
            if not self.local_request() or self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                return self.respond(403, {'error': '无效来源或内容类型'})
            data = self.body()
            if not isinstance(data, dict):
                raise ValueError('请求必须是对象')
            path = self.path
            if path == '/api/projects':
                return self.respond(200, STORE.create(data.get('title', '')))
            project = STORE.load(data['projectId'])
            if path == '/api/workflow':
                return self.respond(200, FLOW.update(project['id'], data.get('action'), data))
            if path == '/api/workflow-scene-audio':
                state = FLOW.read(project['id'])
                storyboard = _approved_storyboard(state)
                engine = data.get('engine')
                language = state.get('intake', {}).get('language', 'en')
                if engine not in ('edge', 'kokoro'):
                    raise ValueError('请选择 Edge 或 Kokoro 作为逐场声音引擎')
                if engine == 'kokoro' and language != 'en':
                    raise ValueError('Kokoro 的逐词时间目前仅支持英文，请改用 Edge')
                scene_id = data.get('sceneId')
                if not isinstance(scene_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', scene_id):
                    raise ValueError('scene ID 无效')
                try:
                    chapter = int(data.get('chapter'))
                except (TypeError, ValueError):
                    chapter = None
                matches = [item for item in storyboard['scenes']
                           if isinstance(item, dict) and item.get('sceneId') == scene_id
                           and (chapter is None or item.get('chapter') == chapter)]
                if len(matches) != 1:
                    if not matches:
                        raise ValueError('scene 不属于当前已批准分镜')
                    raise ValueError('已批准分镜存在重复 scene ID，无法安全生成声音')
                scene = matches[0]
                if scene is None:
                    raise ValueError('scene 不属于当前已批准分镜')
                if type(scene.get('chapter')) is not int or not 1 <= scene['chapter'] <= len((state.get('plan') or {}).get('chapters') or []):
                    raise ValueError('scene 章节编号无效')
                default_voice = ('af_heart' if engine == 'kokoro' else
                                 'zh-CN-XiaoxiaoNeural' if language == 'zh' else 'en-US-JennyNeural')
                voice = data.get('voice') or state.get('intake', {}).get('voice') or default_voice
                if not isinstance(voice, str) or not voice.strip() or len(voice) > 160:
                    raise ValueError('TTS voice 无效')
                voices = data.get('voices')
                if voices is not None and (not isinstance(voices, dict) or len(voices) > 100
                                           or any(not isinstance(key, str) or not isinstance(value, str)
                                                  or len(key) > 80 or not value.strip() or len(value) > 160
                                                  for key, value in voices.items())):
                    raise ValueError('角色声音映射无效')
                fingerprint = storyboard['fingerprint']
                scene_key = f"{scene.get('chapter')}:{scene_id}"
                lock = _scene_audio_lock(project['id'], fingerprint, scene_key)
                if not lock.acquire(blocking=False):
                    raise ValueError(f'{scene_id} 正在生成，请稍后查看进度')
                _start_scene_audio(project['id'], state, scene, engine, voice, voices, lock)
                return self.respond(202, {'accepted': True,
                                          'progress': _scene_audio_progress(project['id'], FLOW.read(project['id']))})
            if path == '/api/character-image':
                character_name = data.get('characterName')
                state = FLOW.read(project['id'])
                package = require_cast_design_package(state)
                if not isinstance(character_name, str) or not any(item.get('name') == character_name for item in package.get('characters', [])):
                    raise ValueError('角色不属于当前项目，请刷新页面后重试')
                raw = base64.b64decode(data.get('data', ''), validate=True)
                extension = Path(data.get('name', '')).suffix.lower()
                image_id = save_character_image(FLOW.folder(project['id']), raw, extension)
                updated = json.loads(json.dumps(package))
                character = next(item for item in updated['characters'] if item.get('name') == character_name)
                character['conceptCandidates'] = list(dict.fromkeys([*(character.get('conceptCandidates') or []), image_id]))[-12:]
                character['selectedConcept'] = image_id
                character['designStatus'] = 'pending'
                return self.respond(200, FLOW.update(project['id'], 'visual-edit', {'visualPackage': updated}))
            if path == '/api/character-concepts':
                state = FLOW.read(project['id'])
                artifact = state.get('contract', {}).get('artifacts', {}).get('visualPackage', {})
                package = require_cast_design_package(state)
                character_name = data.get('characterName')
                character = next((item for item in package.get('characters', []) if item.get('name') == character_name), None)
                if not character:
                    raise ValueError('角色不属于当前项目，请刷新页面后重试')
                feedback = data.get('feedback', '')
                if feedback:
                    state = FLOW.update(project['id'], 'character-design-feedback', {
                        'characterName': character_name, 'feedback': feedback,
                    })
                    package = state['contract']['artifacts']['visualPackage']['package']
                    character = next(item for item in package['characters'] if item['name'] == character_name)
                image_ids = generate_character_concepts(
                    FLOW.folder(project['id']), character, package.get('style', ''), feedback=feedback,
                )
                updated = json.loads(json.dumps(package))
                target = next(item for item in updated['characters'] if item['name'] == character_name)
                candidates = list(target.get('conceptCandidates') or [])
                target['conceptCandidates'] = (candidates + image_ids)[-12:]
                target['designStatus'] = 'changes_requested' if feedback else 'pending'
                result = FLOW.update(project['id'], 'visual-edit', {'visualPackage': updated})
                return self.respond(200, result)
            if path == '/api/workflow-audio-batch':
                state = FLOW.read(project['id'])
                chapters = (state.get('plan') or {}).get('chapters') or []
                engine = data.get('engine', '')
                language = state.get('intake', {}).get('language', 'en')
                if engine not in ('edge', 'kokoro'):
                    raise ValueError('请先选择 Edge 或 Kokoro 作为全书旁白方式')
                if engine == 'kokoro' and language != 'en':
                    raise ValueError('Kokoro 的逐词时间目前仅支持英文，请改用 Edge')
                statuses = state.get('chapterAudioStatus') or []
                replace_completed = data.get('replaceCompleted') is True
                pending = [index for index, chapter in enumerate(chapters)
                           if chapter.get('narration', '').strip()
                           and (replace_completed or not (index < len(statuses) and statuses[index].get('audio')))]
                if not pending:
                    return self.respond(200, state)
                voice = data.get('voice') or state.get('intake', {}).get('voice') or ('af_heart' if engine == 'kokoro' else 'zh-CN-XiaoxiaoNeural' if language == 'zh' else 'en-US-JennyNeural')
                source, output = workflow_tts_workspace(project['id'], language)
                beats = {f'ch{index + 1:02d}': chapters[index]['narration'].strip() for index in pending}
                source.write_text(json.dumps({'engine': engine, 'voice': voice, 'rate': '+0%', 'beats': beats}, ensure_ascii=False), encoding='utf-8')
                command = ['uv', 'run'] + (['--python', '3.12', '--with', 'kokoro'] if engine == 'kokoro' else ['--with', 'edge-tts'])
                command += ['python', str(ROOT / '.claude/skills/papermorph/scripts/tts.py'), str(source), str(output)]
                result = subprocess.run(command, capture_output=True, text=True, timeout=3600)
                if result.returncode:
                    raise ValueError((result.stderr or result.stdout)[-2000:] or f'{engine} 旁白生成失败')
                cache = json.loads(source.with_suffix('.timings.json').read_text(encoding='utf-8'))
                generated = []
                for index in pending:
                    chapter_id = f'ch{index + 1:02d}'
                    entry = cache.get(chapter_id) or {}
                    words = entry.get('words') or []
                    audio_path = output / f'{chapter_id}.mp3'
                    if not words or not audio_path.is_file():
                        raise ValueError(f'第 {index + 1} 章没有生成有效音频和逐词时间')
                    timing = {key: entry[key] for key in ('dur', 'marks', 'cues', 'words') if key in entry}
                    timing.update(alignment='aligned', method=engine)
                    generated.append((index, chapters[index]['narration'].strip(), audio_path.read_bytes(), timing))
                target_dir = FLOW.folder(project['id']) / 'narration'
                target_dir.mkdir(parents=True, exist_ok=True)
                for index, narration, audio_bytes, timing in generated:
                    target_audio = target_dir / f'chapter-{index + 1:02d}.mp3'
                    staged = target_audio.with_suffix('.mp3.tmp')
                    staged.write_bytes(audio_bytes)
                    os.replace(staged, target_audio)
                    target_audio.with_suffix('.json').write_text(json.dumps({'text': narration, 'timing': timing}, ensure_ascii=False), encoding='utf-8')
                for index, *_ in generated:
                    state = FLOW.update(project['id'], 'chapter-audio', {'chapterIndex': index})
                return self.respond(200, state)
            if path == '/api/workflow-audio':
                state = FLOW.read(project['id'])
                chapters = (state.get('plan') or {}).get('chapters') or []
                try:
                    index = int(data.get('chapterIndex'))
                except (TypeError, ValueError) as exc:
                    raise ValueError('章节编号无效') from exc
                if index < 0 or index >= len(chapters):
                    raise ValueError('章节不存在')
                narration = chapters[index].get('narration', '').strip()
                if not narration:
                    raise ValueError('本章没有旁白文本')
                engine = data.get('engine', '')
                language = state.get('intake', {}).get('language', 'en')
                voice = data.get('voice') or state.get('intake', {}).get('voice') or ('af_heart' if engine == 'kokoro' else 'zh-CN-XiaoxiaoNeural' if language == 'zh' else 'en-US-JennyNeural')
                target_dir = FLOW.folder(project['id']) / 'narration'
                target_dir.mkdir(parents=True, exist_ok=True)
                chapter_id = f'ch{index + 1:02d}'
                target_audio = target_dir / f'chapter-{index + 1:02d}.mp3'
                target_meta = target_audio.with_suffix('.json')
                if engine in ('edge', 'kokoro'):
                    if engine == 'kokoro' and language != 'en':
                        raise ValueError('Kokoro 的逐词时间目前仅支持英文，请改用 Edge')
                    source, output = workflow_tts_workspace(project['id'], language)
                    source.write_text(json.dumps({'engine': engine, 'voice': voice, 'rate': '+0%', 'beats': {chapter_id: narration}}, ensure_ascii=False), encoding='utf-8')
                    command = ['uv', 'run'] + (['--python', '3.12', '--with', 'kokoro'] if engine == 'kokoro' else ['--with', 'edge-tts'])
                    command += ['python', str(ROOT / '.claude/skills/papermorph/scripts/tts.py'), str(source), str(output)]
                    result = subprocess.run(command, capture_output=True, text=True, timeout=900)
                    if result.returncode:
                        raise ValueError((result.stderr or result.stdout)[-2000:] or f'{engine} 旁白生成失败')
                    cache = json.loads(source.with_suffix('.timings.json').read_text(encoding='utf-8'))
                    entry = cache.get(chapter_id) or {}
                    words = entry.get('words') or []
                    if not words or not (output / f'{chapter_id}.mp3').is_file():
                        raise ValueError('语音引擎没有返回音频和逐词时间')
                    timing = {key: entry[key] for key in ('dur', 'marks', 'cues', 'words') if key in entry}
                    timing.update(alignment='aligned', method=engine)
                    audio_bytes = (output / f'{chapter_id}.mp3').read_bytes()
                elif data.get('data'):
                    name = data.get('name', '')
                    ext = Path(name).suffix.lower()
                    if ext not in ('.mp3', '.wav', '.m4a'):
                        raise ValueError('请选择 MP3、WAV 或 M4A 录音')
                    try:
                        raw = base64.b64decode(data['data'], validate=True)
                    except (ValueError, TypeError) as exc:
                        raise ValueError('录音文件数据无效') from exc
                    if not raw or len(raw) > 25_000_000:
                        raise ValueError('录音为空或超过 25 MB')
                    with tempfile.TemporaryDirectory() as temp:
                        tmp = Path(temp)
                        uploaded = tmp / ('source' + ext)
                        uploaded.write_bytes(raw)
                        probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nokey=1:noprint_wrappers=1', str(uploaded)], capture_output=True, text=True, timeout=30)
                        if probe.returncode:
                            raise ValueError('无法读取录音时长，请检查音频文件')
                        duration = float(probe.stdout.strip() or '0')
                        if not 0 < duration <= 3600:
                            raise ValueError('录音时长无效')
                        normalized = tmp / 'narration.mp3'
                        converted = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(uploaded), '-codec:a', 'libmp3lame', '-b:a', '96k', str(normalized)], capture_output=True, timeout=120)
                        if converted.returncode:
                            raise ValueError('录音转码失败，请检查 ffmpeg 和音频文件')
                        timing = align_audio(normalized, narration, duration)
                        audio_bytes = normalized.read_bytes()
                else:
                    raise ValueError('请选择 Edge、Kokoro，或上传一段录音')
                staged = target_audio.with_suffix('.mp3.tmp')
                staged.write_bytes(audio_bytes)
                os.replace(staged, target_audio)
                target_meta.write_text(json.dumps({'text': narration, 'timing': timing}, ensure_ascii=False), encoding='utf-8')
                return self.respond(200, FLOW.update(project['id'], 'chapter-audio', {'chapterIndex': index}))
            if path == '/api/job':
                return self.respond(200, FLOW.start(project['id'], data.get('kind'), data.get('feedback', ''), data.get('feedbackImages', []), data.get('returnStage')))
            if path == '/api/generated-export':
                state = FLOW.read(project['id'])
                if not state.get('artifactApproved') or state.get('job', {}).get('status') != 'succeeded':
                    raise ValueError('请先确认当前成品')
                requested = data.get('formats', ['static'])
                archive, manifest = build_delivery_bundle(project, state, requested)
                state = FLOW.read(project['id'])
                state = set_artifact(state, 'delivery', 'ready', formats=manifest['formats'], fingerprint=manifest['sourceFingerprint'])
                state['contract']['stage'] = 'delivery'
                FLOW.write(project['id'], state)
                return self.respond(200, archive, 'application/zip')
            assets = STORE.path(project['id']).parent / 'assets'
            assets.mkdir(exist_ok=True)
            if path == '/api/save':
                project = data['project']
                if project.get('id') != data['projectId']:
                    raise ValueError('项目 ID 不匹配')
                STORE.save(project)
                return self.respond(200, {'ok': True})
            if path == '/api/upload':
                raw = base64.b64decode(data['data'], validate=True)
                ext = Path(data['name']).suffix.lower()
                if ext not in ('.png', '.jpg', '.jpeg', '.webp', '.mp3', '.wav', '.m4a'):
                    raise ValueError('不支持的文件格式')
                if len(raw) > 25_000_000:
                    raise ValueError('素材超过 25 MB')
                if ext == '.png' and not raw.startswith(b'\x89PNG\r\n\x1a\n') or ext in ('.jpg', '.jpeg') and not raw.startswith(b'\xff\xd8') or ext == '.webp' and not (raw.startswith(b'RIFF') and raw[8:12] == b'WEBP'):
                    raise ValueError('图片内容与扩展名不符')
                name = hashlib.sha256(raw).hexdigest()[:24] + ext
                (assets / name).write_bytes(raw)
                return self.respond(200, {'name': name})
            if path == '/api/upload-audio':
                scene = next(s for s in project['scenes'] if s['id'] == data['sceneId'])
                name = data['name']
                if not UPLOAD.fullmatch(name) or Path(name).suffix not in ('.mp3', '.wav', '.m4a'):
                    raise ValueError('无效音频素材')
                source = assets / name
                if not source.is_file():
                    raise ValueError('音频素材不存在')
                sid = scene['id']
                result = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nokey=1:noprint_wrappers=1', str(source)], capture_output=True, text=True, timeout=30, check=True)
                duration = float(result.stdout.strip())
                if not 0 < duration <= 3600:
                    raise ValueError('音频时长无效')
                with tempfile.NamedTemporaryFile(dir=assets, suffix='.mp3', delete=False) as file:
                    staged = Path(file.name)
                try:
                    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(source), '-codec:a', 'libmp3lame', '-b:a', '96k', str(staged)], capture_output=True, timeout=120, check=True)
                    timing = align_audio(staged, scene['narration'], duration)
                    os.replace(staged, assets / (sid + '.mp3'))
                    (assets / (sid + '.json')).write_text(json.dumps({'text': scene['narration'], 'timing': timing}, ensure_ascii=False))
                finally:
                    staged.unlink(missing_ok=True)
                return self.respond(200, {'ok': True, 'duration': duration, 'alignment': 'aligned', 'method': timing['method']})
            if path == '/api/voice':
                scene = next(s for s in project['scenes'] if s['id'] == data['sceneId'])
                engine = data['engine']
                if engine not in ('edge', 'kokoro'):
                    raise ValueError('不支持的语音引擎')
                if engine == 'kokoro' and data.get('language') != 'en':
                    raise ValueError('Kokoro 的逐词时间目前仅支持英文')
                sid = scene['id']
                if not sid.isalnum() or not scene.get('narration', '').strip():
                    raise ValueError('分镜 ID 或旁白无效')
                with tempfile.TemporaryDirectory() as temp:
                    tmp = Path(temp)
                    spec = {'engine': engine, 'voice': data['voice'], 'rate': '+0%', 'beats': {sid: scene['narration']}}
                    (tmp / 'narration.en.json').write_text(json.dumps(spec, ensure_ascii=False))
                    cmd = ['uv', 'run'] + (['--python', '3.12', '--with', 'kokoro'] if engine == 'kokoro' else ['--with', 'edge-tts'])
                    cmd += ['python', str(ROOT / '.claude/skills/papermorph/scripts/tts.py'), str(tmp / 'narration.en.json'), str(tmp / 'audio')]
                    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
                    if result.returncode:
                        raise ValueError((result.stderr or result.stdout)[-2000:])
                    cache = json.loads((tmp / 'narration.en.timings.json').read_text())[sid]
                    timing = {k: cache[k] for k in ('dur', 'marks', 'cues')}
                    timing['words'] = cache.get('words', [])
                    timing['alignment'] = 'aligned'
                    timing['method'] = engine
                    shutil.copyfile(tmp / 'audio' / (sid + '.mp3'), assets / (sid + '.mp3'))
                    (assets / (sid + '.json')).write_text(json.dumps({'text': scene['narration'], 'timing': timing}, ensure_ascii=False))
                return self.respond(200, {'ok': True})
            if path in ('/api/preview', '/api/export'):
                with tempfile.TemporaryDirectory() as temp:
                    dest = Path(temp) / 'book'
                    build(project, dest, allow_missing_audio=path == '/api/preview')
                    if path == '/api/preview':
                        preview = STORE.path(project['id']).parent / 'preview'
                        staged = preview.with_name('preview-new')
                        if staged.exists():
                            shutil.rmtree(staged)
                        shutil.copytree(dest, staged)
                        if preview.exists():
                            shutil.rmtree(preview)
                        os.replace(staged, preview)
                        return self.respond(200, {'url': '/preview/' + project['id'] + '/ch01/'})
                    archive = Path(temp) / 'book.zip'
                    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
                        for file in dest.rglob('*'):
                            if file.is_file():
                                z.write(file, file.relative_to(dest))
                    return self.respond(200, archive.read_bytes(), 'application/zip')
            raise ValueError('未知请求')
        except (ValueError, TypeError, KeyError, StopIteration, OSError, subprocess.TimeoutExpired, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
            self.respond(400, {'error': str(exc) or '请求失败'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8768)
    args = parser.parse_args()
    FLOW.recover_interrupted()
    print(f'OntoScience Studio: http://127.0.0.1:{args.port}', flush=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
    finally:
        FLOW.shutdown()
