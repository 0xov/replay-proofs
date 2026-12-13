#!/usr/bin/env python3
"""Capture a bounded public order book sample or replay it offline. Python 3.9+."""
import argparse
import datetime as dt
import hashlib
import json
import re
import time
from decimal import Decimal, ROUND_HALF_UP, localcontext
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener

MARKETS = ("BTC-USD", "ETH-USD", "SOL-USD")
ENDPOINT = "https://indexer.dydx.trade/v4/orderbooks/perpetualMarket/"
BAND = 10
STEP = 30
ROUNDS = 7
HERE = Path(__file__).resolve().with_name("depth.json")
UTC = dt.timezone.utc


def iso(moment):
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def snapshot(market):
    if market not in MARKETS:
        raise ValueError("unexpected market")
    row = dict(serverDate=None, ageSeconds=None, bids=[], asks=[], error=None)
    try:
        request = Request(ENDPOINT + market, headers={"Cache-Control": "no-cache"})
        with build_opener(RejectRedirects).open(request, timeout=7) as response:
            data = response.read(1_000_001)
            if len(data) > 1_000_000:
                raise ValueError("response exceeds 1 MB")
            date = response.headers.get("Date")
            age = response.headers.get("Age")
            row["fetchedAt"] = iso(dt.datetime.now(UTC))
        if date:
            server = parsedate_to_datetime(date)
            if server.tzinfo is None:
                raise ValueError("HTTP Date missing timezone")
            row["serverDate"] = iso(server)
        if age:
            row["ageSeconds"] = int(age)
        book = json.loads(data)
        for side in ("bids", "asks"):
            row[side] = [[level["price"], level["size"]] for level in book[side]]
    except OSError:
        row["error"] = "request"
    except (AttributeError, KeyError, IndexError, TypeError, ValueError, OverflowError):
        row["error"] = "schema"
        row["bids"] = row["asks"] = []
    row.setdefault("fetchedAt", iso(dt.datetime.now(UTC)))
    return row


def collect():
    rows = {market: [] for market in MARKETS}
    for i in range(ROUNDS):
        start = time.monotonic()
        for market in MARKETS:
            row = snapshot(market)
            rows[market].append(row)
            print(i + 1, market, row["fetchedAt"], row["error"] or "received", flush=True)
        if i + 1 < ROUNDS:
            time.sleep(max(0, start + STEP - time.monotonic()))
    return rows


INPUT = ("fetchedAt", "serverDate", "ageSeconds", "bids", "asks", "error")
NUMBERS = ("mid", "spreadBps", "bidUsd", "askUsd", "bidSize", "askSize",
           "bidChangePct", "askChangePct")
PIN = "11cb56ea72e4bac93ecbdae6a6ed9d0119d8c3a971123d7c22bb1735fcad519f"


def canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def moment(timestamp):
    if not isinstance(timestamp, str) or not timestamp.endswith("Z"):
        raise ValueError("expected a UTC timestamp")
    instant = dt.datetime.fromisoformat(timestamp[:-1] + "+00:00")
    if iso(instant) != timestamp:
        raise ValueError("expected UTC milliseconds")
    return instant


def positive(s):
    if not isinstance(s, str) or not re.fullmatch(r"[0-9]{1,16}(?:\.[0-9]{1,18})?", s):
        raise ValueError("bad decimal string")
    value = Decimal(s)
    if value <= 0:
        raise ValueError("non-positive number")
    return value


def levels(rows, direction):
    result = []
    if not isinstance(rows, list):
        raise ValueError("bad price ladder")
    for pair in rows:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("bad price level")
        price, size = map(positive, pair)
        if result and direction * (price - result[-1][0]) <= 0:
            raise ValueError("out of order or duplicate price")
        result.append((price, size))
    return result


