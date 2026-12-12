"""Regression tests for comparisons independent of the browser."""
from copy import deepcopy
import json
import unittest

from recheck import reconstruct, THRESHOLDS, verify


class ExportTests(unittest.TestCase):
    def test_sensitivity(self):
        table = reconstruct("BTC-USD", "0.10", 162, False)["sensitivity"]
        self.assertEqual(len(table), 12)
        for t, expected in zip(THRESHOLDS, [(13, 28, 136), (13, 27, 90),
                                            (7, 6, 42), (8, 1, 12)]):
            total = tuple(sum(row[k] for row in table if row["thresholdBp"] == t)
                          for k in ("false", "missed", "crossings"))
            self.assertEqual(total, expected)

    def test_endpoints_and_restore(self):
        for i in (0, 167):
            for restored in (True, False):
                doc = reconstruct("SOL-USD", "0.50", i, restored)
                self.assertEqual(verify(json.dumps(doc))["comparisonsHeld"], int(not restored))
                self.assertEqual(len(doc["originalRows"]), 2)

    def test_revised_labels_and_digests_fail(self):
        doc = deepcopy(reconstruct("BTC-USD", "0.10", 162, False))
        for key, value in (("evidenceSha256", "fake"), ("thresholdBp", "0.50"),
                           ("sensitivity", []), ("comparisonsHeld", 1), ("restored", 0),
                           ("schema", True), ("extra", "noise")):
            with self.assertRaises(ValueError):
                verify(json.dumps(dict(doc, **{key: value})))
        doc["trial"]["kind"] = "quiet"
        with self.assertRaises(ValueError):
            verify(json.dumps(doc))

    def test_rewritten_inputs_and_duplicate_fields_fail(self):
        doc = deepcopy(reconstruct("ETH-USD", "0.20", 43, True))
        doc["originalRows"][0]["rate"] = "0"
        with self.assertRaises(ValueError):
            verify(json.dumps(doc))
        with self.assertRaises(ValueError):
            verify('{"schema":1,"schema":2}')
