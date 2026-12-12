"""Offline reproducibility check, Python 3.9+ and standard library only."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PROGRAM = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"
UNCERTAIN = {"MISSING_TIME", "NOT_FINALIZED", "NO_RECEIPT",
             "MISSING_STATUS", "MISSING_TRANSACTION"}
CASES = ("PASS", "MISSING_FIXTURE", "MISSING_TIME", "LATE", "WRONG_SIGNER",
         "WRONG_PROGRAM", "NOT_FINALIZED", "CONFLICT", "WRONG_DIGEST",
         "NO_RECEIPT", "MISSING_STATUS", "MISSING_TRANSACTION", "MISSING_RESULT",
         "RESULT_HISTORY_MISMATCH", "INVALID_CORRECTION", "FORECAST_EDIT")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def read(name):
    return json.loads((HERE / name).read_text(encoding="utf8"), object_pairs_hook=unique)


def digest(obj):
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                         allow_nan=False).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def memo(manifest):
    return "forecast:v1:sha256:" + digest(manifest)


def checkpoints(manifest, events):
    # Freeze the forecast and each result revision separately.
    root = head = memo(manifest)
    revisions = []
    for event in events:
        head = digest([head, event])
        revisions.append(head)
    return {"memo": root, "result_revisions": revisions}


def audit(manifest, events, pins):
    require(memo(manifest) == pins["memo"], "forecast commitment mismatch")
    require(type(manifest["version"]) is int and manifest["version"] == 1 and manifest["rule"] == "brier-home-win-permille-v1",
            "unsupported scoring rule")
    require(isinstance(manifest.get("model"), str) and manifest["model"].strip(), "INVALID_MODEL")
    fixtures = manifest["fixtures"]
    require(all(set(f) == {"id", "home", "away", "home_win"} for f in fixtures),
            "invalid fixture")
    p = {f["id"]: f["home_win"] for f in fixtures}
    require(p and len(p) == len(fixtures), "empty or duplicate fixture")
    require(all(type(v) is int and 0 <= v <= 1000 for v in p.values()), "bad probability")
    state, last, snapshots = {}, {}, []
    for n, e in enumerate(events, 1):
        key, score = e["id"], e["score"]
        require(key in p, "unknown fixture")
        require(isinstance(score, list) and len(score) == 2 and all(type(x) is int and x >= 0 for x in score), "bad score")
        if key in state:
            require(len(state) == len(p) and set(e) == {"id", "score", "replaces", "reason"}
                    and type(e["replaces"]) is int and e["replaces"] == last[key]
                    and isinstance(e["reason"], str) and e["reason"].strip()
                    and score != state[key], "invalid correction or duplicate result")
        else:
            require(set(e) == {"id", "score"}, "unexpected replacement")
        state[key], last[key] = score, n
        if len(state) == len(p):
            # Integer squared errors avoid early rounding. A draw is not a home win.
            loss = sum((p[k] - 1000 * (a > b)) ** 2 for k, (a, b) in state.items())
            snapshots.append((n, loss / (1_000_000 * len(p))))
    require(set(state) == set(p), "missing result")
    require(checkpoints(manifest, events) == pins, "result history mismatch")
    return len(state), snapshots


def cutoff(manifest, schedule):
    """The separate fixture list defines the denominator even if local pins change."""
    expected = schedule["fixtures"]
    require(isinstance(expected, list) and expected, "INVALID_SCHEDULE")
    for f in expected:
        require(all(isinstance(f[k], str) and f[k].strip() for k in ("id", "home", "away"))
                and f["home"] != f["away"] and type(f["kickoff"]) is int
                and f["kickoff"] > 0, "INVALID_SCHEDULE")
    teams = {f["id"]: (f["home"], f["away"]) for f in expected}
    require(len(teams) == len(expected), "DUPLICATE_SCHEDULE_ID")
    submitted = {f["id"]: (f["home"], f["away"]) for f in manifest["fixtures"]}
    require(len(submitted) == len(manifest["fixtures"]), "DUPLICATE_FIXTURE")
    require(teams.keys() <= submitted.keys(), "MISSING_FIXTURE")
    require(teams == submitted, "SCHEDULE_MISMATCH")
    t = manifest["declared_cutoff_utc"]
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", t),
            "INVALID_CUTOFF")
    declared = datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return min(int(declared.timestamp()), min(f["kickoff"] for f in expected))


def inspect_receipt(receipt, publisher, deadline):
    """Narrow simulated profile: one publisher, one top-level Memo, one status."""
    tx_response, status_response = receipt["getTransaction"], receipt["getSignatureStatuses"]
    require("error" not in tx_response and "error" not in status_response, "RPC_ERROR")
    tx = tx_response.get("result")
    require(tx is not None, "MISSING_TRANSACTION")
    txid = receipt["signature"]
    body = tx["transaction"]
    require(isinstance(txid, str) and txid.strip() and body["signatures"] == [txid],
            "SIGNATURE_MISMATCH")
    message = body["message"]
    keys = message["accountKeys"]
    require(isinstance(publisher, str) and publisher.strip() and publisher != PROGRAM
            and keys and keys[0]["pubkey"] == publisher and keys[0]["signer"] is True
            and keys[0]["writable"] is True, "WRONG_SIGNER")
    require(len(keys) == 2 and keys[1]["pubkey"] == PROGRAM and keys[1]["signer"] is False
            and keys[1]["writable"] is False, "INVALID_ACCOUNT_KEYS")
    instructions = message["instructions"]
    require(len(instructions) == 1, "AMBIGUOUS_MEMO")
    inst = instructions[0]
    require(inst["programId"] == PROGRAM and inst["program"] == "spl-memo", "WRONG_PROGRAM")
    payload = inst["parsed"]
    require(isinstance(payload, str) and re.fullmatch("forecast:v1:sha256:[0-9a-f]{64}", payload),
            "WRONG_DIGEST")
    statuses = (status_response.get("result") or {}).get("value")
    require(statuses and len(statuses) == 1 and statuses[0] is not None, "MISSING_STATUS")
    status = statuses[0]
    require(type(tx["slot"]) is int and tx["slot"] >= 0 and type(status["slot"]) is int
            and tx["slot"] == status["slot"], "SLOT_MISMATCH")
    require(tx["meta"]["err"] is None and status["err"] is None, "EXECUTION_FAILED")
    require(status.get("confirmationStatus") == "finalized", "NOT_FINALIZED")
    require(status.get("confirmations") is None and
            all(item.get("status", {"Ok": None}) == {"Ok": None}
                for item in (status, tx["meta"])), "INCONSISTENT_STATUS")
    if "context" in status_response["result"]:
        context_slot = status_response["result"]["context"]["slot"]
        require(type(context_slot) is int and context_slot >= tx["slot"], "STALE_CONTEXT")
    observed = tx.get("blockTime")
    require(observed is not None, "MISSING_TIME")
    require(type(observed) is int and observed > 0, "INVALID_TIME")
    require(observed < deadline, "LATE")
    return payload, tx["slot"], observed


def verify_bundle(manifest, events, pins, schedule, receipts):
    """Return the complete report only when all independent checks pass."""
    deadline = cutoff(manifest, schedule)
    require(receipts, "NO_RECEIPT")
    found = [inspect_receipt(r, schedule["publisher"], deadline) for r in receipts]
    times = {}
    for _, slot, observed in found:
        require(times.setdefault(slot, observed) == observed, "INCONSISTENT_BLOCK_TIME")
    require(len({entry[0] for entry in found}) == 1, "CONFLICT")
    require(len({r["signature"] for r in receipts}) == len(receipts), "DUPLICATE_RECEIPT")
    require(found[0][0] == memo(manifest), "WRONG_DIGEST")
    return audit(manifest, events, pins)


def example(case="PASS"):
    """Perturb one assumption in memory. Source files stay untouched."""
    m, events, pins, schedule, receipts = map(read, (
        "manifest.json", "events.json", "pins.json", "schedule.json", "receipts.json"))
    require(case in CASES, "UNKNOWN_CASE")
    tx = receipts[0]["getTransaction"]["result"]
    status = receipts[0]["getSignatureStatuses"]["result"]["value"]
    msg = tx["transaction"]["message"]
    alternate = "forecast:v1:sha256:" + "0" * 64
    if case == "MISSING_FIXTURE":
        schedule["fixtures"].append(dict(schedule["fixtures"][-1], id="M5", home="Sky Fern", away="North Lake"))
    elif case == "MISSING_TIME":
        tx["blockTime"] = None
    elif case == "LATE":
        tx["blockTime"] = cutoff(m, schedule)
    elif case == "WRONG_SIGNER":
        msg["accountKeys"][0]["signer"] = False
    elif case == "WRONG_PROGRAM":
        msg["instructions"][0]["programId"] = "OTHER_PROGRAM"
    elif case == "NOT_FINALIZED":
        status[0]["confirmationStatus"] = "confirmed"
    elif case == "CONFLICT":
        other = deepcopy(receipts[0])
        other["signature"] = "SIMULATED_TX_2"
        second = other["getTransaction"]["result"]["transaction"]
        second["signatures"][0] = other["signature"]
        second["message"]["instructions"][0]["parsed"] = alternate
        receipts.append(other)
    elif case == "WRONG_DIGEST":
        msg["instructions"][0]["parsed"] = alternate
    elif case == "NO_RECEIPT":
        receipts.clear()
    elif case == "MISSING_STATUS":
        status[0] = None
    elif case == "MISSING_TRANSACTION":
        receipts[0]["getTransaction"]["result"] = None
    elif case == "MISSING_RESULT":
        del events[3:]
    elif case == "RESULT_HISTORY_MISMATCH":
        events.pop()
    elif case == "INVALID_CORRECTION":
        events[-1]["replaces"] = 2
    elif case == "FORECAST_EDIT":
        m["fixtures"][0]["home_win"] = 990
    return m, events, pins, schedule, receipts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, default="PASS")
    print("SYNTHETIC | OFFLINE | Unsigned simulated RPC data. No on-chain timestamp.")
    try:
        bundle = example(parser.parse_args().case)
        covered, snapshots = verify_bundle(*bundle)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, OSError) as exc:
        reason = {"invalid correction or duplicate result": "INVALID_CORRECTION",
                  "result history mismatch": "RESULT_HISTORY_MISMATCH",
                  "missing result": "MISSING_RESULT"}.get(str(exc), str(exc))
        if reason in UNCERTAIN:
            print("INCONCLUSIVE:", reason, "| scores withheld")
            return 2
        print("REJECTED:", reason, "| scores withheld")
        return 1
    m, events, pins, schedule, receipts = bundle
    tx = receipts[0]["getTransaction"]["result"]
    print("Proposed memo:", pins["memo"])
    print("Simulated block time:", tx["blockTime"], "| strict cutoff:", cutoff(m, schedule))
    print("Coverage: %d/%d" % (covered, len(schedule["fixtures"])))
    for n, score in snapshots:
        label = "initial" if n == len(m["fixtures"]) else "corrected " + events[n-1]["id"]
        print(f"Event {n} ({label}) | mean Brier loss {score:.6f}")
    print("PASS: supplied schedule, simulated receipt, forecast and history agree.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
