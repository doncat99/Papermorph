import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from audio_alignment import align_audio


class AudioAlignmentTest(unittest.TestCase):
    def test_configured_adapter_aligns_known_text(self):
        with tempfile.TemporaryDirectory() as folder:
            helper = Path(folder) / 'aligner.py'
            helper.write_text(
                "import json,sys\n"
                "request=json.load(sys.stdin)\n"
                "print(json.dumps({'words':[{'start':0.2,'word':w} for w in request['text'].split()]}))\n"
            )
            with patch.dict(os.environ, {
                'PAPERMORPH_AUDIO_ALIGNER': 'command',
                'PAPERMORPH_AUDIO_ALIGNER_COMMAND': f'{os.sys.executable} {helper}',
            }):
                result = align_audio(folder, 'Red Riding Hood', 3.0)
        self.assertEqual(result['method'], 'external-command')
        self.assertEqual(result['alignment'], 'aligned')
        self.assertEqual(result['words'], [[0.2, 'Red'], [0.2, 'Riding'], [0.2, 'Hood']])

    def test_rejects_unknown_adapter_instead_of_marking_audio_aligned(self):
        with patch.dict(os.environ, {'PAPERMORPH_AUDIO_ALIGNER': 'missing'}):
            with self.assertRaisesRegex(ValueError, '未知的录音文本对齐器'):
                align_audio('/tmp/audio.mp3', 'known narration', 2.0)

    def test_empty_narration_does_not_invoke_an_aligner(self):
        with patch.dict(os.environ, {'PAPERMORPH_AUDIO_ALIGNER': 'missing'}):
            result = align_audio('/tmp/audio.mp3', '  ', 2.0)
        self.assertEqual(result['method'], 'empty')
        self.assertEqual(result['words'], [])


if __name__ == '__main__':
    unittest.main()
