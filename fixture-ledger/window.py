"""Inspect the saved address-window counts offline. Only --live contacts public Devnet."""
import argparse
from http.client import HTTPSConnection, HTTPException
import json
import re
import subprocess
import sys

import verify_devnet as dev
from verify import HERE, read, unique

PUBLISHER = "8sD6G1SWqUKQHZECqc8hS54a4XkjfgErrg7QtfYUyXwe"
SIGNATURE = "2zgz8yYRn24fQ2Ame14yA3SSQWv6JcV4pSWjnjU1aJ2ganQXxmoYBAgMJJRBdo7LvYVZz938ccuCh1qgvr74YNaL"
SLOT, BLOCK_TIME = 532239333, 1797072819
LOW, HIGH = SLOT - 100, SLOT + 100
PAGE_SIZE, MAX_PAGES = 32, 3
SCOPE = {"first_slot": LOW, "last_slot": HIGH, "pinned_slot": SLOT,
         "page_size": PAGE_SIZE, "page_limit": MAX_PAGES}
COUNTS = {"first_available_block", "finalized_tip", "pages_read", "rows_read",
          "oldest_slot", "newest_slot", "in_window", "successful_in_window",
          "memo_fields_in_window", "forecast_v1_hints", "pinned_matches"}


def require(ok, code):
    if not ok:
        raise dev.Unavailable(code)


def signed_memo():
    """Verify the fixed message and signature locally before any optional RPC."""
    js = """require('./signed.js').verify(require('./devnet.json'),require('./manifest.json'))
        .then(proof => process.stdout.write(JSON.stringify(proof)))"""
    result = subprocess.run(["node", "-e", js], cwd=HERE, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=10)
    require(result.returncode == 0, "LOCAL_VERIFIER_UNAVAILABLE")
    proof = json.loads(result.stdout, object_pairs_hook=unique)
    require(proof.get("ok") is True and proof.get("signatureValid") is True
            and proof.get("transactionId") == SIGNATURE and proof.get("publisher") == PUBLISHER
            and proof.get("memo") == dev.reference_deadline(None)[0], "LOCAL_PROOF_UNCONFIRMED")
    return proof["memo"]


def history_rpc(method, before=None):
    """Two extra read methods. Leave verify_devnet's method allowlist unchanged."""
    if method == "getFirstAvailableBlock" and before is None:
        params = []
    elif method == "getSignaturesForAddress":
        options = {"commitment": "finalized", "limit": PAGE_SIZE, "minContextSlot": HIGH}
        if before is not None:
            require(dev.valid_public_id(before, 64), "INVALID_CURSOR")
            options["before"] = before
        params = [PUBLISHER, options]
    else:
        raise ValueError("UNSUPPORTED_METHOD")
    data = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    conn = HTTPSConnection(dev.HOST, timeout=10)
    try:
        conn.request("POST", "/", data, {"Content-Type": "application/json"})
        response = conn.getresponse()
        require(response.status == 200, "HTTP_" + str(response.status))
        raw = response.read(dev.LIMIT + 1)
    except (OSError, HTTPException) as exc:
        raise dev.Unavailable("TRANSPORT_FAILURE") from exc
    finally:
        conn.close()
    require(len(raw) <= dev.LIMIT, "OVERSIZED_RESPONSE")
    try:
        obj = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError) as exc:
        raise dev.Unavailable("INVALID_JSON") from exc
    require(type(obj) is dict and obj.get("jsonrpc") == "2.0" and type(obj.get("id")) is int
            and obj["id"] == 1 and "error" not in obj and "result" in obj, "INVALID_RPC_RESPONSE")
    return obj["result"]


