"""Network-free counterexamples for the one-shot watch."""
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import watch

AT = watch.moment("2026-11-30T12:00:00.000Z")
BTC = "BTC-USD"


def at(seconds):
    return watch.iso(AT + timedelta(seconds=seconds))


def row(offset, rate="0", ticker=BTC):
    return {"ticker": ticker, "rate": rate, "effectiveAt": at(offset * 3600 + .25),
            "effectiveAtHeight": str(5000 + offset * 100)}


def event(name, second, slots=(-1, 0), error=None):
    if name == "height":
        data = dict(height="5000", time=at(second - 2))
    else:
        data = dict(historicalFunding=[row(k, ticker=name) for k in slots])
    return dict(requestedAt=at(second - .125), receivedAt=at(second),
                data=None if error else data, error=error)


def example():
    config = dict(schema=1, minutes=2, intervalSeconds=30, startedAt=at(-21), paths=watch.PATHS,
                  base=watch.BASE)
    rounds = []
    for i, second in enumerate((-20, 10, 40, 70), 1):
        reads = {n: event(n, second + j, (-2, -1) if i < 3 else (-1, 0))
                 for j, n in enumerate(watch.PATHS)}
        rounds.append({"round": i, "reads": reads})
    return config, rounds


class WatchTests(unittest.TestCase):
    def test_transition_absent_then_visible(self):
        endpoints = watch.analyze(*example())["endpoints"]
        old, current = endpoints[BTC]["hours"]
        self.assertFalse(old["priorReadBeforeHour"])
        self.assertTrue(current["priorReadBeforeHour"])
        self.assertEqual(current["validReads"], 3)
        self.assertEqual(current["currentAbsent"], 1)
        self.assertEqual(current["lastAbsentAt"], at(11))
        self.assertEqual(current["firstSeenAt"], at(41))
        self.assertEqual(current["effectiveAt"], at(.25))
        self.assertEqual(current["firstSeenOffsetSeconds"], 41)
        self.assertEqual(current["pairs"], 2)
        self.assertEqual(current["changeBp"], "0")
        self.assertEqual(endpoints["height"]["maxClockDifferenceSeconds"], 2)
        self.assertEqual(endpoints["height"]["repeatedHeights"], 3)

    def test_one_market_and_height_failure_do_not_hide_others(self):
        config, rounds = example()
        rounds[1]["reads"][BTC] = event(BTC, 11, error="http429")
        rounds[2]["reads"]["height"] = event("height", 40, error="network")
        results = watch.analyze(config, rounds)["endpoints"]
        self.assertEqual(results[BTC]["failures"], {"http429": 1})
        self.assertEqual(results[BTC]["hours"][1]["currentAbsent"], 0)
        self.assertEqual(results["height"]["valid"], 3)
        self.assertEqual(results["SOL-USD"]["valid"], 4)
        self.assertEqual(results["ETH-USD"]["hours"][1]["currentAbsent"], 1)

    def test_hole_never_bridged(self):
        config, rounds = example()
        for n in range(1, 4):
            rounds[n]["reads"][BTC] = event(BTC, 30 * n - 19, slots=(-2, 0))
        current = watch.analyze(config, rounds)["endpoints"][BTC]["hours"][1]
        self.assertEqual(current["pairs"], 0)
        self.assertEqual(current["previousAbsent"], 3)
        self.assertIsNone(current["changeBp"])
        self.assertIsNone(current["firstPairAt"])

    def test_first_pair_straddles_hour_then_disappears(self):
        start, end = watch.moment(at(-.25)), watch.moment(at(.5))
        summary = watch.market_summary([
            (start, end, {"historicalFunding": [row(-1), row(0, "0.00001")]}),
            (end, watch.moment(at(30)), {"historicalFunding": [row(-1)]})])
        result = summary["hours"][0]
        self.assertEqual(result["straddled"], 1)
        self.assertEqual(result["laterDisappearances"], 1)
        self.assertEqual(result["firstPairAt"], at(.5))
        self.assertEqual(result["changeBp"], "0.10000")

    def test_later_conflict_withholds_prior_pair(self):
        config, rounds = example()
        rounds[-1]["reads"][BTC]["data"]["historicalFunding"][-1]["rate"] = "0.00001"
        details = watch.analyze(config, rounds)["endpoints"][BTC]
        self.assertEqual(details["conflictingHours"], [at(0)])
        current = details["hours"][1]
        self.assertTrue(current["conflict"])
        self.assertEqual(current["pairs"], 0)
        self.assertIsNone(current["changeBp"])

    def test_distinct_hours_off_boundary(self):
        prev = dict(row(-1), effectiveAt=at(-1915.37))
        events = [(AT,watch.moment(at(10)),{"historicalFunding":[prev,row(0)]})]
        summary = watch.market_summary(events)["hours"][0]
        self.assertEqual(summary["currentAbsent"],0)
        self.assertEqual(summary["pairs"],0)
        self.assertIsNone(summary["changeBp"])

    def test_input_rejection(self):
        for rows in ([row(0), row(0)], [row(0, "NaN")], [row(0, ticker="ETH-USD")],
                     [row(0), dict(row(-1), effectiveAtHeight="6000")],
                     [dict(row(0), effectiveAt="2026-10-05")], [row(-1)] * 4):
            with self.assertRaises(ValueError):
                watch.normalize(BTC, {"historicalFunding": rows})
        ordered = watch.normalize(BTC, {"historicalFunding": [row(0), row(-1)]})
        self.assertEqual(ordered["historicalFunding"], [row(-1), row(0)])
        with self.assertRaises(ValueError):
            watch.normalize("height", {"time": at(0), "height": "0"})

    @patch("watch.build_opener")
    def test_no_redirect_no_error_body_no_unknown_fields(self, opener):
        client = opener.return_value
        client.open.side_effect = HTTPError("unused", 429, "private", {}, None)
        self.assertEqual(watch.read(BTC)["error"], "http429")
        request = client.open.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.full_url, "https://indexer.dydx.trade/v4/historicalFunding/BTC-USD?limit=3")
        client.open.side_effect = TimeoutError()
        self.assertEqual(watch.read(BTC)["error"], "network")
        client.open.side_effect = None
        response = client.open.return_value.__enter__.return_value
        response.status = 200
        response.headers.get_content_type.return_value = "application/json"
        response.read.return_value = b'{"height":"9","height":"10"}'
        self.assertEqual(watch.read("height")["error"], "invalid")
        response.read.return_value = json.dumps(dict(height="12", time=at(4), extra="drop")).encode()
        self.assertEqual(watch.read("height")["data"], {"time": at(4), "height": "12"})

    def test_bounded_skipped_and_partial(self):
        self.assertEqual(watch.plan(40, 30), 80)
        for args in ((0, 30), (41, 30), (1, 0), (4, 10)):
            with self.assertRaises(ValueError):
                watch.plan(*args)
        config, rounds = example()
        rounds[1]["reads"] = {}
        self.assertEqual(watch.analyze(config, rounds)["skipped"], [2])
        with self.assertRaises(ValueError):
            watch.analyze(config, rounds[:-1])
        del rounds[2]["reads"][BTC]
        with self.assertRaises(ValueError):
            watch.analyze(config, rounds)

    @patch("watch.time.sleep")
    @patch("watch.now", return_value=AT)
    @patch("watch.read", side_effect=lambda n: event(n, 10 + list(watch.PATHS).index(n)))
    def test_roundtrip_and_mutation(self, fake_read, fake_now, fake_sleep):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "one"
            with patch("builtins.print"):
                report = watch.collect(out, 1, 60)
            self.assertEqual(watch.replay(out), report)
            self.assertEqual(fake_read.call_count, 4)
            with self.assertRaises(FileExistsError):
                watch.collect(out, 1, 60)
            text = out / "report.json"
            text.write_bytes(text.read_bytes().replace(b'"planned": 1', b'"planned": 2'))
            with self.assertRaises(ValueError):
                watch.replay(out)
