"""Create word-timed transcript evidence from exported film audio."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

def transcript_document(segments, language, duration, model_name):
    words = []
    for segment in segments:
        for word in segment.words or ():
            words.append({'start': round(float(word.start), 3),
                          'end': round(float(word.end), 3),
                          'text': word.word.strip()})
    return {
        'language': language,
        'durationSeconds': round(float(duration), 3),
        'text': ''.join((' ' if item['text'][:1].isalnum() else '') + item['text'] for item in words).strip(),
        'words': words,
        'source': 'papermorph-film-export-local-whisper',
        'model': model_name,
    }


def transcribe(paths, language):
    import numpy as np
    from faster_whisper import WhisperModel

    model_name = 'base.en' if language == 'en' else 'base'
    model = WhisperModel(model_name, device='cpu', compute_type='int8')
    result = {}
    for path in paths:
        decoded = subprocess.run(
            ['ffmpeg', '-v', 'error', '-i', str(path), '-map', '0:a:0', '-f', 'f32le',
             '-ac', '1', '-ar', '16000', '-'], capture_output=True, check=True,
        )
        audio = np.frombuffer(decoded.stdout, dtype=np.float32)
        if not audio.size:
            raise ValueError(f'No audio samples decoded from {path}')
        segments, info = model.transcribe(
            audio, language=language, word_timestamps=True, beam_size=1,
            condition_on_previous_text=False,
        )
        result[path.stem] = transcript_document(segments, info.language, info.duration, model_name)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--language', required=True, choices=('en', 'zh'))
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('media', nargs='+', type=Path)
    args = parser.parse_args(argv)
    try:
        result = transcribe(args.media, args.language)
        args.out.write_text(json.dumps({'version': 1, 'chapters': result}, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception as exc:
        print(f'Film audio transcription failed: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
