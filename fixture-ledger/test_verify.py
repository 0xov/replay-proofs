import unittest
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


if __name__ == "__main__":
    unittest.main()
