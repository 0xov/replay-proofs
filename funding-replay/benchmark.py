"""Build or check the three-market dYdX replay. Standard library, offline."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from replay import HOUR, THRESHOLD_BP, bucket, check, reconcile

ROOT = Path(__file__).resolve().parent
MANIFEST_SHA = "cae5f9dce06b3a685499bfc0fdb2c883766b57988809f1320e8330b986076800"
MARKETS = ("BTC-USD", "ETH-USD", "SOL-USD")
START = datetime(2026, 12, 5, 11, tzinfo=timezone.utc)
SLOTS = tuple(START + i * HOUR for i in range(168))
EVIDENCE = ROOT / "evidence.json"


def read_fixture(filename, digest):
    data = (ROOT / "fixtures" / filename).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected source bytes in {filename}")
    return json.loads(data)


def load_rows(market, manifest):
    rows = []
    for page, size in ((1, 100), (2, 68)):
        name = f"{market}.{page}.json"
        part = read_fixture(name, manifest[name]["sha256"])["historicalFunding"]
        check(len(part) == size, f"Page size: {name}")
        rows.extend(part)
    return sorted(rows, key=lambda row: bucket(row, market))


def utc(t):
    return t.strftime("%Y-%m-%dT%H:00:00Z")


def exact(x):
    if x is None:
        return None
    s = format(x, ".5f")
    check(Decimal(s) == x, "Unexpected precision in the fixture")
    return s


def flagged(x):
    return abs(x) >= THRESHOLD_BP


def trial(index, left, right):
    """The left/right legs end at and start at the missing hour respectively."""
    bridge = None
    if left is None or right is None:
        kind = "edge"
    else:
        bridge = left + right
        actual = flagged(left) or flagged(right)
        if flagged(bridge):
            kind = "corroborated" if actual else "false"
        else:
            kind = "masked" if actual else "quiet"
    return dict(index=index, prevBp=exact(left), nextBp=exact(right),
                bridgeBp=exact(bridge), kind=kind)


def benchmark(market, rows):
    def run(data):
        return reconcile(data, market, SLOTS)

    missing, changes = reference = run(rows)
    n = len(SLOTS)
    check(len(rows) == n and not missing and len(changes) == n-1, "Incomplete fixture")
    exported = []
    for t, row in zip(SLOTS, rows):
        check(bucket(row, market) == t, "Unexpected time order")
        exported.append(dict(market=market, hour=utc(t), effectiveAt=row["effectiveAt"],
                             height=row["effectiveAtHeight"], rate=row["rate"],
                             bp=exact(Decimal(row["rate"]) * 10000)))
    # Independent difference oracle using already scaled rates.
    rates = [Decimal(r["bp"]) for r in exported]
    check(changes == {SLOTS[i]: rates[i]-rates[i-1] for i in range(1, n)}, "Rate deltas")
    stats = dict(slots=n, pairs=len(changes), gaps=len(missing),
                 crossings=sum(map(flagged, changes.values())), omissions=n,
                 detected=0, backfills=0, interior=n-2, bridgesFlagged=0,
                 falseCrossings=0, maskedCrossings=0, duplicates=0, conflicts=0, reorders=0)
    for permuted in (rows[::-1], rows[1::2]+rows[::2], rows[37:]+rows[:37]):
        check(run(permuted) == reference, "Reordering changed baseline")
        stats["reorders"] += 1
    trials = []
    for i, row in enumerate(rows):
        t = SLOTS[i]
        partial = rows[:i] + rows[i+1:]
        gaps, actual = run(partial)
        expected = {k: v for k, v in changes.items() if k not in (t, t+HOUR)}
        check(gaps == [t] and actual == expected, f"Wrong gap or delta at {t}")
        stats["detected"] += 1
        check(run(partial + [row]) == reference, f"Incomplete backfill at {t}")
        stats["backfills"] += 1
        check(run(rows + [row]) == reference, f"Duplicate changed result at {t}")
        stats["duplicates"] += 1
        conflict = dict(row, rate="0" if rates[i] else "0.000000001")
        try:
            run(rows + [conflict])
        except ValueError as exc:
            check("Conflicting" in str(exc), "Unrelated validation error")
            stats["conflicts"] += 1
        else:
            raise AssertionError(f"Failed to reject conflict at {t}")
        result = trial(i, changes.get(t), changes.get(t + HOUR))
        if 0 < i < n-1:
            # Reproduce a naive comparator: chronological consecutive records.
            bridge = (Decimal(partial[i]["rate"]) - Decimal(partial[i-1]["rate"])) * 10000
            check(exact(bridge) == result["bridgeBp"], "Inconsistent bridge")
            stats["bridgesFlagged"] += int(flagged(bridge))
        stats["falseCrossings"] += int(result["kind"] == "false")
        stats["maskedCrossings"] += int(result["kind"] == "masked")
        trials.append(result)
    return dict(rows=exported, stats=stats, trials=trials)


def build():
    manifest = read_fixture("manifest.json", MANIFEST_SHA)
    markets = {m: benchmark(m, load_rows(m, manifest)) for m in MARKETS}
    totals = Counter()
    for market in markets.values():
        totals.update(market["stats"])
    return dict(schema=2, start=utc(SLOTS[0]), end=utc(SLOTS[-1]),
                thresholdBp=str(THRESHOLD_BP), markets=markets, totals=dict(totals))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate evidence.json")
    args = parser.parse_args()
    report = build()
    encoded = (json.dumps(report, separators=(",", ":")) + "\n").encode()
    if args.write:
        EVIDENCE.write_bytes(encoded)
    else:
        check(EVIDENCE.read_bytes() == encoded, "evidence.json differs from replay")
    for ticker, market in report["markets"].items():
        print(ticker, market["stats"])
    print("Combined", report["totals"])
    print("SHA-256", sha256(encoded).hexdigest(), EVIDENCE.name)


if __name__ == "__main__":
    main()
