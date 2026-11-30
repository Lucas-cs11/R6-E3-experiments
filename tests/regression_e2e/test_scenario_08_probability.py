import unittest
from tests.regression_e2e.support import check_scenario


class ProbabilityScenario(unittest.TestCase):
    def test_valid_invalid_and_unresolved_evidence(self):
        check_scenario(self, 'probability_evidence', [
            ('probability_valid_interval', 'CONDITIONAL_ONLY', '1', 'PASS'),
            ('probability_valid_but_failing_certificate', 'CONDITIONAL_ONLY', '0', 'FAIL'),
            ('probability_unresolved_applicability', 'CONDITIONAL_ONLY', 'PERP', 'UNRESOLVED'),
            ('probability_zero_hypothesis', 'CONDITIONAL_ONLY', 'PERP', 'NOT_APPLICABLE'),
            ('probability_invalid_model_binding', 'INVALID_EVIDENCE', 'PERP', 'INVALID_EVIDENCE'),
        ])


if __name__ == '__main__':
    unittest.main()
