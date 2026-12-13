# Watch one UTC hour boundary

A worker reads the funding history a few seconds after the hour. SOL-USD has a new row. BTC-USD still shows the previous hour. What did the Indexer report for each market, and when did this client first have two adjacent rates to compare?

Use this pilot to collect evidence during a planned maintenance window or a quiet control period. The [dYdX Indexer guide](https://docs.dydx.exchange/api_integration-clients/indexer_client) describes the block parsed by the Indexer and the market funding history. The [REST reference](https://indexer.dydx.trade/docs/) documents both routes.

## Run once

From this folder with Python 3.9 or later, start at about 11:40 UTC for a window around 12:00 UTC, or choose another hour. Start the command yourself at the desired time. It begins immediately and exits after the planned rounds.

```sh
python3 -B watch.py --minutes 40 --interval 30 --out "$HOME/dydx-maintenance-utc"
python3 -B watch.py --check "$HOME/dydx-maintenance-utc"
```

For a quick connection test, choose another new directory and use `--minutes 1 --interval 30`. This requests two rounds, at the start and about 30 seconds later. An ordinary test away from the hour cannot measure a transition.

Each round requests `/v4/height`, then `/v4/historicalFunding/{ticker}?limit=3` for BTC-USD, ETH-USD and SOL-USD in that order. The 40-minute option requests 80 rounds at offsets 0 through 2,370 seconds. At most 320 public GET requests go to `https://indexer.dydx.trade`. A missed round is skipped once its full interval has elapsed. The client has a five-second socket timeout, rejects redirects and responses over 100,000 bytes, and makes no immediate retries. Slow responses may change the actual timing.

Use 1–40 whole minutes and 30- or 60-second intervals. No key, account or wallet is needed. No background job is installed. The command uploads no logs and includes no telemetry. The public server can see the requests. Keep logs outside the checkout. Each run requires an unused directory, created with private permissions on POSIX.

## Inspect the evidence

`reads.jsonl` begins with the plan. Each subsequent line holds one round of local request and receipt times, selected public response fields or an error code. The log is flushed after each round. An interrupted run can leave a partial log. Only a finished run produces `report.json`. The offline checker rebuilds the report and compares its bytes. Its SHA-256 covers the parsed log as a compact, sorted JSON array. This detects differences between the two files. It cannot authenticate the responses.

Compare each endpoint's successful reads and failures first. The console shows the last block parsed by the Indexer alongside the client's receipt time. The full report also counts repeated and decreasing heights. A clock difference can reflect processing, network travel or clock skew. A repeated height alone cannot diagnose downtime.

For each successful market response, the **client receipt hour** determines the current and preceding UTC slots. Funding rows use the hour containing their `effectiveAt`. A zero rate counts. Each endpoint has its own timestamp, so a single round can span two hours. To inspect the boundary, look for these fields in the market's second hour.

| Field | Interpretation |
| --- | --- |
| `priorReadBeforeHour`, `straddled` | Whether an earlier successful response preceded the hour and how many requests started before it but finished afterward. |
| `currentAbsent`, `previousAbsent` | Valid responses lacking the named slot. Network, HTTP and malformed responses count separately under failures. |
| `firstSeenAt`, `effectiveAt` | First local receipt containing this hour and the timestamp reported on that funding row. |
| `firstSeenOffsetSeconds` | Seconds from the hour to that first receipt. A first read long after the hour can make this large. It does not measure publication latency. |
| `lastAbsentAt`, `laterDisappearances` | Last successful read missing the current slot, and how often it disappeared after first appearing. |
| `firstPairAt`, `pairs`, `changeBp` | First receipt with both adjacent slots, number of usable reads and the current minus preceding rate times 10,000. Repeated reads may refer to the same pair. |
| `conflict` | A slot changed across reads. Comparisons touching it are withheld for that market, including earlier pairs. |

A usable comparison requires both rates in the same response, each effective within the first minute of its UTC hour. A response with multiple rows in one hour fails validation. For a forensic view of retained multi-event hours see [the incident replay](INCIDENT.md). The last three events cannot establish that a slot is complete. The worker cannot bridge a missing hour. If every request to one endpoint fails, the remaining endpoints can still produce results. A successful offline check establishes consistency even for a run with no usable evidence.

## Challenge the assumptions offline

```sh
python3 -B -m unittest -v test_watch
```

One synthetic test starts before noon. At 12:00:11 UTC the client still lacks the current BTC-USD row. At 12:00:41 it sees the row carrying 12:00:00.250 and can compare adjacent rates. That gives two observed responses, with no evidence for the exact moment of availability in between. Other tests cover an HTTP 429, a height timeout, an omitted hour, a disappearing row, conflicting rates and an interrupted report. No maintenance event is implied by these examples.
