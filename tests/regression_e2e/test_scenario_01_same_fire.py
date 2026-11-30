import unittest
from tests.regression_e2e.support import check_scenario


class SameFireScenario(unittest.TestCase):
    def test_completion_and_fault_in_one_firing(self):
        check_scenario(self, 'same_fire', [
            ('same_fire_valid', 'REPLAYED_HISTORY', '1', 'PASS'),
            ('same_fire_violation', 'REPLAYED_HISTORY', '0', 'FAIL'),
            ('same_fire_pending', 'REPLAYED_HISTORY', 'PERP', 'UNRESOLVED'),
            ('same_fire_no_window', 'REPLAYED_HISTORY', 'PERP', 'NOT_APPLICABLE'),
        ])


if __name__ == '__main__':
    unittest.main()
