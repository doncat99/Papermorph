"""Word alignment adapters for uploaded narration recordings.

Generated Edge/Kokoro speech already carries word timings and must not pass
through this module. Upload adapters return the same compact word contract.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path


def _words(text):
    return [word for word in re.findall(r"[\w\u4e00-\u9fff']+", text or '') if word]


def _comparison_words(text):
    """Compare Chinese by character so aligners may segment it differently."""
    return [part.casefold() for word in _words(text)
            for part in (list(word) if re.search(r'[\u4e00-\u9fff]', word) else [word])]


def _normalize(payload, duration, method, expected_text):
    raw = payload.get('words') or payload.get('cues') or []
    aligned = []
    for item in raw:
        if isinstance(item, dict):
            at, word = item.get('start', item.get('time')), item.get('word', item.get('text'))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            at, word = item[0], item[1]
        else:
            continue
        if at is None or not isinstance(word, str) or not word.strip():
            continue
        at = float(at)
        if at < 0 or at > duration:
            raise ValueError('对齐器返回了超出音频时长的时间点')
        aligned.append([round(at, 3), word.strip()])
    if not aligned:
        raise ValueError('对齐器未返回可用的逐词时间')
    aligned.sort(key=lambda item: item[0])
    expected = _comparison_words(expected_text)
    observed = _comparison_words(' '.join(item[1] for item in aligned))
    if observed != expected:
        raise ValueError('录音内容与当前旁白文本不一致，无法确认字幕对齐；请更正文本或重新录制')
    return {'dur': round(duration, 3), 'marks': {}, 'cues': aligned,
            'words': aligned, 'alignment': 'aligned', 'method': method}


def _align_whisper(audio_path, text, duration):
    local_whisper = Path(__file__).resolve().parent.parent / '.venv' / 'bin' / 'whisper'
    executable = shutil.which('whisper') or (str(local_whisper) if local_whisper.is_file() else None)
    if not executable:
        raise ValueError('没有可用的录音文本对齐器。请配置 PAPERMORPH_AUDIO_ALIGNER_COMMAND，或安装 Whisper 适配器。')
    with tempfile.TemporaryDirectory() as temp:
        result = subprocess.run([executable, str(audio_path), '--model', 'tiny', '--output_format', 'json',
                                 '--output_dir', temp, '--word_timestamps', 'True'],
                                capture_output=True, text=True, timeout=900)
        if result.returncode:
            raise ValueError((result.stderr or result.stdout)[-1200:])
        report = Path(temp) / (Path(audio_path).stem + '.json')
        if not report.is_file():
            raise ValueError('录音对齐器没有生成结果文件')
        payload = json.loads(report.read_text())
    words = [word for segment in payload.get('segments', []) for word in segment.get('words', [])]
    return _normalize({'words': words}, duration, 'whisper', text)


def _align_command(audio_path, text, duration):
    """Run a replaceable local adapter using JSON stdin/stdout (no shell)."""
    command = os.environ.get('PAPERMORPH_AUDIO_ALIGNER_COMMAND', '').strip()
    if not command:
        raise ValueError('请配置 PAPERMORPH_AUDIO_ALIGNER_COMMAND 指向录音文本对齐器')
    try:
        result = subprocess.run(shlex.split(command), input=json.dumps({
            'audioPath': str(Path(audio_path).resolve()), 'text': text, 'duration': duration,
        }, ensure_ascii=False), capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f'录音文本对齐器执行失败：{exc}') from exc
    if result.returncode:
        raise ValueError((result.stderr or result.stdout)[-1200:])
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError('录音文本对齐器必须在标准输出返回 JSON') from exc
    return _normalize(payload, duration, 'external-command', text)


def align_audio(audio_path, text, duration):
    """Align uploaded audio to known narration text using a replaceable adapter.

    Set PAPERMORPH_AUDIO_ALIGNER=command and provide
    PAPERMORPH_AUDIO_ALIGNER_COMMAND. The command reads JSON from stdin with
    audioPath/text/duration and prints {"words":[{"start":0.0,"word":"..."}]}
    (or [time, word] pairs) to stdout. `whisper` remains a compatibility adapter.
    """
    if not _words(text):
        return {'dur': round(duration, 3), 'marks': {}, 'cues': [], 'words': [],
                'alignment': 'aligned', 'method': 'empty'}
    adapter = os.environ.get('PAPERMORPH_AUDIO_ALIGNER', '').strip().lower()
    if not adapter:
        adapter = 'command' if os.environ.get('PAPERMORPH_AUDIO_ALIGNER_COMMAND', '').strip() else 'whisper'
    if adapter == 'whisper':
        return _align_whisper(audio_path, text, duration)
    if adapter == 'command':
        return _align_command(audio_path, text, duration)
    raise ValueError(f'未知的录音文本对齐器：{adapter}')
