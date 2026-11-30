import unittest
from tests.regression_e2e.support import check_scenario


class CompletionDistinctionScenario(unittest.TestCase):
    def test_completed_uncompleted_and_frontier_are_distinct(self):
        check_scenario(self, 'completion_distinction', [
            ('completion_three_classes', 'EXACT_IMMEDIATE_PATH_MASS', '1', 'PASS'),
            ('completion_never_reached', 'EXACT_IMMEDIATE_PATH_MASS', '0', 'FAIL'),
            ('completion_budget', 'UNRESOLVED', 'PERP', 'UNRESOLVED'),
            ('completion_custom_rule_absent', 'NON_COMPLETION_RULE_NOT_DEFINED', 'PERP', 'NOT_APPLICABLE'),
        ])


if __name__ == '__main__':
    unittest.main()
