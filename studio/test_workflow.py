import json
import base64
import http.client
import tempfile
import threading
import os
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from projects import ProjectStore
from workflow import (CAST_SCHEMA, Workflow, atomic_json, local_visual_package, materialize_character_references,
                      classify_agent_failure, output_book, preserve_character_choices, validate_cast,
                      expected_scene_sets, validate_plan, validate_selected_character_concepts)
from workflow_contract import validate_visual_package
from character_concepts import save_character_image


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = ProjectStore(self.temp.name)
        self.pid = self.store.create('Pilot')['id']
        self.flow = Workflow(self.store)

    def intake(self):
        return self.flow.update(self.pid, 'intake', {'intake': {'source': 'Water cycle', 'tier': 'lesson', 'language': 'zh', 'engine': 'edge'}})

    def test_cast_normalizes_agent_snake_case_visual_cues_to_canonical_contract(self):
        result = validate_cast([{'name': 'Little Red', 'role': 'protagonist', 'visual_cues': 'Red hood and basket'}])
        self.assertEqual(result, [{'name': 'Little Red', 'role': 'protagonist', 'visualCues': 'Red hood and basket'}])

    def test_cast_rejects_missing_visual_cues_after_alias_normalization(self):
        with self.assertRaisesRegex(ValueError, '可识别的外形线索'):
            validate_cast([{'name': 'Little Red', 'role': 'protagonist'}])

    def test_cast_output_schema_requires_every_property_for_strict_json_mode(self):
        def check(schema):
            if not isinstance(schema, dict):
                return
            properties = schema.get('properties', {})
            if properties:
                self.assertEqual(set(schema.get('required', [])), set(properties))
                for value in properties.values():
                    check(value)
            check(schema.get('items'))

        check(CAST_SCHEMA)
        self.assertNotIn('reason', CAST_SCHEMA['properties'])

    def test_plan_accepts_one_hundred_chapters(self):
        plan = {'summary': 'A long book', 'chapters': [
            {'title': f'Chapter {i + 1}', 'narration': 'A line.', 'visual': 'A scene.',
             'scenes': [{'sceneId': f'scene-{i + 1}', 'title': f'Scene {i + 1}',
                         'location': 'Shared location', 'description': 'A narrative beat.'}]}
            for i in range(100)
        ]}
        self.assertEqual(len(validate_plan(plan)['chapters']), 100)

    def test_plan_rejects_missing_or_empty_scene_inventory(self):
        base = {'summary': 'A story', 'chapters': [
            {'title': 'One', 'narration': 'Text', 'visual': 'A scene.',
             'scenes': [{'sceneId': 'one', 'title': 'One', 'location': 'Forest', 'description': 'Red enters.'}]}
        ]}
        missing = json.loads(json.dumps(base))
        del missing['chapters'][0]['scenes']
        empty = json.loads(json.dumps(base))
        empty['chapters'][0]['scenes'] = []
        for invalid in (missing, empty):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, '必须列出 1–200 个叙事场景'):
                validate_plan(invalid)

    def test_expected_scene_sets_covers_all_chapters_and_deduplicates_locations(self):
        plan = {'chapters': [
            {'scenes': [
                {'location': 'Forest'}, {'location': 'Grandma’s house'},
            ]},
            {'scenes': [
                {'location': 'forest'}, {'location': 'House interior'},
            ]},
        ]}
        self.assertEqual(expected_scene_sets(plan), ['Forest', 'Grandma’s house', 'House interior'])

    def test_storyboard_job_accepts_animatic_return_stage(self):
        state = self.approved_plan()
        state['intake']['tier'] = 'picture'
        state['contract']['artifacts']['visualPackage']['status'] = 'approved'
        self.flow.write(self.pid, state)
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen') as worker:
            worker.return_value.wait.return_value = 0
            started = self.flow.start(self.pid, 'storyboard', return_stage='animatic')
        self.assertEqual(started['job']['returnStage'], 'animatic')
        self.assertEqual(started['job']['kind'], 'storyboard')
        self.assertEqual(started['contract']['artifacts']['storyboard']['status'], 'running')
        self.assertTrue((self.flow.folder(self.pid) / 'jobs' / started['job']['id'] / 'snapshot.json').is_file())

    def test_job_rejects_mismatched_return_stage_before_starting_worker(self):
        self.approved_plan()
        with patch('workflow.subprocess.Popen') as worker:
            for kind, stage in [('storyboard', 'cast'), ('visual', 'animatic'), ('plan', 'animatic')]:
                with self.subTest(kind=kind, stage=stage), self.assertRaisesRegex(ValueError, '任务返回阶段无效'):
                    self.flow.start(self.pid, kind, return_stage=stage)
            worker.assert_not_called()

    def storyboard_job(self, result):
        state = self.approved_plan(chapters=2)
        state['intake']['tier'] = 'picture'
        state['contract']['artifacts']['visualPackage']['status'] = 'approved'
        self.flow.write(self.pid, state)
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen') as worker:
            worker.return_value.wait.return_value = 0
            started = self.flow.start(self.pid, 'storyboard', return_stage='animatic')
        folder = self.flow.folder(self.pid) / 'jobs' / started['job']['id']

        def execute(command, **kwargs):
            self.assertIn('--output-schema', command)
            schema = json.loads(Path(command[command.index('--output-schema') + 1]).read_text())
            self.assertEqual(schema['required'], ['scenes'])
            self.assertNotIn('Implement the APPROVED plan', command[-1])
            self.assertIn('BEFORE production', command[-1])
            brief = json.loads((folder / 'work/request.json').read_text())
            self.assertNotIn('sources', brief)
            self.assertFalse((folder / 'work/engine').exists())
            self.assertFalse((folder / 'work/cast_assets.py').exists())
            (folder / 'result.txt').write_text(json.dumps(result))
            self.assertEqual(self.flow.read(self.pid)['job']['phase'], 'storyboard_generating')
            return worker.return_value

        with patch('workflow.subprocess.Popen', side_effect=execute), patch.object(self.flow, 'check_artifact') as check:
            worker.return_value.poll.return_value = 0
            self.flow.run(self.pid, started, '')
            check.assert_not_called()
        return self.flow.read(self.pid)

    def storyboard_result(self):
        return {'scenes': [{'chapter': index, 'sceneId': f'chapter-{index}-scene-1', 'title': f'Chapter {index}',
            'lines': [{'lineId': 'line-1', 'speakerId': None, 'text': 'The water moves.'}],
            'shots': [{'shotId': 'shot-1', 'visual': 'Water moves over a rock.',
                       'speakerText': 'The water moves.', 'cast': [], 'set': 'River', 'props': [],
                       'framing': 'wide', 'motion': 'static', 'transition': 'cut',
                       'motivation': 'Establish the river.', 'start': 0, 'end': 3}]}
            for index in (1, 2)]}

    def test_storyboard_executor_saves_editable_draft_and_can_approve(self):
        state = self.storyboard_job(self.storyboard_result())
        self.assertEqual(state['job']['status'], 'succeeded')
        self.assertEqual(state['job']['phase'], 'storyboard_ready')
        self.assertEqual(state['approvedStoryboard']['status'], 'draft')
        self.assertEqual(state['contract']['artifacts']['storyboard']['status'], 'ready')
        self.assertIn('Water moves over a rock.', state['approvedStoryboard']['content'])
        draft = state['approvedStoryboard']
        draft['scenes'][0]['shots'][0]['visual'] = 'Water flows past the cottage.'
        state = self.flow.update(self.pid, 'save-storyboard', {'storyboard': draft})
        self.assertIn('Water flows past the cottage.', state['approvedStoryboard']['content'])
        state = self.flow.update(self.pid, 'approve-storyboard', {})
        self.assertEqual(state['approvedStoryboard']['status'], 'approved')
        self.assertEqual(state['contract']['stage'], 'animatic')

    def test_storyboard_executor_rejects_incomplete_chapter_coverage(self):
        result = self.storyboard_result()
        result['scenes'].pop()
        state = self.storyboard_job(result)
        self.assertEqual(state['job']['status'], 'failed')
        self.assertIn('全部章节', state['job']['error'])
        self.assertEqual(state['contract']['artifacts']['storyboard']['status'], 'failed')
        self.assertFalse(state['approvedStoryboard']['scenes'])

    def test_storyboard_executor_rejects_invalid_structure(self):
        state = self.storyboard_job({'scenes': []})
        self.assertEqual(state['job']['status'], 'failed')
        self.assertEqual(state['job']['phase'], 'storyboard_failed')
        self.assertFalse(state['approvedStoryboard']['scenes'])

    def test_storyboard_output_schema_has_strict_required_fields(self):
        from workflow import STORYBOARD_SCHEMA

        def check(schema):
            if schema.get('type') == 'object':
                self.assertFalse(schema['additionalProperties'])
                self.assertEqual(set(schema['required']), set(schema['properties']))
                for child in schema['properties'].values():
                    check(child)
            if 'items' in schema:
                check(schema['items'])

        check(STORYBOARD_SCHEMA)

    def approved_plan(self, chapters=1):
        self.intake()
        plan = {'summary': 'A complete story package', 'chapters': [
            {'title': f'Chapter {index + 1}', 'narration': 'The water moves.', 'visual': 'Layered paper scene with a clear foreground and background.',
             'scenes': [{'sceneId': f'chapter-{index + 1}-scene-1', 'title': 'The water moves',
                         'location': 'River', 'description': 'Water moves through the landscape.'}]}
            for index in range(chapters)
        ]}
        self.flow.update(self.pid, 'plan', {'plan': plan})
        self.flow.update(self.pid, 'approve-plan', {})
        return self.flow.read(self.pid)

    def review_ready_state(self):
        state = self.approved_plan()
        job_id = 'review-proof-job'
        job_dir = self.flow.folder(self.pid) / 'jobs' / job_id
        book = job_dir / 'work' / 'site' / 'book'
        book.mkdir(parents=True)
        (book / 'index.html').write_text('<html>proof</html>')
        fingerprint = self.flow.fingerprint(book)
        evidence = job_dir / 'runtime-check.json'
        atomic_json(evidence, {'version': 1, 'passed': True, 'errors': [], 'nativeReview': []})
        state.update(job={'id': job_id, 'kind': 'produce', 'status': 'succeeded'},
                     artifact={'jobId': job_id, 'slug': 'book', 'verification': {
                         'version': 1, 'passed': True, 'fingerprint': fingerprint,
                         'evidence': str(evidence)}}, artifactStale=False)
        state['contract']['artifacts']['directorReview'].update(status='ready')
        self.flow.write(self.pid, state)
        return fingerprint

    def test_review_actions_reject_client_forged_checks_and_findings(self):
        self.approved_plan()
        with self.assertRaisesRegex(ValueError, '验收|宿主验收证据'):
            self.flow.update(self.pid, 'technical-review', {'checks': [{'passed': True}]})
        with self.assertRaisesRegex(ValueError, '验收|宿主验收证据'):
            self.flow.update(self.pid, 'director-review', {'findings': []})
        self.assertEqual(self.flow.read(self.pid)['contract']['artifacts']['directorReview']['status'], 'missing')

    def test_review_receipts_are_bound_to_current_artifact_fingerprint(self):
        fingerprint = self.review_ready_state()
        reviewed = self.flow.update(self.pid, 'technical-review', {'checks': [{'passed': True}]})
        self.assertEqual(reviewed['contract']['artifacts']['technicalReview']['status'], 'passed')
        self.assertEqual(reviewed['contract']['artifacts']['technicalReview']['fingerprint'], fingerprint)
        with self.assertRaisesRegex(ValueError, '独立导演审查报告'):
            self.flow.update(self.pid, 'director-review', {'findings': []})
        state = self.flow.read(self.pid)
        state['artifact']['directorReport'] = {'passed': True, 'findings': [], 'artifactFingerprint': 'wrong'}
        self.flow.write(self.pid, state)
        with self.assertRaisesRegex(ValueError, '独立导演审查报告'):
            self.flow.update(self.pid, 'director-review', {'findings': []})

    def test_delivery_cannot_reuse_approval_for_another_artifact(self):
        self.review_ready_state()
        state = self.flow.read(self.pid)
        state['contract']['artifacts']['directorReview'].update(status='approved', fingerprint='old-artifact')
        self.flow.write(self.pid, state)
        with self.assertRaisesRegex(ValueError, '导演审查未通过'):
            self.flow.update(self.pid, 'delivery', {'formats': {'static': 'ready'}})

    def test_artifact_approval_requires_matching_passing_director_report(self):
        fingerprint = self.review_ready_state()
        state = self.flow.read(self.pid)
        state['artifact']['directorReport'] = {'passed': True, 'findings': [], 'artifactFingerprint': 'wrong'}
        self.flow.write(self.pid, state)
        with self.assertRaisesRegex(ValueError, '导演审查发现'):
            self.flow.update(self.pid, 'approve-artifact', {})
        state = self.flow.read(self.pid)
        state['artifact']['directorReport']['artifactFingerprint'] = fingerprint
        self.flow.write(self.pid, state)
        approved = self.flow.update(self.pid, 'approve-artifact', {})
        self.assertTrue(approved['artifactApproved'])
        self.assertEqual(approved['contract']['artifacts']['directorReview']['fingerprint'], fingerprint)

    def test_upstream_failure_has_clear_recovery_message(self):
        code, message = classify_agent_failure(
            'ERROR: {"error":{"message":"Upstream request failed","type":"upstream_error"}}', 1)
        self.assertEqual(code, 'upstream_error')
        self.assertIn('模型服务', message)
        self.assertIn('故事内容和人物清单没有被修改', message)
        self.assertNotIn('Agent 执行失败', message)

    def test_untrusted_directory_failure_is_actionable(self):
        code, message = classify_agent_failure(
            'Not inside a trusted directory and --skip-git-repo-check was not specified.', 1)
        self.assertEqual(code, 'untrusted_directory')
        self.assertIn('续跑命令缺少仓库检查参数', message)

    def test_production_agent_persists_session_and_retry_uses_resume_command(self):
        session_id = '12345678-1234-1234-1234-123456789abc'
        job_id = 'session-start'
        state = self.flow.read(self.pid)
        state['job'] = {'id': job_id, 'status': 'running', 'kind': 'produce'}
        self.flow.write(self.pid, state)
        folder = self.flow.folder(self.pid) / 'jobs' / job_id / 'steps' / 'shared-design'
        (folder / 'work').mkdir(parents=True)
        atomic_json(folder / 'work/request.json', {'chapterNumber': 1, 'castOptions': [{'id': 'red'}],
                    'setOptions': [{'name': 'forest'}], 'propOptions': [{'name': 'basket'}],
                    'requiredReferences': ['stories.md']})
        atomic_json(folder.parent.parent / 'pipeline.json', {'steps': [{'id': 'shared-design', 'status': 'running'}]})
        commands = []

        class Process:
            pid = 4321
            def poll(self): return 0
            def wait(self, *args, **kwargs): return 0

        def popen(command, **kwargs):
            commands.append((command, kwargs))
            if len(commands) == 1:
                kwargs['stdout'].write(json.dumps({'type': 'thread.started', 'thread_id': session_id}) + '\n')
                kwargs['stdout'].flush()
            return Process()

        with patch('workflow.subprocess.Popen', side_effect=popen):
            self.flow.production_agent(self.pid, state, folder, 'produce this scoped step')
        saved = json.loads((folder.parent.parent / 'pipeline.json').read_text())['steps'][0]
        self.assertEqual(saved['sessionId'], session_id)
        self.assertEqual(saved['sessionCwd'], str((folder / 'work').resolve()))
        self.assertNotIn('--ephemeral', commands[0][0])
        self.assertIn('--json', commands[0][0])
        execution = json.loads((folder / 'execution.json').read_text())
        self.assertEqual(execution['contextSources']['characterCount'], 1)
        self.assertEqual(execution['contextSources']['setCount'], 1)
        self.assertEqual(execution['contextSources']['propCount'], 1)

        retry_id = 'session-retry'
        retry_state = self.flow.read(self.pid)
        retry_state['job'] = {'id': retry_id, 'status': 'running', 'kind': 'produce'}
        self.flow.write(self.pid, retry_state)
        retry = self.flow.folder(self.pid) / 'jobs' / retry_id / 'steps' / 'shared-design'
        (retry / 'work').mkdir(parents=True)
        atomic_json(retry / 'work/request.json', {'chapterNumber': 3, 'castOptions': [{'id': 'wolf'}],
                    'setOptions': [{'name': 'cottage'}], 'propOptions': [{'name': 'door'}]})
        atomic_json(retry.parent.parent / 'pipeline.json', {'steps': [{'id': 'shared-design', 'status': 'running',
            'sessionId': session_id, 'sessionCwd': saved['sessionCwd'], 'resumeMode': 'session'}]})
        (folder / 'work' / 'partial-output.txt').write_text('retained model work')
        with patch('workflow.subprocess.Popen', side_effect=popen):
            self.flow.production_agent(self.pid, retry_state, retry, 'continue this scoped step')
        resumed_command, resumed_options = commands[1]
        self.assertEqual(resumed_command[1:6], ['exec', 'resume', '--json', '--skip-git-repo-check', session_id])
        self.assertEqual(resumed_command[6:8], ['-o', str(retry / 'result.txt')])
        self.assertEqual(resumed_options['cwd'], saved['sessionCwd'])
        refreshed_request = json.loads((Path(saved['sessionCwd']) / 'request.json').read_text())
        self.assertEqual(refreshed_request['chapterNumber'], 3)
        self.assertEqual(refreshed_request['propOptions'][0]['name'], 'door')
        self.assertIn('authoritative current contract', resumed_command[-1])
        self.assertEqual((retry / 'work/partial-output.txt').read_text(), 'retained model work')

    def test_production_agent_upstream_retry_resumes_compactly_without_deleting_worktree(self):
        session_id = '12345678-1234-1234-1234-123456789abc'
        job_id = 'upstream-session-retry'
        state = self.flow.read(self.pid)
        state['job'] = {'id': job_id, 'status': 'running', 'kind': 'produce'}
        self.flow.write(self.pid, state)
        folder = self.flow.folder(self.pid) / 'jobs' / job_id / 'steps' / 'shared-design'
        (folder / 'work').mkdir(parents=True)
        atomic_json(folder.parent.parent / 'pipeline.json', {'steps': [{'id': 'shared-design', 'status': 'running'}]})
        output = folder / 'work' / 'completed.txt'
        output.write_text('keep this work')
        commands = []

        class Process:
            pid = 4322
            def __init__(self, code): self.code = code
            def poll(self): return self.code
            def wait(self, *args, **kwargs): return self.code

        def popen(command, **kwargs):
            commands.append(command)
            if len(commands) == 1:
                kwargs['stdout'].write(json.dumps({'type': 'thread.started', 'thread_id': session_id}) + '\n')
                kwargs['stdout'].write('ERROR: {"error":{"type":"upstream_error"}}\n')
                kwargs['stdout'].flush()
                return Process(1)
            return Process(0)

        with patch('workflow.subprocess.Popen', side_effect=popen):
            self.flow.production_agent(self.pid, state, folder, 'full initial context and scoped work')

        self.assertEqual(commands[1][1:6], ['exec', 'resume', '--json', '--skip-git-repo-check', session_id])
        self.assertEqual(commands[1][6:8], ['-o', str(folder / 'result.txt')])
        self.assertIn('Continue the same production step', commands[1][-1])
        self.assertNotIn('full initial context', commands[1][-1])
        self.assertEqual(output.read_text(), 'keep this work')

    def test_production_agent_keeps_running_past_previous_five_minute_limit(self):
        job_id = 'long-running-agent'
        state = self.flow.read(self.pid)
        state['job'] = {'id': job_id, 'status': 'running', 'kind': 'produce'}
        self.flow.write(self.pid, state)
        folder = self.flow.folder(self.pid) / 'jobs' / job_id / 'steps' / 'shared-design'
        (folder / 'work').mkdir(parents=True)
        atomic_json(folder.parent.parent / 'pipeline.json', {'steps': [{'id': 'shared-design', 'status': 'running'}]})

        class Process:
            pid = 4323
            calls = 0
            def poll(self):
                self.calls += 1
                return 0 if self.calls > 305 else None
            def wait(self, *args, **kwargs): return 0

        process = Process()
        with patch('workflow.subprocess.Popen', return_value=process), patch('workflow.time.sleep') as sleep:
            self.flow.production_agent(self.pid, state, folder, 'continue the scoped step')

        self.assertGreater(process.calls, 300)
        self.assertGreater(sleep.call_count, 300)
        execution = json.loads((folder / 'execution.json').read_text())
        self.assertNotIn('timeoutSeconds', execution)

    def test_visual_failure_is_recovered_as_upstream_error(self):
        state = self.approved_plan()
        state['intake']['tier'] = 'picture'
        state['plan']['characters'] = [{'name': 'Red', 'role': 'protagonist', 'visualCues': 'Red hood and basket'}]
        state['planApproved'] = True
        state['job'] = {'id': 'visual-job', 'kind': 'visual', 'status': 'failed',
                        'returnStage': 'cast', 'error': 'Agent 执行失败，请展开执行记录查看网络、认证或依赖错误。'}
        state['contract']['artifacts']['visualPackage'].update(status='failed', error=state['job']['error'])
        self.flow.write(self.pid, state)
        log = self.flow.folder(self.pid) / 'jobs' / 'visual-job' / 'agent.log'
        log.parent.mkdir(parents=True)
        log.write_text('ERROR: {"error":{"message":"Upstream request failed","type":"upstream_error"}}')

        loaded = self.flow.read(self.pid)

        self.assertEqual(loaded['job']['status'], 'failed')
        self.assertEqual(loaded['job']['failureCode'], 'upstream_error')
        self.assertEqual(loaded['contract']['artifacts']['visualPackage']['status'], 'missing')
        self.assertEqual(loaded['visualGeneration']['status'], 'queued')
        self.assertIn('自动重新准备', loaded['contract']['artifacts']['visualPackage']['error'])

    def test_visual_job_retries_one_upstream_failure_and_completes(self):
        self.approved_plan()
        call_count = 0

        class Process:
            def __init__(self, code): self.code = code
            def poll(self): return self.code
            def wait(self, *args, **kwargs): return self.code

        def popen(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                kwargs['stdout'].write('ERROR: {"error":{"message":"Upstream request failed","type":"upstream_error"}}\n')
                kwargs['stdout'].flush()
                return Process(1)
            return Process(0)

        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen', side_effect=popen):
            started = self.flow.start(self.pid, 'visual')
            folder = self.flow.folder(self.pid) / 'jobs' / started['job']['id']
            (folder / 'result.txt').write_text(json.dumps(local_visual_package(self.flow.read(self.pid))), encoding='utf-8')
            self.flow.run(self.pid, started, '')

        loaded = self.flow.read(self.pid)
        self.assertEqual(call_count, 3)  # worker, failed agent attempt, successful retry
        self.assertEqual(loaded['job']['status'], 'succeeded')
        self.assertEqual(loaded['job']['autoRetryAttempt'], 1)

    def test_cast_visual_job_recovers_to_story_matched_package_after_upstream_retries(self):
        self.approved_plan()
        state = self.flow.read(self.pid)
        state['intake']['tier'] = 'picture'
        state['plan']['characters'] = [{'name': 'Red', 'role': 'protagonist', 'visualCues': 'Red hood and basket'}]
        state['planApproved'] = True
        self.flow.write(self.pid, state)
        call_count = 0

        class Process:
            def poll(self): return 1
            def wait(self, *args, **kwargs): return 1

        def popen(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count > 1:
                kwargs['stdout'].write('ERROR: {"error":{"message":"Upstream request failed","type":"upstream_error"}}\n')
                kwargs['stdout'].flush()
                return Process()
            process = Process()
            process.poll = lambda: 0
            process.wait = lambda *args, **kwargs: 0
            return process

        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen', side_effect=popen):
            started = self.flow.start(self.pid, 'visual', return_stage='cast')
            self.flow.run(self.pid, started, '')

        loaded = self.flow.read(self.pid)
        visual = loaded['contract']['artifacts']['visualPackage']
        self.assertEqual(call_count, 3)  # worker plus two agent attempts
        self.assertEqual(loaded['job']['status'], 'failed')
        self.assertEqual(loaded['job']['failureCode'], 'upstream_error')
        self.assertEqual(visual['status'], 'missing')
        self.assertEqual(loaded['visualGeneration']['mode'], 'concepts_pending')
        self.assertEqual(loaded['visualGeneration']['status'], 'queued')

    def run_visual_job(self, feedback=''):
        """Run a visual job with the JSON artifact a real visual agent returns."""
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen') as popen:
            popen.return_value.poll.return_value = 0
            popen.return_value.wait.return_value = 0
            job = self.flow.start(self.pid, 'visual', feedback)
            package = local_visual_package(self.flow.read(self.pid), feedback)
            folder = self.flow.folder(self.pid) / 'jobs' / job['job']['id']
            folder.mkdir(parents=True, exist_ok=True)
            (folder / 'result.txt').write_text(json.dumps(package), encoding='utf-8')
            self.flow.run(self.pid, job, feedback)
        return job

    def align_chapters(self):
        state = self.flow.read(self.pid)
        folder = self.flow.folder(self.pid) / 'narration'
        folder.mkdir(parents=True, exist_ok=True)
        for index, chapter in enumerate(state['plan']['chapters']):
            audio = folder / f'chapter-{index + 1:02d}.mp3'
            audio.write_bytes(b'chapter audio')
            meta = audio.with_suffix('.json')
            meta.write_text(json.dumps({'text': chapter['narration'], 'timing': {
                'dur': 2.0, 'words': [[0.2, word] for word in chapter['narration'].split()],
                'alignment': 'aligned', 'method': 'test'}}))
            self.flow.update(self.pid, 'chapter-audio', {'chapterIndex': index})

    def production_ready_state(self, job_id, kind='produce'):
        self.approved_plan()
        self.align_chapters()
        state = self.flow.read(self.pid)
        state['job'] = {'id': job_id, 'status': 'running', 'kind': kind}
        self.flow.write(self.pid, state)
        return state

    def test_activity_reports_elapsed_time_phase_and_idle_without_percentage(self):
        state = self.production_ready_state('activity-job')
        state['job']['started'] = time.time() - 125
        self.flow.write(self.pid, state)
        folder = self.flow.folder(self.pid) / 'jobs' / 'activity-job'
        folder.mkdir(parents=True)
        log = folder / 'agent.log'
        log.write_text("exec python lint.py\nsucceeded:\n1 chapters: 0 errors, 0 warnings\n")
        os.utime(log, (time.time() - 70, time.time() - 70))

        activity = self.flow.activity(self.pid)

        self.assertEqual(activity['phase'], 'produce')  # Legacy logs do not prove a current step.
        self.assertGreaterEqual(activity['elapsedSeconds'], 125)
        self.assertGreaterEqual(activity['idleSeconds'], 70)
        self.assertTrue(activity['running'])
        self.assertNotIn('percent', activity)

    def test_completed_activity_uses_recorded_finish_time(self):
        state = self.production_ready_state('finished-activity-job')
        state['job'].update(status='succeeded', started=time.time() - 900, finished=time.time() - 30)
        self.flow.write(self.pid, state)

        activity = self.flow.activity(self.pid)

        self.assertGreaterEqual(activity['elapsedSeconds'], 869)
        self.assertLessEqual(activity['elapsedSeconds'], 871)
        self.assertFalse(activity['running'])

    def test_activity_uses_persisted_chapter_receipts_not_model_log_claims(self):
        self.production_ready_state('structured-progress')
        folder = self.flow.folder(self.pid) / 'jobs/structured-progress'
        folder.mkdir(parents=True)
        (folder / 'agent.log').write_text('All chapters complete; final browser checks passed')
        atomic_json(folder / 'pipeline.json', {'activeStep': 'ch02', 'completedChapters': [1], 'totalChapters': 6,
                    'updatedAt': time.time(), 'steps': [{'id': 'ch02', 'label': 'chapter', 'phase': 'shotplan', 'status': 'running'}]})
        activity = self.flow.activity(self.pid)
        self.assertEqual(activity['phase'], 'shotplan')
        self.assertEqual(activity['pipeline']['completedChapters'], [1])
        self.assertEqual(activity['pipeline']['totalChapters'], 6)

    def test_activity_projects_per_step_reported_usage_and_live_usage_once(self):
        self.production_ready_state('usage-steps')
        folder = self.flow.folder(self.pid) / 'jobs/usage-steps'
        finished = folder / 'steps' / 'shared-design'
        live = folder / 'steps' / 'scene-01'
        (finished / 'work').mkdir(parents=True)
        (live / 'work').mkdir(parents=True)
        atomic_json(folder / 'pipeline.json', {'activeStep': 'scene-01', 'activeSteps': ['scene-01'], 'steps': [
            {'id': 'shared-design', 'phase': 'shared_design', 'status': 'succeeded'},
            {'id': 'scene-01', 'phase': 'chapter', 'status': 'running'}]})
        (finished / 'invocations.jsonl').write_text(json.dumps({'usage': {'input_tokens': 100,
            'cached_input_tokens': 60, 'output_tokens': 12, 'turns': 1}}) + '\n')
        atomic_json(live / 'execution.json', {'attempt': 1, 'logOffset': 0})
        (live / 'agent.log').write_text(json.dumps({'type': 'turn.completed', 'usage': {
            'input_tokens': 30, 'cached_input_tokens': 10, 'output_tokens': 4}}) + '\n')

        activity = self.flow.activity(self.pid)

        by_id = {step['id']: step['tokenUsage'] for step in activity['pipeline']['steps']}
        self.assertEqual(by_id['shared-design']['status'], 'available')
        self.assertEqual(by_id['shared-design']['usage']['input_tokens'], 100)
        self.assertEqual(by_id['scene-01']['status'], 'available')
        self.assertEqual(by_id['scene-01']['usage']['input_tokens'], 30)
        self.assertEqual(activity['tokenUsage']['usage']['input_tokens'], 130)
        self.assertEqual(activity['tokenUsage']['invocations'], 2)

    def test_activity_distinguishes_missing_usage_from_no_model_call(self):
        state = self.production_ready_state('usage-status', kind='plan')
        state['job'].update(status='failed', finished=time.time())
        self.flow.write(self.pid, state)
        folder = self.flow.folder(self.pid) / 'jobs/usage-status'
        folder.mkdir(parents=True)
        (folder / 'invocations.jsonl').write_text(json.dumps({'status': 'failed', 'usageAvailable': False,
            'usage': {'input_tokens': 0, 'cached_input_tokens': 0, 'output_tokens': 0, 'turns': 0}}) + '\n')

        activity = self.flow.activity(self.pid)

        self.assertEqual(activity['tokenUsage']['status'], 'unavailable')

        folder = self.flow.folder(self.pid) / 'jobs/usage-status'
        (folder / 'invocations.jsonl').write_text('\n'.join([
            json.dumps({'status': 'succeeded', 'usage': {'input_tokens': 20, 'cached_input_tokens': 5,
                'output_tokens': 3, 'turns': 1}}),
            json.dumps({'status': 'failed', 'error': 'provider omitted usage'}),
        ]) + '\n')
        activity = self.flow.activity(self.pid)
        self.assertEqual(activity['tokenUsage']['status'], 'partial')
        self.assertEqual(activity['tokenUsage']['usage']['input_tokens'], 20)

    def test_activity_keeps_revision_and_scene_audio_as_separate_stages(self):
        state = self.production_ready_state('usage-stage-ledger', kind='revise')
        folder = self.flow.folder(self.pid) / 'jobs/usage-stage-ledger'
        pipeline = {'activeStep': None, 'steps': []}
        atomic_json(folder / 'pipeline.json', pipeline)
        atomic_json(folder / 'snapshot.json', state)
        storyboard_content = json.dumps({'scenes': [{'chapter': 1, 'sceneId': 'scene-1'}]})
        fingerprint = __import__('hashlib').sha256(storyboard_content.encode()).hexdigest()
        state['approvedStoryboard'] = {'content': storyboard_content, 'fingerprint': fingerprint,
                                       'scenes': [{'chapter': 1, 'sceneId': 'scene-1'}]}
        self.flow.write(self.pid, state)
        status_path = self.flow.folder(self.pid) / 'narration/scenes/.status' / f'{fingerprint}.json'
        atomic_json(status_path, {'1:scene-1': {'status': 'complete', 'stage': 'complete'}})

        activity = self.flow.activity(self.pid)

        self.assertEqual(activity['workflowUsage']['revise']['status'], 'not_called')
        self.assertEqual(activity['workflowUsage']['audio']['status'], 'not_measured')
        self.assertIn('1 / 1', activity['workflowUsage']['audio']['detail'])

    def test_activity_exposes_cast_phase_and_failed_terminal_state(self):
        state = self.production_ready_state('failed-cast-job', kind='cast')
        state['job'].update(status='failed', started=time.time() - 9, finished=time.time(), error='Agent returned invalid cast data')
        self.flow.write(self.pid, state)
        activity = self.flow.activity(self.pid)
        self.assertEqual(activity['phase'], 'cast')
        self.assertFalse(activity['running'])
        self.assertEqual(self.flow.read(self.pid)['job']['error'], 'Agent returned invalid cast data')

    def test_visual_job_generates_a_concrete_package(self):
        state = self.approved_plan()
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen') as popen:
            popen.return_value.poll.return_value = 0
            popen.return_value.wait.return_value = 0
            started = self.flow.start(self.pid, 'visual')
            folder = self.flow.folder(self.pid) / 'jobs' / started['job']['id']
            (folder / 'result.txt').write_text(json.dumps(local_visual_package(self.flow.read(self.pid))), encoding='utf-8')
            self.flow.run(self.pid, started, '')
        self.assertEqual(popen.call_count, 2)
        loaded = self.flow.read(self.pid)
        visual = loaded['contract']['artifacts']['visualPackage']
        self.assertEqual(loaded['job']['status'], 'succeeded')
        self.assertEqual(visual['status'], 'ready')
        self.assertEqual(loaded['visualGeneration']['mode'], 'agent')
        self.assertTrue(visual['package']['style'])
        self.assertTrue(visual['package']['sets'])
        self.assertTrue((self.flow.folder(self.pid) / 'jobs' / started['job']['id'] / 'result.txt').is_file())

    def test_visual_regeneration_increments_version_and_keeps_feedback(self):
        self.approved_plan()
        self.run_visual_job()
        version = self.flow.read(self.pid)['contract']['artifacts']['visualPackage']['version']
        self.run_visual_job('Move the house behind the character')
        visual = self.flow.read(self.pid)['contract']['artifacts']['visualPackage']
        self.assertEqual(visual['status'], 'ready')
        self.assertEqual(visual['version'], version + 1)
        self.assertIn('Move the house behind the character', visual['package']['style'])

    def test_visual_review_records_feedback_and_scope(self):
        self.approved_plan()
        self.run_visual_job()
        loaded = self.flow.update(self.pid, 'visual-review', {
            'feedback': 'Keep the house behind Little Red in shot 03.',
            'scope': 'sets',
        })
        visual = loaded['contract']['artifacts']['visualPackage']
        self.assertEqual(visual['reviewStatus'], 'changes_requested')
        self.assertEqual(visual['reviewScope'], 'sets')
        self.assertEqual(visual['reviewFeedback'], 'Keep the house behind Little Red in shot 03.')

    def test_visual_review_can_target_one_named_character(self):
        self.intake()
        plan = {'summary': 'A story with a named cast', 'characters': [
            {'name': 'Mara', 'role': 'protagonist', 'visualCues': 'Red hood and round glasses'},
            {'name': 'Wolf', 'role': 'antagonist', 'visualCues': 'Grey fur and a green vest'},
        ], 'chapters': [{'title': 'The meeting', 'narration': 'Mara meets the Wolf.', 'visual': 'They meet in the forest.', 'scenes': [{'sceneId': 'meeting-1', 'title': 'Forest meeting', 'location': 'Forest', 'description': 'Mara meets the Wolf.'}]}]}
        self.flow.update(self.pid, 'plan', {'plan': plan})
        self.flow.update(self.pid, 'approve-plan', {})
        package = local_visual_package(self.flow.read(self.pid))
        self.flow.update(self.pid, 'visual', {'visualPackage': package})

        loaded = self.flow.update(self.pid, 'visual-review', {
            'feedback': 'Change the hood to blue, while keeping Mara recognizable.',
            'scope': 'characters',
            'characterName': 'Mara',
        })

        visual = loaded['contract']['artifacts']['visualPackage']
        self.assertEqual(visual['reviewScope'], 'characters')
        self.assertEqual(visual['reviewCharacter'], 'Mara')
        with self.assertRaisesRegex(ValueError, '请选择要修改的角色'):
            self.flow.update(self.pid, 'visual-review', {
                'feedback': 'Change a character.', 'scope': 'characters', 'characterName': 'Unknown',
            })

    def test_camera_defaults_are_per_shot_and_independent_of_chapter_count(self):
        for count in (1, 100):
            state = {'plan': {'chapters': [{'title': str(i)} for i in range(count)]}}
            rules = local_visual_package(state)['cameraRules']
            self.assertEqual(len(rules), 1)
            self.assertEqual(rules[0]['scope'], 'per-shot')
            for field in ('framing', 'motion', 'transition'):
                self.assertEqual(rules[0][field], 'AI decides per shot')
            self.assertNotIn('shot', rules[0])

    def test_camera_preferences_survive_validation_without_forcing_motion(self):
        package = local_visual_package({'plan': {'chapters': [{'title': 'One'}]}})
        package['cameraRules'][0]['motion'] = 'Prefer static holds'
        self.assertEqual(validate_visual_package(package)['cameraRules'][0]['motion'], 'Prefer static holds')
        package['cameraRules'][0]['scope'] = 'chapter'
        with self.assertRaisesRegex(ValueError, 'per-shot'):
            validate_visual_package(package)

    def test_camera_preferences_save_reload_and_generation_schema(self):
        self.approved_plan(chapters=3)
        job = self.run_visual_job()
        folder = self.flow.folder(self.pid) / 'jobs' / job['job']['id']
        schema = json.loads((folder / 'schema.json').read_text())['properties']['cameraRules']
        self.assertEqual(schema['maxItems'], 1)
        self.assertEqual(schema['items']['properties']['scope']['enum'], ['per-shot'])
        package = self.flow.read(self.pid)['contract']['artifacts']['visualPackage']['package']
        package['cameraRules'][0]['motion'] = 'Prefer static holds'
        self.flow.update(self.pid, 'visual-edit', {'visualPackage': package})
        loaded = Workflow(self.store).read(self.pid)['contract']['artifacts']['visualPackage']['package']
        self.assertEqual(loaded['cameraRules'], package['cameraRules'])
        self.assertEqual(len(loaded['cameraRules']), 1)

    def test_visual_generation_schema_is_strict_and_declares_puppet_type(self):
        self.approved_plan(chapters=1)
        job = self.run_visual_job()
        schema = json.loads((self.flow.folder(self.pid) / 'jobs' / job['job']['id'] / 'schema.json').read_text())
        character = schema['properties']['characters']['items']
        self.assertEqual(set(character['required']), set(character['properties']))
        self.assertEqual(character['properties']['puppetType']['enum'], ['figurePuppet', 'kidPuppet', 'beast', 'bitmap', 'lifted'])

    def test_visual_edit_invalidates_every_downstream_approval(self):
        self.approved_plan()
        self.run_visual_job()
        state = self.flow.read(self.pid)
        for name in ('animatic', 'productionManifest', 'technicalReview', 'directorReview'):
            state['contract']['artifacts'][name].update(status='approved', version=3, approvedAt=123)
        state['contract']['artifacts']['revisionFindings'].update(status='approved', items=[{'status': 'closed'}], round=2)
        state['contract']['artifacts']['delivery'].update(status='ready', formats={'mp4': 'file.mp4'}, fingerprint='old')
        state.update(artifact={'jobId': 'a' * 32}, artifactApproved=True, artifactStale=False)
        self.flow.write(self.pid, state)
        package = state['contract']['artifacts']['visualPackage']['package']
        edited = self.flow.update(self.pid, 'visual-edit', {'visualPackage': package})
        artifacts = edited['contract']['artifacts']
        for name in ('animatic', 'productionManifest', 'technicalReview', 'directorReview', 'delivery'):
            self.assertEqual(artifacts[name]['status'], 'missing', name)
            self.assertIsNone(artifacts[name]['approvedAt'], name)
        self.assertEqual(artifacts['revisionFindings']['items'], [])
        self.assertFalse(edited['artifactApproved'])
        self.assertTrue(edited['artifactStale'])
        self.assertEqual(edited['contract']['stage'], 'visual')

    def test_scroll_tier_has_no_chapter_alignment_gate(self):
        self.flow.update(self.pid, 'intake', {'intake': {
            'source': 'A visual scroll story', 'tier': 'scroll', 'language': 'en', 'engine': 'edge',
        }})
        self.flow.update(self.pid, 'plan', {'plan': {
            'summary': 'A reader-paced story',
            'chapters': [{'title': 'Step one', 'narration': 'A short card transcript.', 'visual': 'A complete scene.', 'scenes': [{'sceneId': 'step-one', 'title': 'Step one', 'location': 'Page', 'description': 'A complete scene.'}]}],
        }})
        self.flow.update(self.pid, 'approve-plan', {})
        package = local_visual_package(self.flow.read(self.pid))
        self.flow.update(self.pid, 'visual', {'visualPackage': package})
        self.flow.update(self.pid, 'approve-visual', {})
        sound = self.flow.update(self.pid, 'sound-aligned', {})
        self.assertEqual(sound['contract']['artifacts']['soundPackage']['status'], 'not-required')
        approved = self.flow.update(self.pid, 'approve-animatic', {})
        self.assertEqual(approved['contract']['artifacts']['animatic']['status'], 'approved')
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            started = self.flow.start(self.pid, 'produce')
        self.assertEqual(started['job']['kind'], 'produce')

    def test_chapter_camera_rules_are_rejected(self):
        package = local_visual_package({'plan': {'chapters': [{'title': 'One'}]}})
        package['cameraRules'] = [{'shot': 'ch01', 'framing': 'medium wide by default', 'transition': 'cut', 'safeArea': 'central 80 percent'}]
        with self.assertRaises(ValueError):
            validate_visual_package(package)

    def test_local_visual_package_preserves_each_story_character(self):
        state = {'plan': {'chapters': [], 'characters': [
            {'name': 'Mara', 'role': 'protagonist', 'visualCues': 'Red hood and round glasses'},
            {'name': 'Wolf', 'role': 'antagonist', 'visualCues': 'Grey fur and green vest'},
        ]}}
        characters = local_visual_package(state)['characters']
        self.assertEqual([item['name'] for item in characters], ['Mara', 'Wolf'])
        self.assertIn('Red hood', characters[0]['appearance'])
        self.assertTrue(all(item['frontView'] and item['sideView'] and item['continuity'] for item in characters))

    def test_cast_recovery_preserves_story_and_reopens_visual_gate(self):
        self.flow.update(self.pid, 'intake', {'intake': {
            'source': 'Little Red Riding Hood', 'tier': 'picture', 'language': 'en', 'engine': 'edge',
        }})
        original_plan = {
            'summary': 'A short retelling',
            'chapters': [{'title': 'The forest', 'narration': 'Little Red Riding Hood meets the Wolf in the forest.', 'visual': 'Little Red Riding Hood and the Wolf meet among the trees.', 'scenes': [{'sceneId': 'forest-1', 'title': 'The forest', 'location': 'Forest', 'description': 'Red meets the Wolf.'}]}],
        }
        state = self.flow.read(self.pid)
        state.update(plan=original_plan, planApproved=True)
        state['contract']['stage'] = 'visual'
        state['contract']['artifacts']['visualPackage'].update(
            status='approved', version=1,
            package={'characters': [{'name': 'Narrative subjects'}]},
        )
        self.flow.write(self.pid, state)

        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen') as popen:
            popen.return_value.poll.return_value = 0
            popen.return_value.wait.return_value = 0
            started = self.flow.start(self.pid, 'cast')
            job_folder = self.flow.folder(self.pid) / 'jobs' / started['job']['id']
            (job_folder / 'result.txt').write_text(json.dumps({'characters': [
                {'name': 'Little Red Riding Hood', 'role': 'protagonist', 'visual_cues': 'Red cloak and basket'},
                {'name': 'Wolf', 'role': 'antagonist', 'visual_cues': 'Grey fur and sharp ears'},
            ]}))
            self.flow.run(self.pid, started, '')

        recovered = self.flow.read(self.pid)
        self.assertEqual(recovered['plan']['summary'], original_plan['summary'])
        self.assertEqual(recovered['plan']['chapters'], original_plan['chapters'])
        self.assertEqual([item['name'] for item in recovered['plan']['characters']], ['Little Red Riding Hood', 'Wolf'])
        self.assertFalse(recovered['planApproved'])
        self.assertEqual(recovered['contract']['stage'], 'story')
        self.assertEqual(recovered['contract']['artifacts']['visualPackage']['status'], 'missing')
        self.assertEqual(recovered['job']['status'], 'succeeded')

    def test_plan_save_cannot_add_characters_outside_story_regeneration(self):
        self.flow.update(self.pid, 'intake', {'intake': {
            'source': 'A short story', 'tier': 'picture', 'language': 'en', 'engine': 'edge',
        }})
        plan = {'summary': 'A short story', 'characters': [
            {'name': 'Mira', 'role': 'protagonist', 'visualCues': 'Blue coat'},
        ], 'chapters': [{'title': 'The walk', 'narration': 'Mira walks home.', 'visual': 'Mira walks down a path.', 'scenes': [{'sceneId': 'walk-1', 'title': 'The path', 'location': 'Path', 'description': 'Mira walks home.'}]}]}
        self.flow.update(self.pid, 'plan', {'plan': plan})
        changed = {**plan, 'characters': plan['characters'] + [
            {'name': 'Fox', 'role': 'friend', 'visualCues': 'Orange fur'},
        ]}

        with self.assertRaisesRegex(ValueError, '人物名单由故事方案生成'):
            self.flow.update(self.pid, 'plan', {'plan': changed})

    def test_character_choices_survive_visual_package_regeneration(self):
        old = local_visual_package({'plan': {'characters': [
            {'name': 'Mara', 'role': 'hero', 'visualCues': 'Red hood'},
        ]}})
        old['characters'][0].update(puppetType='bitmap', conceptCandidates=['a' * 32], selectedConcept='a' * 32)
        regenerated = local_visual_package({'plan': {'characters': [
            {'name': 'Mara', 'role': 'hero', 'visualCues': 'Red hood'},
        ]}})

        preserved = preserve_character_choices(regenerated, old)

        self.assertEqual(preserved['characters'][0]['puppetType'], 'bitmap')
        self.assertEqual(preserved['characters'][0]['selectedConcept'], 'a' * 32)
        self.assertEqual(preserved['characters'][0]['conceptCandidates'], ['a' * 32])

    def test_character_model_sheet_is_cleared_when_story_appearance_changes(self):
        old = local_visual_package({'plan': {'characters': [
            {'name': 'Mara', 'role': 'hero', 'visualCues': 'Red hood'},
        ]}})
        old['characters'][0].update(
            puppetType='bitmap', conceptCandidates=['a' * 32], selectedConcept='a' * 32,
            designStatus='approved', designFeedback='Keep the red hood',
        )
        regenerated = local_visual_package({'plan': {'characters': [
            {'name': 'Mara', 'role': 'hero', 'visualCues': 'Blue coat and a walking stick'},
        ]}})

        preserved = preserve_character_choices(regenerated, old)

        self.assertEqual(preserved['characters'][0]['puppetType'], 'bitmap')
        self.assertNotIn('conceptCandidates', preserved['characters'][0])
        self.assertNotIn('selectedConcept', preserved['characters'][0])
        self.assertNotEqual(preserved['characters'][0].get('designStatus'), 'approved')

    def test_invalid_approved_character_package_is_queued_for_automatic_rebuild(self):
        self.flow.update(self.pid, 'intake', {'intake': {
            'source': 'Little Red Riding Hood', 'tier': 'picture', 'language': 'en', 'engine': 'edge',
        }})
        plan = {'summary': 'A short retelling', 'characters': [
            {'name': 'Red', 'role': 'protagonist', 'visualCues': 'Red hood and basket'},
        ], 'chapters': [{'title': 'The forest', 'narration': 'Red enters the forest.', 'visual': 'Red walks among trees.', 'scenes': [{'sceneId': 'forest-1', 'title': 'The forest', 'location': 'Forest', 'description': 'Red enters the forest.'}]}]}
        self.flow.update(self.pid, 'plan', {'plan': plan})
        self.flow.update(self.pid, 'approve-plan', {})
        state = self.flow.read(self.pid)
        package = local_visual_package(state)
        # The cast matches the story, but a malformed design field must still
        # invalidate the visual package and start the guided recovery path.
        package['characters'][0]['sideView'] = ''
        state['contract']['artifacts']['visualPackage'].update(status='approved', package=package)
        state['contract']['stage'] = 'visual'
        self.flow.write(self.pid, state)

        loaded = self.flow.read(self.pid)

        visual = loaded['contract']['artifacts']['visualPackage']
        self.assertEqual(visual['status'], 'missing')
        self.assertIsNone(visual['approvedAt'])
        self.assertEqual(loaded['contract']['stage'], 'visual')
        self.assertEqual(loaded['visualGeneration']['mode'], 'concepts_pending')
        self.assertEqual(loaded['visualGeneration']['status'], 'queued')
        self.assertIn('Studio 正在自动重新准备', visual['error'])

    def test_rebuild_discards_missing_character_image_references(self):
        old = local_visual_package({'plan': {'characters': [
            {'name': 'Red', 'role': 'protagonist', 'visualCues': 'Red hood and basket'},
        ]}})
        old['characters'][0].update(
            puppetType='bitmap', conceptCandidates=['a' * 32], selectedConcept='a' * 32,
            designStatus='approved',
        )
        regenerated = local_visual_package({'plan': {'characters': [
            {'name': 'Red', 'role': 'protagonist', 'visualCues': 'Red hood and basket'},
        ]}})

        preserved = preserve_character_choices(regenerated, old, self.flow.folder(self.pid))

        self.assertEqual(preserved['characters'][0]['puppetType'], 'bitmap')
        self.assertNotIn('conceptCandidates', preserved['characters'][0])
        self.assertNotIn('selectedConcept', preserved['characters'][0])
        self.assertNotEqual(preserved['characters'][0].get('designStatus'), 'approved')

    def test_selected_character_image_is_copied_into_production_reference(self):
        package = local_visual_package({'plan': {'characters': [
            {'name': 'Mara', 'role': 'hero', 'visualCues': 'Red hood'},
        ]}})
        png = b'\x89PNG\r\n\x1a\n' + b'character image bytes'
        image_id = save_character_image(self.flow.folder(self.pid), png, '.png')
        package['characters'][0].update(conceptCandidates=[image_id], selectedConcept=image_id)
        work = Path(self.temp.name) / 'production-work'

        materialize_character_references(package, self.flow.folder(self.pid), work)

        reference = work / package['characters'][0]['imageReference']
        self.assertEqual(reference.read_bytes(), png)
        self.assertEqual(package['characters'][0]['imageReference'], 'visual-references/characters/character-01.png')

    def test_stale_selected_character_image_blocks_production(self):
        package = local_visual_package({'plan': {'characters': [
            {'name': 'Mara', 'role': 'hero', 'visualCues': 'Red hood'},
        ]}})
        package['characters'][0].update(conceptCandidates=['b' * 32], selectedConcept='b' * 32)

        with self.assertRaisesRegex(ValueError, '图片不存在，请重新上传或生成'):
            materialize_character_references(package, self.flow.folder(self.pid), Path(self.temp.name) / 'work')

    def test_character_media_rejects_missing_or_out_of_sync_design_package(self):
        import server
        state = {
            'planApproved': True,
            'plan': {'characters': [{'name': 'Little Red', 'visualCues': 'Red hood'}]},
            'contract': {'artifacts': {'visualPackage': {'status': 'missing', 'package': {'characters': []}}}},
        }
        with self.assertRaisesRegex(ValueError, '还没有可审阅的角色设定'):
            server.require_cast_design_package(state)
        state['plan'] = {'characters': [{'name': 'Little Red', 'visualCues': 'Red hood'}], 'chapters': [{'title': 'The forest'}]}
        state['intake'] = {'tier': 'picture'}
        package = local_visual_package(state)
        state['contract']['artifacts']['visualPackage'] = {'status': 'ready', 'package': package}
        self.assertEqual(server.require_cast_design_package(state)['characters'][0]['name'], 'Little Red')
        state['plan']['characters'].append({'name': 'Wolf', 'visualCues': 'Grey fur'})
        with self.assertRaisesRegex(ValueError, '角色设定与当前故事不一致'):
            server.require_cast_design_package(state)

    def test_picture_visual_approval_requires_selected_character_art(self):
        self.flow.update(self.pid, 'intake', {'intake': {
            'source': 'Little Red Riding Hood', 'tier': 'picture', 'language': 'en', 'engine': 'edge',
        }})
        self.flow.update(self.pid, 'plan', {'plan': {
            'summary': 'A story with a named character',
            'characters': [{'name': 'Red', 'role': 'protagonist', 'visualCues': 'Red hood and basket'}],
            'chapters': [{'title': 'The path', 'narration': 'Red walks.', 'visual': 'Red walks through a forest.', 'scenes': [{'sceneId': 'path-1', 'title': 'The path', 'location': 'Forest', 'description': 'Red walks.'}]}],
        }})
        self.flow.update(self.pid, 'approve-plan', {})
        package = local_visual_package(self.flow.read(self.pid))
        self.flow.update(self.pid, 'visual', {'visualPackage': package})

        with self.assertRaisesRegex(ValueError, '选择或上传一张形象参考图'):
            self.flow.update(self.pid, 'approve-visual', {})

        image_id = save_character_image(self.flow.folder(self.pid), b'\x89PNG\r\n\x1a\nreference', '.png')
        package['characters'][0].update(conceptCandidates=[image_id], selectedConcept=image_id)
        self.flow.update(self.pid, 'visual-edit', {'visualPackage': package})

        with self.assertRaisesRegex(ValueError, '逐个确认角色造型'):
            self.flow.update(self.pid, 'approve-visual', {})

        self.flow.update(self.pid, 'confirm-character-design', {'characterName': 'Red'})
        approved = self.flow.update(self.pid, 'approve-visual', {})
        self.assertEqual(approved['contract']['artifacts']['visualPackage']['status'], 'approved')

    def test_picture_visual_approval_requires_every_story_character_to_be_confirmed(self):
        self.flow.update(self.pid, 'intake', {'intake': {
            'source': 'Little Red Riding Hood', 'tier': 'picture', 'language': 'en', 'engine': 'edge',
        }})
        self.flow.update(self.pid, 'plan', {'plan': {
            'summary': 'Red meets the Wolf',
            'characters': [
                {'name': 'Red', 'role': 'protagonist', 'visualCues': 'Red hood'},
                {'name': 'Wolf', 'role': 'antagonist', 'visualCues': 'Grey fur'},
            ],
            'chapters': [{'title': 'The path', 'narration': 'Red meets a wolf.', 'visual': 'They meet in the forest.', 'scenes': [{'sceneId': 'path-1', 'title': 'The path', 'location': 'Forest', 'description': 'Red meets a wolf.'}]}],
        }})
        self.flow.update(self.pid, 'approve-plan', {})
        package = local_visual_package(self.flow.read(self.pid))
        for character in package['characters']:
            image_id = save_character_image(self.flow.folder(self.pid), b'\x89PNG\r\n\x1a\n' + character['name'].encode(), '.png')
            character.update(conceptCandidates=[image_id], selectedConcept=image_id, designStatus='pending')
        self.flow.update(self.pid, 'visual', {'visualPackage': package})
        self.flow.update(self.pid, 'confirm-character-design', {'characterName': 'Red'})

        with self.assertRaisesRegex(ValueError, 'Wolf'):
            self.flow.update(self.pid, 'approve-visual', {})

        self.flow.update(self.pid, 'confirm-character-design', {'characterName': 'Wolf'})
        approved = self.flow.update(self.pid, 'approve-visual', {})
        self.assertEqual(approved['contract']['artifacts']['visualPackage']['status'], 'approved')

    def test_character_design_feedback_requires_known_story_character_and_persists(self):
        self.flow.update(self.pid, 'intake', {'intake': {
            'source': 'Little Red Riding Hood', 'tier': 'picture', 'language': 'en', 'engine': 'edge',
        }})
        self.flow.update(self.pid, 'plan', {'plan': {
            'summary': 'Red walks through the forest',
            'characters': [{'name': 'Red', 'role': 'protagonist', 'visualCues': 'Red hood'}],
            'chapters': [{'title': 'The path', 'narration': 'Red walks.', 'visual': 'Red walks through the forest.', 'scenes': [{'sceneId': 'path-1', 'title': 'The path', 'location': 'Forest', 'description': 'Red walks.'}]}],
        }})
        self.flow.update(self.pid, 'approve-plan', {})
        self.flow.update(self.pid, 'visual', {'visualPackage': local_visual_package(self.flow.read(self.pid))})

        with self.assertRaisesRegex(ValueError, '当前故事中的角色'):
            self.flow.update(self.pid, 'character-design-feedback', {'characterName': 'Wolf', 'feedback': 'Make the coat blue'})

        updated = self.flow.update(self.pid, 'character-design-feedback', {'characterName': 'Red', 'feedback': 'Make the cloak dark red'})
        character = updated['contract']['artifacts']['visualPackage']['package']['characters'][0]
        self.assertEqual(character['designStatus'], 'changes_requested')
        self.assertEqual(character['designFeedback'], 'Make the cloak dark red')

    def test_picture_character_reference_must_exist_before_approval(self):
        with self.assertRaisesRegex(ValueError, '选择或上传一张形象参考图'):
            validate_selected_character_concepts({
                'characters': [{'name': 'Red', 'selectedConcept': 'b' * 32, 'conceptCandidates': ['b' * 32]}],
            }, self.flow.folder(self.pid))

    def test_selected_character_appearance_persists_after_workflow_reload(self):
        self.intake()
        self.flow.update(self.pid, 'plan', {'plan': {
            'summary': 'A story with a named character',
            'characters': [{'name': 'Mara', 'role': 'hero', 'visualCues': 'Red hood'}],
            'chapters': [{'title': 'Meeting', 'narration': 'Mara enters the forest.', 'visual': 'Mara walks through a paper forest.', 'scenes': [{'sceneId': 'meeting-1', 'title': 'Meeting', 'location': 'Forest', 'description': 'Mara enters the forest.'}]}],
        }})
        self.flow.update(self.pid, 'approve-plan', {})
        state = self.flow.read(self.pid)
        package = local_visual_package(state)
        image_id = save_character_image(self.flow.folder(self.pid), b'\x89PNG\r\n\x1a\nreference', '.png')
        package['characters'][0].update(conceptCandidates=[image_id], selectedConcept=image_id, puppetType='beast', designStatus='pending')
        self.flow.update(self.pid, 'visual', {'visualPackage': package})

        reloaded = Workflow(self.store).read(self.pid)['contract']['artifacts']['visualPackage']['package']['characters'][0]

        self.assertEqual(reloaded['selectedConcept'], image_id)
        self.assertEqual(reloaded['puppetType'], 'beast')

    def test_visual_review_rejects_empty_feedback_and_unknown_scope(self):
        self.approved_plan()
        self.run_visual_job()
        with self.assertRaisesRegex(ValueError, '修改建议'):
            self.flow.update(self.pid, 'visual-review', {'feedback': '   ', 'scope': 'sets'})
        with self.assertRaisesRegex(ValueError, '范围'):
            self.flow.update(self.pid, 'visual-review', {'feedback': 'Fix the foreground.', 'scope': 'anything'})

    def test_visual_regeneration_returns_to_reviewable_ready_state(self):
        self.approved_plan()
        self.run_visual_job()
        self.flow.update(self.pid, 'visual-review', {'feedback': 'Make the forest brighter.', 'scope': 'sets'})
        self.run_visual_job('Make the forest brighter.')
        visual = self.flow.read(self.pid)['contract']['artifacts']['visualPackage']
        self.assertEqual(visual['status'], 'ready')
        self.assertEqual(visual['reviewStatus'], 'ready')
        self.assertIsNotNone(visual['package'])

    def test_production_requires_approved_visual_package(self):
        self.approved_plan()
        with patch.object(self.flow, 'available', return_value={'available': True}):
            with self.assertRaisesRegex(ValueError, '视觉包'):
                self.flow.start(self.pid, 'produce')
        self.run_visual_job()
        self.flow.update(self.pid, 'approve-visual', {})
        self.align_chapters()
        self.flow.update(self.pid, 'sound-aligned', {})
        self.flow.update(self.pid, 'approve-animatic', {})
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            started = self.flow.start(self.pid, 'produce')
        self.assertEqual(started['job']['kind'], 'produce')
        self.assertEqual(started['contract']['stage'], 'production')

    def test_approve_visual_is_idempotent_for_restored_approved_package(self):
        self.approved_plan()
        state = self.flow.read(self.pid)
        state['contract']['artifacts']['visualPackage'].update(status='approved', version=2, approvedAt=123.0, package=local_visual_package(state))
        state['contract']['stage'] = 'visual'
        self.flow.write(self.pid, state)
        loaded = self.flow.update(self.pid, 'approve-visual', {})
        self.assertEqual(loaded['contract']['artifacts']['visualPackage']['status'], 'approved')
        self.assertEqual(loaded['contract']['stage'], 'animatic')
        self.assertEqual(loaded['contract']['artifacts']['visualPackage']['approvedAt'], 123.0)

    def test_production_request_contains_approved_visual_package(self):
        self.approved_plan()
        self.run_visual_job()
        self.flow.update(self.pid, 'approve-visual', {})
        self.align_chapters()
        self.flow.update(self.pid, 'sound-aligned', {})
        self.flow.update(self.pid, 'approve-animatic', {})
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            started = self.flow.start(self.pid, 'produce')
        with patch('workflow.subprocess.Popen') as popen:
            popen.return_value.wait.return_value = 0
            self.flow.run(self.pid, started, '')
        request = json.loads((self.flow.folder(self.pid) / 'jobs' / started['job']['id'] / 'work/request.json').read_text())
        self.assertEqual(request['visualPackage']['style'], self.flow.read(self.pid)['contract']['artifacts']['visualPackage']['package']['style'])
        self.assertEqual(request['visualPackage']['sets'][0]['layers'][0], 'background')
        self.assertEqual(request['cameraPolicy']['decisionUnit'], 'shot')
        self.assertNotIn('legacyChapterRules', request['cameraPolicy'])
        prompt = (self.flow.folder(self.pid) / 'jobs' / started['job']['id'] / 'prompt.txt').read_text()
        self.assertIn('independently for EACH SHOT', prompt)
        self.assertIn('storyboard.md', prompt)
        self.assertEqual(len(request['narrationAssets']), 1)
        self.assertTrue((self.flow.folder(self.pid) / 'jobs' / started['job']['id'] / 'work' / request['narrationAssets'][0]['audio']).is_file())

    def test_approval_and_source_invalidation_survive_reload(self):
        self.intake()
        with self.assertRaisesRegex(ValueError, '确认制作方案'):
            self.flow.start(self.pid, 'produce')
        state = self.flow.read(self.pid)
        state['plan'] = {'summary': 'A pilot', 'chapters': [{'title': 'Pilot', 'narration': 'A short story.', 'visual': 'A simple scene.'}]}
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
        self.assertEqual(loaded['plan'], {**plan, 'characters': []})
        self.assertFalse(loaded['planApproved'])
        self.assertFalse(loaded['artifactApproved'])
        self.assertTrue(loaded['artifactStale'])
        self.flow.update(self.pid, 'approve-plan', {})
        with self.assertRaisesRegex(ValueError, '完成当前方案'):
            self.flow.update(self.pid, 'approve-artifact', {})
        with self.assertRaisesRegex(ValueError, '每章'):
            self.flow.update(self.pid, 'plan', {'plan': {'summary': 'x', 'chapters': [{'title': 'x', 'narration': '', 'visual': 'x'}]}})
        normalized_plan = {**plan, 'characters': []}
        self.assertEqual(self.flow.read(self.pid)['plan'], normalized_plan)

    def test_plan_feedback_survives_failure_and_retains_edits(self):
        self.intake()
        plan = {'summary': 'Keep this', 'chapters': [{'title': 'Water', 'narration': 'Edited text', 'visual': 'Blue clouds'}]}
        self.flow.update(self.pid, 'plan', {'plan': plan})
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            state = self.flow.start(self.pid, 'plan', 'Make it slower')
        with patch('workflow.subprocess.Popen', side_effect=OSError('offline')):
            self.flow.run(self.pid, state, 'Make it slower')
        normalized_plan = {**plan, 'characters': []}
        self.assertEqual(self.flow.read(self.pid)['plan'], normalized_plan)
        request = json.loads((self.flow.folder(self.pid) / 'jobs' / state['job']['id'] / 'work/request.json').read_text())
        self.assertEqual(request['feedback'], 'Make it slower')
        self.assertEqual(request['plan'], normalized_plan)
        self.assertEqual(request['task'], 'plan')

    def test_continuation_requires_approved_pilot_and_multiple_chapters(self):
        self.approved_plan(chapters=2)
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            with self.assertRaisesRegex(ValueError, '确认样片'):
                self.flow.start(self.pid, 'continue')
            self.align_chapters()
            state = self.flow.read(self.pid)
            state.update(artifact={'jobId': 'a' * 32}, artifactStale=False, artifactApproved=True)
            state['contract']['artifacts']['visualPackage'].update(status='approved', version=1)
            state['contract']['artifacts']['animatic'].update(status='approved', version=1)
            self.flow.write(self.pid, state)
            started = self.flow.start(self.pid, 'continue')
            self.assertEqual(started['job']['kind'], 'continue')
            self.assertFalse(started['artifactApproved'])
            self.assertEqual(started['job']['approvedPilotJobId'], 'a' * 32)
            started['job']['status'] = 'failed'
            self.flow.write(self.pid, started)
            retried = self.flow.start(self.pid, 'continue')
            self.assertEqual(retried['job']['approvedPilotJobId'], 'a' * 32)
            retried['job']['status'] = 'failed'
            retried['artifact']['jobId'] = 'b' * 32
            self.flow.write(self.pid, retried)
            with self.assertRaisesRegex(ValueError, '确认样片'):
                self.flow.start(self.pid, 'continue')

    def test_continuation_retry_requires_current_approval_receipt(self):
        self.approved_plan(chapters=2)
        self.align_chapters()
        state = self.flow.read(self.pid)
        state.update(artifact={'jobId': 'a' * 32}, artifactStale=False, artifactApproved=True)
        state['contract']['artifacts']['visualPackage'].update(status='approved', version=1, approvedAt=1)
        state['contract']['artifacts']['animatic'].update(status='approved', version=1, approvedAt=1)
        self.flow.write(self.pid, state)
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            started = self.flow.start(self.pid, 'continue')
            started['job'].pop('approvedPilotJobId')
            started['job']['status'] = 'failed'
            snapshot_path = self.flow.folder(self.pid) / 'jobs' / started['job']['id'] / 'snapshot.json'
            snapshot = json.loads(snapshot_path.read_text())
            snapshot['job'].pop('approvedPilotJobId')
            original_plan = snapshot['plan']
            snapshot['plan'] = {'summary': 'A different story'}
            atomic_json(snapshot_path, snapshot)
            self.flow.write(self.pid, started)
            with self.assertRaisesRegex(ValueError, '确认样片'):
                self.flow.start(self.pid, 'continue')
            snapshot['plan'] = original_plan
            atomic_json(snapshot_path, snapshot)
            started['artifactStale'] = True
            self.flow.write(self.pid, started)
            with self.assertRaisesRegex(ValueError, '确认样片'):
                self.flow.start(self.pid, 'continue')
            started['artifactStale'] = False
            self.flow.write(self.pid, started)
            started['job']['status'] = 'failed'
            started['job']['approvedPilotJobId'] = 'a' * 32
            self.flow.write(self.pid, started)
            retried = self.flow.start(self.pid, 'continue')
            self.assertEqual(retried['job']['approvedPilotJobId'], 'a' * 32)
            self.assertFalse(retried['artifactApproved'])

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
        state = self.production_ready_state('b' * 32)
        folder = self.flow.folder(self.pid) / 'jobs' / state['job']['id']
        folder.mkdir(parents=True)
        (folder / 'result.txt').write_text('All done!')
        with patch('production.Production.preflight'), patch.object(self.flow, 'production_agent'):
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
        fingerprint = self.flow.fingerprint(book)
        state['artifact']['verification'] = {'version': 1, 'passed': True, 'fingerprint': fingerprint}
        state['artifact']['directorReport'] = {'passed': False, 'findings': [{'severity': 'blocking'}]}
        self.flow.write(self.pid, state)
        with self.assertRaisesRegex(ValueError, '导演审查'):
            self.flow.update(self.pid, 'approve-artifact', {})
        self.assertFalse(self.flow.read(self.pid)['artifactApproved'])
        state['artifact']['directorReport'] = {'passed': True, 'findings': [], 'artifactFingerprint': fingerprint}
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
                    self.assertIn('--native-review', command)
                    Path(command[command.index('--report') + 1]).write_text(json.dumps({'version': 1, 'passed': False, 'errors': ['paperCam requires baked layer arrays'], 'failures': []}))
                    return subprocess.CompletedProcess(command, 1, '', '')
                return run.return_value
            import subprocess
            run.side_effect = verify
            with self.assertRaisesRegex(ValueError, 'baked layer arrays'):
                self.flow.check_artifact(self.pid, state, folder, chapter='ch01')

    def test_revision_images_are_validated_and_persisted_with_job(self):
        state = self.intake()
        state.update(plan={'summary': 'Pilot', 'chapters': [{'title': 'One', 'narration': 'Text', 'visual': 'Scene'}]}, planApproved=True, artifact={'jobId': 'a' * 32, 'slug': 'book'}, artifactStale=False)
        state['contract']['artifacts']['visualPackage'].update(status='approved', version=1)
        self.flow.write(self.pid, state)
        self.align_chapters()
        self.flow.update(self.pid, 'approve-animatic', {})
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
        started['job']['status'] = 'failed'
        self.flow.write(self.pid, started)
        with patch.object(self.flow, 'available', return_value={'available': True}), patch('workflow.subprocess.Popen'):
            retried = self.flow.start(self.pid, 'revise', 'Fix the overlap')
        retry_folder = self.flow.folder(self.pid) / 'jobs' / retried['job']['id']
        self.assertEqual((retry_folder / 'feedback-images/01-overlap.png').read_bytes(), buffer.getvalue())
        self.assertEqual(retried['job']['feedbackImages'], started['job']['feedbackImages'])

    def test_animatic_gate_requires_audio_and_timings_for_every_chapter(self):
        self.approved_plan(chapters=2)
        with self.assertRaisesRegex(ValueError, '完成所有章节旁白'):
            self.flow.update(self.pid, 'sound-aligned', {})
        self.align_chapters()
        state = self.flow.update(self.pid, 'sound-aligned', {})
        self.assertEqual(state['contract']['artifacts']['soundPackage']['status'], 'aligned')
        self.assertTrue(all(item['audio'] and item['captions'] and item['timing'] for item in state['chapterAudioStatus']))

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

    def test_interrupted_invocation_gets_one_receipt_with_usage_and_file_delta(self):
        state = self.intake()
        state['job'] = {'id': 'c' * 32, 'status': 'running'}
        self.flow.write(self.pid, state)
        job = self.flow.folder(self.pid) / 'jobs' / state['job']['id']
        step = job / 'steps' / 'chapter-01'
        (step / 'work').mkdir(parents=True)
        atomic_json(job / 'pipeline.json', {'activeStep': 'chapter-01', 'steps': [{'id': 'chapter-01', 'status': 'running'}]})
        atomic_json(step / 'execution.json', {'attempt': 1, 'startedAt': time.time() - 2,
                    'requestContractHash': 'contract-hash', 'contextSources': {'chapter': 1},
                    'inputSnapshot': {}, 'logOffset': 0, 'receiptWritten': False, 'resumeMode': 'fresh'})
        (step / 'agent.log').write_text(json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': 17,
                    'cached_input_tokens': 11, 'output_tokens': 3, 'reasoning_output_tokens': 1}}) + '\n')
        (step / 'work' / 'partial.md').write_text('partial')

        self.flow.recover_interrupted()
        self.flow.recover_interrupted()
        receipts = (step / 'invocations.jsonl').read_text().splitlines()
        self.assertEqual(len(receipts), 1)
        receipt = json.loads(receipts[0])
        self.assertEqual(receipt['status'], 'interrupted')
        self.assertEqual(receipt['failureCategory'], 'executor_interrupted')
        self.assertEqual(receipt['usage']['input_tokens'], 17)
        self.assertIn('partial.md', receipt['changedFiles'])
        self.assertEqual(receipt['requestContractHash'], 'contract-hash')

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
        state = self.production_ready_state('f' * 32)
        folder = self.flow.folder(self.pid) / 'jobs' / state['job']['id']
        folder.mkdir(parents=True)
        (folder / 'result.txt').write_text('All done!')
        def complete(pid, state, dest, prompt):
            book = dest / 'work/site/book'
            book.mkdir(parents=True, exist_ok=True)
            (book / 'index.html').write_text('<h1>Silent placeholder</h1>')
            kit = dest / 'work/books/book/shared-kit.md'
            kit.parent.mkdir(parents=True, exist_ok=True)
            kit.write_text('Shared assets')
            if 'Plan ONLY' in prompt:
                shots = dest / 'work/shot-plans/ch01.json'
                atomic_json(shots, [dict(scene='room', shot='one', framing='wide', motion='hold', transition='cut', motivation='intro', castIds=[], setNames=[], propNames=[], start=0, end=1)])
        with patch('production.Production.preflight'), patch.object(self.flow, 'production_agent', side_effect=complete):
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

    def test_workflow_audio_upload_aligns_known_text_and_marks_chapter_ready(self):
        import server
        self.approved_plan()
        audio_bytes = b'uploaded audio fixture'

        def media_command(command, **kwargs):
            from types import SimpleNamespace
            if command[0] == 'ffprobe':
                return SimpleNamespace(returncode=0, stdout='2.4\n', stderr='')
            Path(command[-1]).write_bytes(b'normalized mp3 fixture')
            return SimpleNamespace(returncode=0, stdout='', stderr=b'')

        aligned_timing = {
            'dur': 2.4, 'marks': {}, 'cues': [[0.2, 'The'], [0.7, 'water'], [1.3, 'moves']],
            'words': [[0.2, 'The'], [0.7, 'water'], [1.3, 'moves']],
            'alignment': 'aligned', 'method': 'forced-aligner-test',
        }
        with patch.object(server, 'FLOW', self.flow), patch.object(server, 'STORE', self.store), \
             patch.object(server, 'align_audio', return_value=aligned_timing) as aligner, \
             patch.object(server.subprocess, 'run', side_effect=media_command):
            httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            connection = http.client.HTTPConnection('127.0.0.1', httpd.server_port)
            try:
                payload = json.dumps({
                    'projectId': self.pid, 'chapterIndex': 0, 'name': 'recording.wav',
                    'data': base64.b64encode(audio_bytes).decode('ascii'),
                })
                connection.request('POST', '/api/workflow-audio', payload, headers={
                    'Content-Type': 'application/json',
                    'Origin': f'http://127.0.0.1:{httpd.server_port}',
                })
                response = connection.getresponse()
                body = json.loads(response.read())
                self.assertEqual(response.status, 200, body)
                aligner.assert_called_once()
                self.assertEqual(aligner.call_args.args[1], 'The water moves.')
                self.assertTrue(body['chapterAudioStatus'][0]['audio'])
                self.assertTrue(body['chapterAudioStatus'][0]['captions'])
                self.assertTrue(body['chapterAudioStatus'][0]['timing'])
                folder = self.flow.folder(self.pid) / 'narration'
                self.assertEqual((folder / 'chapter-01.mp3').read_bytes(), b'normalized mp3 fixture')
                saved = json.loads((folder / 'chapter-01.json').read_text())
                self.assertEqual(saved['timing']['method'], 'forced-aligner-test')
            finally:
                connection.close()
                httpd.shutdown()
                httpd.server_close()
                thread.join()

    def test_workflow_audio_batch_generates_all_pending_chapters_in_one_tts_run(self):
        import server
        self.approved_plan(chapters=2)
        generated_beats = []

        def tts_command(command, **kwargs):
            from types import SimpleNamespace
            source = Path(command[-2])
            output = Path(command[-1])
            output.mkdir(parents=True, exist_ok=True)
            beats = json.loads(source.read_text())['beats']
            generated_beats.extend(beats)
            timings = {}
            for chapter_id in beats:
                (output / f'{chapter_id}.mp3').write_bytes(f'audio {chapter_id}'.encode())
                timings[chapter_id] = {'dur': 1.0, 'words': [[0.1, 'The']], 'cues': [], 'marks': {}}
            source.with_suffix('.timings.json').write_text(json.dumps(timings))
            return SimpleNamespace(returncode=0, stdout='', stderr='')

        with patch.object(server, 'FLOW', self.flow), patch.object(server, 'STORE', self.store), \
             patch.object(server.subprocess, 'run', side_effect=tts_command) as tts:
            httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            connection = http.client.HTTPConnection('127.0.0.1', httpd.server_port)
            try:
                payload = json.dumps({'projectId': self.pid, 'engine': 'edge'})
                connection.request('POST', '/api/workflow-audio-batch', payload, headers={
                    'Content-Type': 'application/json',
                    'Origin': f'http://127.0.0.1:{httpd.server_port}',
                })
                response = connection.getresponse()
                body = json.loads(response.read())
                self.assertEqual(response.status, 200, body)
                tts.assert_called_once()
                self.assertEqual(len(generated_beats), 2)
                self.assertTrue(all(item['audio'] for item in body['chapterAudioStatus']))
                self.assertEqual({item['method'] for item in body['chapterAudioStatus']}, {'edge'})
                saved = json.loads((self.flow.folder(self.pid) / 'narration' / 'chapter-01.json').read_text())
                self.assertEqual(saved['timing']['alignment'], 'aligned')
                generated_beats.clear()
                payload = json.dumps({'projectId': self.pid, 'engine': 'edge', 'replaceCompleted': True})
                connection.request('POST', '/api/workflow-audio-batch', payload, headers={
                    'Content-Type': 'application/json',
                    'Origin': f'http://127.0.0.1:{httpd.server_port}',
                })
                response = connection.getresponse()
                replacement = json.loads(response.read())
                self.assertEqual(response.status, 200, replacement)
                self.assertEqual(tts.call_count, 2)
                self.assertEqual(len(generated_beats), 2)
                self.assertEqual({item['method'] for item in replacement['chapterAudioStatus']}, {'edge'})
            finally:
                connection.close()
                httpd.shutdown()
                httpd.server_close()
                thread.join()

    def test_workflow_audio_batch_keeps_partial_tts_cache_for_retry(self):
        import server
        self.approved_plan(chapters=2)
        calls = []

        def tts_command(command, **kwargs):
            from types import SimpleNamespace
            source = Path(command[-2])
            output = Path(command[-1])
            calls.append((source, output))
            output.mkdir(parents=True, exist_ok=True)
            cache_path = source.with_suffix('.timings.json')
            cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
            beats = json.loads(source.read_text())['beats']
            if len(calls) == 1:
                chapter_id = next(iter(beats))
                (output / f'{chapter_id}.mp3').write_bytes(b'audio ch01')
                cache[chapter_id] = {'dur': 1.0, 'words': [[0.1, 'The']], 'cues': [], 'marks': {}, 'key': 'cached'}
                cache_path.write_text(json.dumps(cache))
                return SimpleNamespace(returncode=1, stdout='', stderr='simulated later-beat failure')

            for chapter_id in beats:
                audio = output / f'{chapter_id}.mp3'
                if not audio.exists():
                    audio.write_bytes(f'audio {chapter_id}'.encode())
                cache[chapter_id] = {'dur': 1.0, 'words': [[0.1, 'The']], 'cues': [], 'marks': {}, 'key': 'cached'}
            cache_path.write_text(json.dumps(cache))
            return SimpleNamespace(returncode=0, stdout='', stderr='')

        with patch.object(server, 'FLOW', self.flow), patch.object(server, 'STORE', self.store), \
             patch.object(server.subprocess, 'run', side_effect=tts_command):
            httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            connection = http.client.HTTPConnection('127.0.0.1', httpd.server_port)
            headers = {
                'Content-Type': 'application/json',
                'Origin': f'http://127.0.0.1:{httpd.server_port}',
            }
            try:
                payload = json.dumps({'projectId': self.pid, 'engine': 'edge'})
                connection.request('POST', '/api/workflow-audio-batch', payload, headers=headers)
                failed = connection.getresponse()
                self.assertEqual(failed.status, 400)
                self.assertIn('simulated later-beat failure', failed.read().decode())

                connection.request('POST', '/api/workflow-audio-batch', payload, headers=headers)
                retried = connection.getresponse()
                body = json.loads(retried.read())
                self.assertEqual(retried.status, 200, body)
                self.assertEqual(len(calls), 2)
                self.assertEqual(calls[0], calls[1])
                self.assertTrue(all(item['audio'] for item in body['chapterAudioStatus']))
            finally:
                connection.close()
                httpd.shutdown()
                httpd.server_close()
                thread.join()


if __name__ == '__main__':
    unittest.main()
