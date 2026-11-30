"""Shared assertions for the G2 end-to-end scenario registry."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'implementations/subject'),
                str(ROOT / 'implementations/probability'),
                str(ROOT / 'oracles/independent')]

from g2_regression import run_scenario


def assert_case(test, row, case_id, status, verdict, role):
    test.assertEqual(row['case_id'], case_id)
    test.assertEqual(row['result_status'], status)
    test.assertEqual(row['v_L'], verdict)
    test.assertEqual(row['case_role'], role)
    test.assertIsInstance(row['evidence'], dict)
    test.assertTrue(row['evidence'])
    test.assertRegex(row['model_sha256'], r'^[0-9a-f]{64}$')
    test.assertIsNotNone(row['witness_path'])
    certificate = row['completeness_certificate']
    test.assertIn('scope', certificate)
    test.assertIn('complete', certificate)
    test.assertIn('reason', certificate)


def check_scenario(test, scenario, expected):
    rows = run_scenario(scenario)
    test.assertEqual([row['case_id'] for row in rows], [item[0] for item in expected])
    test.assertEqual(len({row['case_id'] for row in rows}), len(rows))
    for row, item in zip(rows, expected):
        with test.subTest(scenario=scenario, case_id=item[0]):
            assert_case(test, row, *item)
    return rows
