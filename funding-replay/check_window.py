"""Inspect a saved, single-market Indexer historicalFunding response offline."""
import argparse
from datetime import datetime, timezone
from decimal import DecimalException
import json
from pathlib import Path
import sys

from replay import HOUR, reconcile


def parse_start(value):
    start = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if start.tzinfo is None:
        raise ValueError("--start requires Z or an explicit UTC offset")
    start = start.astimezone(timezone.utc)
    if start.minute or start.second or start.microsecond:
        raise ValueError("--start must be aligned to a UTC hour")
    return start


def inspect_window(path, market, start, hours):
    if not 1 <= hours <= 8784:
        raise ValueError("--hours must be between 1 and 8784")
    content = json.loads(path.read_bytes())
    if not isinstance(content, dict) or not isinstance(content.get("historicalFunding"), list):
        raise ValueError("Expected an object with a historicalFunding array")
    rows = content["historicalFunding"]
    for i, row in enumerate(rows):
        fields = ("ticker", "effectiveAt", "effectiveAtHeight", "rate")
        if not isinstance(row, dict) or any(not isinstance(row.get(k), str) for k in fields):
            raise ValueError(f"Row {i} requires string fields {', '.join(fields)}")
        if not row["effectiveAtHeight"].isascii() or not row["effectiveAtHeight"].isdigit():
            raise ValueError(f"Invalid height in row {i}")
    slots = [start+i*HOUR for i in range(hours)]
    gaps, changes = reconcile(rows, market, slots)
    present = hours-len(gaps)
    return {
        "market": market,
        "start": slots[0].isoformat().replace("+00:00", "Z"),
        "hours": hours,
        "inputRows": len(rows),
        "observedHours": present,
        "duplicatesIgnored": len(rows)-present,
        "missingCount": len(gaps),
        "missingHours": [t.isoformat().replace("+00:00", "Z") for t in gaps],
        "validComparisons": len(changes),
        "withheldComparisons": hours-1-len(changes),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="JSON file containing historicalFunding")
    parser.add_argument("--market", required=True, help="exact ticker, for example BTC-USD")
    parser.add_argument("--start", required=True, help="inclusive ISO hour with time zone")
    parser.add_argument("--hours", required=True, type=int, help="number of expected hourly slots")
    args = parser.parse_args()
    try:
        result = inspect_window(args.file, args.market, parse_start(args.start), args.hours)
    except (ValueError, OSError, DecimalException, OverflowError) as exc:
        print(f"Invalid window: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 1 if result["missingCount"] else 0


if __name__ == "__main__":
    sys.exit(main())
