import unittest
import json
from datetime import datetime, timezone
from hashlib import sha256
from incident import build, ROOT, PIN, panel


class HistoricalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = build()
        cls.market = "SOL-USD"
        cls.end = datetime(2025,10,11,7,tzinfo=timezone.utc)
        cls.rows = json.loads((ROOT/"incident/outage-SOL-USD-24.json").read_bytes())["historicalFunding"]

    def audit(self, rows):
        return panel(rows, self.market, self.end)

    def test_hash_and_rebuild(self):
        raw = (ROOT/"incident.json").read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), PIN)
        self.assertEqual(self.study, json.loads(raw))

    def test_outage(self):
        for v in self.study["outage"].values():
            self.assertEqual([len(h["records"]) for h in v["hours"]], [1,1,0,2,0,0,3,1,1,1,1,1])
            self.assertEqual((v["count"],v["allowed"]), (12,3))
            self.assertEqual([p["end"][11:13] for p in v["pairs"] if p["allowed"]], ["21","06","07"])
        self.assertEqual(sum(v['flags'] for v in self.study['outage'].values()), 14)
        self.assertEqual(sum(v['held'] for v in self.study['outage'].values()), 8)

    def test_other_clocks(self):
        elapsed, adjacent = [], []
        stamp = lambda x: datetime.fromisoformat(x[:-1]+"+00:00")
        for v in self.study["outage"].values():
            single = {h["records"][0]["at"] for h in v["hours"] if len(h["records"]) == 1}
            for p in v["pairs"]:
                a,b = map(stamp, (p["start"], p["end"]))
                if abs((b-a).total_seconds() - 3600) <= 60:
                    elapsed.append(p)
                if p["start"] in single and p["end"] in single and int(b.timestamp()/3600)-int(a.timestamp()/3600)==1:
                    adjacent.append(p)
        self.assertEqual((len(elapsed),sum(x["triggered"] for x in elapsed)),(9,6))
        self.assertEqual((len(adjacent),sum(x["triggered"] for x in adjacent)),(15,9))

    def test_dates(self):
        for label in ("prior","next","lag"):
            for v in self.study[label].values():
                self.assertEqual((v["count"],v["allowed"],v["held"]), (12,11,0))

    def test_overlap_is_idempotent(self):
        self.assertEqual(self.audit(self.rows),self.audit(list(reversed(self.rows)) + self.rows[:12]))

    def test_conflict_aborts(self):
        with self.assertRaises(ValueError):
            self.audit(self.rows+[dict(self.rows[0],rate="1")])

    def test_incomplete_page(self):
        with self.assertRaises(ValueError):
            self.audit(self.rows[:12])

    def test_invalid(self):
        for fields in (dict(rate="NaN"),dict(rate="1e3"),dict(ticker="BTC-USD"),
                       dict(effectiveAtHeight="0"),dict(effectiveAtHeight="4"),
                       dict(effectiveAt="2025-10-11T08:00:00.000Z"),dict(effectiveAt="invalid")):
            with self.assertRaises(ValueError):
                self.audit([dict(self.rows[0],**fields)]+self.rows[1:])

    def test_tolerance_and_no_bridge(self):
        rows = [dict(self.rows[0],effectiveAt="2025-10-11T07:01:00.000Z")]+self.rows[1:]
        self.assertEqual(self.audit(rows)["allowed"],2)
        self.assertEqual(self.audit(rows[2:])["allowed"],1)
        rows[0]["effectiveAt"]="2025-10-11T07:00:59.999Z"
        self.assertEqual(self.audit(rows)["allowed"],3)
