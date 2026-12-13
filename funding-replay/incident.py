"""Audit effective timestamps in saved dYdX pages. Network only with --refresh."""
from datetime import datetime, timezone
from decimal import Decimal
import argparse
import json
import re
import time
from hashlib import sha256
from pathlib import Path
from benchmark import HOUR, MARKETS, THRESHOLD_BP, utc
from collect_window import API, read_url, unique

ROOT = Path(__file__).resolve().parent
END = {"outage": "2025-10-11T07", "prior": "2025-10-04T07",
       "next": "2025-10-18T07", "lag": "2026-04-18T00"}
PIN = "e1efbf72f158b5d962c2c027d5b8f87e51288e6eae52c57b152b3878af76d957"
WIDTH = 12


def url(name, market, n):
    return API + market + "?effectiveBeforeOrAt=" + END[name] + "%3A59%3A59.999Z&limit=" + str(n)


def panel(rows, market, end):
    """Retain individual events. Only compare consecutive, unique, near-boundary hours."""
    start = end - (WIDTH-1)*HOUR
    hours = [dict(hour=utc(start+i*HOUR), records=[]) for i in range(WIDTH)]
    seen = {}
    for row in rows:
        stamp = row["effectiveAt"]
        if (row["ticker"] != market or not re.fullmatch(r"[0-9T:-]{19}\.[0-9]{3}Z", stamp)
                or not re.fullmatch(r"-?[0-9]{1,4}(\.[0-9]{1,16})?", row["rate"])
                or not re.fullmatch(r"[1-9]\d{0,15}", row["effectiveAtHeight"])):
            raise ValueError("Bad ticker, timestamp, rate or height")
        at = datetime.fromisoformat(stamp[:-1]+"+00:00")
        height = int(row["effectiveAtHeight"])
        if height in seen:
            if seen[height] != row:
                raise ValueError("Two versions of a block")
            continue
        seen[height] = row
        if at >= end + HOUR:
            raise ValueError("Future row")
        if at >= start:
            hours[(at-start)//HOUR]["records"].append(
                dict(at=stamp, height=height, bp=format(Decimal(row["rate"])*10000, "f")))
    if not any(x["effectiveAt"] < utc(start)[:19]+"." for x in rows):
        raise ValueError("No earlier sentinel. A short page may obscure other events")
    prev = None
    prior_status = None
    pairs = []
    for hour in hours:
        items = hour["records"]
        items.sort(key=lambda x: x["height"])
        state = "empty" if not items else "multiple" if len(items)>1 else (
            "offset" if items[0]["at"][14:16] != "00" else "single")
        hour["state"] = state
        for row in items:
            if prev:
                if prev["height"] >= row["height"] or prev["at"] >= row["at"]:
                    raise ValueError("Inconsistent event order")
                diff = Decimal(row["bp"])-Decimal(prev["bp"])
                allow = prior_status == state == "single"
                pairs.append(dict(start=prev["at"], end=row["at"], change=format(diff, "f"),
                                  triggered=abs(diff) >= THRESHOLD_BP, allowed=allow))
            prev = row
            prior_status = state
        if not items:
            prior_status = state
    return dict(hours=hours, pairs=pairs, count=sum(len(h["records"]) for h in hours),
                empty=sum(h["state"]=="empty" for h in hours),
                multiple=sum(h["state"]=="multiple" for h in hours),
                allowed=sum(p["allowed"] for p in pairs),
                flags=sum(p["triggered"] for p in pairs),
                held=sum(p["triggered"] and not p["allowed"] for p in pairs))


def build(live=False):
    report = {}
    for name, tag in END.items():
        end = datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
        report[name] = {}
        for market in MARKETS:
            pages = []
            for n in (24, 12):
                if live:
                    time.sleep(.60)
                    raw = read_url(url(name, market, n), 0)
                else:
                    raw = (ROOT/"incident"/f"{name}-{market}-{n}.json").read_bytes()
                page = json.loads(raw, object_pairs_hook=unique)["historicalFunding"]
                if len(page)!=n or len(set(r["effectiveAtHeight"] for r in page))!=n:
                    raise ValueError("Page incomplete or repeated heights")
                pages.append((page, sha256(raw).hexdigest()))
            rows = pages[0][0]
            if rows[:12] != pages[1][0]:
                raise ValueError("Page overlap differs")
            result = panel(rows, market, end)
            result["pages"] = [dict(url=url(name, market, n), sha256=p[1]) for n,p in zip((24,12),pages)]
            report[name][market] = result
    return report


def check(live=False):
    raw = (ROOT/"incident.json").read_bytes()
    if sha256(raw).hexdigest()!=PIN or json.loads(raw) != build():
        raise ValueError("Incident report or inputs changed")
    saved = json.loads(raw)
    if live:
        other = build(True)
        for name, ms in saved.items():
            for m, d in ms.items():
                if any(other[name][m][k]!=v for k,v in d.items() if k!="pages"):
                    raise ValueError("New data differs in the audit window")
        print("Fresh queries agree on all displayed events")
    for name, ms in saved.items():
        print(name, "  ".join(f"{k}={sum(d[k] for d in ms.values())}"
                              for k in ("count","empty","multiple","allowed","flags","held")))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Compare with 24 public Indexer GETs")
    check(parser.parse_args().refresh)
