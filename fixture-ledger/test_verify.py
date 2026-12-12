from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import unittest
from verify import CASES, UNCERTAIN, cutoff, example, verify_bundle
from verify import audit, checkpoints, memo, read, unique


class Check(unittest.TestCase):
    def setUp(self):
        self.m, self.e, self.pins = map(read, ("manifest.json", "events.json", "pins.json"))

    def verify(self):
        return audit(self.m, self.e, self.pins)

    def test_two_scores_and_memo(self):
        self.assertEqual(self.verify(), (4, [(4, 0.245), (5, 0.145)]))
        self.assertEqual(len(memo(self.m).encode("utf8")), 83)

    def test_late_probability_edit(self):
        self.m["fixtures"][0]["home_win"] = 980
        with self.assertRaisesRegex(ValueError, "forecast commitment"):
            self.verify()

    def test_removing_a_match_from_both_files(self):
        self.m["fixtures"].pop(2)
        self.e.pop(2)
        with self.assertRaisesRegex(ValueError, "forecast commitment"):
            self.verify()

    def test_missing_result(self):
        self.e = self.e[:3]
        with self.assertRaisesRegex(ValueError, "missing result"):
            self.verify()

    def test_overwriting_original_score(self):
        self.e[0]["score"] = [0, 1]
        with self.assertRaisesRegex(ValueError, "history mismatch"):
            self.verify()

    def test_suppressing_a_correction(self):
        self.e.pop()
        with self.assertRaisesRegex(ValueError, "history mismatch"):
            self.verify()

    def test_incorrect_revision_pointer(self):
        self.e[-1]["replaces"] = 2
        with self.assertRaisesRegex(ValueError, "invalid correction"):
            self.verify()

    def test_duplicate_result(self):
        self.e.append(self.e[0])
        with self.assertRaisesRegex(ValueError, "duplicate result"):
            self.verify()

    def test_duplicate_json_keys(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            unique([("home_win", 0), ("home_win", 1)])

    def test_trust_boundary(self):
        # An actor controlling ALL local files can generate a new consistent history.
        self.m["fixtures"][0]["home_win"] = 900
        self.pins = checkpoints(self.m, self.e)
        self.assertEqual(self.verify()[0], 4)


class ReceiptCheck(unittest.TestCase):
    def setUp(self):
        self.bundle = example()
        self.m, self.events, self.pins, self.schedule, self.receipts = self.bundle
        self.receipt = self.receipts[0]
        self.tx = self.receipt["getTransaction"]["result"]
        self.msg = self.tx["transaction"]["message"]
        self.status = self.receipt["getSignatureStatuses"]["result"]["value"][0]

    def rejected(self, reason, case=None):
        with self.assertRaisesRegex(ValueError, reason):
            verify_bundle(*(example(case) if case else self.bundle))

    def test_clean_replay(self):
        self.assertEqual(verify_bundle(*self.bundle), (4, [(4, 0.245), (5, 0.145)]))
        self.assertEqual(cutoff(self.m, self.schedule), 1901361600)

    def test_missing_scheduled_match(self):
        self.rejected("MISSING_FIXTURE", "MISSING_FIXTURE")

    def test_omission_even_after_repinning(self):
        self.m["fixtures"].pop(2)
        self.events.pop(2)
        self.events[-1]["replaces"] = 3
        self.pins.update(checkpoints(self.m, self.events))
        self.msg["instructions"][0]["parsed"] = memo(self.m)
        self.rejected("MISSING_FIXTURE")

    def test_duplicate_schedule_id(self):
        self.schedule["fixtures"].append(self.schedule["fixtures"][0])
        self.rejected("DUPLICATE_SCHEDULE_ID")

    def test_reversed_teams(self):
        f = self.schedule["fixtures"][0]
        f["home"], f["away"] = f["away"], f["home"]
        self.rejected("SCHEDULE_MISMATCH")

    def test_wrong_signer_key(self):
        self.msg["accountKeys"][0]["pubkey"] = "OTHER"
        self.rejected("WRONG_SIGNER")

    def test_signer_flag_required(self):
        self.rejected("WRONG_SIGNER", "WRONG_SIGNER")

    def test_missing_memo_key(self):
        self.msg["accountKeys"].pop()
        self.rejected("INVALID_ACCOUNT_KEYS")

    def test_duplicate_publisher(self):
        keys = self.msg["accountKeys"]
        keys.insert(0, dict(keys[0], signer=False))
        self.rejected("WRONG_SIGNER")

    def test_readonly_fee_payer(self):
        self.msg["accountKeys"][0]["writable"] = False
        self.rejected("WRONG_SIGNER")

    def test_conflicting_times_for_one_slot(self):
        extra = deepcopy(self.receipt)
        extra["signature"] = "SIMULATED_TX_2"
        tx = extra["getTransaction"]["result"]
        tx["transaction"]["signatures"][0] = extra["signature"]
        tx["blockTime"] += 1
        self.receipts.append(extra)
        self.rejected("INCONSISTENT_BLOCK_TIME")

    def test_finalized_with_zero_confirmations(self):
        self.status["confirmations"] = 0
        self.rejected("INCONSISTENT_STATUS")

    def test_legacy_status_conflicts(self):
        self.status["status"] = {"Err": "failure"}
        self.rejected("INCONSISTENT_STATUS")

    def test_legacy_meta_conflicts(self):
        self.tx["meta"]["status"] = {"Err": "failure"}
        self.rejected("INCONSISTENT_STATUS")

    def test_stale_status_context(self):
        self.receipt["getSignatureStatuses"]["result"]["context"] = {"slot": 8100}
        self.rejected("STALE_CONTEXT")

    def test_missing_model_even_if_repinned(self):
        del self.m["model"]
        self.pins.update(checkpoints(self.m, self.events))
        self.msg["instructions"][0]["parsed"] = memo(self.m)
        self.rejected("INVALID_MODEL")

    def test_wrong_program_id_even_with_correct_label(self):
        self.rejected("WRONG_PROGRAM", "WRONG_PROGRAM")

    def test_two_instructions_are_ambiguous(self):
        self.msg["instructions"].append(self.msg["instructions"][0])
        self.rejected("AMBIGUOUS_MEMO")

    def test_wrong_digest(self):
        self.rejected("WRONG_DIGEST", "WRONG_DIGEST")

    def test_exact_bytes_only(self):
        self.msg["instructions"][0]["parsed"] += "\n"
        self.rejected("WRONG_DIGEST")

    def test_conflict_outranks_matching_first(self):
        self.rejected("CONFLICT", "CONFLICT")

    def test_conflict_outranks_matching_last(self):
        bundle = example("CONFLICT")
        bundle[-1].reverse()
        with self.assertRaisesRegex(ValueError, "CONFLICT"):
            verify_bundle(*bundle)

    def test_repeated_receipt(self):
        self.receipts.append(deepcopy(self.receipt))
        self.rejected("DUPLICATE_RECEIPT")

    def test_matching_distinct_receipts(self):
        extra = deepcopy(self.receipt)
        extra["signature"] = "SIMULATED_TX_2"
        extra["getTransaction"]["result"]["transaction"]["signatures"][0] = extra["signature"]
        self.receipts.append(extra)
        self.assertEqual(verify_bundle(*self.bundle)[0], 4)

    def test_query_signature_does_not_match(self):
        self.receipt["signature"] = "OTHER_TX"
        self.rejected("SIGNATURE_MISMATCH")

    def test_status_slot_differs(self):
        self.status["slot"] += 1
        self.rejected("SLOT_MISMATCH")

    def test_execution_failure_in_tx(self):
        self.tx["meta"]["err"] = "failure"
        self.rejected("EXECUTION_FAILED")

    def test_execution_failure_in_status(self):
        self.status["err"] = "failure"
        self.rejected("EXECUTION_FAILED")

    def test_confirmed_is_not_finalized(self):
        self.rejected("NOT_FINALIZED", "NOT_FINALIZED")

    def test_missing_transaction(self):
        self.rejected("MISSING_TRANSACTION", "MISSING_TRANSACTION")

    def test_null_status(self):
        self.rejected("MISSING_STATUS", "MISSING_STATUS")

    def test_no_receipt(self):
        self.rejected("NO_RECEIPT", "NO_RECEIPT")

    def test_time_unknown(self):
        self.rejected("MISSING_TIME", "MISSING_TIME")

    def test_time_bool(self):
        self.tx["blockTime"] = True
        self.rejected("INVALID_TIME")

    def test_cutoff_exclusive(self):
        self.rejected("LATE", "LATE")

    def test_earlier_kickoff_overrides_cutoff(self):
        self.schedule["fixtures"][3]["kickoff"] = self.tx["blockTime"]
        self.rejected("LATE")

    def test_one_second_before_deadline(self):
        self.tx["blockTime"] = cutoff(self.m, self.schedule) - 1
        self.assertEqual(verify_bundle(*self.bundle)[0], 4)

    def test_edited_probability_with_fresh_local_pins(self):
        self.m["fixtures"][0]["home_win"] = 950
        self.pins.update(checkpoints(self.m, self.events))
        self.rejected("WRONG_DIGEST")

    def test_trust_boundary_replacing_all_records(self):
        self.m["fixtures"][0]["home_win"] = 950
        self.pins.update(checkpoints(self.m, self.events))
        self.msg["instructions"][0]["parsed"] = memo(self.m)
        self.assertEqual(verify_bundle(*self.bundle)[0], 4)

    def test_all_command_line_scenarios_and_score_suppression(self):
        script = Path(__file__).with_name("verify.py").resolve()
        for case in CASES:
            with self.subTest(case=case):
                run = subprocess.run([sys.executable, "-B", str(script), "--case", case],
                                     text=True, capture_output=True)
                code = 0 if case == "PASS" else 2 if case in UNCERTAIN else 1
                self.assertEqual(run.returncode, code, run.stderr + run.stdout)
                self.assertIn(("PASS:", "REJECTED:", "INCONCLUSIVE:")[code], run.stdout)
                self.assertEqual("mean Brier loss" in run.stdout, code == 0)


if __name__ == "__main__":
    unittest.main()
