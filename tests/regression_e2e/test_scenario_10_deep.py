import unittest
from tests.regression_e2e.support import check_scenario


class DeepPathScenario(unittest.TestCase):
    def test_depth_ten_is_exhausted_by_subject_not_fake_reference_pass(self):
        rows = check_scenario(self, 'deep_path', [
            ('deep_ten_valid', 'EXHAUSTED_FOR_MODEL', '1', 'PASS'),
            ('deep_ten_late', 'EXHAUSTED_FOR_MODEL', '0', 'FAIL'),
            ('deep_ten_budget', 'UNRESOLVED', 'PERP', 'UNRESOLVED'),
            ('deep_ten_reference_limit', 'UNSUPPORTED', 'PERP', 'NOT_APPLICABLE'),
        ])
        self.assertEqual(len(rows[0]['witness_path']), 10)
        self.assertTrue(rows[0]['completeness_certificate']['complete'])
        self.assertEqual(rows[3]['evidence']['reason'], 'REFERENCE_COMPLETION_DEPTH_EXCEEDS_9')


if __name__ == '__main__':
    unittest.main()
