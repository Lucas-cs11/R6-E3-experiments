import unittest
from tests.regression_e2e.support import check_scenario


class DBMScenario(unittest.TestCase):
    def test_exact_mixed_class_split(self):
        check_scenario(self, 'dbm_split', [
            ('dbm_mixed_both_cells', 'EXACT_DBM_DIFFERENCE_SPLIT', '1', 'PASS'),
            ('dbm_empty_violation', 'EXACT_DBM_DIFFERENCE_SPLIT', '0', 'FAIL'),
            ('dbm_vertex_budget', 'UNRESOLVED', 'PERP', 'UNRESOLVED'),
            ('dbm_unsupported_dimension', 'UNSUPPORTED', 'PERP', 'NOT_APPLICABLE'),
        ])


if __name__ == '__main__':
    unittest.main()
