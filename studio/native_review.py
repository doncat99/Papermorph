"""Run upstream Papermorph tools unchanged; visual findings remain director evidence."""
import subprocess
import sys
import re
import hashlib
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / '.claude/skills/papermorph/scripts'


def tool_fingerprint():
    """Fingerprint the upstream scripts whose output is stored as evidence."""
    names = ('check.py', 'strip.py', 'shot.py', 'still.py', 'playlog.py', 'perf.py',
             'check_blank.py', 'overlap.py', 'explore.py',
             '../assets/templates/scroll/e2e.py')
    digest = hashlib.sha256()
    for name in names:
        path = (SCRIPTS / name).resolve()
        digest.update(name.encode())
        digest.update(b'\0')
        digest.update(path.read_bytes())
    return digest.hexdigest()

_EXPORTED_AUDIO = re.compile(
    r"(?P<path>[^\r\n]+\.mp4):\s*(?P<integrated>-?\d+(?:\.\d+)?)\s+LUFS,\s*"
    r"(?P<true_peak>-?\d+(?:\.\d+)?)\s+dBTP after the AAC encode"
)


def exported_audio_measurement(export_output):
    """Read Papermorph export.py's final AAC loudness measurement as evidence.

    The exporter is authoritative for the encoded MP4; the earlier "page mix"
    measurement is pre-encode and must not be reported as the delivered value.
    A missing match remains unknown instead of being treated as a pass.
    """
    matches = list(_EXPORTED_AUDIO.finditer(export_output or ''))
    if not matches:
        return None
    match = matches[-1]
    return {
        'file': match.group('path').strip(),
        'integratedLufs': float(match.group('integrated')),
        'truePeakDbtp': float(match.group('true_peak')),
        'source': 'papermorph-export-aac-measurement',
    }


