"""Fictional in-memory records only. These are verifier tests, never pilot results."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from pilot import CLUBS, FORMAT, QUESTION, Invalid, score, summarize
from recheck import reproduce


def trial(missing=None, answer="COMPLETE", n=4, shift=0):
    clubs = CLUBS[shift:] + CLUBS[:shift]
    games = [dict(code=chr(65 + i), home=clubs[i*2], away=clubs[i*2+1]) for i in range(n)]
    record = [dict(home=g["home"], away=g["away"], homeWinPercent=65)
              for g in reversed(games) if g["code"] != missing]
    return dict(format=FORMAT, fictional=True,
                task=dict(question=QUESTION, schedule=games, record=record),
                firstAnswer=answer, expectedAnswer=missing or "COMPLETE",
                correct=answer == (missing or "COMPLETE"), elapsedMs=3210)


def raw(obj):
    return json.dumps(obj).encode()


class TrialChecks(unittest.TestCase):
    def setUp(self):
        self.row = trial("B", "B")
        self.task = self.row["task"]

    def reject(self):
        with self.assertRaises(Invalid):
            score(raw(self.row))

    def test_all_slots_all_answers(self):
        for n in (4, 5):
            codes = "ABCDE"[:n]
            for missing in [None] + list(codes):
                for choice in ["COMPLETE"] + list(codes):
                    key, expected, answer = score(raw(trial(missing, choice, n)))
                    self.assertEqual((len(key), expected, answer), (n, missing or "COMPLETE", choice))

    def test_answer_key_recomputed(self):
        self.row.update(expectedAnswer="A", firstAnswer="A", correct=True)
        self.reject()

    def test_first_answer_altered(self):
        self.row.update(firstAnswer="COMPLETE")
        self.reject()

    def test_false_success(self):
        self.row = trial("D", "C")
        self.row.update(correct=True)
        self.reject()

    def test_only_current_options(self):
        self.row.update(firstAnswer="E", correct=False)
        self.reject()

    def test_do_not_claim_ability_to_detect_a_consistent_rewrite(self):
        self.row.update(firstAnswer="D", correct=False)
        self.assertEqual(score(raw(self.row))[1:], ("B", "D"))

    def test_reject_extra_identifying_fields(self):
        self.row["identifier"] = "forbidden"
        self.reject()

    def test_unrecognized_format(self):
        self.row.update(format="different-version")
        self.reject()

    def test_truth_flags_strict(self):
        for key in ("fictional", "correct"):
            with self.subTest(key=key):
                self.row = trial()
                self.row[key] = 1
                self.reject()

    def test_unknown_club(self):
        self.task["schedule"][1]["home"] = "other"
        self.reject()

    def test_duplicate_team(self):
        self.task["schedule"][1]["home"] = self.task["schedule"][0]["away"]
        self.reject()

    def test_duplicate_code(self):
        self.task["schedule"][1]["code"] = "A"
        self.reject()

    def test_duplicate_pair(self):
        self.task["record"][1] = self.task["record"][2]
        self.reject()

    def test_second_omission(self):
        self.task["record"].pop()
        self.reject()

    def test_reversed_pair(self):
        game = self.task["record"][0]
        game["home"], game["away"] = game["away"], game["home"]
        self.reject()

    def test_probability_grid(self):
        for bad in (0, 19, 41, 80.0, True, 85, 100):
            self.task["record"][0]["homeWinPercent"] = bad
            self.reject()

    def test_elapsed_not_used_as_proof(self):
        for bad in (-1, True, 1.25, "1234", 2**53):
            self.row["elapsedMs"] = bad
            self.reject()

    def test_duplicate_fields_and_non_json(self):
        for text in [b'{"firstAnswer":"A",' + raw(self.row)[1:], b'[]', b'NaN', b'\xff']:
            with self.assertRaises(Invalid):
                score(text)

    def test_counts_separate_misses_and_false_alarms(self):
        cases = [trial(), trial(answer="A", shift=1), trial("A", "A", shift=2),
                 trial("B", "C", shift=3), trial("D", "COMPLETE", n=5)]
        result = summarize(map(raw, cases))
        self.assertEqual(result["blind_review"]["complete"],
                         {"records": 2, "correct_complete": 1, "false_alarm": 1})
        self.assertEqual(result["blind_review"]["omission"],
                         {"records": 3, "exact_slot": 1, "wrong_slot": 1, "missed": 1})
        for key in ("verified_participants", "observed_reader_completions", "pilot_outcome"):
            self.assertIsNone(result[key])

    def test_duplicate_task_despite_metadata_edits(self):
        copied = trial("B", "C")
        copied["elapsedMs"] += 9
        copied["task"]["record"].reverse()
        copied["task"]["record"][0]["homeWinPercent"] = 25
        with self.assertRaisesRegex(Invalid, "REPEATED_PAIRINGS"):
            summarize([raw(self.row), raw(copied)])

    def test_duplicate_task_despite_new_answer_key(self):
        with self.assertRaisesRegex(Invalid, "REPEATED_PAIRINGS"):
            summarize([raw(self.row), raw(trial())])

    def test_separate_replay_examples(self):
        replay = [raw(reproduce(k)) for k in ["PASS", "MISSING_TIME", "LATE"]]
        result = summarize([], replay)
        self.assertEqual(result["replay_reference_checks"],
                         {"distinct_examples": 3, "both_score_snapshots_reproduced": True})
        self.assertIsNone(result["verified_participants"])

    def test_tampered_replay(self):
        export = reproduce("PASS")
        export["report"]["scores"][0]["mean"] = 0.0
        with self.assertRaisesRegex(Invalid, "INCONSISTENT_EXPORT"):
            summarize([], [raw(export)])

    def test_refuse_duplicate_replay(self):
        with self.assertRaisesRegex(Invalid, "REPEATED_EXAMPLE"):
            summarize([], [raw(reproduce("PASS"))] * 2)

    def test_cli_suppresses_private_input_and_partial_reports(self):
        cmd = [sys.executable, "-B", str(Path(__file__).with_name("pilot.py")), "-"]
        for text, expected in [(raw(self.row), 0), (b'private-string', 1)]:
            run = subprocess.run(cmd, input=text, capture_output=True)
            self.assertEqual(run.returncode, expected)
            self.assertNotIn(b"private-string", run.stderr + run.stdout)
            self.assertNotIn(b"elapsedMs", run.stdout)
            if expected:
                self.assertEqual(run.stdout, b"")


if __name__ == "__main__":
    unittest.main()
