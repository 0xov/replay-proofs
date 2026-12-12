import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from recheck import recheck, reproduce
from verify import CASES, UNCERTAIN, example


class ExportCheck(unittest.TestCase):
    def setUp(self):
        self.record = reproduce("PASS")
        self.report = self.record["report"]
        self.inputs = self.record["inputs"]

    def mismatch(self, record=None):
        with self.assertRaises(ValueError):
            recheck(json.dumps(self.record if record is None else record))

    def test_all_examples(self):
        for name in CASES:
            with self.subTest(case=name):
                expected = "PASS" if name == "PASS" else "INCONCLUSIVE" if name in UNCERTAIN else "REJECTED"
                raw = json.dumps(reproduce(name), sort_keys=True, indent=2)
                self.assertEqual(recheck(raw), (name, expected, "WRONG_DIGEST" if name == "FORECAST_EDIT" else name))

    def test_printed_score_changed(self):
        self.report["scores"][1]["mean"] = 0.123
        self.mismatch()

    def test_hidden_first_snapshot_changed(self):
        self.report["scores"][0]["results"]["M2"] = [0, 0]
        self.mismatch()

    def test_revision_removed(self):
        self.report["computed_revisions"].pop()
        self.mismatch()

    def test_pin_swapped_even_before_early_failure(self):
        rec = reproduce("NO_RECEIPT")
        rec["inputs"]["pins"]["result_revisions"][2] = "0" * 64
        self.mismatch(rec)

    def test_publisher_and_signer_both_substituted(self):
        self.inputs["schedule"]["publisher"] = "ALTERNATE"
        self.inputs["receipts"][0]["getTransaction"]["result"]["transaction"]["message"]["accountKeys"][0]["pubkey"] = "ALTERNATE"
        self.mismatch()

    def test_schedule_time_shift_without_changing_cutoff(self):
        self.inputs["schedule"]["fixtures"][-1]["kickoff"] += 90
        self.mismatch()

    def test_case_swapped_even_with_identical_reason(self):
        rec = reproduce("FORECAST_EDIT")
        rec["example"] = "WRONG_DIGEST"
        self.mismatch(rec)

    def test_unknown_case(self):
        self.record["example"] = "OTHER"
        self.mismatch()

    def test_simulation_label_required(self):
        self.report["simulated"] = False
        self.mismatch()

    def test_verdict_override(self):
        rec = reproduce("LATE")
        rec["report"]["verdict"] = "PASS"
        self.mismatch(rec)

    def test_check_override(self):
        rec = reproduce("MISSING_TIME")
        rec["report"]["checks"][1]["status"] = "Pass"
        self.mismatch(rec)

    def test_scores_disclosed_on_failure(self):
        rec = reproduce("CONFLICT")
        rec["report"]["scores"] = self.report["scores"]
        self.mismatch(rec)

    def test_cutoff_override(self):
        self.report["cutoff"] += 1
        self.mismatch()

    def test_duplicate_key(self):
        raw = '{"example":"LATE",' + json.dumps(self.record)[1:]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            recheck(raw)

    def test_precision_hidden_by_float_rounding(self):
        raw = json.dumps(self.record).replace("0.245", "0.245000000000000000000001")
        with self.assertRaises(ValueError):
            recheck(raw)

    def test_boolean_as_one(self):
        self.report["simulated"] = 1
        self.mismatch()

    def test_unexpected_claim(self):
        self.report["authenticated"] = True
        self.mismatch()

    def test_local_reference_drift(self):
        drift = example()
        drift[3]["publisher"] = "ALTERNATE"
        with patch("recheck.example", return_value=drift):
            with self.assertRaisesRegex(ValueError, "reference files changed"):
                recheck(json.dumps(self.record))

    def test_replayed_failure_and_false_success_cli(self):
        rec = reproduce("WRONG_PROGRAM")
        for code in (0, 1):
            if code:
                rec["report"]["verdict"] = "PASS"
            cmd = [sys.executable, "-B", str(Path(__file__).with_name("recheck.py")), "-"]
            run = subprocess.run(cmd, input=json.dumps(rec), text=True, capture_output=True)
            self.assertEqual(run.returncode, code)
            self.assertIn("MISMATCH:" if code else "simulated verdict: REJECTED", run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
