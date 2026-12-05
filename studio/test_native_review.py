import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from native_review import run_review


class NativeReviewTest(unittest.TestCase):
    def test_original_tools_and_evidence_are_preserved(self):
        with tempfile.TemporaryDirectory() as temp, patch('native_review.subprocess.run') as run:
            run.return_value = subprocess.CompletedProcess([], 0, 'still: 3-6s\n', '')
            output = Path(temp) / 'native-review'
            receipts = run_review('http://127.0.0.1:1234/', [('ch03', ['arrival'], 12)], output)
            self.assertEqual([r['tool'] for r in receipts], ['check', 'strip', 'cuts', 'still', 'playlog', 'perf'])
            self.assertTrue(all(r['passed'] for r in receipts))
            self.assertIn('3-6s', (output / 'ch03/still.log').read_text())
            check = run.call_args_list[0].args[0]
            self.assertNotIn('--browsers', check)  # Upstream default runs Chromium AND Firefox.
            self.assertIn('arrival', run.call_args_list[1].args[0])
            self.assertIn('--hold-cam', run.call_args_list[3].args[0])

    def test_native_tool_failure_and_timeout_cannot_pass_silently(self):
        for outcome in (subprocess.CompletedProcess([], 1, '', 'missing asset'),
                        subprocess.TimeoutExpired('check', 180)):
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as temp:
                with patch('native_review.subprocess.run') as run:
                    if isinstance(outcome, Exception):
                        run.side_effect = outcome
                    else:
                        run.return_value = outcome
                    receipts = run_review('http://127.0.0.1:1234/', [('ch03', ['arrival'], 12)], Path(temp))
                self.assertFalse(receipts[0]['passed'])
                self.assertEqual(len(receipts), 1)
                self.assertTrue((Path(temp) / 'ch03/check.log').read_text())
