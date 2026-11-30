import unittest
from tests.regression_e2e.support import check_scenario


class ImmediateConflictScenario(unittest.TestCase):
    def test_complete_immediate_competition(self):
        check_scenario(self, 'immediate_conflict', [
            ('immediate_three_roots', 'EXACT_IMMEDIATE_PATH_MASS', '1', 'PASS'),
            ('immediate_priority_violation', 'INVALID_INPUT_OR_HISTORY', '0', 'FAIL'),
            ('immediate_budget', 'UNRESOLVED', 'PERP', 'UNRESOLVED'),
            ('immediate_no_fault', 'UNSUPPORTED', 'PERP', 'NOT_APPLICABLE'),
        ])


if __name__ == '__main__':
    unittest.main()
