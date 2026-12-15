# Replay Proofs

[Open the examples](https://0xov.github.io/replay-proofs/) or [download the ZIP](https://github.com/0xov/replay-proofs/archive/refs/heads/main.zip) and open `index.html` locally.

## [Funding Replay](funding-replay/)

[Open the October outage](https://0xov.github.io/replay-proofs/funding-replay/#incident) and select 23:00 UTC for SOL-USD. Two events just 124.109 seconds apart differ by 2.23750 basis points. Across three markets, 36 events cover only 27 of the 36 clock hours. A count check misses every empty hour.

The [historical comparison](funding-replay/INCIDENT.md) includes both neighboring weeks. Of 14 changes at or above 0.10 bp in the outage window, five fail a simple adjacency test and eight fail a stricter first-minute rule. These are comparisons of effective timestamps. No alerts from a real operator were observed.

[Watch a new boundary](funding-replay/WATCH.md) using read-only Indexer requests. In a separate [order book sample](https://0xov.github.io/replay-proofs/funding-replay/#depth), SOL bid depth fell 52.18% between two snapshots with the same spread. The [book study](funding-replay/DEPTH.md) explains the 10 bp band and the limits of a three-minute sample.

The [SQLite replay](https://0xov.github.io/replay-proofs/funding-replay/#restart) and [controlled gaps](funding-replay/HOLDOUT.md) use separate test data.

[![Hourly distribution of funding events](funding-replay/preview.png)](https://0xov.github.io/replay-proofs/funding-replay/#incident)

## [Fixture Ledger](fixture-ledger/)

[Restore the missing pick](https://0xov.github.io/replay-proofs/fixture-ledger/#audit) on a fictional match sheet. The fourth game takes the average Brier loss from 0.0733 back to 0.1450. A new checksum on the edited sheet passes. A reader’s earlier copy and the signed Solana Devnet Memo both expose the change.

[Try six cases](fixture-ledger/AUDIT.md), including a score change that neither forecast hash can detect. The [public address search](fixture-ledger/WINDOW.md) returned two references in 201 slots. One matches the original signed Memo. This retrospective search cannot prove a unique forecast or a complete publication history.

[Check the original signature](https://0xov.github.io/replay-proofs/fixture-ledger/#signed) without a wallet. [Inspect two competing records](https://0xov.github.io/replay-proofs/fixture-ledger/#batch) in a separate simulation.

[![Checking an omitted prediction against the original hash](fixture-ledger/preview.png)](https://0xov.github.io/replay-proofs/fixture-ledger/#audit)

## Reproduce the results

Run `python3 -B reproduce.py` in the repository root with Python 3.9+ and Node.js 22.13+. It checks the reports, runs the tests and rebuilds both tool pages in temporary directories without network access.

### Individual checks

From the extracted repository root, run the following with Python 3.9 or later. The Python checks below use the standard library and local files.

```sh
python3 -B funding-replay/incident.py
python3 -B funding-replay/depth.py --check
python3 -B funding-replay/benchmark.py
python3 -B funding-replay/holdout.py
python3 -B funding-replay/restart_demo.py
python3 -B -m unittest discover -s funding-replay -q
python3 -B fixture-ledger/verify.py
python3 -B -m unittest discover -s fixture-ledger -q
```

To check the signatures, saved transaction and browser helpers offline, run the following with Node.js 22.13 or later.

```sh
node fixture-ledger/signed.js fixture-ledger/devnet.json fixture-ledger/manifest.json
python3 -B fixture-ledger/window.py
node --test fixture-ledger/test_audit.js funding-replay/test_inspect.js fixture-ledger/test_signed.js fixture-ledger/test_devnet_signed.js fixture-ledger/test_chain.js fixture-ledger/test_batch.js
```

**Check live status** in the signature demo is optional. It uses Solana’s public Devnet RPC to confirm the original transaction and estimated block time. All other browser checks run locally.

Each folder also includes a `recheck.py` command. It compares an exported browser record with a fresh calculation using the local reference files. A match establishes reproducibility given those files. Neither demo independently authenticates its source.
