import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
import run_e3_06_baselines as baselines


class BaselineComparisonTests(unittest.TestCase):
    def test_toy_comparison_counts(self):
        rows = [
            {'comparison': 'MATCH'},
            {'comparison': 'MATCH'},
            {'comparison': 'MISMATCH'},
            {'comparison': 'NOT_COMPARED'},
        ]
        self.assertEqual(
            baselines.comparison_counts(rows),
            {'MATCH': 2, 'MISMATCH': 1, 'NOT_COMPARED': 1},
        )

    def test_prism_result_parser(self):
        self.assertEqual(
            baselines.parse_prism_probability('Result: 0.3934693402873666 (value in the initial state)'),
            0.3934693402873666,
        )
        with self.assertRaises(ValueError):
            baselines.parse_prism_probability('PRISM finished without a result')

    def test_ten_reduced_ctmc_models(self):
        specs = baselines.ctmc_specs()
        self.assertEqual(len(specs), 10)
        self.assertEqual(len({s['model_id'] for s in specs}), 10)
        self.assertTrue(all(float(s['rate_normal']) > 0 and float(s['rate_fault']) > 0 for s in specs))
        self.assertIn('s : [0..2] init 0;', baselines.prism_model(specs[0]))

    def test_engine_ctmc_probability(self):
        self.assertEqual(baselines.ctmc_fault_by_deadline(1.0, 2.0, 0.0), 0.0)
        expected = (2.0 / 3.0) * (1.0 - math.exp(-3.0))
        self.assertAlmostEqual(baselines.ctmc_fault_by_deadline(1.0, 2.0, 1.0), expected)

    def test_sirio_density_coverage_is_preregistered(self):
        kinds = [baselines.sirio_density(s) for s in baselines.ctmc_specs()]
        self.assertEqual(kinds.count('EXP'), 5)
        self.assertEqual(kinds.count('UNIF'), 5)

    def test_independent_completion_reference(self):
        expected = (1.0 - math.exp(-1.0)) * (1.0 - math.exp(-2.0))
        self.assertAlmostEqual(baselines.both_completion_by_deadline(1.0, 2.0, 'EXP'), expected)
        self.assertEqual(baselines.both_completion_by_deadline(0.5, 2.0, 'UNIF'), 0.25)
        failure_rows = baselines.sirio_failure_rows(baselines.ctmc_specs(), 'missing jar')
        self.assertEqual(len(failure_rows), 10)
        self.assertTrue(all(r['result_status'] == 'FAILED' for r in failure_rows))


if __name__ == '__main__':
    unittest.main()
