"""Independent oracle for delay trials, plus collector behavior without network access."""
from decimal import Decimal
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

import collect_window as collector
import holdout as h
from benchmark import ROOT
from check_window import parse_start


class TrialChecks(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = h.build()
        cls.ref, cls.prior = [cls.report["windows"][k] for k in ("reference", "holdout")]

    def test_fixed_bytes(self):
        self.assertEqual(h.encode(self.report), h.REPORT.read_bytes())
        self.assertEqual(self.report["thresholdBp"], "0.10")
        self.assertEqual(parse_start(self.prior["end"]) + h.HOUR, parse_start(self.ref["start"]))

    def test_earlier_single_omission_results_unchanged(self):
        original = json.loads((ROOT/"evidence.json").read_bytes())
        for market, data in original["markets"].items():
            current = self.ref["markets"][market]
            self.assertEqual(data["rows"], current["rows"])
            self.assertEqual(len(current["bursts"]["1"]["trials"]), 168)
            for a, b in zip(data["trials"], current["bursts"]["1"]["trials"]):
                for key in ("index", "kind", "bridgeBp"):
                    self.assertEqual(a[key], b[key])

    def test_independent_integer_oracle(self):
        # Compare individual trial labels, not just aggregate counts.
        total = 0
        for window in (self.ref, self.prior):
            for data in window["markets"].values():
                rates = [int(Decimal(r["rate"])*10**9) for r in data["rows"]]
                for width in (1, 2, 4):
                    trials = data["bursts"][str(width)]["trials"]
                    self.assertEqual(len(trials), len(rates)-width+1)
                    for i, t in enumerate(trials):
                        total += 1
                        seq = rates[max(0,i-1):i+width+1]
                        n = sum(abs(a-b) >= 10000 for a,b in zip(seq,seq[1:]))
                        self.assertEqual(t["legCrossings"], n)
                        self.assertEqual(t["index"], i)
                        if len(seq) < width + 2:
                            self.assertEqual(t["kind"], "edge")
                            self.assertIsNone(t["bridgeBp"])
                        else:
                            diff = seq[-1]-seq[0]
                            self.assertEqual(Decimal(t["bridgeBp"])*100000, diff)
                            expected = {(True,True):"corroborated", (True,False):"false",
                                        (False,True):"masked", (False,False):"quiet"}
                            self.assertEqual(t["kind"], expected[abs(diff)>=10000, bool(n)])
        self.assertEqual(total, 3000)

    def test_expected_counts_and_threshold_boundary(self):
        for window, known in ((self.ref, [(13,27),(13,35),(10,46)]),
                              (self.prior, [(30,34),(35,49),(56,78)])):
            self.assertEqual(window["totals"]["gaps"], 0)
            for w, expected in zip(("1","2","4"), known):
                stats = window["totals"]["bursts"][w]
                self.assertEqual(stats["edges"], 6)
                self.assertEqual(stats["backfills"], stats["omissions"])
                self.assertEqual((stats["falseCrossings"], stats["maskedCrossings"]), expected)
        btc = self.prior["markets"]["BTC-USD"]["bursts"]["4"]["trials"]
        self.assertEqual(btc[26], dict(index=26,kind="false",bridgeBp="0.10000",legCrossings=0))
        self.assertEqual(btc[10], dict(index=10,kind="masked",bridgeBp="-0.01375",legCrossings=2))


class CollectionChecks(TestCase):
    start = parse_start("2026-11-28T11:00:00Z")
    sample = (ROOT/"holdout"/"source"/"BTC-USD.2.json").read_bytes()

    def test_six_requests_max(self):
        jobs = list(collector.pages(self.start, 168, collector.MARKETS))
        self.assertEqual(len(jobs), 6)
        self.assertEqual([len(j[-1]) for j in jobs], [100,68]*3)
        for hours in (0,169):
            with self.assertRaises(ValueError):
                list(collector.pages(self.start, hours, collector.MARKETS))

    def test_collect_offline_and_reject_overwrite_or_tamper(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp, patch.object(
                collector, "read_url", return_value=self.sample) as request, patch("builtins.print"):
            out = Path(tmp)/"new"
            collector.collect(out, self.start, 68, ["BTC-USD"])
            self.assertEqual(h.build(out)["windows"]["custom"]["totals"]["pairs"], 67)
            with self.assertRaises(FileExistsError):
                collector.collect(out, self.start, 68, ["BTC-USD"])
            self.assertEqual(request.call_count, 1)
            (out/"BTC-USD.1.json").write_bytes(self.sample + b" ")
            with self.assertRaisesRegex(ValueError, "Digest mismatch"):
                h.load(out)

    def test_missing_source_slot_keeps_raw_page_unmarked(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp, patch.object(
                collector, "read_url", return_value=self.sample):
            out = Path(tmp)/"new"
            with self.assertRaisesRegex(ValueError, "Missing"):
                collector.collect(out,self.start,69,["BTC-USD"])
            self.assertFalse((out/"manifest.json").exists())
            self.assertEqual((out/"BTC-USD.1.json").read_bytes(), self.sample)

    def test_only_retry_transient_errors(self):
        for status, expected in ((403,1),(429,1),(503,2)):
            with patch.object(collector, "build_opener") as client, patch.object(collector.time,"sleep"):
                send = client.return_value.open
                send.side_effect = HTTPError(collector.API,status,"test",{},None)
                with self.assertRaises(HTTPError):
                    collector.read_url(collector.API,1)
                self.assertEqual(send.call_count, expected)
