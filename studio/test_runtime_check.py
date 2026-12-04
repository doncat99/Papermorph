"""Real Chromium checks for the generated book contract."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class RuntimeContractTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('uv') and shutil.which('ffmpeg'), 'uv and ffmpeg are required for browser acceptance')
    def test_baked_layers_and_template_text(self):
        with tempfile.TemporaryDirectory() as temp:
            book = Path(temp) / 'book'
            chapter = book / 'ch01'
            chapter.mkdir(parents=True)
            audio = chapter / 'audio/en'
            audio.mkdir(parents=True)
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'anullsrc=r=24000:cl=mono', '-t', '1',
                            '-codec:a', 'libmp3lame', '-q:a', '9', str(audio / 'scene1.mp3')], check=True)
            (book / 'index.html').write_text('<title>Real Story</title><h1>Real Story</h1>')
            page = chapter / 'index.html'
            def html(manifest, title='Real Chapter', duration=1, end=1):
                return f'''<!doctype html><title>{title}</title><div id="stage" style="width:min(100%,500px);height:300px;background:#efeeea">Scene</div><button id="cover" onclick="P.playing=true;P.audio={{readyState:4,error:null}}">Play</button>
<script>const SETS={{forest:{manifest}}};function paperCam(){{return SETS.forest.find(x=>x.name==='back')}}
const CHAPTER={{language:'en'}}, BEATS=[{{id:'scene1'}}], TIMINGS={{scene1:{{dur:{duration},cues:[[0,'Once upon a time']]}}}}, P={{end:{end},t:0,audio:null}};
function seek(){{paperCam();P.audio=new Audio('audio/en/scene1.mp3');P.audio.load()}} function evalTo(){{paperCam()}}</script>'''
            report = Path(temp) / 'report.json'
            command = ['uv', 'run', '--with', 'playwright==1.58.0', 'python', str(Path(__file__).with_name('runtime_check.py')), '--book', str(book), '--report', str(report), '--tier', 'picture', '--language', 'en']
            page.write_text(html("[{name:'back',k:0,box:[0,0,500,300]}]"))
            good = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'anullsrc=r=24000:cl=mono', '-t', '13.74',
                            '-codec:a', 'libmp3lame', '-q:a', '9', str(audio / 'scene1.mp3')], check=True)
            page.write_text(html("[{name:'back',k:0,box:[0,0,500,300]}]", duration=13.74, end=26))
            long_timeline = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertNotEqual(long_timeline.returncode, 0)
            timeline_errors = json.loads(report.read_text())['errors']
            self.assertTrue(any('Narration/timeline mismatch' in e and '+11.66s' in e for e in timeline_errors))
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'anullsrc=r=24000:cl=mono', '-t', '1',
                            '-codec:a', 'libmp3lame', '-q:a', '9', str(audio / 'scene1.mp3')], check=True)
            page.write_text(html("[{name:'back',k:0,box:[0,0,500,300]}]", duration=1.5, end=1.5))
            mismatched_clip = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertNotEqual(mismatched_clip.returncode, 0)
            self.assertTrue(any('Narration file/timing mismatch' in e for e in json.loads(report.read_text())['errors']))
            page.write_text(html('()=>[]'))
            bad_manifest = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertNotEqual(bad_manifest.returncode, 0)
            self.assertTrue(any('baked layer arrays' in e for e in json.loads(report.read_text())['errors']))
            page.write_text(html("[{name:'back',k:0,box:[0,0,500,300]}]", 'SERIES TITLE'))
            bad_title = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertNotEqual(bad_title.returncode, 0)
            self.assertTrue(any('template placeholder' in e for e in json.loads(report.read_text())['errors']))
