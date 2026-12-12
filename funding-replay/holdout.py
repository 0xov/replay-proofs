"""Exhaustive delay replay across two disjoint dYdX funding windows."""
import argparse
from collections import Counter
from decimal import Decimal, DecimalException
from hashlib import sha256
import json
from pathlib import Path
import sys

import benchmark as v2
from collect_window import pages, parse_start, unique, validate
from replay import HOUR, THRESHOLD_BP, check, reconcile

ROOT = Path(__file__).resolve().parent
PLAN_SHA = "56f7867797d0d334c8d53d319f2153a619bd328ee95384cdb7674aa5adce59f7"
SOURCE_SHA = "106de339e2f5657d64521c08cda645681c716545bccf7a6de0db1a850c370b9b"
REPORT = ROOT / "holdout.json"


def pinned(path, wanted=None):
    data = path.read_bytes()
    if wanted is not None and sha256(data).hexdigest() != wanted:
        raise ValueError(f"Digest mismatch for {path.name}")
    return data


def load(folder, expected_sha=None):
    manifest = json.loads(pinned(folder/"manifest.json", expected_sha), object_pairs_hook=unique)
    start, hours = parse_start(manifest["start"]), manifest["hours"]
    markets = manifest["markets"]
    if type(hours) is not int or not isinstance(markets, list):
        raise ValueError("Invalid metadata")
    jobs = list(pages(start, hours, markets))
    if set(manifest["files"]) != {j[1] for j in jobs}:
        raise ValueError("Unexpected file set")
    data = {m: [] for m in markets}
    for m, name, url, slots in jobs:
        meta = manifest["files"][name]
        if meta["url"] != url or not isinstance(meta["sha256"], str):
            raise ValueError("Unexpected page metadata")
        raw = pinned(folder/name, meta["sha256"])
        data[m][:0] = validate(raw, m, slots)
    return tuple(start+i*HOUR for i in range(hours)), data


def experiment(market, rows, slots, changes, width):
    trials = []
    for i in range(len(slots)-width+1):
        j = i + width
        subset = rows[:i] + rows[j:]
        gaps, available = reconcile(subset, market, slots)
        held = slots[max(i, 1):j+1]
        expected = changes.copy()
        for t in held:
            del expected[t]
        check(gaps == list(slots[i:j]) and available == expected, "Incorrect omission")
        backfill = subset + rows[i:j][::-1]
        check(reconcile(backfill, market, slots) == ([], changes), "Incomplete backfill")
        legs = [changes[t] for t in held]
        hits = sum(map(v2.flagged, legs))
        bridge = None
        if i == 0 or j == len(slots):
            kind = "edge"
        else:
            bridge = (Decimal(rows[j]["rate"])-Decimal(rows[i-1]["rate"])) * 10000
            check(sum(legs) == bridge, "Bridge mismatch")
            if v2.flagged(bridge):
                kind = "corroborated" if hits else "false"
            else:
                kind = "masked" if hits else "quiet"
        if width == 1:
            prior = v2.trial(i, changes.get(slots[i]), changes.get(slots[i]+HOUR))
            check(prior["kind"] == kind and prior["bridgeBp"] == v2.exact(bridge),
                  "Single-hour replay differs from original method")
        trials.append(dict(index=i, kind=kind, bridgeBp=v2.exact(bridge), legCrossings=hits))
    counts = Counter(t["kind"] for t in trials)
    n = len(trials)  # Every included trial passed both omission and backfill checks.
    stats = dict(omissions=n, detected=n, backfills=n, interior=n-counts["edge"],
                 edges=counts["edge"], bridgesFlagged=counts["false"]+counts["corroborated"],
                 falseCrossings=counts["false"], maskedCrossings=counts["masked"])
    return dict(stats=stats, trials=trials)


def evaluate(slots, series, lengths):
    markets, totals = {}, Counter()
    blocks = {str(n):Counter() for n in lengths if n <= len(slots)}
    for m, rows in series.items():
        missing, changes = reconcile(rows, m, slots)
        check(not missing and len(rows) == len(slots), "Incomplete source")
        exported = []
        for t, row in zip(slots, rows):
            check(v2.bucket(row, m) == t, "Unexpected row order")
            exported.append(dict(market=m, hour=v2.utc(t), effectiveAt=row["effectiveAt"],
                                 height=row["effectiveAtHeight"], rate=row["rate"],
                                 bp=v2.exact(Decimal(row["rate"])*10000)))
        stats = dict(slots=len(rows), pairs=len(changes), gaps=len(missing),
                     crossings=sum(map(v2.flagged, changes.values())))
        totals.update(stats)
        bursts = {}
        for width, summary in blocks.items():
            bursts[width] = experiment(m, rows, slots, changes, int(width))
            summary.update(bursts[width]["stats"])
        markets[m] = dict(rows=exported, stats=stats, bursts=bursts)
    return dict(start=v2.utc(slots[0]), end=v2.utc(slots[-1]), markets=markets,
                totals=dict(**totals, bursts=blocks))


def build(source=None):
    plan = json.loads(pinned(ROOT/"holdout"/"plan.json", PLAN_SHA))
    check(str(THRESHOLD_BP) == plan["thresholdBp"], "Threshold changed")
    lengths = plan["burstLengths"]
    if source:
        windows = {"custom": evaluate(*load(source), lengths)}
    else:
        manifest = v2.read_fixture("manifest.json", v2.MANIFEST_SHA)
        previous = {m:v2.load_rows(m, manifest) for m in v2.MARKETS}
        earlier, data = load(ROOT/"holdout"/"source", SOURCE_SHA)
        check(earlier[-1]+HOUR == v2.SLOTS[0], "Unexpected overlap or boundary gap")
        windows = {"reference": evaluate(v2.SLOTS, previous, lengths),
                   "holdout": evaluate(earlier, data, lengths)}
        for label, window in windows.items():
            check(all(window[k] == plan[label][k] for k in ("start","end")), "Plan date mismatch")
            check(list(window["markets"]) == plan["markets"], "Changed market set")
            check(all(len(item["rows"]) == plan["hours"] for item in window["markets"].values()),
                  "Window length changed")
    return dict(schema=3, thresholdBp=plan["thresholdBp"], planSha256=PLAN_SHA, windows=windows)


def encode(report):
    return (json.dumps(report, separators=(",", ":")) + "\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="directory produced by collect_window.py")
    parser.add_argument("--out", type=Path, help="create a new report file, never overwrite")
    args = parser.parse_args()
    if args.source and not args.out:
        parser.error("a custom --source requires a new --out path")
    try:
        report = build(args.source)
        encoded = encode(report)
        if args.out:
            with args.out.open("xb") as f:
                f.write(encoded)
        elif REPORT.read_bytes() != encoded:
            raise ValueError("holdout.json differs from offline computation")
        for name, window in report["windows"].items():
            print(name, json.dumps(window["totals"]))
        print("SHA-256", sha256(encoded).hexdigest())
    except (OSError, KeyError, ValueError, TypeError, DecimalException, AssertionError) as e:
        print("Replay stopped:", e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
