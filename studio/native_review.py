"""Run upstream Papermorph tools unchanged; visual findings remain director evidence."""
import subprocess
import sys
import re
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / '.claude/skills/papermorph/scripts'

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


def run_review(base, chapters, output):
    output.mkdir(parents=True, exist_ok=True)
    receipts = []
    for chapter, beats, duration in chapters:
        target = output / chapter
        target.mkdir(parents=True, exist_ok=True)
        commands = [
            ('check', ['check.py', chapter], 180),
            ('strip', ['strip.py', chapter, str(target), *beats], max(180, duration * 10)),
            ('cuts', ['shot.py', chapter, '--out', str(target / 'cuts'), '--cuts'], max(180, duration * 5)),
            ('still', ['still.py', chapter, '--hold-cam', '--tsv', str(target / 'still.tsv')], max(180, duration * 10)),
            ('playlog', ['playlog.py', chapter, '--out', str(target)], max(180, duration * 2 + 60)),
            ('perf', ['perf.py', chapter, str(target / 'perf.txt')], max(180, len(beats) * 30)),
        ]
        for name, args, timeout in commands:
            command = [sys.executable, str(SCRIPTS / args[0]), *args[1:], '--url', base]
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
                text, code = result.stdout + result.stderr, result.returncode
            except (subprocess.TimeoutExpired, OSError) as exc:
                text, code = f'Native {name} could not complete (limit {timeout}s): {exc}', -1
            log = target / (name + '.log')
            log.write_text(text, encoding='utf-8')
            receipts.append({'tool': name, 'chapter': chapter, 'exitCode': code,
                             'log': str(log.relative_to(output.parent)),
                             'passed': code == 0, 'diagnostic': text[-6000:] if code else '',
                             'failureKind': 'execution' if code == -1 or any(marker in text for marker in
                                 ("Executable doesn't exist", 'browser is not installed', 'ModuleNotFoundError', 'Connection refused')) else 'artifact'})
            if code:
                break  # Infrastructure/page failure is not evidence of an artistic defect.
    return receipts