def validate(r):
    """Sanity checks on the aggregate only. It is not an authenticated RPC transcript."""
    require(type(r) is dict and set(r) == set(SCOPE) | COUNTS
            and all(type(v) is int and 0 <= v < 2**64 for v in r.values())
            and all(r[k] == v for k, v in SCOPE.items()), "INVALID_WINDOW")
    require(r["first_available_block"] <= LOW and r["finalized_tip"] >= HIGH, "WINDOW_OUTSIDE_BOUNDS")
    require(1 <= r["pages_read"] <= MAX_PAGES and
            (r["pages_read"] - 1) * PAGE_SIZE <= r["rows_read"] <= r["pages_read"] * PAGE_SIZE,
            "INVALID_PAGE_COUNTS")
    require(r["pinned_matches"] == 1 and 1 <= r["forecast_v1_hints"] <= r["memo_fields_in_window"]
            <= r["successful_in_window"] <= r["in_window"] <= r["rows_read"]
            and r["first_available_block"] <= r["oldest_slot"] <= SLOT <= r["newest_slot"],
            "INCONSISTENT_COUNTS")
    outside = int(r["oldest_slot"] < LOW) + int(r["newest_slot"] > HIGH)
    require((r["rows_read"] - r["in_window"] >= outside if outside else
             r["rows_read"] == r["in_window"]), "INCONSISTENT_RANGE")
    require(r["oldest_slot"] < LOW or r["rows_read"] < r["pages_read"] * PAGE_SIZE
            or r["pages_read"] == MAX_PAGES, "UNEXPECTED_STOP")
    return r


def observe(memo):
    """The five existing pinned-receipt calls, two bounds and up to three pages."""
    slot, block_time, _, payload = dev.verify_public(SIGNATURE, PUBLISHER)
    require((slot, block_time, payload) == (SLOT, BLOCK_TIME, memo), "PIN_MISMATCH")
    tip = dev.slot_number(dev.rpc("getSlot", [{"commitment": "finalized"}]))
    first = history_rpc("getFirstAvailableBlock")
    require(type(first) is int and 0 <= first <= LOW and tip >= HIGH, "WINDOW_OUTSIDE_BOUNDS")
    r = {**SCOPE, **dict.fromkeys(COUNTS, 0), "first_available_block": first, "finalized_tip": tip}
    cursor, previous, seen = None, None, set()
    for _ in range(MAX_PAGES):
        page = history_rpc("getSignaturesForAddress", cursor)
        require(type(page) is list and len(page) <= PAGE_SIZE, "INVALID_PAGE")
        r["pages_read"] += 1
        for row in page:
            require(type(row) is dict and dev.valid_public_id(row.get("signature"), 64)
                    and row.get("confirmationStatus") == "finalized" and "err" in row
                    and (row["err"] is None or type(row["err"]) in (str, dict))
                    and "memo" in row and (row["memo"] is None or type(row["memo"]) is str),
                    "INVALID_ADDRESS_ROW")
            slot = dev.slot_number(row.get("slot"))
            cursor = row["signature"]
            require(cursor not in seen and (previous is None or slot <= previous), "INCONSISTENT_PAGE")
            seen.add(cursor)
            previous = slot
            r["rows_read"] += 1
            r["newest_slot"] = r["newest_slot"] or slot
            r["oldest_slot"] = slot
            if cursor == SIGNATURE:
                require(slot == SLOT and row.get("blockTime") == BLOCK_TIME and row["err"] is None
                        and row["memo"] in (memo, f"[{len(memo)}] {memo}"), "PIN_ROW_MISMATCH")
                r["pinned_matches"] += 1
            if LOW <= slot <= HIGH:
                r["in_window"] += 1
                if row["err"] is None:
                    r["successful_in_window"] += 1
                    if row["memo"] is not None:
                        r["memo_fields_in_window"] += 1
                        if re.search(r"forecast:v1:sha256:[0-9a-f]{64}", row["memo"]):
                            r["forecast_v1_hints"] += 1
        if len(page) < PAGE_SIZE or previous < LOW:
            break
    require(r["pinned_matches"] == 1, "PIN_NOT_IN_RETURNED_PAGES")
    return validate(r)


def stop_reason(report):
    if report["oldest_slot"] < LOW:
        return "older slot reached"
    if report["rows_read"] < report["pages_read"] * PAGE_SIZE:
        return "short page"
    return "page budget exhausted"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--live", action="store_true", help="Read the fixed public Devnet profile")
    args = parser.parse_args(argv)
    try:
        memo = signed_memo()
        report = observe(memo) if args.live else validate(read("window.json"))
    except dev.Unavailable as exc:
        print("INCONCLUSIVE |", exc, file=sys.stderr)
        return 2
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError,
            OSError, subprocess.SubprocessError, RecursionError):
        print("INCONCLUSIVE | reference, local signature or RPC evidence unavailable", file=sys.stderr)
        return 2
    label = "LIVE RPC OBSERVATION" if args.live else "SAVED COUNTS ONLY"
    print(label, "|", stop_reason(report), "| local signature verified | completeness and uniqueness unproven",
          file=sys.stderr)
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