def run_review(base, chapters, output, include_perf=True, scene=None, episode_only=False,
               tier='picture', book=None):
    """Collect native evidence at exactly one ownership level.

    Scene workers own strip, representative frames, scene cut boundaries,
    still-motion measurements, and their scene playlog. The coordinator owns
    the assembled chapter check, the chapter cut sheet used for review, and
    the single post-assembly performance profile. ``episode_only`` remains a
    compatibility argument. Picture-book coordinators always use episode
    scope, even when older callers omit the flag.
    """
    output.mkdir(parents=True, exist_ok=True)
    receipts = []
    tools_hash = tool_fingerprint()
    # Pages without the beat engine have their own authoritative checkers.
    # Keep these commands at the native scope rather than routing them through
    # the picture-book beat tools below.
    if not scene and tier == 'scroll':
        target = output / 'scroll'
        target.mkdir(parents=True, exist_ok=True)
        command = [sys.executable, str(SCRIPTS.parent / 'assets/templates/scroll/e2e.py'),
                   base, '--out', str(target)]
        commands = [('scroll-e2e', command, 1800)]
        for name, command, timeout in commands:
            started = time.time()
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
                text, code = result.stdout + result.stderr, result.returncode
            except (subprocess.TimeoutExpired, OSError) as exc:
                text, code = f'Native {name} could not complete (limit {timeout}s): {exc}', -1
            log = target / (name + '.log')
            log.write_text(text, encoding='utf-8')
            receipts.append({'tool': name, 'scope': 'page', 'chapter': None, 'scene': None,
                             'exitCode': code, 'log': str(log.relative_to(output.parent)),
                             'commandHash': hashlib.sha256('\0'.join(command).encode()).hexdigest()[:16],
                             'durationSeconds': round(time.time() - started, 3),
                             'toolFingerprint': tools_hash, 'passed': code == 0,
                             'diagnostic': text[-6000:] if code else '',
                             'failureKind': 'execution' if code == -1 else 'artifact'})
        return receipts
    if not scene and tier == 'explore':
        target = output / 'explore'
        target.mkdir(parents=True, exist_ok=True)
        script = SCRIPTS / 'explore.py'
        commands = [
            ('explore-check', [sys.executable, str(script), 'check', base], 1800),
            ('explore-shots', [sys.executable, str(script), 'shots', base, '--out', str(target / 'shots')], 1800),
        ]
        if include_perf:
            commands.append(('explore-perf', [sys.executable, str(script), 'perf', base,
                                               '--out', str(target / 'perf.txt')], 1800))
        for name, command, timeout in commands:
            started = time.time()
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
                text, code = result.stdout + result.stderr, result.returncode
            except (subprocess.TimeoutExpired, OSError) as exc:
                text, code = f'Native {name} could not complete (limit {timeout}s): {exc}', -1
            log = target / (name + '.log')
            log.write_text(text, encoding='utf-8')
            receipts.append({'tool': name, 'scope': 'map-page', 'chapter': None, 'scene': None,
                             'exitCode': code, 'log': str(log.relative_to(output.parent)),
                             'commandHash': hashlib.sha256('\0'.join(command).encode()).hexdigest()[:16],
                             'durationSeconds': round(time.time() - started, 3),
                             'toolFingerprint': tools_hash, 'passed': code == 0,
                             'diagnostic': text[-6000:] if code else '',
                             'failureKind': 'execution' if code == -1 else 'artifact'})
            if code:
                break
        return receipts

    for chapter, beats, duration in chapters:
        # Scene workers can be merged without overwriting one another's
        # contact sheets or receipts. Keep the native chapter layout for
        # episode-wide checks and put scene evidence under its own directory.
        target = output / chapter / scene if scene else output / chapter
        target.mkdir(parents=True, exist_ok=True)
        if scene:
            commands = [
                ('strip', ['strip.py', chapter, str(target), scene], 180),
                # Keep the native full-size key frames alongside the cut sheet;
                # director and picture reviewers use these to inspect close-ups
                # and hand/prop arrivals at scene boundaries.
                ('shots', ['shot.py', chapter, '--out', str(target / 'shots'),
                           f'{scene}:open', f'{scene}:mid', f'{scene}:end'], 180),
                ('cuts', ['shot.py', chapter, '--out', str(target / 'cuts'), '--cuts', scene], 180),
                ('still', ['still.py', chapter, scene, '--hold-cam', '--tsv', str(target / 'still.tsv')], 180),
                ('playlog', ['playlog.py', chapter, '--from', scene, '--to', scene, '--out', str(target)], 180),
            ]
        else:
            scope = 'chapter'
            if tier == 'picture':
                # Picture-book scene workers already own the expensive and
                # scene-specific strip, close-up frames, scene cuts, stillness
                # and playback log. The coordinator only checks the assembled
                # chapter, captures the episode contact/cut sheets for the
                # director, then profiles the completed episode once.
                commands = [
                    ('check', ['check.py', chapter], 180),
                    ('shots', ['shot.py', chapter, '--out', str(target / 'shots')], max(180, duration * 5)),
                    ('cuts', ['shot.py', chapter, '--out', str(target / 'cuts'), '--cuts'], max(180, duration * 5)),
                ]
            else:
                commands = [
                    ('check', ['check.py', chapter], 180),
                    ('strip', ['strip.py', chapter, str(target / 'strips'), *beats], max(180, duration * 10)),
                    ('shots', ['shot.py', chapter, '--out', str(target / 'shots')], max(180, duration * 5)),
                    ('cuts', ['shot.py', chapter, '--out', str(target / 'cuts'), '--cuts'], max(180, duration * 5)),
                    ('still', ['still.py', chapter, '--tsv', str(target / 'still.tsv')], max(180, duration * 10)),
                    ('playlog', ['playlog.py', chapter, '--out', str(target)], max(180, duration * 2 + 60)),
                ]
                if tier == 'lesson' and book is not None:
                    commands.extend([
                        # The common runner appends the candidate URL to every
                        # beat-tool invocation. Keep it out of these command
                        # specs too; passing --url twice makes the receipt
                        # ambiguous and can select the wrong endpoint when a
                        # checker changes its argparse handling.
                        ('check-blank', ['check_blank.py', str(book), chapter], 900),
                        ('overlap', ['overlap.py', chapter], 900),
                    ])
                if tier in ('documentary', 'shorts'):
                    commands.append(('still-hold-cam', ['still.py', chapter, '--hold-cam', '--tsv',
                                                        str(target / 'still-hold-cam.tsv')], max(180, duration * 10)))
        # Papermorph profiles performance once after all scenes in the episode
        # are assembled. This branch is coordinator-only by construction.
        if include_perf and not scene:
            commands.append(('perf', ['perf.py', chapter, str(target / 'perf.txt')], max(180, len(beats) * 30)))
        for name, args, timeout in commands:
            started = time.time()
            command = [sys.executable, str(SCRIPTS / args[0]), *args[1:], '--url', base]
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
                text, code = result.stdout + result.stderr, result.returncode
            except (subprocess.TimeoutExpired, OSError) as exc:
                text, code = f'Native {name} could not complete (limit {timeout}s): {exc}', -1
            log = target / (name + '.log')
            log.write_text(text, encoding='utf-8')
            receipts.append({'tool': name, 'scope': 'scene' if scene else ('episode' if tier in ('picture', 'documentary', 'shorts') else scope), 'scene': scene,
                             'chapter': chapter, 'exitCode': code,
                             'log': str(log.relative_to(output.parent)),
                             'commandHash': hashlib.sha256('\0'.join(command).encode()).hexdigest()[:16],
                             'durationSeconds': round(time.time() - started, 3),
                             'toolFingerprint': tools_hash,
                             'passed': code == 0, 'diagnostic': text[-6000:] if code else '',
                             'failureKind': 'execution' if code == -1 or any(marker in text for marker in
                                 ("Executable doesn't exist", 'browser is not installed', 'ModuleNotFoundError', 'Connection refused')) else 'artifact'})
    return receipts
