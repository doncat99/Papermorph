import unittest

from workflow import Workflow
from workflow_contract import new_contract, require_current_state, set_artifact, set_stage, validate


class WorkflowContractTest(unittest.TestCase):
    def test_new_contract_has_all_reviewable_artifacts(self):
        contract = new_contract()
        validate(contract)
        self.assertEqual(contract['stage'], 'understanding')
        self.assertIn('soundPackage', contract['artifacts'])
        self.assertIn('directorReview', contract['artifacts'])

    def test_state_without_current_contract_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported or legacy'):
            require_current_state({'plan': {'summary': 'x'}, 'planApproved': True})

    def test_gates_require_explicit_alignment_and_approvals(self):
        state = {'contract': new_contract()}
        with self.assertRaises(ValueError):
            set_stage(state, 'production')
        state = set_artifact(state, 'storyPackage', 'approved')
        state = set_artifact(state, 'visualPackage', 'approved')
        state = set_artifact(state, 'soundPackage', 'aligned', method='forced-aligner')
        state = set_artifact(state, 'animatic', 'approved')
        state = set_stage(state, 'production')
        self.assertEqual(state['contract']['stage'], 'production')

    def test_old_or_incomplete_contract_is_rejected(self):
        for state in ({'contract': {'version': 1}}, {'contract': new_contract() | {'artifacts': {}}}):
            with self.assertRaises(ValueError):
                require_current_state(state)


if __name__ == '__main__':
    unittest.main()