def rounded(value, places):
    return float(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def measure(row, baseline):
    """Keep one out-of-band witness per side. Compute before rounding."""
    if row["error"] == "request":
        return "missing", {}, None
    if row["error"] is not None:
        return "invalid", {}, None
    bids, asks = levels(row["bids"], -1), levels(row["asks"], 1)
    if not bids or not asks:
        return "missing", {}, None
    bid, ask = bids[0][0], asks[0][0]
    if ask <= bid:
        return "invalid", {}, None
    mid = (ask + bid) / 2
    totals = {}
    for side, ladder in (("bid", bids), ("ask", asks)):
        size, usd = Decimal(0), Decimal(0)
        for i, (price, qty) in enumerate(ladder):
            if abs(price - mid) * 10000 > mid * BAND:
                row[side + "s"] = row[side + "s"][:i + 1]
                totals[side] = (size, usd)
                break
            size += qty
            usd += price * qty
    if not row["serverDate"]:
        return "missing", {}, None
    lag = (moment(row["fetchedAt"]) - moment(row["serverDate"])).total_seconds()
    age = row["ageSeconds"] if row["ageSeconds"] is not None else 0
    if type(age) is not int or age < 0 or lag < -3:
        return "invalid", {}, None
    if lag > 15 or age > 15:
        return "stale", {}, None
    if len(totals) != 2:
        return "incomplete", {}, None
    observed = dict(mid=rounded(mid, 10), spreadBps=rounded((ask - bid) * 10000 / mid, 4))
    if not all(size for size, _ in totals.values()):
        return "gap", observed, None
    for side, (size, usd) in totals.items():
        observed[side + "Size"] = rounded(size, 12)
        observed[side + "Usd"] = rounded(usd, 2)
        if baseline is not None:
            observed[side + "ChangePct"] = rounded((usd / baseline[side][1] - 1) * 100, 4)
    return "ok", observed, totals


def build(rows):
    if set(rows) != set(MARKETS):
        raise ValueError("expected BTC, ETH and SOL markets")
    report = dict(schema=1, bandBps=BAND, intervalSeconds=STEP, rounds=ROUNDS,
                  endpoint=ENDPOINT, markets={})
    with localcontext() as ctx:
        ctx.prec = 96
        for market in MARKETS:
            if len(rows[market]) != ROUNDS:
                raise ValueError("wrong number of observations")
            output = report["markets"][market] = []
            baseline = previous = None
            for i, source in enumerate(rows[market]):
                row = {key: source[key] for key in INPUT}
                now = moment(row["fetchedAt"])
                if previous is not None and previous >= now:
                    raise ValueError("observation times must increase")
                previous = now
                try:
                    state, metrics, totals = measure(row, baseline)
                except ValueError:
                    state, metrics, totals = "invalid", {}, None
                    row.update(error="schema", bids=[], asks=[])
                if i == 0:
                    baseline = totals
                    if totals:
                        metrics.update(bidChangePct=0.0, askChangePct=0.0)
                row["sha256"] = digest(dict(market=market, **row))
                row["state"] = state
                row.update({key: metrics.get(key) for key in NUMBERS})
                output.append(row)
    report["sha256"] = digest(report)
    return report


def check(report, pin=None):
    regenerated = build(report["markets"])
    if canonical(report) != canonical(regenerated):
        raise ValueError("saved and rebuilt reports differ")
    if pin and report["sha256"] != pin:
        raise ValueError("report differs from pinned sample")
    return regenerated


def save(report, path):
    with path.open("xb") as out:
        out.write(canonical(report) + b"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture", action="store_true", help="make 21 public GET requests")
    mode.add_argument("--check", action="store_true", help="check offline (default)")
    mode.add_argument("--rebuild", action="store_true", help="recalculate offline")
    parser.add_argument("--source", type=Path, help="different local report")
    parser.add_argument("--out", type=Path, help="new local file for capture or rebuild")
    args = parser.parse_args()
    if bool(args.out) != bool(args.capture or args.rebuild) or args.capture and args.source:
        parser.error("capture and rebuild require --out, only offline modes accept --source")
    if args.out and args.out.exists():
        parser.error("choose an unused output path")
    try:
        if args.capture:
            result = build(collect())
        else:
            source = args.source or HERE
            raw = source.read_bytes()
            report = json.loads(raw)
            if args.rebuild:
                result = build(report["markets"])
            else:
                result = check(report, PIN if source.resolve() == HERE.resolve() else None)
                if raw != canonical(result) + b"\n":
                    raise ValueError("expected canonical report bytes")
        if args.out:
            save(result, args.out)
        for market, rows in result["markets"].items():
            print(market, sum(r["state"] == "ok" for r in rows), "of", ROUNDS, "usable")
        print("sha256", result["sha256"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, "depth: " + str(error) + "\n")


if __name__ == "__main__":
    main()
