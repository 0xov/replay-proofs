"""Offline SQLite restart exercise for a single pinned BTC-USD funding week."""
import argparse
from contextlib import closing
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

import benchmark as source
from replay import THRESHOLD_BP, bucket, check, reconcile

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "restart.json"
MARKET = "BTC-USD"
SLOTS = source.SLOTS
GAP = 120
STEPS = (("gap", 71), ("reopen", 0), ("rollback", 72),
         ("beforeAck", 73), ("recover", 0), ("replay", 0))


def fixture():
    manifest = source.read_fixture("manifest.json", source.MANIFEST_SHA)
    return source.load_rows(MARKET, manifest)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def connect(directory, filename):
    conn = sqlite3.connect(str(directory / filename))
    conn.execute("PRAGMA synchronous=FULL")
    return conn


def initialize(directory):
    # Only the consumer owns effect tables. No cross-database transaction.
    with closing(connect(directory, "source.sqlite")) as src:
        src.executescript("""
            CREATE TABLE observations(hour TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE outbox(
                event_id TEXT PRIMARY KEY, delta_bp TEXT NOT NULL,
                acked INTEGER NOT NULL DEFAULT 0 CHECK(acked IN (0, 1)));
            CREATE TABLE rejected(hour TEXT, incoming_sha256 TEXT, PRIMARY KEY(hour, incoming_sha256));
        """)
    with closing(connect(directory, "consumer.sqlite")) as sink:
        sink.executescript("""
            CREATE TABLE naive_effects(event_id TEXT NOT NULL, delta_bp TEXT NOT NULL);
            CREATE TABLE effects(event_id TEXT PRIMARY KEY, delta_bp TEXT NOT NULL);
        """)


def records(src):
    return [json.loads(r[0]) for r in src.execute("SELECT payload FROM observations ORDER BY hour")]


def event_id(t):
    return f"funding-v1/{MARKET}/{source.utc(t)}/abs-ge-{THRESHOLD_BP}bp"


def alerts(changes):
    return {event_id(t):source.exact(d) for t,d in changes.items() if source.flagged(d)}


class ObservationConflict(ValueError):
    pass


def ingest(src, batch, interrupt=False):
    """Stage a whole batch and its adjacent-hour alerts in one transaction."""
    with src:
        for row in batch:
            key, raw = source.utc(bucket(row, MARKET)), canonical(row)
            old = src.execute("SELECT payload FROM observations WHERE hour=?", (key,)).fetchone()
            if old and old[0] != raw:
                raise ObservationConflict(key, fingerprint(row))
            if not old:
                src.execute("INSERT INTO observations VALUES (?,?)", (key, raw))
        _, changes = reconcile(records(src), MARKET, SLOTS)
        for key, delta in alerts(changes).items():
            src.execute("INSERT INTO outbox(event_id, delta_bp) VALUES (?,?) "
                        "ON CONFLICT(event_id) DO NOTHING", (key, delta))
            known = src.execute("SELECT delta_bp FROM outbox WHERE event_id=?", (key,)).fetchone()
            check(known == (delta,), "Outbox key reused with different content")
        if interrupt:
            os._exit(72)  # new observation and both alerts still uncommitted


def deliver(sink, key, delta):
    """A naïve append and a keyed write receive the identical delivery."""
    with sink:
        sink.execute("INSERT INTO naive_effects VALUES (?,?)", (key, delta))
        sink.execute("INSERT INTO effects VALUES (?,?) ON CONFLICT(event_id) DO NOTHING",
                     (key, delta))
        known = sink.execute("SELECT delta_bp FROM effects WHERE event_id=?", (key,)).fetchone()
        if known != (delta,):
            raise ValueError("Consumer key reused with different content")


def drain(src, sink, interrupt=False):
    queue = src.execute("SELECT event_id, delta_bp FROM outbox WHERE acked=0 "
                        "ORDER BY event_id").fetchall()
    for key, delta in queue:
        deliver(sink, key, delta)
        if interrupt:
            os._exit(73)  # consumer committed, source still expects acknowledgement
        with src:
            src.execute("UPDATE outbox SET acked=1 WHERE event_id=?", (key,))


def worker(directory, step):
    rows = fixture()
    partial = rows[:GAP] + rows[GAP+1:]
    with closing(connect(directory, "source.sqlite")) as src, \
            closing(connect(directory, "consumer.sqlite")) as sink:
        if step == "gap":
            ingest(src, partial)
            drain(src, sink)
            os._exit(71)  # committed data with an unresolved middle gap
        elif step == "reopen":
            missing, _ = reconcile(records(src), MARKET, SLOTS)
            check(missing == [SLOTS[GAP]], "Gap lost after restart")
            ingest(src, reversed(partial))
        elif step == "rollback":
            ingest(src, [rows[GAP]], interrupt=True)
        elif step == "beforeAck":
            ingest(src, [rows[GAP]])
            drain(src, sink, interrupt=True)
        elif step == "recover":
            pass  # resume the committed outbox without ingesting anything
        elif step == "replay":
            ingest(src, reversed(rows))
            conflict = dict(rows[GAP], rate="0")
            try:
                ingest(src, [conflict])
            except ObservationConflict as err:
                with src:
                    src.execute("INSERT INTO rejected VALUES (?,?)", err.args)
            else:
                raise AssertionError("Conflicting source record accepted")
        else:
            raise ValueError("Unknown worker step")
        drain(src, sink)


