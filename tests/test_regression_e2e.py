"""Top-level discovery and population contract for the ten G2 scenarios."""
import importlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'implementations/subject'),
                str(ROOT / 'implementations/probability'),
                str(ROOT / 'oracles/independent')]

from g2_regression import SCENARIOS


class RegressionPopulationTests(unittest.TestCase):
    def test_exact_scenario_registry(self):
        self.assertEqual(len(SCENARIOS), 10)
        self.assertEqual(set(SCENARIOS), {
            'same_fire', 'clock_reset', 'immediate_conflict', 'endpoint',
            'completion_distinction', 'dbm_split', 'observation_injectivity',
            'probability_evidence', 'reachable_loop', 'deep_path',
        })


def load_tests(loader, standard_tests, pattern):
    suite = unittest.TestSuite()
    suite.addTests(standard_tests)
    for index in range(1, 11):
        suite.addTests(loader.loadTestsFromModule(
            importlib.import_module(f'tests.regression_e2e.test_scenario_{index:02d}_' + {
                1: 'same_fire', 2: 'clock_reset', 3: 'immediate_conflict', 4: 'endpoint',
                5: 'completion', 6: 'dbm', 7: 'observation', 8: 'probability',
                9: 'loop', 10: 'deep',
            }[index])))
    return suite


if __name__ == '__main__':
    unittest.main()
