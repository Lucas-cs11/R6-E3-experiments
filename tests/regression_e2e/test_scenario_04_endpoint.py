import unittest
from tests.regression_e2e.support import check_scenario


class EndpointScenario(unittest.TestCase):
    def test_zero_delay_suffix_before_truncation(self):
        check_scenario(self, 'endpoint', [
            ('endpoint_immediate_completion', 'EXHAUSTED_AT_ENDPOINT_FOR_PREFIX', '1', 'PASS'),
            ('endpoint_deadline_violation', 'EXHAUSTED_AT_ENDPOINT_FOR_PREFIX', '0', 'FAIL'),
            ('endpoint_budget', 'UNRESOLVED', 'PERP', 'UNRESOLVED'),
            ('endpoint_not_at_horizon', 'NOT_AT_HORIZON', 'PERP', 'NOT_APPLICABLE'),
        ])


if __name__ == '__main__':
    unittest.main()
