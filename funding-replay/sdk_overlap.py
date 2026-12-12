"""Optional online comparison. Six public GETs, no account or signing client."""
import argparse
import asyncio
from hashlib import sha256
import json

from benchmark import MARKETS, MANIFEST_SHA, SLOTS, load_rows, read_fixture
from replay import check, reconcile

HOST = "https://indexer.dydx.trade"
UNTIL = "2026-12-12T10:59:59.999Z"


def compare(market, recent, older, baseline):
    check(len(recent) == 100 and len(older) == 69, "Unexpected pagination lengths")
    check(recent[-1] == older[0], "Inclusive page boundary changed")
    observed = recent + older
    heights = [int(r["effectiveAtHeight"]) for r in observed]
    check(heights == sorted(heights, reverse=True), "Unexpected ordering")
    gaps, pairs = reconcile(observed, market, SLOTS)
    check(not gaps and len(pairs) == 167, "Incomplete coverage")
    unique = list(reversed(recent + older[1:]))
    check(unique == baseline, "Historical rows differ from pinned data")
    check(pairs == reconcile(baseline, market, SLOTS)[1], "Differences do not match")
    return dict(market=market, fetched=len(observed), distinct=len(unique),
                repeatedHeight=recent[-1]["effectiveAtHeight"], pairs=len(pairs),
                sha256=sha256(json.dumps(unique, sort_keys=True, separators=(",", ":")).encode()).hexdigest())


async def run(client):
    manifest = read_fixture("manifest.json", MANIFEST_SHA)
    fetch = client.get_perpetual_market_historical_funding
    reports = []
    for market in MARKETS:
        recent = (await fetch(market=market, effective_before_or_at=UNTIL, limit=100))["historicalFunding"]
        check(len(recent) == 100, "First page incomplete")
        older = (await fetch(market=market, effective_before_or_at_height=int(recent[-1]["effectiveAtHeight"]),
                             limit=69))["historicalFunding"]
        reports.append(compare(market, recent, older, load_rows(market, manifest)))
    return dict(endpoint=HOST, cutoff=UNTIL, markets=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true", required=True,
                        help="Query dYdX's public Indexer using the optional dydx-v4-client package")
    parser.parse_args()
    from dydx_v4_client.indexer.rest.modules.markets import MarketsClient
    print(json.dumps(asyncio.run(run(MarketsClient(HOST))), indent=2))
