import unittest
from tests.regression_e2e.support import check_scenario


class ObservationScenario(unittest.TestCase):
    def test_injectivity_uses_observation_not_path_id(self):
        check_scenario(self, 'observation_injectivity', [
            ('observation_same_omega', 'INJECTIVE_ON_REPLAYED_SET', '1', 'PASS'),
            ('observation_time_collision', 'COLLISION', '0', 'FAIL'),
            ('observation_unresolved', 'UNRESOLVED', 'PERP', 'UNRESOLVED'),
            ('observation_empty_set', 'UNSUPPORTED', 'PERP', 'NOT_APPLICABLE'),
        ])


if __name__ == '__main__':
    unittest.main()