def inspect(directory, step, exit_code):
    # Reopening the producer triggers SQLite recovery after the uncommitted exit.
    with closing(connect(directory, "source.sqlite")) as src, \
            closing(connect(directory, "consumer.sqlite")) as sink:
        rows = records(src)
        gaps, changes = reconcile(rows, MARKET, SLOTS)
        queued = dict(src.execute("SELECT event_id, delta_bp FROM outbox ORDER BY event_id"))
        acked = src.execute("SELECT COUNT(*) FROM outbox WHERE acked=1").fetchone()[0]
        accepted = dict(sink.execute("SELECT event_id, delta_bp FROM effects ORDER BY event_id"))
        naive = list(sink.execute("SELECT event_id, delta_bp FROM naive_effects ORDER BY rowid"))
        conflicts = src.execute("SELECT COUNT(*) FROM rejected").fetchone()[0]
        check(queued == alerts(changes), "Alert IDs or values differ from source")
        check(accepted == dict(naive), "Consumer state mismatch")
        check(all(queued.get(k) == v for k,v in naive), "Unknown or altered delivery")
        return dict(id=step, exitCode=exit_code, rows=len(rows), gaps=len(gaps), pairs=len(changes),
                    withheld=len(SLOTS)-1-len(changes), alerts=len(queued), pending=len(queued)-acked,
                    attempts=len(naive), naiveEffects=len(naive), uniqueEffects=len(accepted),
                    deduplicated=len(naive)-len(accepted), acked=acked, conflicts=conflicts,
                    sourceSha256=fingerprint(rows), effectsSha256=fingerprint(accepted))


def run(directory):
    initialize(directory)
    rows = fixture()
    gaps, full = reconcile(rows, MARKET, SLOTS)
    check(not gaps and len(rows) == 168, "Incomplete source")
    partial = rows[:GAP] + rows[GAP+1:]
    naive = [(Decimal(b["rate"])-Decimal(a["rate"]))*10000 for a,b in zip(partial,partial[1:])]
    legs = [full[SLOTS[GAP]], full[SLOTS[GAP+1]]]
    bridge = naive[GAP-1]
    check(not source.flagged(bridge) and all(map(source.flagged, legs)), "Expected masked pair")
    control = dict(fullAlerts=len(alerts(full)), naiveGapAlerts=sum(map(source.flagged, naive)),
                   missedByBridge=sum(map(source.flagged, legs)))
    stages = []
    for name, expected in STEPS:
        command = [sys.executable, "-B", "-c",
                   "import sys, restart_demo as d; d.worker(d.Path(sys.argv[1]), sys.argv[2])",
                   str(directory.resolve()), name]
        status = subprocess.run(command, cwd=ROOT, timeout=20).returncode
        check(status == expected, f"{name}: worker returned {status}, expected {expected}")
        stage = inspect(directory, name, status)
        complete = name in ("beforeAck","recover","replay")
        expected_rows = rows if complete else partial
        check(stage["sourceSha256"] == fingerprint(expected_rows), "Unexpected durable source")
        if name in ("recover","replay"):
            check(stage["effectsSha256"] == fingerprint(alerts(full)), "Recovery differs from control")
            check(stage["pending"] == 0, "Outstanding alerts")
        stages.append(stage)
    last = stages[-1]
    summary = dict(workers=len(stages), crashes=sum(s["exitCode"] != 0 for s in stages),
                   uniqueAlerts=last["alerts"])
    for k in ("attempts","naiveEffects","uniqueEffects","deduplicated","conflicts","pending"):
        summary[k] = last[k]
    with closing(connect(directory, "consumer.sqlite")) as db:
        retried = db.execute("SELECT event_id FROM naive_effects GROUP BY event_id "
                             "HAVING COUNT(*) > 1").fetchall()
    check(retried == [(event_id(SLOTS[GAP]),)], "Unexpected retry identity")
    return dict(schema=1, market=MARKET, gapHour=source.utc(SLOTS[GAP]),
                thresholdBp=str(THRESHOLD_BP), bridgeBp=source.exact(bridge),
                legsBp=list(map(source.exact, legs)), control=control, stages=stages,
                summary=summary, retriedEventId=retried[0][0],
                controlEffectsSha256=fingerprint(alerts(full)))


def encoded(result):
    return (json.dumps(result, indent=2)+"\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", type=Path, help="create a new directory and retain both databases")
    parser.add_argument("--out", type=Path, help="write a new JSON report instead of comparing")
    args = parser.parse_args()
    if args.keep:
        args.keep.mkdir(exist_ok=False)
        report = run(args.keep)
    else:
        with tempfile.TemporaryDirectory(prefix=".restart-", dir=ROOT) as folder:
            report = run(Path(folder))
    data = encoded(report)
    if args.out:
        with args.out.open("xb") as dest:
            dest.write(data)
    else:
        check(data == REPORT.read_bytes(), "Local replay differs from restart.json")
    print("Fixture replay | gap", report["gapHour"], "| simulated process exits")
    for s in report["stages"]:
        print("{id:9} exit={exitCode:2} pairs={pairs} pending={pending} "
              "naive={naiveEffects} keyed={uniqueEffects} conflicts={conflicts}".format(**s))
    print("SHA-256", hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
