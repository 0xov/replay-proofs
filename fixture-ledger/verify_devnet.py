"""Read-only Solana Devnet checks for the bundled forecast. Public identifiers only."""
import argparse
from datetime import datetime, timezone
from http.client import HTTPSConnection, HTTPException
import json
import re
import sys

from verify import PROGRAM, UNCERTAIN, cutoff, inspect_receipt, memo, read, unique

HOST = "api.devnet.solana.com"
GENESIS = "EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG"
METHODS = {"getGenesisHash", "getSlot", "getBlockTime", "getTransaction", "getSignatureStatuses"}
LIMIT = 262144
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class Unavailable(Exception):
    """The public endpoint could not establish a claim."""


def check(value, code):
    if not value:
        raise ValueError(code)


def rpc(method, params):
    """HTTPS with certificate checks, no redirects, no credentials, fixed endpoint."""
    check(method in METHODS, "UNSUPPORTED_METHOD")
    data = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    conn = HTTPSConnection(HOST, timeout=10)
    try:
        conn.request("POST", "/", data, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise Unavailable("HTTP_" + str(response.status))
        raw = response.read(LIMIT + 1)
    except (OSError, HTTPException) as exc:
        raise Unavailable("TRANSPORT_FAILURE") from exc
    finally:
        conn.close()
    if len(raw) > LIMIT:
        raise Unavailable("OVERSIZED_RESPONSE")
    try:
        obj = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError) as exc:
        raise Unavailable("INVALID_JSON") from exc
    if (type(obj) is not dict or obj.get("jsonrpc") != "2.0" or type(obj.get("id")) is not int
            or obj["id"] != 1 or "error" in obj or "result" not in obj):
        raise Unavailable("RPC_RESPONSE_INVALID_OR_ERROR")
    return obj["result"]


def valid_public_id(value, size):
    if type(value) is not str or not size <= len(value) <= (88 if size == 64 else 44):
        return False
    n = 0
    for char in value:
        if char not in BASE58:
            return False
        n = 58 * n + BASE58.index(char)
    return n != 0 and len(value) - len(value.lstrip("1")) + (n.bit_length() + 7) // 8 == size


def reference_deadline(extra):
    m, schedule = read("manifest.json"), read("schedule.json")
    expected = memo(m)
    check(expected == read("pins.json")["memo"], "REFERENCE_MISMATCH")
    deadline = cutoff(m, schedule)
    if extra is not None:
        check(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", extra),
              "INVALID_UTC_CUTOFF")
        try:
            parsed = datetime.strptime(extra, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise ValueError("INVALID_UTC_CUTOFF") from exc
        seconds = int(parsed.timestamp())
        check(0 < seconds <= deadline, "CUTOFF_MUST_NOT_RELAX_REFERENCE")
        deadline = seconds
    return expected, deadline


def epoch(value):
    if type(value) is not int or not 0 < value <= 253402300799:
        raise Unavailable("BLOCK_TIME_UNAVAILABLE")
    return value


def slot_number(value):
    if type(value) is not int or not 0 < value < 2**64:
        raise Unavailable("INVALID_SLOT")
    return value


def smoke():
    check(rpc("getGenesisHash", []) == GENESIS, "WRONG_CLUSTER")
    slot = slot_number(rpc("getSlot", [{"commitment": "finalized"}]))
    return slot, epoch(rpc("getBlockTime", [slot]))


def verify_public(signature, publisher, extra_cutoff=None):
    check(valid_public_id(signature, 64), "INVALID_PUBLIC_SIGNATURE")
    check(valid_public_id(publisher, 32) and publisher != PROGRAM, "INVALID_PUBLIC_PUBLISHER")
    expected, deadline = reference_deadline(extra_cutoff)
    check(rpc("getGenesisHash", []) == GENESIS, "WRONG_CLUSTER")
    tx = rpc("getTransaction", [signature, {
        "commitment": "finalized", "encoding": "jsonParsed", "maxSupportedTransactionVersion": 0
    }])
    if tx is None:
        raise Unavailable("MISSING_TRANSACTION")
    check(tx.get("version") == "legacy", "REQUIRE_EXPLICIT_LEGACY_VERSION")
    slot = slot_number(tx["slot"])
    check(tx["meta"].get("innerInstructions") in (None, []), "UNEXPECTED_INNER_INSTRUCTION")
    message = tx["transaction"]["message"]
    check(valid_public_id(message.get("recentBlockhash"), 32), "INVALID_RECENT_BLOCKHASH")
    check(message.get("addressTableLookups") in (None, []), "UNEXPECTED_LOOKUPS")
    check(all(k.get("source", "transaction") == "transaction" for k in message["accountKeys"]),
          "INVALID_ACCOUNT_SOURCE")
    status = rpc("getSignatureStatuses", [[signature], {"searchTransactionHistory": True}])
    if not status or status.get("value") == [None]:
        raise Unavailable("MISSING_STATUS")
    ctx = slot_number(status["context"]["slot"])
    check(ctx >= slot, "STALE_CONTEXT")
    check(len(status["value"]) == 1, "INVALID_STATUS_COUNT")
    if status["value"][0].get("confirmationStatus") == "finalized":
        check(status["value"][0]["confirmations"] is None, "INCONSISTENT_STATUS")
    receipt = {"signature": signature, "getTransaction": {"result": tx},
               "getSignatureStatuses": {"result": status}}
    try:
        payload, _, observed = inspect_receipt(receipt, publisher, deadline)
    except ValueError as exc:
        if str(exc) in UNCERTAIN:
            raise Unavailable(str(exc)) from exc
        raise
    check(payload == expected, "WRONG_DIGEST")
    confirmed_slot = slot_number(rpc("getSlot", [{"commitment": "finalized"}]))
    if confirmed_slot < slot:
        raise Unavailable("FINALIZED_TIP_BEHIND")
    check(epoch(rpc("getBlockTime", [slot])) == observed, "INCONSISTENT_BLOCK_TIME")
    return slot, observed, deadline, payload


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--smoke", action="store_true", help="Check genesis, finalized slot and time only")
    parser.add_argument("--signature", help="Public transaction signature in Base58")
    parser.add_argument("--publisher", help="Expected public signer in Base58, checked locally")
    parser.add_argument("--cutoff", help="Optional earlier exclusive UTC deadline YYYY-MM-DDTHH:MM:SSZ")
    args = parser.parse_args()
    try:
        if args.smoke:
            check(args.signature is None and args.publisher is None and args.cutoff is None,
                  "SMOKE_TAKES_NO_TRANSACTION_INPUTS")
            slot, observed = smoke()
            print(f"DEVNET SMOKE ONLY | genesis matched | finalized slot {slot} | blockTime {observed}")
            print("No transaction was checked.")
        else:
            slot, observed, deadline, payload = verify_public(args.signature, args.publisher, args.cutoff)
            print(f"DEVNET RPC MATCH | slot {slot} | estimated blockTime {observed} < {deadline}")
            print(payload)
            print("One supplied transaction only. No independent signature or publication-time proof.")
    except Unavailable as exc:
        print("INCONCLUSIVE:", exc, file=sys.stderr)
        return 2
    except ValueError as exc:
        print("REJECTED:", exc, file=sys.stderr)
        return 1
    except (TypeError, KeyError, AttributeError, IndexError, OSError, OverflowError):
        print("INCONCLUSIVE: malformed response or missing reference", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
