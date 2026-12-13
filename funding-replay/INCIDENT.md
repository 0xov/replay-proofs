# When 12 funding events cover only nine clock hours

[Replay the October incident](https://0xov.github.io/replay-proofs/funding-replay/#incident) · [Mainnet outage notice](https://status.dydx.trade/incidents/6m2zkvzg0984) · [Independent timeline on the dYdX forum](https://dydx.forum/t/gauntlet-dydx-megavault-10-10-post-mortem/4693)

On the night of October 10–11, 2025 each of BTC-USD, ETH-USD and SOL-USD returned twelve historical funding events from 20:00 to 08:00 UTC (end excluded). Three hours had no effective timestamp. Different heights landed in the same clock hour at 23:00 and 02:00. These are distinct events. An empty clock hour does not establish lost data or a missed payment.

A check that counts twelve records passes. A check that requires an entire clean series with one record per hour rejects all three markets. A consumer that checks each pair can still use the intervals ending at 21:00, 06:00 and 07:00. The intervening events stay in the history. The program never assigns a different settlement hour to a row.

| Period, UTC | Rows | Empty market-hours | Multi-event market-hours | Eligible pairs / 33 | Crossings on successive rows | Held |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Oct 3–4, 2025 | 36 | 0 | 0 | 33 | 8 | 0 |
| Oct 10–11, 2025 | 36 | 9 | 6 | 9 | 14 | 8 |
| Oct 17–18, 2025 | 36 | 0 | 0 | 33 | 8 | 0 |
| Apr 17–18, 2026 | 36 | 0 | 0 | 33 | 17 | 0 |

## What qualifies as an hour

This example operator wants consecutive UTC buckets containing exactly one event apiece, each within the first 60 seconds of its hour. This is a conservative reporting rule chosen for this example. The 0.10 bp absolute change threshold is illustrative. It has no official status. Of 14 crossings in the incident window, eight fail this time test. They remain real changes in successive records. We cannot tell whether any outside service sent an alert.

The SOL-USD events at 23:31:55.902 and 23:34:00.011 are 124.109 seconds apart. Their rates differ by 2.23750 bp. The second event has its own block height. Overwriting one row with the other or describing this as an hourly move would lose information.

### How much does the timing rule matter?

With only the one-per-adjacent-hour test, 15 pairs qualify and five crossings are held. The records at 04:28:04.630 and 05:00:00.108 fit in different clock hours but are only 1,915.478 seconds apart. That pair crosses the threshold in all three markets. Adding the first-minute test holds those three additional alerts. A separate check based on elapsed time of 3,600 ± 60 seconds also holds eight crossings in this sample. Other samples can differ.

The two Friday windows one week either side use the same UTC hours. A fourth window from 13:00 on April 17 to 01:00 on April 18 includes an [Indexer lag notice](https://status.dydx.trade/incidents/fllx2yhlmmxm). Its historical timestamps look regular. Retrieval after the fact cannot measure what an operator could read at the time. This retrospective case selection cannot estimate incidence, causality, avoided losses or demand.

## Reproduce

From this directory run `python3 -B incident.py`. Use `python3 -B incident.py --refresh` to repeat the read-only public queries and compare events. Full [Indexer](https://docs.dydx.exchange/api_integration-clients/indexer_client) response bytes are in `incident/`. Each market and period uses two different page lengths ending at the same boundary. The twelve-event page must exactly match the leading twelve events of the 24-event page. Both reads use the same provider. An earlier observation must bracket the left edge. The pinned report in `incident.json` includes every URL and response SHA-256. Edited or conflicting source files fail the offline check.

To test the receiver separately, see [the SQLite replay](RESTART.md). The simulated crash and the [order book sample](DEPTH.md) took place separately from this historical window.
