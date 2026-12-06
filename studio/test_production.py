import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from production import (Production, chapter_request, checkpoint_files, codex_session_history,
                        codex_session_id, failure_category, protected, shot_duration_evidence,
                        validate_shot_plan)


class ProductionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.flow = Mock()
        self.flow.read.return_value = {'job': {'id': 'one', 'status': 'running'}}
        self.state = {'job': {'id': 'one'}}
        self.pipeline = self.make('one')

    def make(self, name, resume=None):
        folder = self.root / name
        (folder / 'work/site/book').mkdir(parents=True)
        (folder / 'work/site/book/index.html').write_text('cover')
        state = {'job': {'id': name}}
        if resume:
            state['job']['resumeJobId'] = resume
        return Production(self.flow, 'project', state, folder, {}, '')

    def action(self, dest):
        page = dest / 'work/site/book/ch01/index.html'
        page.parent.mkdir(parents=True)
        page.write_text('accepted')

    @staticmethod
    def approved_storyboard_text():
        return ('## Chapter 1 — The Forest\n\n'
                '| scene | shot | what we see | who says what | cast | set | props | framing | motion | transition | motivation | start | end |\n'
                '|---|---|---|---|---|---|---|---|---|---|---|---:|---:|\n'
                '| room | The room | Red enters the room | Narrator: Hello | — | — | — | wide | hold | cut | establish | 0 | 2 |\n')

    def test_chapter_request_and_shot_plan_are_scoped_to_selected_assets(self):
        brief = {
            'title': 'Book', 'task': 'produce', 'tier': 'picture', 'language': 'en',
            'audience': 'early readers', 'engine': 'edge', 'voice': 'en-US-AriaNeural',
            'pacing': 'gentle', 'cast': 'story cast only', 'music': 'quiet strings',
            'interaction': 'tap to reveal',
            'plan': {'characters': [{'name': 'Red', 'role': 'hero', 'visualCues': 'red hood'},
                                    {'name': 'Wolf', 'role': 'wolf', 'visualCues': 'gray wolf'}],
                     'chapters': [{'title': 'Forest', 'narration': 'Red enters the forest.', 'visual': 'Red meets Wolf.'}]},
            'narrationAssets': [{'text': 'Red enters the forest.', 'audio': 'red.mp3', 'timing': 'red.json'}],
            'sceneAudioManifest': {'version': 2, 'storyboardFingerprint': 'approved', 'scenes': []},
            'visualPackage': {'style': 'paper', 'characters': [{'name': 'Red', 'castAssetId': 'cast-red', 'design': 'hood'}],
                              'sets': [{'name': 'Forest'}, {'name': 'Castle'}],
                              'props': [{'name': 'Basket'}, {'name': 'Crown'}]},
        }
        request = chapter_request(brief, 1)
        self.assertEqual(request['sceneAudioManifest'], brief['sceneAudioManifest'])
        self.assertNotIn('narrationAssets', request)
        self.assertEqual(request['audience'], 'early readers')
        self.assertEqual(request['voice'], 'en-US-AriaNeural')
        self.assertNotIn('sources', request)
        shots = [{'scene': 'Forest', 'shot': 'Red enters', 'framing': 'wide', 'motion': 'walks',
                  'transition': 'cut', 'motivation': 'establish place', 'castIds': ['cast-red'],
                  'setNames': ['Forest'], 'propNames': ['Basket'], 'start': 0, 'end': 2}]
        self.assertEqual(validate_shot_plan(shots, request), 2)
        shots[0]['castIds'] = ['invented-person']
        with self.assertRaisesRegex(ValueError, '视觉包之外'):
            validate_shot_plan(shots, request)

    def test_chapter_request_uses_concrete_shared_kit_inventory(self):
        brief = {
            'plan': {'characters': [{'name': 'Red', 'role': 'hero', 'visualCues': 'red hood'}],
                     'chapters': [{'title': 'Wolf arrives', 'narration': 'The wolf enters the cottage.',
                                   'visual': 'He settles under a blanket.'}]},
            'narrationAssets': [{'text': 'The wolf enters.', 'audio': 'ch03.mp3', 'timing': 'ch03.json'}],
            'visualPackage': {'characters': [], 'sets': [{'name': 'Wolf arrives'}, {'name': 'Bedroom'}],
                              'props': [{'name': 'Story props', 'rule': 'Preserve continuity.'}]},
        }
        kit = ('## Sets and layer contract\n| Exact set name | Function | Chapter purpose |\n'
               '|---|---|---|\n| Wolf arrives | exterior | cottage and door |\n'
               '| Bedroom | interior | bed and blanket |\n\n'
               '## Props and continuity IDs\n- `cottage-door`: Fixed location.\n'
               '- `bed-blanket`: Covers the wolf.\n'
               '- `cottage-window`, `wardrobe-door`: Fixed cottage landmarks.\n')
        request = chapter_request(brief, 1, shared_kit=kit)
        self.assertEqual([item['name'] for item in request['setOptions']], ['Wolf arrives', 'Bedroom'])
        self.assertEqual([item['name'] for item in request['propOptions']],
                         ['cottage-door', 'bed-blanket', 'cottage-window', 'wardrobe-door'])
        shots = [{'scene': 'bedroom', 'shot': 'wolf settles', 'framing': 'wide', 'motion': 'lie down',
                  'transition': 'cut', 'motivation': 'show disguise', 'castIds': ['cast-01'],
                  'setNames': ['Bedroom'], 'propNames': ['bed-blanket'], 'start': 0, 'end': 1}]
        self.assertEqual(validate_shot_plan(shots, request), 1)

    def test_shot_duration_is_diagnostic_not_a_native_failure_threshold(self):
        evidence = shot_duration_evidence(8.736, 25.4)
        self.assertEqual(evidence, {
            'classification': 'informational-native-duration',
            'narrationDurationSeconds': 8.736,
            'plannedFilmDurationSeconds': 25.4,
            'differenceSeconds': 16.664,
        })
        self.assertEqual(shot_duration_evidence(None, 3)['classification'], 'narration-duration-unavailable')

    def test_step_receipt_records_usage_delta_duration_and_failure_attribution(self):
        def broken(dest):
            invocation = {'usage': {'input_tokens': 10, 'cached_input_tokens': 8, 'output_tokens': 2,
                                    'cache_write_input_tokens': 0, 'reasoning_output_tokens': 1, 'turns': 1}}
            (dest / 'invocations.jsonl').write_text(json.dumps(invocation) + '\n')
            partial = dest / 'work/site/book/ch01/index.html'
            partial.parent.mkdir(parents=True)
            partial.write_text('partial output')
            raise ValueError('生成结果未通过 Papermorph 静态检查')
        with self.assertRaisesRegex(ValueError, '静态检查'):
            self.pipeline.step('chapter', 'chapter', {'story': 'A'}, broken)
        record = json.loads(self.pipeline.path.read_text())['steps'][0]
        self.assertEqual(record['failureCategory'], 'artifact_validation_failure')
        self.assertEqual(record['usage']['input_tokens'], 10)
        self.assertGreaterEqual(record['durationSeconds'], 0)
        self.assertEqual(record['outputDelta']['changedFileCount'], 1)

    def test_failure_categories_keep_model_timeout_and_acceptance_distinct(self):
        self.assertEqual(failure_category('upstream model service failed'), 'model_service_failure')
        self.assertEqual(failure_category('task timed out'), 'task_timeout')
        self.assertEqual(failure_category('artistic_acceptance rejected'), 'artistic_acceptance_failure')

    def test_codex_session_id_ignores_json_scalar_lines_in_mixed_log(self):
        log = self.root / 'agent.log'
        session_id = '12345678-1234-1234-1234-123456789abc'
        log.write_text('\n'.join([
            'Reading additional input from stdin...',
            json.dumps('00fbe19f300e49fa9706cee54442f1ae'),
            json.dumps({'type': 'thread.started', 'thread_id': session_id}),
        ]))

        self.assertEqual(codex_session_id(log), session_id)

    def test_codex_session_id_ignores_non_json_session_headers(self):
        log = self.root / 'agent.log'
        log.write_text('\n'.join([
            json.dumps('00fbe19f300e49fa9706cee54442f1ae'),
            'OpenAI Codex v0.171.0-alpha.13',
            'session id: 01a243da-58d2-7e70-b3ae-46d4dcce5f52',
        ]))

        self.assertIsNone(codex_session_id(log))

    def test_retry_finds_session_through_intermediate_job_that_failed_before_agent_start(self):
        jobs = self.root / 'jobs'
        original = jobs / 'original'
        intermediary = jobs / 'intermediary'
        (original / 'steps/shared-design/work').mkdir(parents=True)
        (intermediary / 'steps/shared-design/work').mkdir(parents=True)
        session_id = '01a243da-58d2-7e70-b3ae-46d4dcce5f52'
        (original / 'steps/shared-design/agent.log').write_text(
            json.dumps({'type': 'thread.started', 'thread_id': session_id}) + '\n')
        (original / 'pipeline.json').write_text(json.dumps({'steps': [{'id': 'shared-design', 'status': 'failed'}]}))
        (intermediary / 'pipeline.json').write_text(json.dumps({'steps': [{'id': 'shared-design', 'status': 'failed'}]}))
        (intermediary / 'snapshot.json').write_text(json.dumps({'job': {'resumeJobId': 'original'}}))

        self.assertEqual(codex_session_history(intermediary, 'shared-design'),
                         (session_id, str((original / 'steps/shared-design/work').resolve())))

    def test_failure_never_promotes_candidate_and_success_receipt_survives_new_instance(self):
        def broken(dest):
            self.action(dest)
            raise ValueError('browser rejected')
        with self.assertRaisesRegex(ValueError, 'browser rejected'):
            self.pipeline.step('ch01', 'chapter', {}, broken, chapter=1)
        self.assertFalse((self.pipeline.work / 'site/book/ch01').exists())
        saved = json.loads(self.pipeline.path.read_text())
        self.assertEqual(saved['steps'][0]['status'], 'failed')
        self.assertEqual(saved['completedChapters'], [])

    def test_retry_resumes_matching_failed_step_files_when_no_session_was_saved(self):
        def broken(dest):
            partial = dest / 'work/books/book/shared-kit.md'
            partial.parent.mkdir(parents=True)
            partial.write_text('cast and sets already prepared')
            raise ValueError('upstream timeout')
        with self.assertRaisesRegex(ValueError, 'timeout'):
            self.pipeline.step('shared-design', 'design', {'story': 'A'}, broken)
        retry = self.make('two', 'one')
        self.flow.read.return_value['job']['id'] = 'two'
        seen = []
        def finish(dest):
            partial = dest / 'work/books/book/shared-kit.md'
            seen.append(partial.read_text() if partial.exists() else None)
            partial.write_text('complete')
        retry.step('shared-design', 'design', {'story': 'A'}, finish)
        self.assertEqual(seen, ['cast and sets already prepared'])
        self.assertEqual(retry.data['steps'][0]['resumeMode'], 'files')
        self.assertIn('没有可恢复的 Codex 会话', retry.data['steps'][0]['resumeReason'])
        self.assertEqual(retry.data['steps'][0]['resumedFrom'], 'one')

    def test_retry_carries_codex_session_id_and_original_working_directory(self):
        session_id = '12345678-1234-1234-1234-123456789abc'
        session_cwd = self.pipeline.folder / 'steps/shared-design/work'
        def broken(dest):
            self.action(dest)
            (dest / 'invocations.jsonl').write_text(json.dumps({'usage': {'input_tokens': 40, 'cached_input_tokens': 30,
                'cache_write_input_tokens': 0, 'output_tokens': 5, 'reasoning_output_tokens': 2, 'turns': 1}}) + '\n')
            saved = json.loads(self.pipeline.path.read_text())
            saved['steps'][0].update(sessionId=session_id, sessionCwd=str(session_cwd))
            self.pipeline.path.write_text(json.dumps(saved))
            raise ValueError('interrupted')
        with self.assertRaisesRegex(ValueError, 'interrupted'):
            self.pipeline.step('shared-design', 'design', {'story': 'A'}, broken)
        retry = self.make('two', 'one')
        self.flow.read.return_value['job']['id'] = 'two'
        retry.step('shared-design', 'design', {'story': 'A'}, lambda dest: None)
        record = retry.data['steps'][0]
        self.assertEqual(record['resumeMode'], 'session')
        self.assertEqual(record['sessionId'], session_id)
        self.assertEqual(record['sessionCwd'], str(session_cwd))
        self.assertEqual(record['resumedUsage']['input_tokens'], 40)
        self.assertEqual(record['totalUsageIncludingResume']['input_tokens'], 40)
        self.assertTrue((retry.folder / 'steps/shared-design/resume-history.jsonl').is_file())

    def test_codex_session_retry_sends_only_the_current_step_prompt(self):
        folder = self.root / 'prompt-step'
        (folder / 'work').mkdir(parents=True)
        self.pipeline.folder = folder
        self.pipeline.prompt = 'FULL BOOK CONTEXT MUST NOT BE SENT AGAIN'
        self.pipeline.data['steps'] = [{'id': 'shared-design', 'resumeMode': 'session'}]
        self.pipeline.agent(folder, {'plan': {'summary': 'already in session'}}, 'Prepare only the shared set declarations.')
        sent_prompt = self.flow.production_agent.call_args.args[3]
        self.assertNotIn('FULL BOOK CONTEXT MUST NOT BE SENT AGAIN', sent_prompt)
        self.assertIn('Prepare only the shared set declarations.', sent_prompt)

    def test_changed_inputs_and_symlinked_partial_work_start_clean(self):
        def broken(dest):
            marker = dest / 'work/partial.txt'
            marker.write_text('old result')
            raise ValueError('failed')
        with self.assertRaisesRegex(ValueError, 'failed'):
            self.pipeline.step('chapter', 'chapter', {'story': 'A'}, broken)
        retry = self.make('two', 'one')
        self.flow.read.return_value['job']['id'] = 'two'
        seen = []
        retry.step('chapter', 'chapter', {'story': 'B'}, lambda dest: seen.append((dest / 'work/partial.txt').exists()))
        self.assertEqual(seen, [False])

        unsafe = self.make('unsafe')
        self.flow.read.return_value['job']['id'] = 'unsafe'
        def broken_with_link(dest):
            (dest / 'work/outside').symlink_to(self.root)
            raise ValueError('failed')
        with self.assertRaisesRegex(ValueError, 'failed'):
            unsafe.step('chapter', 'chapter', {'story': 'A'}, broken_with_link)
        retry = self.make('three', 'unsafe')
        self.flow.read.return_value['job']['id'] = 'three'
        seen = []
        retry.step('chapter', 'chapter', {'story': 'A'}, lambda dest: seen.append((dest / 'work/outside').exists()))
        self.assertEqual(seen, [False])

    def test_failed_step_without_current_receipt_is_not_resumed(self):
        state = {'job': {'id': 'one', 'feedback': '', 'feedbackImages': []}, 'plan': {'story': 'A'},
                 'intake': {'tier': 'picture'}, 'sources': [], 'chapterAudioStatus': [],
                 'contract': {'artifacts': {'visualPackage': {'package': {'style': 'paper'}}}}}
        self.pipeline.state = state
        self.pipeline.brief = {'title': 'Book', 'tier': 'picture', 'language': 'en', 'visualPackage': {'style': 'paper'}, 'feedback': ''}
        def broken(dest):
            (dest / 'work/partial.txt').write_text('partial output')
            (dest / 'work/request.json').write_text(json.dumps(self.pipeline.brief))
            raise ValueError('failed')
        with self.assertRaisesRegex(ValueError, 'failed'):
            self.pipeline.step('shared-design', 'design', {'story': 'A'}, broken)
        saved = json.loads(self.pipeline.path.read_text())
        saved['steps'][0].pop('resumeKey')
        saved['steps'][0].pop('baseOutput')
        self.pipeline.path.write_text(json.dumps(saved))
        retry_state = json.loads(json.dumps(state))
        retry_state['job'] = {'id': 'two', 'status': 'running', 'feedback': '', 'feedbackImages': [], 'resumeJobId': 'one'}
        (self.root / 'two/work').mkdir(parents=True)
        retry = Production(self.flow, 'project', retry_state, self.root / 'two', self.pipeline.brief, '')
        self.flow.read.return_value['job']['id'] = 'two'
        seen = []
        retry.step('shared-design', 'design', {'story': 'A'}, lambda dest: seen.append((dest / 'work/partial.txt').exists()))
        self.assertEqual(seen, [False])

    def test_retry_reuses_only_matching_receipt_and_output(self):
        self.pipeline.step('ch01', 'chapter', {'text': 'A'}, self.action, chapter=1)
        retry = self.make('two', 'one')
        self.flow.read.return_value['job']['id'] = 'two'
        action = Mock(side_effect=AssertionError('must reuse'))
        retry.step('ch01', 'chapter', {'text': 'A'}, action, chapter=1)
        action.assert_not_called()
        self.assertEqual(retry.data['steps'][0]['reusedFrom'], 'one')
        self.assertEqual(retry.data['completedChapters'], [1])

    def test_host_tool_change_reuses_chapter_output_then_runs_current_acceptance(self):
        self.pipeline.step('ch01', 'chapter', {'story': 'A', 'tools': {'runtime': 'old'}},
                           self.action, chapter=1)
        retry = self.make('two', 'one')
        self.flow.read.return_value['job']['id'] = 'two'
        action = Mock(side_effect=AssertionError('valid output should not be regenerated'))
        retry.step('ch01', 'chapter', {'story': 'A', 'tools': {'runtime': 'new'}},
                   action, chapter=1)
        action.assert_not_called()
        self.flow.check_artifact.assert_called_once_with('project', retry.state,
                                                         retry.folder / 'steps/ch01', chapter='ch01')
        record = retry.data['steps'][0]
        self.assertEqual(record['reusedFrom'], 'one')
        self.assertTrue(record['reuseDecision']['hostRevalidated'])

    def test_host_only_code_change_does_not_repeat_completed_generation_step(self):
        self.pipeline.step('shared-design', 'design', {'story': 'A', 'tools': {'host': 'old'}}, self.action)
        retry = self.make('two', 'one')
        self.flow.read.return_value['job']['id'] = 'two'
        model_call = Mock(side_effect=AssertionError('must reuse the generated design'))
        retry.step('shared-design', 'design', {'story': 'A', 'tools': {'host': 'new'}}, model_call)
        model_call.assert_not_called()
        self.assertEqual(retry.data['steps'][0]['reusedFrom'], 'one')

    def test_retry_finds_successful_checkpoint_behind_cancelled_intermediate_job(self):
        self.pipeline.step('shared-design', 'design', {'story': 'A'}, self.action)
        middle = self.root / 'middle'
        (middle / 'steps').mkdir(parents=True)
        (middle / 'pipeline.json').write_text(json.dumps({'version': 1, 'jobId': 'middle', 'steps': []}))
        (middle / 'snapshot.json').write_text(json.dumps({'job': {'resumeJobId': 'one'}}))
        folder = self.root / 'three'
        (folder / 'work/site/book').mkdir(parents=True)
        (folder / 'work/site/book/index.html').write_text('cover')
        state = {'job': {'id': 'three', 'status': 'running', 'resumeJobId': 'middle'}}
        retry = Production(self.flow, 'project', state, folder, {}, '')
        self.flow.read.return_value['job']['id'] = 'three'
        generation = Mock(side_effect=AssertionError('the ancestor generation result should be reused'))
        retry.step('shared-design', 'design', {'story': 'A'}, generation)
        generation.assert_not_called()
        self.assertEqual(retry.data['steps'][0]['reusedFrom'], 'one')

    def test_retry_finds_failed_partial_checkpoint_behind_cancelled_intermediate_job(self):
        def fail_with_partial(dest):
            partial = dest / 'work/books/book/shared-kit.md'
            partial.parent.mkdir(parents=True)
            partial.write_text('already completed declarations')
            raise ValueError('interrupted')
        with self.assertRaisesRegex(ValueError, 'interrupted'):
            self.pipeline.step('shared-design', 'design', {'story': 'A'}, fail_with_partial)
        middle = self.root / 'middle'
        (middle / 'steps').mkdir(parents=True)
        (middle / 'pipeline.json').write_text(json.dumps({'version': 1, 'jobId': 'middle', 'steps': []}))
        (middle / 'snapshot.json').write_text(json.dumps({'job': {'resumeJobId': 'one'}}))
        folder = self.root / 'three'
        (folder / 'work/site/book').mkdir(parents=True)
        (folder / 'work/site/book/index.html').write_text('cover')
        state = {'job': {'id': 'three', 'status': 'running', 'resumeJobId': 'middle'}}
        retry = Production(self.flow, 'project', state, folder, {}, '')
        self.flow.read.return_value['job']['id'] = 'three'
        seen = []
        retry.step('shared-design', 'design', {'story': 'A'},
                   lambda dest: seen.append((dest / 'work/books/book/shared-kit.md').read_text()))
        self.assertEqual(seen, ['already completed declarations'])
        self.assertEqual(retry.data['steps'][0]['resumedFrom'], 'one')

    def test_strict_host_step_reruns_when_its_tool_fingerprint_changes(self):
        self.pipeline.step('shared-validate', 'validate', {'story': 'A', 'tools': {'validator': 'old'}},
                           self.action, strict_tools=True)
        retry = self.make('two', 'one')
        self.flow.read.return_value['job']['id'] = 'two'
        action = Mock(side_effect=self.action)
        retry.step('shared-validate', 'validate', {'story': 'A', 'tools': {'validator': 'new'}},
                   action, strict_tools=True)
        action.assert_called_once()
        self.assertNotIn('reusedFrom', retry.data['steps'][0])

    def test_changed_inputs_or_tampered_checkpoint_are_rebuilt(self):
        self.pipeline.step('ch01', 'chapter', {'text': 'A'}, self.action)
        retry = self.make('two', 'one')
        self.flow.read.return_value['job']['id'] = 'two'
        action = Mock(side_effect=self.action)
        retry.step('ch01', 'chapter', {'text': 'B'}, action)
        action.assert_called_once()
        (self.root / 'one/steps/ch01/work/site/book/ch01/index.html').write_text('tampered')
        retry = self.make('three', 'one')
        self.flow.read.return_value['job']['id'] = 'three'
        action = Mock(side_effect=self.action)
        retry.step('ch01', 'chapter', {'text': 'A'}, action)
        action.assert_called_once()

    def test_cancelled_or_replaced_job_does_not_run(self):
        self.flow.read.return_value['job']['id'] = 'replacement'
        action = Mock()
        with self.assertRaisesRegex(ValueError, '停止'):
            self.pipeline.step('ch01', 'chapter', {}, action)
        action.assert_not_called()

    def test_job_without_receipts_is_not_trusted(self):
        (self.root / 'prior').mkdir()
        retry = self.make('two', 'prior')
        self.flow.read.return_value['job']['id'] = 'two'
        action = Mock(side_effect=self.action)
        retry.step('ch01', 'chapter', {}, action)
        action.assert_called_once()

    def test_shared_and_other_chapters_are_protected(self):
        self.action(self.pipeline.folder)
        before = protected(self.pipeline.work, 'ch02', 'picture')
        (self.pipeline.work / 'site/book/ch01/index.html').write_text('corrupt')
        self.assertNotEqual(before, protected(self.pipeline.work, 'ch02', 'picture'))
        (self.pipeline.work / 'site/book/ch02').mkdir()
        before = protected(self.pipeline.work, 'ch02', 'picture')
        (self.pipeline.work / 'site/book/ch02/index.html').write_text('new chapter')
        self.assertEqual(before, protected(self.pipeline.work, 'ch02', 'picture'))

    def test_symlink_checkpoint_rejected(self):
        (self.pipeline.work / 'site/book/leak').symlink_to(self.root)
        with self.assertRaisesRegex(ValueError, '符号链接'):
            checkpoint_files(self.pipeline.work)

    def test_preflight_failure_is_saved(self):
        self.pipeline.brief = {'plan': {'chapters': [{}]}, 'task': 'produce'}
        self.pipeline.preflight = Mock(side_effect=ValueError('Chromium missing'))
        with self.assertRaisesRegex(ValueError, 'Chromium missing'):
            self.pipeline.run()
        data = json.loads(self.pipeline.path.read_text())
        self.assertEqual(data['steps'][0]['status'], 'failed')
        self.assertEqual(data['completedChapters'], [])

    def test_all_tiers_use_scoped_steps_and_retry_completed_chain(self):
        from workflow_contract import new_contract
        from workflow import atomic_json
        for tier in ('lesson', 'picture', 'documentary', 'shorts', 'scroll', 'explore'):
            with self.subTest(tier=tier):
                pipeline = self.make(tier)
                pipeline.state['contract'] = new_contract()
                storyboard_text = self.approved_storyboard_text()
                storyboard_fingerprint = __import__('hashlib').sha256(storyboard_text.encode()).hexdigest()
                if tier == 'picture':
                    audio_source = pipeline.work / 'scene-input'
                    audio_source.mkdir(parents=True, exist_ok=True)
                    (audio_source / 'room.mp3').write_bytes(b'audio')
                    atomic_json(audio_source / 'room.json', {'alignment': 'aligned', 'dur': 2,
                                'words': [{'word': 'Hello', 'start': 0, 'end': 1}]})
                    pipeline.brief = {
                        'task': 'produce', 'title': 'Book', 'tier': tier, 'language': 'en', 'feedback': '',
                        'visualPackage': {'characters': []},
                        'plan': {'summary': 'Story', 'characters': [], 'chapters': [dict(title='One', narration='Hello', visual='Room')]},
                        'approvedStoryboard': {'fingerprint': storyboard_fingerprint, 'content': storyboard_text, 'status': 'approved',
                                               'scenes': [{'sceneId': 'room', 'chapter': 1, 'lines': [{'lineId': 'l1', 'text': 'Hello', 'speakerId': None}]}]},
                        'sceneAudioManifest': {'version': 2, 'storyboardFingerprint': storyboard_fingerprint,
                                               'scenes': [{'sceneId': 'room', 'chapter': 1,
                                                           'lines': [{'lineId': 'l1', 'text': 'Hello', 'speakerId': None}],
                                                           'audio': 'scene-input/room.mp3', 'timing': 'scene-input/room.json'}]},
                    }
                else:
                    pipeline.brief = {'task': 'produce', 'title': 'Book', 'tier': tier, 'language': 'en', 'feedback': '',
                                      'visualPackage': {'characters': []}, 'plan': {'summary': 'Story', 'characters': [], 'chapters': [dict(title='One', narration='Hello', visual='Room')]},
                                      'narrationAssets': [dict(chapter=1, audio='narration-input/one.mp3', timing='narration-input/one.json')]}
                self.flow.read.return_value['job']['id'] = tier
                audio = pipeline.work / 'narration-input'
                audio.mkdir(parents=True)
                (audio / 'one.mp3').write_bytes(b'audio')
                atomic_json(audio / 'one.json', {'dur': 1})
                calls = []
                def agent(dest, request, instructions):
                    calls.append(instructions)
                    work = dest / 'work'
                    if instructions.startswith('Implement ONLY scene'):
                        scene_file = work / 'site/book/ch01/room.js'
                        scene_file.parent.mkdir(parents=True, exist_ok=True)
                        scene_file.write_text('export function draw() {}')
                    elif instructions.startswith('Prepare ONLY') or instructions.startswith('Act as the Papermorph picture-book coordinator'):
                        kit = work / 'books/book/shared-kit.md'
                        kit.parent.mkdir(parents=True)
                        kit.write_text('kit')
                        (work / 'books/book/style.json').write_text('{}')
                        if tier == 'picture':
                            (work / 'books/book/storyboard.md').write_text(storyboard_text)
                            (work / 'books/book/story.md').write_text('story')
                            sketches = work / 'books/book/art/sets.js'
                            sketches.parent.mkdir(parents=True, exist_ok=True)
                            sketches.write_text('window.SETS = {room: () => []};')
                            (work / 'site/book/index.html').write_text('cover')
                            page = work / 'site/book/ch01/index.html'
                            page.parent.mkdir(parents=True, exist_ok=True)
                            page.write_text('chapter scaffold')
                            timing = work / 'site/book/ch01/audio/en/timings.js'
                            timing.parent.mkdir(parents=True, exist_ok=True)
                            timing.write_text('window.TIMINGS = {};')
                        elif tier == 'documentary':
                            sources = work / 'books/book/art/found/SOURCES.tsv'
                            sources.parent.mkdir(parents=True, exist_ok=True)
                            sources.write_text('source\turl\n')
                            (work / 'books/book/storyboard.md').write_text('## Chapter 1 — Story\n| scene | shot | what we see | who says what | cast | set | props | framing | motion | transition | motivation | start | end |\n|---|---|---|---|---|---|---|---|---|---|---|---:|---:|\n| room | One | Room | Narrator: Hello | — | — | — | wide | hold | cut | establish | 0 | 1 |\n')
                        else:
                            (work / 'books/book/chapters.md').write_text('# chapters')
                        if tier == 'scroll':
                            (work / 'site/book/story.js').write_text('export default {};')
                        if tier == 'explore':
                            for name in ('story.js', 'events.js', 'states.js', 'sprite.js'):
                                path = work / 'site/book/lib' / name
                                path.parent.mkdir(parents=True, exist_ok=True)
                                path.write_text('export default {};')
                            timing = work / 'site/book/audio/en/timings.js'
                            timing.parent.mkdir(parents=True, exist_ok=True)
                            timing.write_text('window.TIMINGS = {};')
                    elif instructions.startswith('Plan ONLY'):
                        self.assertEqual(request['chapterNumber'], 1)
                        self.assertNotIn('sources', request)
                        atomic_json(work / 'shot-plans/ch01.json', [dict(scene='room', shot='one', framing='wide', motion='hold', transition='cut', motivation='intro', castIds=[], setNames=[], propNames=[], start=0, end=2)])
                    elif instructions.startswith('Implement ONLY'):
                        if tier == 'picture':
                            self.assertEqual(request['sceneAudio']['sceneId'], 'room')
                            scene_file = work / 'site/book/ch01/room.js'
                            scene_file.parent.mkdir(parents=True, exist_ok=True)
                            scene_file.write_text('export function draw() {}')
                        else:
                            self.assertEqual(len(request['narrationAssets']), 1)
                        if tier == 'lesson':
                            script = work / 'books/book/chapters/ch01.md'
                        elif tier in ('documentary', 'shorts'):
                            script = work / 'books/book/ch01-script.md'
                        else:
                            script = work / 'books/book/chapters/ch01.md'
                        script.parent.mkdir(parents=True, exist_ok=True)
                        script.write_text('# chapter script')
                        if tier in ('lesson', 'documentary'):
                            (work / 'site/book/index.html').write_text('cover')
                        if tier == 'picture':
                            (work / 'books/book/storyboard.md').write_text(storyboard_text)
                        timing = work / 'site/book/ch01/audio/en/timings.js'
                        timing.parent.mkdir(parents=True, exist_ok=True)
                        timing.write_text('window.TIMINGS = {};')
                        if tier in ('scroll', 'explore'):
                            (work / 'site/book/index.html').write_text('single page chapter')
                        else:
                            page = work / 'site/book/ch01/index.html'
                            page.parent.mkdir(parents=True, exist_ok=True)
                            page.write_text('chapter')
                            if tier in ('lesson', 'documentary', 'shorts'):
                                (work / 'site/book/index.html').write_text('cover')
                        if tier == 'picture':
                            (work / 'books/book/story.md').write_text('story')
                            (work / 'site/book/index.html').write_text('cover')
                            sets = work / 'site/book/img/sets/sets.js'
                            sets.parent.mkdir(parents=True, exist_ok=True)
                            sets.write_text('window.SETS = {};')
                            chapter_script = work / 'books/book/chapters/ch01.md'
                            chapter_script.parent.mkdir(parents=True, exist_ok=True)
                            chapter_script.write_text('# chapter')
                    elif instructions.startswith('Act as the independent'):
                        atomic_json(work / 'director-review.json', {'passed': True, 'summary': 'Sampled review', 'findings': []})
                    elif instructions.startswith('Act as a fresh independent'):
                        atomic_json(work / 'video-director-review.json', {'passed': True, 'summary': 'Exported video review', 'findings': []})
                    elif instructions.startswith('Act as an independent'):
                        role = request['role']
                        filename = 'sound-runtime-review.json' if role == 'sound-runtime-reviewer' else role.replace('reviewer-', 'review-') + '.json'
                        atomic_json(work / filename, {'passed': True, 'summary': 'Scoped review passed', 'findings': []})
                def check(pid, state, dest, **kwargs):
                    atomic_json(dest / 'runtime-check.json', {'version': 1, 'passed': True, 'errors': []})
                    if tier == 'lesson':
                        path = dest / 'work/books/book/chapters/ch01.md'
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text('chapter')
                    if tier == 'shorts':
                        path = dest / 'work/books/book/ch01-script.md'
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text('# script')
                    if tier == 'scroll':
                        (dest / 'work/site/book/story.js').write_text('export default {};')
                    elif tier == 'explore':
                        for name in ('story.js', 'events.js', 'states.js', 'sprite.js'):
                            path = dest / 'work/site/book/lib' / name
                            path.parent.mkdir(parents=True, exist_ok=True)
                            path.write_text('export default {};')
                        timing = dest / 'work/site/book/audio/en/timings.js'
                        timing.parent.mkdir(parents=True, exist_ok=True)
                        timing.write_text('window.TIMINGS = {};')
                    elif tier == 'documentary':
                        (dest / 'work/books/book/storyboard.md').write_text('# documentary storyboard')
                        path = dest / 'work/books/book/art/found/SOURCES.tsv'
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text('source\turl\n')
                    return {'artifact': {'verification': {'fingerprint': 'verified'}, 'report': 'technical'}}
                pipeline.agent = agent
                def production_agent(pid, state, dest, prompt):
                    if prompt.startswith('Implement ONLY scene'):
                        request_path = dest / 'work/request.json'
                        scene_request = json.loads(request_path.read_text(encoding='utf-8'))
                        scene = scene_request['sceneAudio']['sceneId']
                        scene_file = dest / 'work/site/book/ch01' / f'{scene}.js'
                        scene_file.parent.mkdir(parents=True, exist_ok=True)
                        scene_file.write_text('export function draw() {}')
                pipeline.flow.production_agent.side_effect = production_agent
                def fake_export(dest):
                    evidence = dest / 'work/review-evidence/exported-video'
                    (evidence / 'frames/ch01').mkdir(parents=True)
                    (evidence / 'ch01.mp4').write_bytes(b'mp4')
                    (evidence / 'ch01.srt').write_text('')
                    atomic_json(evidence / 'export-receipt.json', {'version': 1, 'passed': True})
                pipeline.export_video_review = fake_export
                if tier == 'picture':
                    def bake_picture(dest, original_sketches=None):
                        baked = dest / 'work/site/book/img/sets/sets.js'
                        baked.parent.mkdir(parents=True, exist_ok=True)
                        baked.write_text('window.SETS = {};')
                    pipeline.bake = bake_picture
                pipeline.preflight = Mock()
                self.flow.check_artifact.side_effect = check
                result = pipeline.run()
                self.assertTrue(result['artifact']['directorReport']['passed'])
                expected_steps = ['preflight', 'shared-design', 'shared-cast', 'shared-bake', 'shared-validate', 'ch01', 'assembly', 'acceptance', 'director']
                if tier == 'picture':
                    expected_steps.insert(6, 'ch01-scene-room')
                    expected_steps += ['picture-review-1', 'sound-runtime-review']
                if tier in ('documentary', 'shorts'):
                    expected_steps += ['video-export', 'video-director']
                self.assertEqual([s['id'] for s in pipeline.data['steps']], expected_steps)
                self.assertEqual(pipeline.data['completedChapters'], [1])
                expected_agent_calls = 5 if tier == 'picture' else (6 if tier in ('documentary', 'shorts') else 5)
                self.assertEqual(len(calls), expected_agent_calls)
                if tier == 'picture':
                    self.assertEqual(pipeline.data['steps'][6]['status'], 'succeeded')
                else:
                    self.assertEqual(pipeline.data['steps'][5]['validationAttempt'], 1)
                evidence_step = pipeline.data['steps'][5]
                expected_duration = 2 if tier == 'picture' else 1
                self.assertEqual(evidence_step['shotDurationEvidence'], {
                    'classification': 'informational-native-duration',
                    'narrationDurationSeconds': expected_duration,
                    'plannedFilmDurationSeconds': 2,
                    'differenceSeconds': 2 - expected_duration,
                })
                self.assertTrue(all(s['status'] == 'succeeded' for s in pipeline.data['steps'][1:5]))

    def test_missing_native_browser_preserves_chapter_without_model_repair(self):
        from workflow import atomic_json
        p = self.pipeline
        storyboard_text = self.approved_storyboard_text()
        storyboard_fingerprint = __import__('hashlib').sha256(storyboard_text.encode()).hexdigest()
        audio_source = p.work / 'scene-input'
        audio_source.mkdir(parents=True, exist_ok=True)
        (audio_source / 'room.mp3').write_bytes(b'audio')
        atomic_json(audio_source / 'room.json', {'alignment': 'aligned', 'dur': 1,
                    'words': [{'word': 'Hello', 'start': 0, 'end': 1}]})
        p.brief = {'task': 'produce', 'title': 'Book', 'tier': 'picture', 'language': 'en',
                   'visualPackage': {'characters': []}, 'plan': {'chapters': [dict(title='One')]},
                   'approvedStoryboard': {'fingerprint': storyboard_fingerprint, 'content': storyboard_text, 'status': 'approved', 'scenes': [{'sceneId': 'room', 'chapter': 1, 'lines': [{'lineId': 'l1', 'text': 'Hello', 'speakerId': None}]}]},
                   'sceneAudioManifest': {'version': 2, 'storyboardFingerprint': storyboard_fingerprint,
                                          'scenes': [{'sceneId': 'room', 'chapter': 1,
                                                      'lines': [{'lineId': 'l1', 'text': 'Hello', 'speakerId': None}],
                                                      'audio': 'scene-input/room.mp3', 'timing': 'scene-input/room.json'}]}}
        p.data['steps'] = [{'id': 'ch01'}]
        script_path = p.work / 'books/book/story.md'
        script_path.parent.mkdir(parents=True, exist_ok=True)
        script_path.write_text('story')
        (p.work / 'books/book/style.json').write_text('{}')
        (p.work / 'books/book/shared-kit.md').write_text('kit')
        (p.work / 'books/book/art').mkdir(parents=True, exist_ok=True)
        (p.work / 'books/book/art/sets.js').write_text('window.SETS = {};')
        (p.work / 'site/book/img/sets/sets.js').parent.mkdir(parents=True, exist_ok=True)
        (p.work / 'site/book/img/sets/sets.js').write_text('window.SETS = {};')
        chapter_script = p.work / 'books/book/chapters/ch01.md'
        chapter_script.parent.mkdir(parents=True, exist_ok=True)
        chapter_script.write_text('# chapter')
        dest = p.folder
        atomic_json(dest / 'work/one.json', {'dur': 1})
        def production_agent(pid, state, worker_dir, prompt):
            if prompt.startswith('Implement ONLY scene'):
                scene_file = worker_dir / 'work/site/book/ch01/room.js'
                scene_file.parent.mkdir(parents=True, exist_ok=True)
                scene_file.write_text('export function draw() {}')
        p.flow.production_agent.side_effect = production_agent
        def check(*args, **kwargs):
            atomic_json(dest / 'runtime-check.json', {'failures': [
                {'failureId': 'artifact', 'ruleId': 'audio.decode'},
                {'failureId': 'browser', 'ruleId': 'papermorph.native-execution', 'actual': 'Firefox missing'}]})
            raise ValueError('Native check failed')
        self.flow.check_artifact.side_effect = check
        with self.assertRaisesRegex(ValueError, 'Native check failed'):
            p.chapter(1, dest)
        self.assertEqual(p.flow.production_agent.call_count, 1)
        self.assertTrue((p.folder / 'steps/ch01-scene-room/work/site/book/ch01/room.js').is_file())

    def test_invalid_shot_plan_cannot_modify_outputs_or_complete_chapter(self):
        self.pipeline.brief = {'tier': 'lesson', 'plan': {'chapters': [dict(title='one')]}, 'narrationAssets': [dict(timing='timing.json')]}
        self.pipeline.data['steps'] = [{'id': 'ch01'}]
        dest = self.root / 'invalid'
        (dest / 'work/site/book').mkdir(parents=True)
        (dest / 'work/site/book/index.html').write_text('original')
        def bad_plan(*args):
            (dest / 'work/site/book/index.html').write_text('changed by planning')
        self.pipeline.agent = bad_plan
        with self.assertRaisesRegex(ValueError, '第 1 章制作计划缺失'):
            self.pipeline.chapter(1, dest)
        self.flow.check_artifact.assert_not_called()

    def test_revised_set_sketches_are_explicitly_rebaked(self):
        sets = self.pipeline.work / 'books/book/art/sets.js'
        sets.parent.mkdir(parents=True)
        sets.write_text('window.SETS = {room: () => [], forest: () => []};')
        self.pipeline.brief = {'task': 'revise'}
        import subprocess
        native_run = subprocess.run
        commands = []
        def run(command, **kwargs):
            if command[0] == 'node':
                return native_run(command, **kwargs)
            commands.append(command)
            return subprocess.CompletedProcess(command, 0, '', '')
        with patch('production.subprocess.run', side_effect=run):
            self.pipeline.bake(self.pipeline.folder, {sets.relative_to(self.pipeline.work): b'old sketches'})
        self.assertEqual(commands[0][-2:], ['room', 'forest'])
