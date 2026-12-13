#!/usr/bin/env python3
"""Run one short public dYdX Indexer watch, or check a saved run offline."""
import argparse
import json
import re
import time
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from collect_window import unique
from depth import MARKETS, UTC, RejectRedirects, canonical, digest, iso, moment
from replay import HOUR

BASE = "https://indexer.dydx.trade/v4/"
PATHS = {"height": "height", **{m: "historicalFunding/" + m + "?limit=3" for m in MARKETS}}
LIMIT = 100_000


def now():
    return datetime.now(UTC)


def hour(t):
    return t.replace(minute=0, second=0, microsecond=0)


def height(s):
    if not isinstance(s, str) or not re.fullmatch("[1-9][0-9]{0,19}", s):
        raise ValueError("expected positive height")
    return s


def normalize(endpoint, data):
    """Retain only allowlisted fields needed for the comparisons."""
    if endpoint == "height":
        return {"time": iso(moment(data["time"])), "height": height(data["height"])}
    rows = data["historicalFunding"]
    if endpoint not in MARKETS or not isinstance(rows, list) or len(rows) > 3:
        raise ValueError("unexpected page")
    slots = {}
    for raw in rows:
        rate = raw["rate"]
        if raw["ticker"] != endpoint or not isinstance(rate, str) or not re.fullmatch(
                r"-?[0-9]{1,6}(?:\.[0-9]{1,20})?", rate):
            raise ValueError("unexpected market or rate")
        when = moment(raw["effectiveAt"])
        slot = hour(when)
        row = dict(ticker=endpoint, effectiveAt=iso(when),
                   effectiveAtHeight=height(raw["effectiveAtHeight"]), rate=rate)
        if slot in slots:
            raise ValueError("duplicate hour")
        slots[slot] = row
    result = [slots[t] for t in sorted(slots)]
    heights = [int(row["effectiveAtHeight"]) for row in result]
    if any(a >= b for a, b in zip(heights, heights[1:])):
        raise ValueError("non-increasing heights")
    return {"historicalFunding": result}


def read(endpoint):
    event = dict(requestedAt=iso(now()), data=None, error=None)
    try:
        request = Request(BASE + PATHS[endpoint], headers={"Cache-Control": "no-cache"})
        with build_opener(RejectRedirects).open(request, timeout=5) as response:
            if response.status != 200 or response.headers.get_content_type() != "application/json":
                raise ValueError("unexpected HTTP response")
            payload = response.read(LIMIT + 1)
            if len(payload) > LIMIT:
                raise ValueError("oversized response")
            event["receivedAt"] = iso(now())
        event["data"] = normalize(endpoint, json.loads(payload, object_pairs_hook=unique))
    except HTTPError as exc:
        event["error"] = "http" + str(exc.code)
    except (OSError, HTTPException):
        event["error"] = "network"
    except (AttributeError, ValueError, KeyError, TypeError, RecursionError, OverflowError):
        event["error"] = "invalid"
    event.setdefault("receivedAt", iso(now()))
    return event


def plan(minutes, interval):
    if type(minutes) is not int or not 1 <= minutes <= 40 or interval not in (30, 60):
        raise ValueError("choose 1–40 minutes and 30 or 60 seconds")
    return minutes * 60 // interval


def collect(out, minutes, interval):
    count = plan(minutes, interval)
    out.mkdir(mode=0o700, exist_ok=False)
    config = {"schema": 1, "minutes": minutes, "intervalSeconds": interval,
              "startedAt": iso(now()), "paths": PATHS, "base": BASE}
    started = time.monotonic()
    with (out / "reads.jsonl").open("xb") as f:
        f.write(canonical(config) + b"\n")
        for index in range(count):
            target = started + index * interval
            time.sleep(max(0.0, target - time.monotonic()))
            # Keep the time bound after a slow connection or laptop sleep.
            if time.monotonic() >= target + interval:
                reads = {}
            else:
                reads = {name: read(name) for name in PATHS}
            f.write(canonical({"round": index + 1, "reads": reads}) + b"\n")
            f.flush()
            errors = sum(bool(item["error"]) for item in reads.values())
            print(index + 1, "/", count, "reads", len(reads), "errors", errors, flush=True)
    return replay(out, write=True)


def event_times(name, item):
    if set(item) != {"requestedAt", "receivedAt", "data", "error"}:
        raise ValueError("unexpected event fields")
    start, end = moment(item["requestedAt"]), moment(item["receivedAt"])
    if start > end:
        raise ValueError("client clock reversed")
    if item["error"] is not None:
        if not re.fullmatch(r"network|invalid|http[1-5][0-9]{2}", item["error"]) or item["data"] is not None:
            raise ValueError("invalid error record")
    elif item["data"] != normalize(name, item["data"]):
        raise ValueError("unexpected saved data")
    return start, end


def height_summary(events):
    points = []
    for _, end, data in events:
        block = moment(data["time"])
        points.append(dict(blockTime=data["time"], height=data["height"],
                           receivedAt=iso(end), clockDifferenceSeconds=round((end-block).total_seconds(), 3)))
    changes = [int(b["height"]) - int(a["height"]) for a, b in zip(points, points[1:])]
    return dict(first=points[0] if points else None, last=points[-1] if points else None,
                repeatedHeights=changes.count(0), decreases=sum(d < 0 for d in changes),
                maxClockDifferenceSeconds=max((p["clockDifferenceSeconds"] for p in points), default=None))


