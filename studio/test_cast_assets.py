import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from cast_assets import bake, validate
from character_concepts import save_character_image


class CastAssetsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'source.png'
        Image.new('RGB', (100, 200), (180, 32, 71)).save(self.source)
        self.concept = save_character_image(self.root, self.source.read_bytes(), '.png')
        self.package = {'characters': [{'name': 'Hero', 'selectedConcept': self.concept, 'conceptCandidates': [self.concept]}]}
        self.sources = {'cast-01': {'path': self.source, 'concept': self.concept, 'name': 'Hero'}}
        self.recipe = {'rigs': {'hero': {'character': 'cast-01', 'polygon': [[10,10],[90,10],[90,190],[10,190]], 'anchor': [50,190],
            'parts': [{'name': 'head', 'polygon': [[10,10],[90,10],[90,60],[10,60]], 'pivot': [50,60]},
                      {'name': 'arm', 'polygon': [[60,70],[90,70],[90,130],[60,130]], 'pivot': [70,70]}]}}}
        self.book = self.root / 'book'
        self.out = self.book / 'img/cut'

    def build(self):
        bake(self.recipe, self.sources, self.out)
        (self.out / 'recipe.json').write_text(json.dumps(self.recipe))

    def test_original_colours_and_transparency_survive_native_bake(self):
        self.build()
        with Image.open(self.out / 'hero-head.png') as image:
            self.assertEqual(image.getpixel((20,20)), (180,32,71,255))
        self.assertEqual(validate(self.book, self.package, self.root)['hero']['concept'], self.concept)
        manifest = json.loads((self.out / 'cut.js').read_text().removeprefix('window.CUT = ').removesuffix(';\n'))
        self.assertEqual(manifest['hero']['parts'][1]['n'], 'head')

    def test_old_generic_output_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '默认纸偶'):
            validate(self.book, self.package, self.root)

    def test_modified_asset_and_stale_selection_are_rejected(self):
        self.build()
        (self.out / 'hero-head.png').write_bytes(b'redrawn character')
        with self.assertRaisesRegex(ValueError, '不一致'):
            validate(self.book, self.package, self.root)
        self.build()
        Image.new('RGB', (100,200), 'blue').save(self.source)
        new = save_character_image(self.root, self.source.read_bytes(), '.png')
        self.package['characters'][0].update(selectedConcept=new, conceptCandidates=[new])
        with self.assertRaisesRegex(ValueError, '不一致'):
            validate(self.book, self.package, self.root)

    def test_sheet_as_single_static_card_is_rejected(self):
        self.recipe['rigs']['hero']['parts'] = []
        with self.assertRaisesRegex(ValueError, '整张立绘'):
            self.build()

    def test_every_character_has_independent_binding(self):
        self.sources['cast-02'] = dict(self.sources['cast-01'], name='Other')
        self.recipe['rigs']['other'] = dict(self.recipe['rigs']['hero'], character='cast-02')
        bindings = bake(self.recipe, self.sources, self.out)
        self.assertEqual(set(bindings), {'hero', 'other'})
        self.assertEqual(bindings['other']['character'], 'cast-02')

    def test_unknown_source_and_invalid_coordinates_fail(self):
        self.recipe['rigs']['hero']['character'] = 'cast-99'
        with self.assertRaisesRegex(ValueError, 'Unknown cast'):
            self.build()
        self.recipe['rigs']['hero']['character'] = 'cast-01'
        self.recipe['rigs']['hero']['anchor'] = [-1, 40]
        with self.assertRaisesRegex(ValueError, 'outside'):
            self.build()

class CastRuntimeTest(unittest.TestCase):
    def test_native_rig_visible_and_articulated_not_hidden_or_static(self):
        import shutil
        import subprocess
        if not shutil.which('uv'):
            self.skipTest('uv required for real Chromium')
        root = Path(__file__).resolve().parent.parent
        fixture = CastAssetsTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.build()
        book = fixture.book
        (book / 'ch01').mkdir()
        (book / 'lib').mkdir()
        shutil.copyfile(root / '.claude/skills/papermorph/assets/templates/picture-book/lib/cut.js', book / 'lib/cut.js')
        bindings = validate(book, fixture.package, fixture.root)
        binding_path = fixture.root / 'bindings.json'
        binding_path.write_text(json.dumps(bindings))
        page = book / 'ch01/index.html'
        template = '''<!doctype html><title>Cast test</title><svg id="stage" viewBox="0 0 400 300" style="width:100%;max-width:400px;height:300px"></svg><button id="cover" onclick="P.playing=true">Play</button>
<script>function mk(n,a,p){const e=document.createElementNS('http://www.w3.org/2000/svg',n);for(const [k,v] of Object.entries(a))e.setAttribute(k,v);p.append(e);return e}function tf(e,v){e.setAttribute('transform',v)}function vis(e,v){e.style.display=v?'':'none'}function jit(){return 0}</script>
<script src="../img/cut/cut.js"></script><script src="../lib/cut.js"></script>
<script>const CHAPTER={language:'en'},BEATS=[{id:'one'}],TIMINGS={one:{silent:true}},P={end:2,t:0,playing:false};
const actor=cutPuppet(document.querySelector('#stage'),'hero');function seek(){evalTo(0)}function evalTo(t){actor.pose({x:150,y:240,parts:{head:MOTION,arm:0}});actor.g.style.opacity='OPACITY'}</script>'''
        report = fixture.root / 'runtime.json'
        command = ['uv','run','--with','playwright==1.58.0','python',str(root/'studio/runtime_check.py'),'--book',str(book),'--report',str(report),'--tier','picture','--language','en','--cast-bindings',str(binding_path)]
        for motion, opacity, succeeds in [('t*8','1',True),('0','1',False),('t*8','0',False)]:
            page.write_text(template.replace('MOTION',motion).replace('OPACITY',opacity))
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode == 0, succeeds, result.stdout + result.stderr)
            if not succeeds:
                self.assertIn('Selected cast', report.read_text())

        page.write_text(template.replace('MOTION', '0').replace('OPACITY', '1'))
        failed = subprocess.run(command, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(failed.returncode, 0)
        failure = json.loads(report.read_text())['failures'][0]
        self.assertEqual(failure['ruleId'], 'cast.articulated-part-motion')
        self.assertTrue(failure['file'])
        focus_path = fixture.root / 'focus.json'
        focus_path.write_text(json.dumps(failure))
        page.write_text(template.replace('MOTION', 't*8').replace('OPACITY', '1'))
        focused = subprocess.run(command + ['--focus-failure', str(focus_path)], capture_output=True, text=True, timeout=60)
        self.assertEqual(focused.returncode, 0, focused.stdout + focused.stderr)

        missing_target = dict(failure, beat='not-a-real-beat')
        focus_path.write_text(json.dumps(missing_target))
        missing = subprocess.run(command + ['--focus-failure', str(focus_path)], capture_output=True, text=True, timeout=60)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn('could not observe', ' '.join(json.loads(report.read_text())['errors']))


if __name__ == '__main__':
    unittest.main()
