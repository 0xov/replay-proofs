"""Replay a pinned public dYdX funding snapshot. No network or credentials."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

FIXTURE = Path(__file__).with_name("funding.json")
SHA256 = "c2ebf06f0fb3a9127154ed39351ec72fbaa4886e8e5c0766457dbcaec77b53d8"
HOUR = timedelta(hours=1)
START = datetime(2026, 12, 11, 11, tzinfo=timezone.utc)
SLOTS = [START + i * HOUR for i in range(24)]
THRESHOLD_BP = Decimal("0.10")


def snapshot():
    raw = FIXTURE.read_bytes()
    if sha256(raw).hexdigest() != SHA256:
        raise ValueError("Unexpected source bytes")
    return json.loads(raw)["historicalFunding"]


def bucket(row, market="BTC-USD"):
    t = datetime.fromisoformat(row["effectiveAt"].replace("Z", "+00:00"))
    if t.tzinfo is None or row["ticker"] != market:
        raise ValueError("Unexpected market or timezone missing")
    return t.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def reconcile(rows, market="BTC-USD", slots=SLOTS):
    # Never use arrival order to infer time intervals.
    allowed = set(slots)
    by_slot = {}
    for row in rows:
        slot = bucket(row, market)
        if slot not in allowed or not Decimal(row["rate"]).is_finite():
            raise ValueError("Unexpected observation")
        if row != by_slot.setdefault(slot, row):
            raise ValueError("Conflicting observations in one UTC hour")
    missing = [t for t in slots if t not in by_slot]
    last_height = 0
    for slot in slots:
        if slot in by_slot:
            height = int(by_slot[slot]["effectiveAtHeight"])
            if height <= last_height:
                raise ValueError("Non-increasing effective height")
            last_height = height
    changes = {}
    for t in slots[1:]:
        if t not in by_slot or t - HOUR not in by_slot:
            continue
        a, b = by_slot[t - HOUR], by_slot[t]
        changes[t] = (Decimal(b["rate"]) - Decimal(a["rate"])) * 10000
    return missing, changes


def check(ok, reason):
    if not ok:
        raise AssertionError(reason)


def run():
    ordered = sorted(snapshot(), key=bucket)
    missing, full = reconcile(ordered)
    check(len(ordered) == 24 and not missing and len(full) == 23, "Base coverage")
    signals = [t for t, d in full.items() if abs(d) >= THRESHOLD_BP]
    print(f"Source: {len(ordered)} hourly rows, {len(full)} adjacent pairs, {len(missing)} gaps")
    print(f"Illustrative absolute change threshold: {THRESHOLD_BP} bp")
    for t in signals:
        print(f"Adjacent change ending {t:%Y-%m-%d %H} UTC: {full[t]:+.5f} bp")
    check(full[SLOTS[14]] == Decimal("0.46125"), "Observed adjacent change")
    for i, row in enumerate(ordered):
        partial = ordered[:i] + ordered[i+1:]
        absent, deltas = reconcile(partial)
        t = SLOTS[i]
        check(absent == [t], "Missing hour")
        check(deltas == {k: x for k, x in full.items() if k not in (t, t + HOUR)},
              "Unexpected comparison across a gap")
        check(reconcile(partial + [row]) == (missing, full), "Late observation")
        if i == 18:
            left, right = partial[i-1], partial[i]
            naive = (Decimal(right["rate"]) - Decimal(left["rate"])) * 10000
            check(abs(naive) >= THRESHOLD_BP > max(abs(full[t]), abs(full[t + HOUR])),
                  "Counterexample")
            print(f"Withheld {t:%Y-%m-%d %H} UTC: {naive:+.5f} bp over 2h, hourly comparison withheld")
            print(f"After backfill: {full[t]:+.5f} bp and {full[t + HOUR]:+.5f} bp")
    check(reconcile(snapshot() + [ordered[0]]) == (missing, full), "Reordered duplicate")
    try:
        reconcile(ordered + [dict(ordered[0], rate="0")])
    except ValueError as e:
        check("Conflicting" in str(e), "Conflict validation")
    else:
        raise AssertionError("Conflicting observation accepted")
    print("PASS: 24/24 induced omissions detected, 24/24 backfills restored all original pairs")
    print("PASS: reordered duplicate ignored, conflicting duplicate rejected")


if __name__ == "__main__":
    run()