def market_summary(events):
    slots, known, conflicts = {}, {}, set()
    previous_observation = None
    for start, end, data in events:
        key = hour(end)
        entry = slots.setdefault(key, dict(hour=iso(key), priorReadBeforeHour=previous_observation is not None,
            validReads=0, straddled=0, currentAbsent=0, previousAbsent=0, pairs=0,
            firstSeenAt=None, effectiveAt=None, firstSeenOffsetSeconds=None,
            lastAbsentAt=None, laterDisappearances=0, firstPairAt=None, changeBp=None))
        previous_observation = end
        entry["validReads"] += 1
        entry["straddled"] += int(start < key)
        rows = {hour(moment(r["effectiveAt"])): r for r in data["historicalFunding"]}
        for slot, row in rows.items():
            if known.setdefault(slot, row) != row:
                conflicts.add(slot)
        previous, current = rows.get(key - HOUR), rows.get(key)
        if not previous:
            entry["previousAbsent"] += 1
        if not current:
            entry["currentAbsent"] += 1
            entry["lastAbsentAt"] = iso(end)
            entry["laterDisappearances"] += int(entry["firstSeenAt"] is not None)
            continue
        if not entry["firstSeenAt"]:
            entry.update(firstSeenAt=iso(end), effectiveAt=current["effectiveAt"],
                         firstSeenOffsetSeconds=round((end-key).total_seconds(), 3))
        if previous and all(moment(r["effectiveAt"]).minute == 0 for r in (previous,current)):
            entry["pairs"] += 1
            if not entry["firstPairAt"]:
                change = (Decimal(current["rate"]) - Decimal(previous["rate"])) * 10000
                entry.update(firstPairAt=iso(end), changeBp=format(change, "f"))
    for key, entry in slots.items():
        entry["conflict"] = key in conflicts or key - HOUR in conflicts
        if entry["conflict"]:
            entry.update(changeBp=None, pairs=0, firstPairAt=None)
    return dict(hours=list(slots.values()), conflictingHours=[iso(t) for t in sorted(conflicts)])


def analyze(config, rounds):
    count = plan(config["minutes"], config["intervalSeconds"])
    if config["schema"] != 1 or config["paths"] != PATHS or config["base"] != BASE or len(rounds) != count:
        raise ValueError("unexpected configuration or incomplete round log")
    good, errors = {key: [] for key in PATHS}, {key: Counter() for key in PATHS}
    last, skipped = moment(config["startedAt"]), []
    for i, row in enumerate(rounds, 1):
        if i != row["round"] or not isinstance(row["reads"], dict):
            raise ValueError("unexpected round")
        if not row["reads"]:
            skipped.append(i)
            continue
        if set(row["reads"]) != set(PATHS):
            raise ValueError("partial round")
        for name in PATHS:
            item = row["reads"][name]
            start, end = event_times(name, item)
            if start < last:
                raise ValueError("nonsequential reads")
            last = end
            if item["error"]:
                errors[name][item["error"]] += 1
            else:
                good[name].append((start, end, item["data"]))
    results = {}
    for name, events in good.items():
        details = height_summary(events) if name == "height" else market_summary(events)
        results[name] = dict(valid=len(events), failures=dict(errors[name]), **details)
    return dict(startedAt=config["startedAt"], lastEventAt=iso(last), planned=count, skipped=skipped,
                endpoints=results, logSha256=digest([config] + rounds))


def replay(out, write=False):
    log = (out / "reads.jsonl").read_bytes().splitlines()
    if not 2 <= len(log) <= 81:
        raise ValueError("unexpected log length")
    config, *rounds = [json.loads(line, object_pairs_hook=unique) for line in log]
    result = analyze(config, rounds)
    path = out / "report.json"
    raw = json.dumps(result, indent=2, sort_keys=True).encode() + b"\n"
    if write:
        with path.open("xb") as f:
            f.write(raw)
    elif path.read_bytes() != raw:
        raise ValueError("report mismatch")
    return result


def show(result):
    print("UTC", result["startedAt"], "to", result["lastEventAt"],
          "| skipped", len(result["skipped"]), "of", result["planned"])
    for name, summary in result["endpoints"].items():
        print(name, summary["valid"], "valid | failures", summary["failures"])
        if name == "height":
            print("  last block", summary["last"])
        for row in summary.get("hours", []):
            print(" ", row["hour"], "seen", row["firstSeenAt"], "absent", row["currentAbsent"],
                  "pairs", row["pairs"], "change (bp)", row["changeBp"], "conflict", row["conflict"])
    print("log SHA-256", result["logSha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new private directory, starts public GET sampling now")
    mode.add_argument("--check", type=Path, help="existing directory, offline comparison only")
    parser.add_argument("--minutes", type=int, help="1–40, default 1")
    parser.add_argument("--interval", type=int, choices=[30, 60], help="seconds, default 30")
    args = parser.parse_args()
    if args.check and (args.minutes is not None or args.interval is not None):
        parser.error("timing options are for collection only")
    try:
        if args.check:
            result = replay(args.check)
        else:
            result = collect(args.out, args.minutes if args.minutes is not None else 1, args.interval or 30)
        show(result)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, AttributeError) as exc:
        parser.exit(1, "watch: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
