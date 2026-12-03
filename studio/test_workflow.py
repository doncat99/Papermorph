import json
import http.client
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from projects import ProjectStore
from workflow import Workflow, atomic_json, output_book


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = ProjectStore(self.temp.name)
        self.pid = self.store.create('Pilot')['id']
        self.flow = Workflow(self.store)

    def intake(self):
        return self.flow.update(self.pid, 'intake', {'intake': {'source': 'Water cycle', 'tier': 'lesson', 'language': 'zh', 'engine': 'edge'}})

    def approved_plan(self, chapters=1):
        self.intake()
        plan = {'summary': 'A complete story package', 'chapters': [
            {'title': f'Chapter {index + 1}', 'narration': 'The water moves.', 'visual': 'Layered paper scene with a clear foreground and background.'}
            for index in range(chapters)
        ]}
        self.flow.update(self.pid, 'plan', {'plan': plan})
        self.flow.update(self.pid, 'approve-plan', {})
        return self.flow.read(self.pid)

    def test_visual_job_generates_a_concrete_package(self):
        state = self.approved_plan()
        with patch('workflow.subprocess.Popen') as popen:
            started = self.flow.start(self.pid, 'visual')
        popen.assert_called_once()
        self.flow.run(self.pid, started, '')
        loaded = self.flow.read(self.pid)
        visual = loaded['contract']['artifacts']['visualPackage']
        self.assertEqual(loaded['job']['status'], 'succeeded')
        self.assertEqual(visual['status'], 'ready')
        self.assertEqual(loaded['visualGeneration']['mode'], 'local')
        self.assertTrue(visual['package']['style'])
        self.assertTrue(visual['package']['sets'])
        self.assertTrue((self.flow.folder(self.pid) / 'jobs' / started['job']['id'] / 'result.txt').is_file())

    def test_visual_regeneration_increments_version_and_keeps_feedback(self):
        self.approved_plan()
        with patch('workflow.subprocess.Popen'):
            first = self.flow.start(self.pid, 'visual')
        self.flow.run(self.pid, first, '')
        version = self.flow.read(self.pid)['contract']['artifacts']['visualPackage']['version']
        with patch('workflow.subprocess.Popen'):
            second = self.flow.start(self.pid, 'visual', 'Move the house behind the character')
        self.flow.run(self.pid, second, 'Move the house behind the character')
        visual = self.flow.read(self.pid)['contract']['artifacts']['visualPackage']
        self.assertEqual(visual['status'], 'ready')
        self.assertEqual(visual['version'], version + 1)
        self.assertIn('Move the house behind the character', visual['package']['style'])

    def test_visual_review_records_feedback_and_scope(self):
        self.approved_plan()
        with patch('workflow.subprocess.Popen'):
            job = self.flow.start(self.pid, 'visual')
        self.flow.run(self.pid, job, '')
        loaded = self.flow.update(self.pid, 'visual-review', {
            'feedback': 'Keep the house behind Little Red in shot 03.',
            'scope': 'sets',
        })
        visual = loaded['contract']['artifacts']['visualPackage']
        self.assertEqual(visual['reviewStatus'], 'changes_requested')
        self.assertEqual(visual['reviewScope'], 'sets')
        self.assertEqual(visual['reviewFeedback'], 'Keep the house behind Little Red in shot 03.')

    def test_visual_review_rejects_empty_feedback_and_unknown_scope(self):
        self.approved_plan()
        with patch('workflow.subprocess.Popen'):
            job = self.flow.start(self.pid, 'visual')
        self.flow.run(self.pid, job, '')
        with self.assertRaisesRegex(ValueError, '修改建议'):
            self.flow.update(self.pid, 'visual-review', {'feedback': '   ', 'scope': 'sets'})
        with self.assertRaisesRegex(ValueError, '范围'):
            self.flow.update(self.pid, 'visual-review', {'feedback': 'Fix the foreground.', 'scope': 'anything'})

    def test_visual_regeneration_returns_to_reviewable_ready_state(self):
        self.approved_plan()
        with patch('workflow.subprocess.Popen'):
            first = self.flow.start(self.pid, 'visual')
        self.flow.run(self.pid, first, '')
        self.flow.update(self.pid, 'visual-review', {'feedback': 'Make the forest brighter.', 'scope': 'sets'})
        with patch('workflow.subprocess.Popen'):
            second = self.flow.start(self.pid, 'visual', 'Make the forest brighter.')
        self.flow.run(self.pid, second, 'Make the forest brighter.')
        visual = self.flow.read(self.pid)['contract']['artifacts']['visualPackage']
        self.assertEqual(visual['status'], 'ready')
        self.assertEqual(visual['reviewStatus'], 'ready')
        self.assertIsNotNone(visual['package'])

    def test_production_requires_approved_visual_package(self):
        self.approved_plan()
        with patch.object(self.flow, 'available', return_value={'available': True}):
            with self.assertRaisesRegex(ValueError, '视觉包'):
                self.flow.start(self.pid, 'produce')
        with patch('workflow.subprocess.Popen'):
            visual_job = self.flow.start(self.pid, 'visual')
        self.flow.run(self.pid, visual_job, '')
        self.flow.update(self.pid, 'approve-visual', {})
        self.flow.update(self.pid, 'sound-aligned', {'alignment': 'aligned', 'method': 'test'})
        self.flow.update(self.pid, 'approve-animatic', {})
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            started = self.flow.start(self.pid, 'produce')
        self.assertEqual(started['job']['kind'], 'produce')
        self.assertEqual(started['contract']['stage'], 'production')

    def test_approve_visual_is_idempotent_for_restored_approved_package(self):
        self.approved_plan()
        state = self.flow.read(self.pid)
        state['contract']['artifacts']['visualPackage'].update(status='approved', version=2, approvedAt=123.0)
        state['contract']['stage'] = 'visual'
        self.flow.write(self.pid, state)
        loaded = self.flow.update(self.pid, 'approve-visual', {})
        self.assertEqual(loaded['contract']['artifacts']['visualPackage']['status'], 'approved')
        self.assertEqual(loaded['contract']['stage'], 'animatic')
        self.assertEqual(loaded['contract']['artifacts']['visualPackage']['approvedAt'], 123.0)

    def test_production_request_contains_approved_visual_package(self):
        self.approved_plan()
        with patch('workflow.subprocess.Popen'):
            visual_job = self.flow.start(self.pid, 'visual')
        self.flow.run(self.pid, visual_job, '')
        self.flow.update(self.pid, 'approve-visual', {})
        self.flow.update(self.pid, 'sound-aligned', {'alignment': 'aligned', 'method': 'test'})
        self.flow.update(self.pid, 'approve-animatic', {})
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            started = self.flow.start(self.pid, 'produce')
        with patch('workflow.subprocess.Popen') as popen:
            popen.return_value.wait.return_value = 0
            self.flow.run(self.pid, started, '')
        request = json.loads((self.flow.folder(self.pid) / 'jobs' / started['job']['id'] / 'work/request.json').read_text())
        self.assertEqual(request['visualPackage']['style'], self.flow.read(self.pid)['contract']['artifacts']['visualPackage']['package']['style'])
        self.assertEqual(request['visualPackage']['sets'][0]['layers'][0], 'background')

    def test_approval_and_source_invalidation_survive_reload(self):
        self.intake()
        with self.assertRaisesRegex(ValueError, '确认制作方案'):
            self.flow.start(self.pid, 'produce')
        state = self.flow.read(self.pid)
        state['plan'] = {'summary': 'A pilot', 'chapters': []}
        self.flow.write(self.pid, state)
        self.flow.update(self.pid, 'approve-plan', {})
        self.assertTrue(Workflow(self.store).read(self.pid)['planApproved'])
        self.flow.update(self.pid, 'source', {'name': 'source.md', 'data': 'SGVsbG8='})
        loaded = self.flow.read(self.pid)
        self.assertFalse(loaded['planApproved'])
        self.assertIsNone(loaded['plan'])
        self.assertEqual(loaded['sources'][0]['name'], 'source.md')

    def test_restart_and_invalid_voice(self):
        self.intake()
        state = self.flow.read(self.pid)
        state['job'] = {'id': 'a' * 32, 'status': 'running'}
        self.flow.write(self.pid, state)
        restarted = Workflow(self.store)
        self.assertEqual(restarted.read(self.pid)['job']['status'], 'running')
        restarted.recover_interrupted()
        loaded = restarted.read(self.pid)
        self.assertEqual(loaded['job']['status'], 'interrupted')
        with self.assertRaisesRegex(ValueError, 'Kokoro'):
            self.flow.update(self.pid, 'intake', {'intake': {'tier': 'lesson', 'language': 'zh', 'engine': 'kokoro'}})

    def test_editable_plan_persists_and_invalidates_old_artifact(self):
        state = self.intake()
        state.update(artifact={'jobId': 'a' * 32}, artifactApproved=True, planApproved=True, job={'status': 'succeeded'})
        self.flow.write(self.pid, state)
        plan = {'summary': 'Editable', 'chapters': [{'title': 'Water', 'narration': 'Clouds form.', 'visual': 'Animate condensation.'}]}
        self.flow.update(self.pid, 'plan', {'plan': plan})
        loaded = Workflow(self.store).read(self.pid)
        self.assertEqual(loaded['plan'], plan)
        self.assertFalse(loaded['planApproved'])
        self.assertFalse(loaded['artifactApproved'])
        self.assertTrue(loaded['artifactStale'])
        self.flow.update(self.pid, 'approve-plan', {})
        with self.assertRaisesRegex(ValueError, '完成当前方案'):
            self.flow.update(self.pid, 'approve-artifact', {})
        with self.assertRaisesRegex(ValueError, '每章'):
            self.flow.update(self.pid, 'plan', {'plan': {'summary': 'x', 'chapters': [{'title': 'x', 'narration': '', 'visual': 'x'}]}})
        self.assertEqual(self.flow.read(self.pid)['plan'], plan)

    def test_plan_feedback_survives_failure_and_retains_edits(self):
        self.intake()
        plan = {'summary': 'Keep this', 'chapters': [{'title': 'Water', 'narration': 'Edited text', 'visual': 'Blue clouds'}]}
        self.flow.update(self.pid, 'plan', {'plan': plan})
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            state = self.flow.start(self.pid, 'plan', 'Make it slower')
        with patch('workflow.subprocess.Popen', side_effect=OSError('offline')):
            self.flow.run(self.pid, state, 'Make it slower')
        self.assertEqual(self.flow.read(self.pid)['plan'], plan)
        request = json.loads((self.flow.folder(self.pid) / 'jobs' / state['job']['id'] / 'work/request.json').read_text())
        self.assertEqual(request['feedback'], 'Make it slower')
        self.assertEqual(request['plan'], plan)
        self.assertEqual(request['task'], 'plan')

    def test_continuation_requires_approved_pilot_and_multiple_chapters(self):
        self.intake()
        plan = {'summary': 'Two chapters', 'chapters': [{'title': str(i), 'narration': 'Text', 'visual': 'Scene'} for i in range(2)]}
        self.flow.update(self.pid, 'plan', {'plan': plan})
        self.flow.update(self.pid, 'approve-plan', {})
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            with self.assertRaisesRegex(ValueError, '确认样片'):
                self.flow.start(self.pid, 'continue')
            state = self.flow.read(self.pid)
            state.update(artifact={'jobId': 'a' * 32}, artifactStale=False, artifactApproved=True)
            state['contract']['artifacts']['visualPackage'].update(status='approved', version=1)
            state['contract']['artifacts']['animatic'].update(status='approved', version=1)
            self.flow.write(self.pid, state)
            started = self.flow.start(self.pid, 'continue')
            self.assertEqual(started['job']['kind'], 'continue')
            self.assertFalse(started['artifactApproved'])

    def test_failed_agent_is_persisted_and_does_not_approve_artifact(self):
        state = self.intake()
        state['job'] = {'id': 'a' * 32, 'status': 'running', 'kind': 'plan'}
        self.flow.write(self.pid, state)
        with patch('workflow.subprocess.Popen', side_effect=OSError('runner missing')):
            self.flow.run(self.pid, state, '')
        loaded = self.flow.read(self.pid)
        self.assertEqual(loaded['job']['status'], 'failed')
        self.assertIn('runner missing', loaded['job']['error'])
        self.assertIsNone(loaded['artifact'])
        with self.assertRaisesRegex(ValueError, '完成当前方案'):
            self.flow.update(self.pid, 'approve-artifact', {})

    def test_missing_output_cannot_succeed(self):
        state = self.intake()
        state['job'] = {'id': 'b' * 32, 'status': 'running', 'kind': 'produce'}
        self.flow.write(self.pid, state)
        folder = self.flow.folder(self.pid) / 'jobs' / state['job']['id']
        folder.mkdir(parents=True)
        (folder / 'result.txt').write_text('All done!')
        with patch('workflow.subprocess.Popen') as popen:
            popen.return_value.wait.return_value = 0
            self.flow.run(self.pid, state, '')
        loaded = self.flow.read(self.pid)
        self.assertEqual(loaded['job']['status'], 'failed')
        self.assertIn('未生成', loaded['job']['error'])

    def test_native_slug_is_validated_and_served_without_renaming(self):
        state = self.intake()
        state['job'] = {'id': 'b' * 32, 'kind': 'produce'}
        folder = self.flow.folder(self.pid) / 'jobs' / state['job']['id']
        book = folder / 'work/site/story-title'
        audio = book / 'ch01/audio/zh/narration.mp3'
        audio.parent.mkdir(parents=True)
        audio.write_bytes(b'audio')
        (book / 'index.html').write_text('Story')
        (folder / 'result.txt').write_text('Pilot')
        with patch('workflow.subprocess.run') as run:
            run.return_value.returncode = 0
            run.return_value.stdout = '1.5'
            run.return_value.stderr = ''
            def verification(command, **kwargs):
                if '--report' in command:
                    Path(command[command.index('--report') + 1]).write_text(json.dumps({'version': 1, 'passed': True, 'errors': []}))
                return run.return_value
            run.side_effect = verification
            updates = self.flow.check_artifact(self.pid, state, folder)
            lint_args = run.call_args_list[1].args[0]
            self.assertIn(str(folder / 'work/content/story-title'), lint_args)
            self.assertIn(str(folder / 'work/books/story-title'), lint_args)
        state.update(updates)
        self.flow.write(self.pid, state)
        self.assertEqual(self.flow.artifact(self.pid), book)
        self.assertEqual(state['artifact']['scope'], 'pilot')
        self.assertFalse(state['artifactApproved'])
        state['artifact']['slug'] = '../private'
        self.flow.write(self.pid, state)
        with self.assertRaisesRegex(ValueError, '目录无效'):
            self.flow.artifact(self.pid)

    def test_verified_artifact_is_required_and_changes_invalidate_approval(self):
        state = self.intake()
        state['plan'] = {'summary': 'Pilot', 'chapters': [{'title': 'One', 'narration': 'Text', 'visual': 'Scene'}]}
        state['planApproved'] = True
        state['artifactStale'] = False
        state['job'] = {'id': 'a' * 32, 'status': 'succeeded'}
        state['artifact'] = {'jobId': 'a' * 32, 'slug': 'native-title'}
        self.flow.write(self.pid, state)
        book = self.flow.artifact(self.pid)
        book.mkdir(parents=True)
        page = book / 'index.html'
        page.write_text('<h1>Story</h1>')
        with self.assertRaisesRegex(ValueError, '验收'):
            self.flow.update(self.pid, 'approve-artifact', {})
        state['artifact']['verification'] = {'version': 1, 'passed': True, 'fingerprint': self.flow.fingerprint(book)}
        self.flow.write(self.pid, state)
        self.flow.update(self.pid, 'approve-artifact', {})
        page.write_text('<h1>Changed</h1>')
        with self.assertRaisesRegex(ValueError, '变化'):
            self.flow.require_verified(self.pid)

    def test_browser_failure_blocks_artifact_acceptance(self):
        state = self.intake()
        state['job'] = {'id': 'd' * 32, 'kind': 'produce', 'status': 'running'}
        folder = self.flow.folder(self.pid) / 'jobs' / state['job']['id']
        book = folder / 'work/site/native-title'
        audio = book / 'ch01/audio/zh/scene1.mp3'
        audio.parent.mkdir(parents=True)
        audio.write_bytes(b'audio')
        (book / 'index.html').write_text('<h1>Story</h1>')
        (folder / 'result.txt').write_text('Agent says done')
        with patch('workflow.subprocess.run') as run:
            run.return_value.returncode = 0
            run.return_value.stdout = '1.5'
            run.return_value.stderr = ''
            def verify(command, **kwargs):
                if '--report' in command:
                    Path(command[command.index('--report') + 1]).write_text(json.dumps({'version': 1, 'passed': False, 'errors': ['paperCam requires baked layer arrays']}))
                    return subprocess.CompletedProcess(command, 1, '', '')
                return run.return_value
            import subprocess
            run.side_effect = verify
            with self.assertRaisesRegex(ValueError, 'baked layer arrays'):
                self.flow.check_artifact(self.pid, state, folder)

    def test_revision_images_are_validated_and_persisted_with_job(self):
        state = self.intake()
        state.update(plan={'summary': 'Pilot', 'chapters': [{'title': 'One', 'narration': 'Text', 'visual': 'Scene'}]}, planApproved=True, artifact={'jobId': 'a' * 32, 'slug': 'book'}, artifactStale=False)
        state['contract']['artifacts']['visualPackage'].update(status='approved', version=1)
        state['contract']['artifacts']['animatic'].update(status='approved', version=1)
        self.flow.write(self.pid, state)
        from PIL import Image
        import io, base64
        buffer = io.BytesIO()
        Image.new('RGB', (3, 3), 'red').save(buffer, format='PNG')
        image = {'name': 'overlap.png', 'data': base64.b64encode(buffer.getvalue()).decode()}
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            with self.assertRaisesRegex(ValueError, '内容与扩展名'):
                self.flow.start(self.pid, 'revise', 'Fix the overlap', [{'name': 'fake.png', 'data': base64.b64encode(b'not an image').decode()}])
            started = self.flow.start(self.pid, 'revise', 'Fix the overlap', [image])
        folder = self.flow.folder(self.pid) / 'jobs' / started['job']['id']
        self.assertEqual((folder / 'feedback-images/01-overlap.png').read_bytes(), buffer.getvalue())
        self.assertEqual(started['job']['feedbackImages'][0]['name'], 'overlap.png')

    def test_recovery_keeps_locked_worker_and_interrupts_orphan(self):
        state = self.intake()
        state['job'] = {'id': 'b' * 32, 'status': 'running'}
        self.flow.write(self.pid, state)
        import fcntl
        import multiprocessing
        lock = self.flow.folder(self.pid) / 'jobs' / state['job']['id'] / 'worker.lock'
        lock.parent.mkdir(parents=True)
        def hold(path, ready, release):
            with open(path, 'a+') as handle:
                fcntl.flock(handle, fcntl.LOCK_EX)
                ready.set()
                release.wait(10)
        context = multiprocessing.get_context('fork')
        ready, release = context.Event(), context.Event()
        worker = context.Process(target=hold, args=(str(lock), ready, release))
        worker.start()
        try:
            self.assertTrue(ready.wait(3))
            self.flow.recover_interrupted()
            self.assertEqual(self.flow.read(self.pid)['job']['status'], 'running')
        finally:
            release.set()
            worker.join(5)
        self.flow.recover_interrupted()
        self.assertEqual(self.flow.read(self.pid)['job']['status'], 'interrupted')

    def test_ambiguous_or_linked_output_is_rejected(self):
        work = Path(self.temp.name) / 'work'
        for slug in ('book', 'other'):
            book = work / 'site' / slug
            book.mkdir(parents=True)
            (book / 'index.html').write_text('Story')
        with self.assertRaisesRegex(ValueError, '唯一'):
            output_book(work)
        (work / 'site/other/index.html').unlink()
        (work / 'site/other').rmdir()
        (work / 'external').symlink_to(self.temp.name, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, '符号链接'):
            output_book(work)

    def test_replaced_job_does_not_launch_an_old_runner(self):
        state = self.intake()
        state['job'] = {'id': 'c' * 32, 'status': 'running', 'kind': 'plan'}
        latest = dict(state, job={'id': 'd' * 32, 'status': 'running', 'kind': 'plan'})
        self.flow.write(self.pid, latest)
        with patch('workflow.subprocess.Popen') as popen:
            self.flow.run(self.pid, state, '')
            popen.assert_not_called()
        self.assertEqual(self.flow.read(self.pid)['job']['id'], 'd' * 32)

    def test_silent_output_cannot_succeed(self):
        state = self.intake()
        state['job'] = {'id': 'f' * 32, 'status': 'running', 'kind': 'produce'}
        self.flow.write(self.pid, state)
        folder = self.flow.folder(self.pid) / 'jobs' / state['job']['id']
        folder.mkdir(parents=True)
        (folder / 'result.txt').write_text('All done!')
        def complete(*args, **kwargs):
            book = folder / 'work/site/book'
            book.mkdir(parents=True)
            (book / 'index.html').write_text('<h1>Silent placeholder</h1>')
            return 0
        with patch('workflow.subprocess.Popen') as popen:
            popen.return_value.wait.side_effect = complete
            self.flow.run(self.pid, state, '')
        loaded = self.flow.read(self.pid)
        self.assertEqual(loaded['job']['status'], 'failed')
        self.assertIn('旁白音频', loaded['job']['error'])
        self.assertIsNone(loaded['artifact'])

    def test_isolated_preview_reads_assets_but_cannot_read_projects(self):
        import server
        state = self.intake()
        state['artifact'] = {'jobId': 'e' * 32}
        self.flow.write(self.pid, state)
        book = self.flow.artifact(self.pid)
        book.mkdir(parents=True)
        (book / 'index.html').write_text('<h1>Pilot</h1>')
        with patch.object(server, 'FLOW', self.flow), patch.object(server, 'STORE', self.store):
            httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            connection = http.client.HTTPConnection('127.0.0.1', httpd.server_port)
            try:
                connection.request('GET', f'/generated/{self.pid}/', headers={'Origin': 'null'})
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader('Access-Control-Allow-Origin'), '*')
                self.assertIn(b'Pilot', response.read())
                connection.request('GET', '/api/projects', headers={'Origin': 'null'})
                response = connection.getresponse()
                self.assertEqual(response.status, 403)
                response.read()
            finally:
                connection.close()
                httpd.shutdown()
                httpd.server_close()
                thread.join()


if __name__ == '__main__':
    unittest.main()
