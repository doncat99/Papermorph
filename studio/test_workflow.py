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
from workflow import (Workflow, atomic_json, local_visual_package, materialize_character_references,
                      output_book, preserve_character_choices, validate_selected_character_concepts)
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

    def approved_plan(self, chapters=1):
        self.intake()
        plan = {'summary': 'A complete story package', 'chapters': [
            {'title': f'Chapter {index + 1}', 'narration': 'The water moves.', 'visual': 'Layered paper scene with a clear foreground and background.'}
            for index in range(chapters)
        ]}
        self.flow.update(self.pid, 'plan', {'plan': plan})
        self.flow.update(self.pid, 'approve-plan', {})
        return self.flow.read(self.pid)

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

        self.assertEqual(activity['phase'], 'checks')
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
        ], 'chapters': [{'title': 'The meeting', 'narration': 'Mara meets the Wolf.', 'visual': 'They meet in the forest.'}]}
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
            'chapters': [{'title': 'The forest', 'narration': 'Little Red Riding Hood meets the Wolf in the forest.', 'visual': 'Little Red Riding Hood and the Wolf meet among the trees.'}],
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
                {'name': 'Little Red Riding Hood', 'role': 'protagonist', 'visualCues': 'Red cloak and basket'},
                {'name': 'Wolf', 'role': 'antagonist', 'visualCues': 'Grey fur and sharp ears'},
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
        ], 'chapters': [{'title': 'The walk', 'narration': 'Mira walks home.', 'visual': 'Mira walks down a path.'}]}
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

    def test_picture_visual_approval_requires_selected_character_art(self):
        self.flow.update(self.pid, 'intake', {'intake': {
            'source': 'Little Red Riding Hood', 'tier': 'picture', 'language': 'en', 'engine': 'edge',
        }})
        self.flow.update(self.pid, 'plan', {'plan': {
            'summary': 'A story with a named character',
            'characters': [{'name': 'Red', 'role': 'protagonist', 'visualCues': 'Red hood and basket'}],
            'chapters': [{'title': 'The path', 'narration': 'Red walks.', 'visual': 'Red walks through a forest.'}],
        }})
        self.flow.update(self.pid, 'approve-plan', {})
        package = local_visual_package(self.flow.read(self.pid))
        self.flow.update(self.pid, 'visual', {'visualPackage': package})

        with self.assertRaisesRegex(ValueError, '选择或上传一张形象参考图'):
            self.flow.update(self.pid, 'approve-visual', {})

        image_id = save_character_image(self.flow.folder(self.pid), b'\x89PNG\r\n\x1a\nreference', '.png')
        package['characters'][0].update(conceptCandidates=[image_id], selectedConcept=image_id)
        self.flow.update(self.pid, 'visual-edit', {'visualPackage': package})
        approved = self.flow.update(self.pid, 'approve-visual', {})
        self.assertEqual(approved['contract']['artifacts']['visualPackage']['status'], 'approved')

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
            'chapters': [{'title': 'Meeting', 'narration': 'Mara enters the forest.', 'visual': 'Mara walks through a paper forest.'}],
        }})
        self.flow.update(self.pid, 'approve-plan', {})
        state = self.flow.read(self.pid)
        package = local_visual_package(state)
        image_id = save_character_image(self.flow.folder(self.pid), b'\x89PNG\r\n\x1a\nreference', '.png')
        package['characters'][0].update(conceptCandidates=[image_id], selectedConcept=image_id, puppetType='beast')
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

    def test_animatic_gate_requires_audio_and_timings_for_every_chapter(self):
        self.approved_plan(chapters=2)
        with self.assertRaisesRegex(ValueError, '每章旁白'):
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


if __name__ == '__main__':
    unittest.main()
