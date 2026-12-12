"""Reproduce an unsigned Fixture Ledger browser example using local reference data."""
import argparse
from decimal import Decimal
import json
import sys

from verify import CASES, UNCERTAIN, checkpoints, cutoff, digest, example, memo, unique, verify_bundle

# Digest of the ordered five-file reference bundle. An accidental edit to the
# local reference must not silently redefine the expected demo.
REFERENCE = "417e38eee1e544a3e4f179540397ccf4274c2dcfe13ca0584f161aaaffa356e9"
INPUTS = ("manifest", "events", "pins", "schedule", "receipts")
STEPS = ("Schedule coverage", "Simulated receipt & cutoff", "Forecast commitment",
         "Result history", "Brier score replay")
HISTORY_ERRORS = {"invalid correction or duplicate result": "INVALID_CORRECTION",
                  "result history mismatch": "RESULT_HISTORY_MISMATCH",
                  "missing result": "MISSING_RESULT"}


def reproduce(case):
    """Only the example name selects a scenario. No exported claim drives scoring."""
    if case not in CASES:
        raise ValueError("unknown example")
    if digest(example()) != REFERENCE:
        raise ValueError("local reference files changed")
    bundle = example(case)
    m, events, pins, schedule, receipts = bundle
    report = {"simulated": True, "manifest_memo": memo(m), "scores": None,
              "computed_revisions": [], "verdict": "PASS", "reason": "PASS"}
    passed = len(STEPS)
    try:
        _, scores = verify_bundle(*bundle)
    except ValueError as exc:
        reason = HISTORY_ERRORS.get(str(exc), str(exc))
        report["reason"] = reason
        report["verdict"] = "INCONCLUSIVE" if reason in UNCERTAIN else "REJECTED"
        if reason == "MISSING_FIXTURE":
            passed = 0
        elif reason in UNCERTAIN | {"WRONG_PROGRAM", "WRONG_SIGNER", "LATE", "CONFLICT"}:
            passed = 1
        elif reason == "WRONG_DIGEST":
            passed = 2
        elif reason in HISTORY_ERRORS.values():
            passed = 3
        else:
            raise ValueError("unsupported verification failure") from exc
    else:
        report["scores"] = [
            {"event": n, "mean": mean, "results": {e["id"]: e["score"] for e in events[:n]}}
            for n, mean in scores
        ]
    if passed:
        report["cutoff"] = cutoff(m, schedule)
    if passed >= 3:
        # In the sole invalid-correction example the fifth event fails before hashing.
        accepted = events[:-1] if report["reason"] == "INVALID_CORRECTION" else events
        report["computed_revisions"] = checkpoints(m, accepted)["result_revisions"]
    status = ["Pass"] * passed
    if passed < len(STEPS):
        status.append("Unknown" if report["verdict"] == "INCONCLUSIVE" else "Fail")
        status.extend(["Skipped"] * (len(STEPS) - len(status)))
    report["checks"] = [{"name": n, "status": s} for n, s in zip(STEPS, status)]
    return {"example": case, "inputs": dict(zip(INPUTS, bundle)), "report": report}


def compare(actual, expected, path="record"):
    """Reject extra/missing keys, list reordering, bool/int coercion and rounded floats."""
    if isinstance(expected, float):
        if type(actual) is not Decimal or actual != Decimal(str(expected)):
            raise ValueError(path)
    elif type(actual) is not type(expected):
        raise ValueError(path)
    elif isinstance(expected, dict):
        if actual.keys() != expected.keys():
            raise ValueError(path + " fields")
        for k, v in expected.items():
            compare(actual[k], v, path + "." + k)
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            raise ValueError(path + " length")
        for i, v in enumerate(expected):
            compare(actual[i], v, f"{path}[{i}]")
    elif actual != expected:
        raise ValueError(path)


def invalid_number(_):
    raise ValueError("invalid number")


def recheck(raw):
    if len(raw) > 131072:
        raise ValueError("export exceeds 128 KiB")
    record = json.loads(raw, object_pairs_hook=unique, parse_float=Decimal,
                        parse_constant=invalid_number)
    if not isinstance(record, dict) or not isinstance(record.get("example"), str):
        raise ValueError("missing example")
    expected = reproduce(record["example"])
    compare(record, expected)
    return expected["example"], expected["report"]["verdict"], expected["report"]["reason"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", help="Download record JSON file, or - for standard input")
    args = parser.parse_args()
    try:
        if args.file == "-":
            raw = sys.stdin.buffer.read(131073)
        else:
            with open(args.file, "rb") as source:
                raw = source.read(131073)
        case, verdict, reason = recheck(raw)
    except (ValueError, KeyError, TypeError, ArithmeticError, RecursionError, OSError) as exc:
        print("MISMATCH:", exc, file=sys.stderr)
        return 1
    print(f"MATCH: {case} | simulated verdict: {verdict} | {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
