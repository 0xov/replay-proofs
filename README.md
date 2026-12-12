# Replay Proofs

[Open the examples](https://0xov.github.io/replay-proofs/) or [download the ZIP](https://github.com/0xov/replay-proofs/archive/refs/heads/main.zip) and open `index.html` locally.

## [Funding Replay](funding-replay/)

At 06:00 UTC on 12 December, the BTC-USD funding rate was 0.16625 basis points lower than at 04:00. An alert set for a 0.10 bp move in one hour would have fired if it had compared those two readings. [Put the 05:00 rate back](https://0xov.github.io/replay-proofs/funding-replay/) and neither hourly change reaches the threshold.

The original dYdX data was complete. The [gap tests](funding-replay/HOLDOUT.md) deliberately omit one, two or four hours at a time. The [SDK check](funding-replay/SDK.md) takes a second pass over the same week using overlapping pages.

In the [recovery log](https://0xov.github.io/replay-proofs/funding-replay/#restart), compare runs 4 and 5. A worker stops after the receiver saves an alert. When the worker retries, one receiver logs a duplicate and the other recognizes the alert ID.

[![Two receivers after a retry](funding-replay/preview.png)](https://0xov.github.io/replay-proofs/funding-replay/#restart)

## [Fixture Ledger](fixture-ledger/)

A forecaster gives Silver Elm a 70% chance of winning. Correcting the final score from 1–2 to 2–1 changes the [average Brier loss](https://0xov.github.io/replay-proofs/fixture-ledger/) from 0.245 to 0.145. All four forecasts stay the same.

The teams and results are fictional. A [Solana Devnet Memo](fixture-ledger/DEVNET.md) records the hash of the forecast file. You can [check its signature](https://0xov.github.io/replay-proofs/fixture-ledger/#signed) without a wallet. A separate [simulation](https://0xov.github.io/replay-proofs/fixture-ledger/#batch) shows what happens if a publisher commits to two different files for the same round.

[![Comparing the signed and calculated hashes](fixture-ledger/preview.png)](https://0xov.github.io/replay-proofs/fixture-ledger/#signed)

## Reproduce the results

Run `python3 -B reproduce.py` in the repository root with Python 3.9+ and Node.js 22.13+. It checks the reports, runs the tests and rebuilds both tool pages in temporary directories without network access.

### Individual checks

From the extracted repository root, run the following with Python 3.9 or later. All checks use the standard library and local files.

```sh
python3 -B funding-replay/benchmark.py
python3 -B funding-replay/holdout.py
python3 -B funding-replay/restart_demo.py
python3 -B -m unittest discover -s funding-replay -q
python3 -B fixture-ledger/verify.py
python3 -B -m unittest discover -s fixture-ledger -q
```

To check the signatures, saved transaction and browser helpers offline, run the following with Node.js 22.13 or later.

```sh
node --test funding-replay/test_inspect.js fixture-ledger/test_signed.js fixture-ledger/test_devnet_signed.js fixture-ledger/test_chain.js fixture-ledger/test_batch.js
node fixture-ledger/signed.js fixture-ledger/devnet.json fixture-ledger/manifest.json
```

**Check live status** in the signature demo is optional. It uses Solana’s public Devnet RPC to confirm the original transaction and estimated block time. All other browser checks run locally.

Each folder also includes a `recheck.py` command. It compares an exported browser record with a fresh calculation using the local reference files. A match establishes reproducibility given those files. Neither demo independently authenticates its source.
