import unittest
from tests.regression_e2e.support import check_scenario


class ReachableLoopScenario(unittest.TestCase):
    def test_loop_never_becomes_budget_exhaustion_proof(self):
        check_scenario(self, 'reachable_loop', [
            ('loop_acyclic_control', 'EXHAUSTED_FOR_MODEL', '1', 'PASS'),
            ('loop_reachable_unresolved', 'UNRESOLVED', 'PERP', 'UNRESOLVED'),
            ('loop_invalid_model', 'UNSUPPORTED', 'PERP', 'NOT_APPLICABLE'),
        ])


if __name__ == '__main__':
    unittest.main()
