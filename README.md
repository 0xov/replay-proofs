# Replay proofs

Two independent, self-contained demonstrations of how a missing or revised record changes what readers can conclude. Each example runs offline with a browser or Python 3.9+. No account, credentials, remote services or package installation are needed.

| Example | Try it | Evidence |
|---|---|---|
| [dYdX funding replay](funding-replay/) | Withhold an hour, then backfill the record. | A fixed public sample of 24 BTC-USD funding observations. All delays are simulated. |
| [Fixture Ledger](fixture-ledger/) | Restore a corrected result or omit a fixture. | Four fictional matches with local SHA-256 checkpoints. No transaction has been submitted. |

## Run the interactive examples

Download this repository as a ZIP, extract it, and open either folder's `index.html` in a modern browser. The HTML files include their example inputs. Each folder also contains a Python reference implementation and the data it reads.

## Check both examples from the repository root

```sh
python3 -B funding-replay/replay.py
python3 -B fixture-ledger/verify.py
python3 -B -m unittest discover -s fixture-ledger -v
```

These examples independently recompute their outputs from fixed inputs. The checks do not establish the accuracy of the source, a real-world incident or a verified publication time.
