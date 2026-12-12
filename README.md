# Replay proofs

What happens to an alert or a published score when one record goes missing? These two offline demonstrations let you change an input and independently reproduce the result.

[Download both demos and their Python checks](https://github.com/0xov/replay-proofs/archive/refs/heads/main.zip). Extract the ZIP and open either folder’s `index.html` in a modern browser. Each page works by itself, without a server, wallet or account.

## [Funding Replay](funding-replay/)

One missing dYdX record can invent a jump or hide two opposing moves. Test three markets and four thresholds with seven days of public Indexer data. The original data is complete. Each omission is simulated.

[![Funding Replay showing a false alert at the 0.10 bp threshold](funding-replay/preview.png)](funding-replay/)

## [Fixture Ledger](fixture-ledger/)

The forecast stays fixed while a corrected match result changes the score. Try a missing forecast, conflicting publication records or a missing timestamp. Four fictional matches and unsigned Solana examples illustrate what a local check can establish.

[![Fixture Ledger showing original and corrected Brier losses for the same four forecasts](fixture-ledger/preview.png)](fixture-ledger/)

## Reproduce the results

From the extracted repository root, run the following with Python 3.9 or later. All checks use the standard library and local files.

```sh
python3 -B funding-replay/benchmark.py
python3 -B -m unittest discover -s funding-replay -q
python3 -B fixture-ledger/verify.py
python3 -B -m unittest discover -s fixture-ledger -q
```

Each folder also includes a `recheck.py` command. It compares an exported browser record with a fresh calculation using the local reference files. A match establishes reproducibility given those files. Neither demo independently authenticates its source.
