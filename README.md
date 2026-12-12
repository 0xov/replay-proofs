# Replay proofs

[**Open the interactive demos**](https://0xov.github.io/replay-proofs/) · [Funding stress test](https://0xov.github.io/replay-proofs/funding-replay/#stress) · [Check a signature](https://0xov.github.io/replay-proofs/fixture-ledger/#signed)

What happens to an alert or a published score when one record goes missing? These two browser demonstrations let you change an input and independently reproduce the result.

[Download both demos and their Python checks](https://github.com/0xov/replay-proofs/archive/refs/heads/main.zip). Extract the ZIP and open either folder’s `index.html` in a modern browser. Each page works by itself, without a server, wallet or account.

## Two checks in a minute

1. [Replay three crashes](https://0xov.github.io/replay-proofs/funding-replay/#restart). Choose **No receipt**, then **Retry**. Compare 15 delivery attempts with 14 saved alerts. Check the [public SDK comparison](funding-replay/SDK.md) to see why page boundaries overlap.
2. [Test a competing forecast](https://0xov.github.io/replay-proofs/fixture-ledger/#batch). Switch from **Two forecasts** to **Missing history**. A proven conflict fails. Partial history leaves the question open. These examples are simulated. The [Devnet receipt](fixture-ledger/DEVNET.md) authenticates one separate message.

To reproduce both projects offline, run `python3 -B reproduce.py` from the extracted repository with Python 3.9+ and Node.js 22.13+. The command checks the saved reports, runs the tests in temporary copies and rebuilds both demo pages byte for byte. It makes no live checks.

## [Funding Replay](funding-replay/)

One missing dYdX record can invent a jump or hide two opposing moves. Test three markets and four thresholds with the original week of public Indexer data, then compare a [second week](funding-replay/HOLDOUT.md) and longer delays across 3,000 trials. The original data is complete. Each omission is simulated.

[![Local replay after three deliberate exits and a retried funding alert](funding-replay/preview.png)](funding-replay/)

## [Fixture Ledger](fixture-ledger/)

The forecast stays fixed while a corrected match result changes the score. Try a missing forecast, conflicting publication records or a missing timestamp. Review four fictional matches, verify a [finalized Solana Devnet Memo](fixture-ledger/DEVNET.md) and try to spot a missing forecast in a [blind review](https://0xov.github.io/replay-proofs/fixture-ledger/#blind).

[![Verifying the Devnet signature and matching its forecast digest](fixture-ledger/preview.png)](fixture-ledger/)

## Reproduce the results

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
