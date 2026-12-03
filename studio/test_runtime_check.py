"""Real Chromium checks for the generated book contract."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class RuntimeContractTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('uv'), 'uv is required for browser acceptance')
    def test_baked_layers_and_template_text(self):
        with tempfile.TemporaryDirectory() as temp:
            book = Path(temp) / 'book'
            chapter = book / 'ch01'
            chapter.mkdir(parents=True)
            audio = chapter / 'audio/en'
            audio.mkdir(parents=True)
            (audio / 'scene1.mp3').write_bytes(b'fixture')
            (book / 'index.html').write_text('<title>Real Story</title><h1>Real Story</h1>')
            page = chapter / 'index.html'
            def html(manifest, title='Real Chapter'):
                return f'''<!doctype html><title>{title}</title><div id="stage" style="width:min(100%,500px);height:300px;background:#efeeea">Scene</div><button id="cover" onclick="P.playing=true;P.audio={{readyState:4,error:null}}">Play</button>
<script>const SETS={{forest:{manifest}}};function paperCam(){{return SETS.forest.find(x=>x.name==='back')}}
const CHAPTER={{language:'en'}}, BEATS=[{{id:'scene1'}}], TIMINGS={{scene1:{{dur:1,cues:[[0,'Once upon a time']]}}}}, P={{end:1,t:0,audio:null}};
function seek(){{paperCam()}} function evalTo(){{paperCam()}}</script>'''
            report = Path(temp) / 'report.json'
            command = ['uv', 'run', '--with', 'playwright==1.58.0', 'python', str(Path(__file__).with_name('runtime_check.py')), '--book', str(book), '--report', str(report), '--tier', 'picture', '--language', 'en']
            page.write_text(html("[{name:'back',k:0,box:[0,0,500,300]}]"))
            good = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
            page.write_text(html('()=>[]'))
            bad_manifest = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertNotEqual(bad_manifest.returncode, 0)
            self.assertTrue(any('baked layer arrays' in e for e in json.loads(report.read_text())['errors']))
            page.write_text(html("[{name:'back',k:0,box:[0,0,500,300]}]", 'SERIES TITLE'))
            bad_title = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertNotEqual(bad_title.returncode, 0)
            self.assertTrue(any('template placeholder' in e for e in json.loads(report.read_text())['errors']))
