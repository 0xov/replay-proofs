"""Offline cross-checks. Run from this directory with python3 -B -m unittest -v."""
from collections import Counter
from decimal import Decimal
import json
import unittest

import benchmark as bench
import replay


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = bench.build()
        manifest = bench.read_fixture("manifest.json", bench.MANIFEST_SHA)
        cls.btc = bench.load_rows("BTC-USD", manifest)

    def test_pinned_report_and_counts(self):
        self.assertEqual(json.loads(bench.EVIDENCE.read_bytes()), self.report)
        self.assertEqual(self.report["totals"], dict(
            slots=504, pairs=501, gaps=0, crossings=90, omissions=504,
            detected=504, backfills=504, interior=498, bridgesFlagged=116,
            falseCrossings=13, maskedCrossings=27, duplicates=504,
            conflicts=504, reorders=9))

    def test_manifest_tamper_rejected(self):
        with self.assertRaisesRegex(ValueError, "source bytes"):
            bench.read_fixture("manifest.json", "0"*64)

    def test_first_snapshot_is_preserved(self):
        self.assertEqual(self.btc[-24:], sorted(replay.snapshot(), key=replay.bucket))
        self.assertEqual(self.report["markets"]["BTC-USD"]["trials"][162],
                         dict(index=162, prevBp="-0.07000", nextBp="-0.09625",
                              bridgeBp="-0.16625", kind="false"))

    def test_all_cases_independent_integer_oracle(self):
        # The threshold in rates scaled by 10^9 equals 10,000.
        for market, data in self.report["markets"].items():
            with self.subTest(market=market):
                rates = [int(Decimal(r["rate"]) * 10**9) for r in data["rows"]]
                self.assertEqual(len(rates), 168)
                self.assertEqual(len(data["trials"]), 168)
                kinds = Counter()
                for i, trial in enumerate(data["trials"]):
                    self.assertEqual(i, trial["index"])
                    x = rates[i] - rates[i-1] if i > 0 else None
                    y = rates[i+1] - rates[i] if i < 167 else None
                    z = rates[i+1] - rates[i-1] if 0 < i < 167 else None
                    for k, value in zip(("prevBp", "nextBp", "bridgeBp"), (x, y, z)):
                        if value is None:
                            self.assertIsNone(trial[k])
                        else:
                            self.assertEqual(Decimal(trial[k]) * 100000, value)
                    expected = "edge" if z is None else {
                        (True, True): "corroborated", (True, False): "false",
                        (False, True): "masked", (False, False): "quiet"
                    }[(abs(z) >= 10000, max(abs(x), abs(y)) >= 10000)]
                    self.assertEqual(trial["kind"], expected)
                    kinds[expected] += 1
                self.assertEqual(kinds["edge"], 2)
                self.assertEqual(kinds["false"], data["stats"]["falseCrossings"])
                self.assertEqual(kinds["masked"], data["stats"]["maskedCrossings"])

    def test_threshold_equality_and_cancellation(self):
        trials = self.report["markets"]["BTC-USD"]["trials"]
        self.assertEqual(trials[127]["bridgeBp"], "0.10000")
        self.assertEqual(trials[127]["kind"], "false")
        self.assertEqual(trials[120]["bridgeBp"], "0.00125")
        self.assertEqual(trials[120]["kind"], "masked")
        self.assertTrue(bench.flagged(Decimal("-0.10")))
        self.assertFalse(bench.flagged(Decimal("-0.09999")))

    def test_boundaries_and_two_consecutive_gaps(self):
        for omitted, lost in [({0}, 1), ({167}, 1), ({55, 56}, 3), ({2, 27}, 4)]:
            partial = [r for i, r in enumerate(self.btc) if i not in omitted]
            missing, changes = replay.reconcile(partial, slots=bench.SLOTS)
            self.assertEqual(missing, [bench.SLOTS[i] for i in sorted(omitted)])
            self.assertEqual(len(changes), 167-lost)
            for i in omitted:
                self.assertNotIn(bench.SLOTS[i], changes)
                self.assertNotIn(bench.SLOTS[i] + replay.HOUR, changes)

    def test_conflicts_even_if_rate_unchanged(self):
        row = self.btc[1]
        for changed in (dict(row, effectiveAtHeight="1"), dict(row, price="0")):
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                replay.reconcile(self.btc+[changed], slots=bench.SLOTS)

    def test_unusable_rows(self):
        for args in (dict(ticker="SOL-USD"), dict(rate="NaN"),
                     dict(effectiveAt="2026-12-05T11:00:01"),
                     dict(effectiveAt="2026-12-05T10:59:59Z")):
            with self.assertRaises(ValueError):
                replay.reconcile([dict(self.btc[0], **args)], slots=bench.SLOTS)
        with self.assertRaisesRegex(ValueError, "Non-increasing"):
            replay.reconcile([self.btc[0], dict(self.btc[3], effectiveAtHeight="1")],
                             slots=bench.SLOTS)


if __name__ == "__main__":
    unittest.main()
