import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class DeliveryBundleTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.book = root / 'jobs' / 'job-1' / 'work' / 'site' / 'red-riding-hood'
        (self.book / 'ch01').mkdir(parents=True)
        (self.book / 'ch01' / 'index.html').write_text('<!doctype html>', encoding='utf-8')
        (self.book / 'ch01' / 'story.txt').write_text('Once', encoding='utf-8')
        self.project = {'id': 'p1', 'title': 'Little Red Riding Hood'}
        self.state = {
            'intake': {'tier': 'lesson'},
            'artifact': {'verification': {'fingerprint': 'abc'}},
        }

        class FakeFlow:
            def require_verified(_, project_id, state):
                return self.book

        self.flow = FakeFlow()
        self.old_flow = server.FLOW
        server.FLOW = self.flow

    def tearDown(self):
        server.FLOW = self.old_flow
        self.temp.cleanup()

    def test_static_bundle_contains_manifest_and_book(self):
        payload, manifest = server.build_delivery_bundle(self.project, self.state, ['static'])
        self.assertIn('static', manifest['formats'])
        self.assertEqual(manifest['formats']['static']['status'], 'ready')
        with tempfile.NamedTemporaryFile(suffix='.zip') as archive:
            Path(archive.name).write_bytes(payload)
            import zipfile
            with zipfile.ZipFile(archive.name) as bundle:
                names = bundle.namelist()
                self.assertIn('manifest.json', names)
                self.assertIn('static-book.zip', names)
                self.assertNotIn('delivery.zip', names)

    def test_unknown_format_is_rejected_before_build(self):
        with self.assertRaisesRegex(ValueError, '不支持的交付格式'):
            server.build_delivery_bundle(self.project, self.state, ['epub'])

    def test_reader_tiers_only_offer_static_book(self):
        for tier in ('scroll', 'explore'):
            with self.subTest(tier=tier):
                self.state['intake']['tier'] = tier
                self.assertEqual(server.delivery_formats_for_tier(tier), {'static'})
                _, manifest = server.build_delivery_bundle(self.project, self.state, ['static'])
                self.assertEqual(manifest['formats']['static']['status'], 'ready')
                with self.assertRaisesRegex(ValueError, '不支持的交付格式'):
                    server.build_delivery_bundle(self.project, self.state, ['mp4'])

    def test_engine_tiers_do_not_offer_course_packages(self):
        for tier in ('picture', 'documentary', 'shorts'):
            with self.subTest(tier=tier):
                self.state['intake']['tier'] = tier
                self.assertEqual(server.delivery_formats_for_tier(tier), {'static', 'mp4', 'srt'})
                with self.assertRaisesRegex(ValueError, '不支持的交付格式'):
                    server.build_delivery_bundle(self.project, self.state, ['scorm'])

    def test_missing_tier_fails_closed(self):
        self.state.pop('intake')
        with self.assertRaisesRegex(ValueError, '作品类型缺失'):
            server.build_delivery_bundle(self.project, self.state, ['static'])

    def test_item_bank_without_source_is_explicitly_not_applicable(self):
        _, manifest = server.build_delivery_bundle(self.project, self.state, ['item-bank'])
        self.assertEqual(manifest['formats']['item-bank']['status'], 'not_applicable')

    def test_native_failure_does_not_return_delivery(self):
        with patch.object(server, '_run_native', side_effect=ValueError('原生脚本执行失败')):
            with self.assertRaisesRegex(ValueError, '原生脚本执行失败'):
                server.build_delivery_bundle(self.project, self.state, ['scorm'])

    def test_item_bank_runs_native_converter_and_records_output(self):
        items = self.book.parent.parent / 'books' / self.book.name / 'items'
        items.mkdir(parents=True)
        (items / 'ch01.items.json').write_text(json.dumps([{'question': 'Q', 'options': ['A'], 'answer': 0}]), encoding='utf-8')
        calls = []

        def fake_run(command, label, timeout=1800):
            calls.append(command)
            out = Path(command[-1])
            out.write_text('window.ITEMS = [];', encoding='utf-8')

        with patch.object(server, '_run_native', side_effect=fake_run):
            _, manifest = server.build_delivery_bundle(self.project, self.state, ['item-bank'])
        self.assertEqual(manifest['formats']['item-bank']['status'], 'ready')
        self.assertTrue(calls)
        self.assertTrue(any('items.py' in part for part in calls[0]))


if __name__ == '__main__':
    unittest.main()
