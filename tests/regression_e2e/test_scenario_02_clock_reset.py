import unittest
from tests.regression_e2e.support import check_scenario


class ClockResetScenario(unittest.TestCase):
    def test_intermediate_disable_resets_clock(self):
        check_scenario(self, 'clock_reset', [
            ('clock_reset_valid', 'REPLAYED_HISTORY', '1', 'PASS'),
            ('clock_reset_old_clock', 'INVALID_INPUT_OR_HISTORY', '0', 'FAIL'),
            ('clock_reset_pending', 'REPLAYED_HISTORY', 'PERP', 'UNRESOLVED'),
            ('clock_reset_no_window', 'REPLAYED_HISTORY', 'PERP', 'NOT_APPLICABLE'),
        ])


if __name__ == '__main__':
    unittest.main()
