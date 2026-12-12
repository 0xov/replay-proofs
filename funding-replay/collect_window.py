"""Download a bounded public dYdX historicalFunding window into a new directory."""
import argparse
from datetime import datetime, timezone
from decimal import DecimalException
import hashlib
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler

from benchmark import HOUR, MARKETS, bucket, reconcile, utc
from check_window import parse_start

API = "https://indexer.dydx.trade/v4/historicalFunding/"
LIMIT_BYTES = 1_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read_url(url, retries):
    """Only transient failures qualify for a single retry. Never follow redirects."""
    client = build_opener(NoRedirect)
    for attempt in range(retries + 1):
        try:
            with client.open(url, timeout=12) as response:
                if response.status != 200 or response.headers.get_content_type() != "application/json":
                    raise ValueError("Expected an HTTP 200 JSON response")
                data = response.read(LIMIT_BYTES+1)
                if len(data) > LIMIT_BYTES:
                    raise ValueError("Response exceeded size limit")
                return data
        except HTTPError as e:
            if attempt >= retries or e.code not in (502, 503, 504) or e.headers.get("Retry-After"):
                raise
        except (URLError, TimeoutError) as e:
            if attempt >= retries or not isinstance(getattr(e, "reason", e), TimeoutError):
                raise
        time.sleep(2)


def pages(start, hours, markets):
    if not 1 <= hours <= 168 or not markets or len(set(markets)) != len(markets):
        raise ValueError("Choose 1–168 hours and distinct markets")
    if not set(markets) <= set(MARKETS):
        raise ValueError("Unsupported ticker")
    if start.tzinfo != timezone.utc or (start.minute, start.second, start.microsecond) != (0,0,0):
        raise ValueError("Expected a UTC hour")
    for market in markets:
        remaining = hours
        page = 1
        while remaining:
            count = min(100, remaining)
            last = start + (remaining-1)*HOUR
            before = last.strftime("%Y-%m-%dT%H:59:59.999Z")
            url = API + market + "?" + urlencode(dict(limit=count, effectiveBeforeOrAt=before))
            slots = tuple(start+i*HOUR for i in range(remaining-count, remaining))
            yield market, f"{market}.{page}.json", url, slots
            remaining -= count
            page += 1


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate key in source JSON")
    return obj


def validate(data, market, slots):
    payload = json.loads(data, object_pairs_hook=unique)
    rows = payload["historicalFunding"]
    if not isinstance(rows, list):
        raise ValueError("Expected an array of funding observations")
    for r in rows:
        if any(not isinstance(r[k], str) for k in ("ticker","effectiveAt","effectiveAtHeight","rate")):
            raise ValueError("Unexpected Indexer row fields")
    ordered = sorted(rows, key=lambda r: bucket(r, market))
    actual = [bucket(r, market) for r in ordered]
    if actual != list(slots):
        gap = sorted(set(slots)-set(actual))
        raise ValueError(f"{market}: expected {len(slots)} distinct hours, got "
                         f"{len(set(actual))} distinct from {len(rows)} rows. "
                         f"Missing: {[utc(t) for t in gap]}")
    reconcile(ordered, market, slots)
    return ordered


def collect(out, start, hours, markets, retries=1):
    jobs = list(pages(start, hours, markets))
    if retries not in (0,1):
        raise ValueError("Allow at most one retry")
    if start + (hours-1)*HOUR > datetime.now(timezone.utc):
        raise ValueError("Future UTC hours are unavailable")
    out.mkdir(exist_ok=False)
    manifest = {"start":utc(start), "hours":hours, "markets":list(markets), "files":{}}
    next_height = {}
    for i, (ticker, name, url, slots) in enumerate(jobs):
        if i:
            time.sleep(0.55)
        data = read_url(url, retries)
        with (out / name).open("xb") as f:
            f.write(data)
        ordered = validate(data, ticker, slots)
        if ticker in next_height and int(ordered[-1]["effectiveAtHeight"]) >= next_height[ticker]:
            raise ValueError("Non-increasing height at page boundary")
        next_height[ticker] = int(ordered[0]["effectiveAtHeight"])
        manifest["files"][name] = {"url":url,"sha256":hashlib.sha256(data).hexdigest()}
        print(name, len(slots), utc(slots[0]), utc(slots[-1]))
    # Publish the completion marker only after all pages pass validation.
    with (out/"manifest.json").open("x", encoding="utf8") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="Inclusive ISO timestamp with UTC offset")
    parser.add_argument("--hours", type=int, default=168)
    parser.add_argument("--market", choices=MARKETS, action="append", help="repeatable, default all three")
    parser.add_argument("--out", type=Path, required=True, help="new directory only")
    parser.add_argument("--retries", type=int, choices=[0,1], default=1)
    args = parser.parse_args()
    try:
        collect(args.out, parse_start(args.start), args.hours, args.market or MARKETS, args.retries)
    except (OSError, KeyError, OverflowError, ValueError, TypeError, DecimalException) as e:
        print(f"Collection stopped: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
