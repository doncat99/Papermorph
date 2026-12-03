import unittest
import threading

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

    def test_sound_alignment_does_not_assume_whisper(self):
        # The workflow action stores the provider selected by the caller; its
        # generic default must not silently label every alignment as Whisper.
        flow = object.__new__(Workflow)
        flow.lock = threading.RLock()
        flow.read = lambda _pid: migrate({})
        flow.write = lambda _pid, state: None
        result = flow.update('unused', 'sound-aligned', {'alignment': 'aligned'})
        self.assertEqual(result['contract']['artifacts']['soundPackage']['alignment'], 'configured-aligner')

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


if __name__ == '__main__':
    unittest.main()
