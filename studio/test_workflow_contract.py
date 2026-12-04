import unittest

from workflow import Workflow
from workflow_contract import new_contract, migrate, set_artifact, set_stage, validate


class WorkflowContractTest(unittest.TestCase):
    def test_new_contract_has_all_reviewable_artifacts(self):
        contract = new_contract()
        validate(contract)
        self.assertEqual(contract['stage'], 'understanding')
        self.assertIn('soundPackage', contract['artifacts'])
        self.assertIn('directorReview', contract['artifacts'])

    def test_legacy_state_migrates_without_skipping_record(self):
        state = migrate({'plan': {'summary': 'x'}, 'planApproved': True})
        self.assertEqual(state['contract']['stage'], 'visual')
        self.assertEqual(state['contract']['artifacts']['storyPackage']['status'], 'approved')

    def test_gates_require_explicit_alignment_and_approvals(self):
        state = migrate({})
        with self.assertRaises(ValueError):
            set_stage(state, 'production')
        state = set_artifact(state, 'storyPackage', 'approved')
        state = set_artifact(state, 'visualPackage', 'approved')
        state = set_artifact(state, 'soundPackage', 'aligned', method='whisper')
        state = set_artifact(state, 'animatic', 'approved')
        state = set_stage(state, 'production')
        self.assertEqual(state['contract']['stage'], 'production')

    def test_migration_preserves_explicit_stage_after_approval(self):
        state = migrate({
            'plan': {'summary': 'x'},
            'planApproved': True,
            'contract': {
                'version': 2,
                'stage': 'animatic',
                'artifacts': {'visualPackage': {'status': 'approved', 'version': 1}},
            },
        })
        self.assertEqual(state['contract']['stage'], 'animatic')

    def test_legacy_picture_placeholder_is_demoted_after_legacy_stage_inference(self):
        legacy = {
            'intake': {'tier': 'picture'},
            'plan': {'summary': 'Red Riding Hood', 'chapters': [{'title': 'Forest', 'narration': 'She walks.', 'visual': 'A forest.'}]},
            'planApproved': True,
            'contract': {'artifacts': {'visualPackage': {
                'status': 'approved', 'version': 1,
                'package': {'characters': [{'name': 'Narrative subjects'}]},
            }}},
        }

        migrated = migrate(legacy)
        migrated_again = migrate(migrated)

        self.assertFalse(migrated['planApproved'])
        self.assertEqual(migrated['contract']['stage'], 'story')
        self.assertEqual(migrated['contract']['artifacts']['visualPackage']['status'], 'missing')
        self.assertEqual(migrated_again['contract']['stage'], 'story')
        self.assertEqual(migrated_again['contract']['artifacts']['visualPackage']['status'], 'missing')

    def test_picture_visual_cast_mismatch_is_demoted(self):
        migrated = migrate({
            'intake': {'tier': 'picture'},
            'plan': {'summary': 'Red Riding Hood', 'characters': [
                {'name': 'Red Riding Hood'}, {'name': 'Wolf'},
            ], 'chapters': []},
            'planApproved': True,
            'contract': {'version': 2, 'stage': 'visual', 'artifacts': {'visualPackage': {
                'status': 'ready', 'package': {'characters': [{'name': 'Red Riding Hood'}]},
            }}},
        })

        self.assertFalse(migrated['planApproved'])
        self.assertEqual(migrated['contract']['artifacts']['visualPackage']['status'], 'missing')
        self.assertEqual(migrated['contract']['stage'], 'story')


if __name__ == '__main__':
    unittest.main()
