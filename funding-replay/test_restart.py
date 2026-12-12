"""Offline process recovery and idempotency checks."""
from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import tempfile
from unittest import TestCase

import restart_demo as demo


class RestartChecks(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix=".restart-test-", dir=demo.ROOT)
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.report = demo.run(cls.folder)
        cls.stage = {r["id"]: r for r in cls.report["stages"]}

    def test_report_reproduces_real_exit_codes(self):
        self.assertEqual(demo.encoded(self.report), demo.REPORT.read_bytes())
        self.assertEqual([x["exitCode"] for x in self.report["stages"]], [71,0,72,73,0,0])

    def test_two_hidden_threshold_crossings(self):
        self.assertEqual(self.report["control"], {"fullAlerts":14,"naiveGapAlerts":12,"missedByBridge":2})
        self.assertEqual(self.report["bridgeBp"], "0.00125")
        self.assertEqual(self.report["legsBp"], ["0.13375","-0.13250"])
        self.assertEqual(self.stage["gap"]["pairs"], 165)
        self.assertEqual(self.stage["gap"]["withheld"], 2)

    def test_reopen_and_rollback_preserve_both_databases(self):
        for key in ("rows", "gaps", "pairs", "alerts", "acked", "attempts",
                    "sourceSha256", "effectsSha256"):
            self.assertEqual(self.stage["gap"][key], self.stage["reopen"][key])
            self.assertEqual(self.stage["gap"][key], self.stage["rollback"][key])
        self.assertEqual(self.stage["rollback"]["gaps"], 1)
        self.assertEqual(self.stage["rollback"]["pending"], 0)

    def test_committed_but_unacknowledged(self):
        s = self.stage["beforeAck"]
        self.assertEqual((s["pairs"], s["acked"], s["uniqueEffects"], s["pending"]),
                         (167, 12, 13, 2))
        r = self.stage["recover"]
        self.assertEqual((r["acked"], r["pending"], r["attempts"], r["deduplicated"]),
                         (14, 0, 15, 1))
        self.assertEqual(r["effectsSha256"], self.report["controlEffectsSha256"])

    def test_independent_event_oracle(self):
        # Integer differences and IDs from previously pinned chronological rows.
        data = json.loads((demo.ROOT/"evidence.json").read_bytes())["markets"]["BTC-USD"]["rows"]
        rates = [int(Decimal(r["rate"])*10**9) for r in data]
        want = {}
        for i in range(1, len(data)):
            diff = rates[i]-rates[i-1]
            if abs(diff) >= 10000:
                key = "funding-v1/BTC-USD/"+data[i]["hour"]+"/abs-ge-0.10bp"
                want[key] = format(Decimal(diff)/100000, ".5f")
        with closing(sqlite3.connect(self.folder/"consumer.sqlite")) as sink:
            self.assertEqual(dict(sink.execute("SELECT event_id, delta_bp FROM effects")), want)
            repeats = sink.execute("SELECT event_id, count(*) FROM naive_effects "
                                   "GROUP BY event_id HAVING count(*) > 1").fetchall()
            self.assertEqual(repeats, [("funding-v1/BTC-USD/2026-12-10T11:00:00Z/abs-ge-0.10bp",2)])

    def test_reread_and_quarantine(self):
        final, recover = self.stage["replay"], self.stage["recover"]
        self.assertEqual(final["conflicts"], 1)
        for key in ("attempts", "alerts", "uniqueEffects", "sourceSha256", "effectsSha256"):
            self.assertEqual(final[key], recover[key])
        with closing(sqlite3.connect(self.folder/"source.sqlite")) as src:
            self.assertEqual(src.execute("SELECT hour FROM rejected").fetchall(),
                             [("2026-12-10T11:00:00Z",)])

    def test_source_batch_is_atomic_on_conflict(self):
        with tempfile.TemporaryDirectory(dir=demo.ROOT) as tmp:
            folder = Path(tmp)
            demo.initialize(folder)
            with closing(demo.connect(folder,"source.sqlite")) as src:
                a,b = demo.fixture()[:2]
                demo.ingest(src, [a])
                with self.assertRaises(demo.ObservationConflict):
                    demo.ingest(src, [b,dict(a, rate="1")])
                self.assertEqual(demo.records(src), [a])
                self.assertEqual(src.execute("SELECT count(*) FROM outbox").fetchone()[0],0)

    def test_consumer_rejects_reused_key_with_new_payload(self):
        with tempfile.TemporaryDirectory(dir=demo.ROOT) as tmp:
            folder = Path(tmp)
            demo.initialize(folder)
            with closing(demo.connect(folder,"consumer.sqlite")) as sink:
                demo.deliver(sink, "demo", "0.12500")
                with self.assertRaisesRegex(ValueError, "different content"):
                    demo.deliver(sink, "demo", "0.12501")
                for table in ("effects","naive_effects"):
                    self.assertEqual(sink.execute("SELECT * FROM "+table).fetchall(), [("demo","0.12500")])
