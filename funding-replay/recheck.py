"""Reproduce a Funding Replay browser export from trusted local fixtures."""
import argparse
from decimal import Decimal
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sys

import benchmark

THRESHOLDS = ("0.05", "0.10", "0.20", "0.50")


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate field")
    return d


def classify(trial, threshold):
    bridge = trial["bridgeBp"]
    if bridge is None:
        return "edge"
    alarm = abs(Decimal(bridge)) >= Decimal(threshold)
    actual = max(abs(Decimal(trial[k])) for k in ("prevBp", "nextBp")) >= Decimal(threshold)
    if alarm:
        return "corroborated" if actual else "false"
    return "masked" if actual else "quiet"


@lru_cache(maxsize=1)
def reference():
    report = benchmark.build()
    encoded = (json.dumps(report, separators=(",", ":")) + "\n").encode()
    if benchmark.EVIDENCE.read_bytes() != encoded:
        raise ValueError("reference differs from the original benchmark")
    matrix = []
    for threshold in THRESHOLDS:
        for market, data in report["markets"].items():
            trials = data["trials"]
            labels = [classify(x, threshold) for x in trials]
            matrix.append({
                "market": market, "thresholdBp": threshold,
                "false": labels.count("false"), "missed": labels.count("masked"),
                "crossings": sum(abs(Decimal(t["prevBp"])) >= Decimal(threshold)
                                 for t in trials[1:]),
            })
    return report["markets"], hashlib.sha256(encoded).hexdigest(), matrix


def reconstruct(market, threshold, i, restored):
    if (market not in benchmark.MARKETS or threshold not in THRESHOLDS
            or type(i) is not int or not 0 <= i < 168 or type(restored) is not bool):
        raise ValueError("invalid selection")
    markets, digest, matrix = reference()
    rows = markets[market]["rows"]
    trial = markets[market]["trials"][i].copy()
    trial["kind"] = classify(trial, threshold)
    return dict(schema=1, source="dYdX historicalFunding", evidenceSha256=digest,
                experiment="Simulated single omission from complete fixed data",
                market=market, thresholdBp=threshold, hour=rows[i]["hour"], restored=restored,
                comparisonsHeld=0 if restored else 1 if trial["kind"] == "edge" else 2,
                originalRows=rows[max(0, i-1):i+2], trial=trial, sensitivity=matrix)


def verify(data):
    record = json.loads(data, object_pairs_hook=unique)
    expected = reconstruct(record["market"], record["thresholdBp"],
                           record["trial"]["index"], record["restored"])
    if json.dumps(expected, sort_keys=True) != json.dumps(record, sort_keys=True):
        raise ValueError("export differs from reconstruction")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", help="path to the exported JSON or - for standard input")
    args = parser.parse_args()
    try:
        checked = verify(sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes())
    except (AssertionError, ValueError, KeyError, TypeError, OSError, RecursionError) as exc:
        print("MISMATCH:", exc, file=sys.stderr)
        return 1
    print("MATCH:", checked["market"], checked["hour"], "| omission type:",
          checked["trial"]["kind"], "| held pairs:", checked["comparisonsHeld"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
