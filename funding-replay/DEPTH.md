# What a three-minute book sample can tell us

SOL-USD showed exactly the same best bid (USD 58.03) and best ask (USD 58.06) twice, 150 seconds apart. The second time, bids within 10 basis points of the midpoint had fallen from USD 74,471.64 to USD 35,610.04. A check that saved only the spread would miss a 52.18% drop in displayed bid depth.

| SOL-USD round | Receipt, UTC on 12 Dec 2026 | Spread, bp | Bid depth, USD | Change from first bid depth |
| --- | --- | ---: | ---: | ---: |
| 1 | 11:39:34.786 | 5.1684 | 74,471.64 | 0.00% |
| 5 | 11:41:34.736 | 8.6140 | 79,164.40 | +6.30% |
| 6 | 11:42:04.774 | 5.1684 | 35,610.04 | −52.18% |
| 7 | 11:42:34.908 | 5.1657 | 84,041.16 | +12.85% |

Try removing round 6 from the comparison. Neither adjacent observation shows the dip. Nothing in those two rows says how long it lasted. All 21 original reads across BTC-USD, ETH-USD and SOL-USD passed the checks below. The example was selected after viewing all seven rounds.

For round 6, the midpoint is USD 58.045. The lower edge is USD 57.986955. Three bids qualify, giving USD 58.03 × 173.6 + USD 58.02 × 2.5 + USD 58.01 × 437.7 = USD 35,610.035. Including the next price at USD 57.98 would add another 3,724.3 SOL outside the boundary.

## Read a row

Start with [depth.json](depth.json), under `markets`. Prices and sizes are decimal strings in exchange order. [The dYdX Indexer client](https://docs.dydx.exchange/api_integration-clients/indexer_client) describes the two sides. The [public REST reference](https://indexer.dydx.trade/docs/) lists the route used here.

1. Average the best bid and best ask to get the midpoint. Divide the full spread by the midpoint and multiply by 10,000 for basis points.
2. Starting at the best price on each side, keep prices within 0.10% of that round's midpoint, including the edge. The next stored level on each side is the first price outside the band. Exclude that last level from the sum. It shows where counting stopped.
3. Add quantities for base units. For USD value, add price times quantity at each included level. Compare each side with its own first observation using `100 × (current USD / first USD − 1)`. A missing baseline leaves all changes on that side undefined. Repricing can move a level across the boundary without changing its size.
4. Round once at the end, half up. The report displays USD to cents, spread and percentage change to four decimal places, midpoint to ten decimals and base units to twelve. Changes use full precision.

The requests target 30-second spacing between round starts. `fetchedAt` is UTC on receipt. `serverDate` and `ageSeconds` come from HTTP Date and Age. The response does not identify when the matching engine last changed the book. A fresh HTTP response can still carry old prices. Each market has its own receipt time.

| State | Evidence |
| --- | --- |
| ok | Both sides have positive depth in the band, with a price beyond each edge. |
| gap | The spread leaves the entire band empty. The midpoint and spread remain visible. |
| incomplete | At least one side ends before a boundary can be confirmed. |
| missing | A request failed, a side is empty or the HTTP date is missing. |
| stale | HTTP Date lags receipt by more than 15 seconds, or Age exceeds 15 seconds. |
| invalid | Malformed data, duplicate or unordered prices, nonpositive values, a locked or crossed book, negative age or a clock more than three seconds ahead. |

The time rules are local quality checks. Only an `ok` row contributes a depth value. No interpolation fills gaps. A later snapshot cannot recover an earlier missing book. The hourly funding windows in this repository cover different dates. Joining these observations to them would misstate the evidence. This sample cannot establish typical liquidity, fills, a cause for a change or a relationship with funding.

## Reproduce offline

Run from this directory with Python 3.9 or later. The checker recalculates the metrics, every digest and the exact report bytes. The tests separately use rational arithmetic to sum the published levels.

```sh
python3 -B depth.py --check
python3 -B -m unittest -v test_depth
python3 -B depth.py --rebuild --out copied-depth.json
python3 -B depth.py --check --source copied-depth.json
```

The digest on each row covers the ticker under `market` and the fields in `depth.INPUT`. The outer digest covers the whole report except its own `sha256`. Both use SHA-256 over compact ASCII JSON with sorted keys and no trailing newline. The file itself ends in one newline. [depth.py](depth.py) pins the bundled report. The retained inputs support replay and change detection. They cannot authenticate the server or prove the endpoint supplied every level.

## Take a separate sample

```sh
python3 -B depth.py --capture --out another-depth.json
python3 -B depth.py --check --source another-depth.json
```

Only `--capture` opens the network. It makes 21 unauthenticated GET attempts to `https://indexer.dydx.trade/v4/orderbooks/perpetualMarket/{ticker}`, rejects redirects, caps each response at 1 MB and uses a seven-second socket timeout. It needs no account, wallet, keys or exchange client. Choose an unused local output path. A new sample will differ. The checker validates internal consistency for alternate files and reports the number of usable observations, even when it is zero.
