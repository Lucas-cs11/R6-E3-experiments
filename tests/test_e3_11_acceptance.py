import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
import e3_11_acceptance


class AcceptanceLabelTests(unittest.TestCase):
    def test_ledger_count_is_not_mathematical_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / 'ledger.csv'
            ledger.write_text('task_id,result_status,v_L\n1,EXHAUSTED_FOR_MODEL,1\n')
            result = e3_11_acceptance.layer3(ledger)
            self.assertNotEqual(result['status_layer'], 'PASS')
            self.assertEqual(result['status_layer'], 'STRUCTURAL_LEDGER_ONLY')


if __name__ == '__main__':
    unittest.main()
