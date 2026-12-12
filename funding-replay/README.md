# dYdX funding history replay

A missing hourly observation can turn a two-hour move into an apparent one-hour jump. This offline check shows how to keep the distinction visible and recover the original comparisons when a late record arrives.

## Run

Open `index.html` locally and choose any observation to simulate its delay. Select **Backfill record** to recover the comparison. The page embeds the same snapshot as the Python replay.

Use Python 3.9 or newer. All inputs are local. The script validates the source digest and exits with an error if any check fails.

```sh
python3 replay.py
python3 replay.py | diff -u expected.txt -
```

## What the snapshot shows

The [public dYdX Indexer](https://indexer.dydx.trade/docs/) returned [24 BTC-USD funding records](https://indexer.dydx.trade/v4/historicalFunding/BTC-USD?limit=24) for 11 December 2026 at 11:00 through 12 December at 10:00 UTC. This rolling URL will return a different window later. The unmodified response in `funding.json` has SHA-256 `c2ebf06f0fb3a9127154ed39351ec72fbaa4886e8e5c0766457dbcaec77b53d8`.

We group by effective UTC hour, require increasing block heights across adjacent pairs and express rate differences in basis points. An illustrative absolute threshold of 0.10 bp marks three of the 23 adjacent changes.

| Case on 12 December, UTC | Result |
| --- | --- |
| 00:00 to 01:00 | The observed one-hour change of +0.46125 bp clears the threshold. |
| 05:00 withheld in the replay | The 04:00 to 06:00 difference of −0.16625 bp spans two hours. Both affected hourly comparisons remain unavailable. |
| 05:00 backfilled out of order | The two hourly changes are −0.07000 and −0.09625 bp. Neither clears the threshold. |

All 24 single-record omissions were detected in separate experiments. All 24 late arrivals restored exactly the original set of comparisons. A repeated record is harmless. A conflicting record in the same hour halts the replay.

## Scope

The source contains no missing hourly slots. We deliberately created each gap in memory. This demonstrates data-quality behavior on one market over a fixed window. It establishes neither a dYdX incident nor independently verified chain state. No production deployment, outside user validation or measured alert reduction is claimed. The threshold exists only to demonstrate the difference between two intervals.
