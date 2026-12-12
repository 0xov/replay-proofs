# Repeating a dYdX page boundary

The dYdX [Python market client](https://github.com/dydxprotocol/v4-clients/blob/9df214d35ca5ceab35c00da842695ea12c8fc160/v4-client-py-v2/dydx_v4_client/indexer/rest/modules/markets.py#L93-L120) retrieves a page of funding history. Its end height is [inclusive](https://github.com/dydxprotocol/v4-chain/blob/25d984f5be51656cd3b6f9528f21095138fdb7d3/indexer/packages/postgres/src/stores/funding-index-updates-table.ts#L94-L108). A consumer can deliberately overlap requests, check that both responses agree on that boundary, then recognize a repeated observation without skipping the following hour.

## What we observed

On 12 December 2026 we ran [sdk_overlap.py](sdk_overlap.py) using the public `MarketsClient` from `dydx-v4-client` 1.1.5 with HTTPX 0.27.2. For each market, we requested 100 rows through 10:59:59.999 UTC, then 69 rows through the last returned height. The pinned [comparison data](fixtures/manifest.json) uses time cutoffs and disjoint pages of 100 and 68 rows.

| Market | Returned | Shared boundary height | Distinct hours | Adjacent changes matched |
| --- | ---: | ---: | ---: | ---: |
| BTC-USD | 169 | 117065855 | 168 | 167 |
| ETH-USD | 169 | 117065855 | 168 | 167 |
| SOL-USD | 169 | 117065855 | 168 | 167 |

All 504 distinct rows, including their prices, timestamps and heights, matched the saved history. See [the recorded hashes](sdk-proof.json). This verifies two ways of reading the same Indexer. The overlap is expected. These six calls cannot measure outage frequency, independent demand or the time at which each row first appeared.

## Check it

Offline, run `python3 -B -m unittest test_sdk_overlap` from this directory. Tests reconstruct the page boundaries from the pinned files, compare report digests, and exercise changes to ordering, length, price and the repeated row.

For a fresh comparison, use a Python environment with [dydx-v4-client 1.1.5](https://pypi.org/project/dydx-v4-client/1.1.5/) and its HTTP dependencies installed. This optional command makes six public GET requests to indexer.dydx.trade. It does not load wallet configuration or submit orders.

```sh
python3 -B sdk_overlap.py --online > latest.json && diff -u sdk-proof.json latest.json
```

An error or difference warrants checking response shapes, retention, revisions and service availability. Repeated delivery of an alert is a separate problem demonstrated in the [restart experiment](RESTART.md).
