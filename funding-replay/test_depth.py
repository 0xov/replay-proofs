import copy
import datetime as dt
import json
import unittest
from unittest.mock import patch
from fractions import Fraction

import depth


def sample():
    """Mid 100, inclusive boundaries 99.9 and 100.1."""
    return {
        "fetchedAt": "2026-10-15T00:00:01.000Z",
        "serverDate": "2026-10-15T00:00:00.000Z",
        "ageSeconds": None,
        "error": None,
        "bids": [["99.95", "1"], ["99.9", "2"], ["99.89", "500"], ["90", "800"]],
        "asks": [["100.05", "2"], ["100.1", "1"], ["100.11", "10"], ["110", "900"]],
    }


def series():
    rows = []
    start = depth.moment(sample()["serverDate"])
    for i in range(depth.ROUNDS):
        instant = depth.iso(start + dt.timedelta(seconds=depth.STEP * i))
        rows.append(dict(sample(), fetchedAt=instant, serverDate=instant))
    return {symbol: copy.deepcopy(rows) for symbol in depth.MARKETS}


class DepthTests(unittest.TestCase):
    @patch("depth.build_opener")
    def test_collector_drops_extra_fields_and_request_errors(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.headers = {"Date": "Sat, 12 Dec 2026 11:39:34 GMT"}
        body = {"bids": [{"price": "1", "size": "2", "other": "drop"}],
                "asks": [{"price": "3", "size": "4"}], "extra": 10}
        response.read.return_value = json.dumps(body).encode()
        row = depth.snapshot("SOL-USD")
        self.assertEqual(set(row), set(depth.INPUT))
        self.assertEqual(row["bids"], [["1", "2"]])
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual("GET", request.get_method())
        self.assertEqual(depth.ENDPOINT + "SOL-USD", request.full_url)
        response.read.return_value = b"a" * 1_000_001
        self.assertEqual("schema", depth.snapshot("SOL-USD")["error"])
        opener.return_value.open.side_effect = TimeoutError
        self.assertEqual("request", depth.snapshot("BTC-USD")["error"])
        with self.assertRaises(ValueError):
            depth.snapshot("unknown")

    def test_just_inside_edge_and_witness(self):
        row = sample()
        state, metrics, _ = depth.measure(row, None)
        self.assertEqual("ok", state)
        self.assertEqual(10, metrics["spreadBps"])
        self.assertEqual(3, metrics["bidSize"])
        self.assertEqual(299.75, metrics["bidUsd"])
        self.assertEqual(300.2, metrics["askUsd"])
        self.assertEqual(["99.89", "500"], row["bids"][-1])
        self.assertEqual(["100.11", "10"], row["asks"][-1])

    def test_failures_do_not_mean_zero_depth(self):
        cases = [
            ("missing", {"asks": []}),
            ("missing", {"serverDate": None}),
            ("missing", {"error": "request"}),
            ("stale", {"ageSeconds": 16}),
            ("stale", {"fetchedAt": "2026-10-15T00:00:15.001Z"}),
            ("invalid", {"serverDate": "2026-10-15T00:00:04.001Z"}),
            ("invalid", {"asks": [["99.95", "2"]]}),
            ("invalid", {"asks": [["99", "2"]]}),
            ("incomplete", {"bids": sample()["bids"][:2]}),
            ("gap", {"bids": [["99", "2"]], "asks": [["101", "1"]]}),
        ]
        for expected, patch in cases:
            with self.subTest(expected=expected, patch=patch):
                state, metrics, base = depth.measure(dict(sample(), **patch), None)
                self.assertEqual(expected, state)
                self.assertIsNone(base)
                self.assertIsNone(metrics.get("bidUsd"))
                self.assertIsNone(metrics.get("askUsd"))

    def test_invalid_ladders_never_count(self):
        for ladder in ([["99.95", "0"]], [["99.95", "NaN"]], [["99.4", "1"], ["99.5", "1"]],
                       [["99.4", "1"], ["99.4", "2"]], [[99, "5"]], [["98", "-2"]]):
            records = series()
            records["SOL-USD"][1]["bids"] = ladder
            report = depth.build(records)
            self.assertEqual("invalid", report["markets"]["SOL-USD"][1]["state"])
            depth.check(report)

    def test_invalid_first_round_never_rolls_baseline(self):
        records = series()
        records["BTC-USD"][0]["ageSeconds"] = 100
        rows = depth.build(records)["markets"]["BTC-USD"]
        self.assertEqual("stale", rows[0]["state"])
        self.assertTrue(all(r["bidChangePct"] is None for r in rows))
        self.assertEqual(299.75, rows[1]["bidUsd"])

    def test_missing_middle_round_and_subcent_values(self):
        records = series()
        first, second, third = records["ETH-USD"][:3]
        first["bids"] = [["99.95", "0.000001"], ["99", "2"]]
        second["error"] = "request"
        third["bids"] = [["99.95", "0.000003"], ["99", "1"]]
        rows = depth.build(records)["markets"]["ETH-USD"]
        self.assertIsNone(rows[1]["bidChangePct"])
        self.assertEqual(200, rows[2]["bidChangePct"])
        self.assertEqual(0, rows[2]["askChangePct"])

    def test_replay_and_pin_detect_different_edits(self):
        report = depth.build(series())
        pin = report["sha256"]
        report["markets"]["SOL-USD"][0]["bidUsd"] += 1
        with self.assertRaises(ValueError):
            depth.check(report)
        report["markets"]["SOL-USD"][0]["asks"][0][1] = "10"
        modified = depth.build(report["markets"])
        with self.assertRaises(ValueError):
            depth.check(modified, pin)

    def test_bad_timing_or_count(self):
        for error in ("duplicate", "short"):
            rows = series()
            if error == "duplicate":
                rows["ETH-USD"][1] = rows["ETH-USD"][0]
            else:
                rows["SOL-USD"].pop()
            with self.assertRaises(ValueError):
                depth.build(rows)

    def test_omission_changes_sol_result_despite_equal_quotes(self):
        rows = json.loads(depth.HERE.read_bytes())["markets"]["SOL-USD"]
        for side in ("bids", "asks"):
            self.assertEqual(rows[0][side][0][0], rows[5][side][0][0])
        self.assertEqual(rows[0]["spreadBps"], rows[5]["spreadBps"])
        self.assertEqual([6], [i+1 for i, row in enumerate(rows)
                              if row["bidUsd"] <= rows[0]["bidUsd"] / 2])
        self.assertLess(rows[0]["bidUsd"], min(rows[4]["bidUsd"], rows[6]["bidUsd"]))

    def test_saved_report_independent_rational_arithmetic(self):
        raw = depth.HERE.read_bytes()
        report = json.loads(raw)
        depth.check(report, depth.PIN)
        self.assertEqual(raw, depth.canonical(report) + b"\n")
        for market, rows in report["markets"].items():
            base = {}
            moments = [depth.moment(r["fetchedAt"]) for r in rows]
            self.assertTrue(all(25 <= (b-a).total_seconds() <= 35
                                for a, b in zip(moments, moments[1:])), market)
            for row in rows:
                self.assertEqual("ok", row["state"])
                mid = (Fraction(row["asks"][0][0]) + Fraction(row["bids"][0][0])) / 2
                spread = (Fraction(row["asks"][0][0]) - Fraction(row["bids"][0][0])) * 10000 / mid
                self.assertAlmostEqual(float(spread), row["spreadBps"], delta=.00005001)
                for side in ("bid", "ask"):
                    levels = [(Fraction(p), Fraction(s)) for p, s in row[side + "s"]]
                    inside = [(p, s) for p, s in levels if mid * 999 <= p * 1000 <= mid * 1001]
                    self.assertEqual(inside, levels[:-1])
                    usd = sum(p * s for p, s in inside)
                    change = (usd / base.setdefault(side, usd) - 1) * 100
                    self.assertAlmostEqual(float(usd), row[side+"Usd"], delta=.005001)
                    self.assertAlmostEqual(float(sum(s for p, s in inside)), row[side+"Size"], delta=1e-10)
                    self.assertAlmostEqual(float(change), row[side+"ChangePct"], delta=.00005001)


if __name__ == "__main__":
    unittest.main()
