# Fixture Ledger

[Remove the worst pick](https://0xov.github.io/replay-proofs/fixture-ledger/#audit) from four fictional predictions. The average Brier loss falls from 0.1450 to 0.0733. A new checksum on the edited sheet passes. A reader’s earlier copy and the signed Solana Devnet Memo both expose the change.

[Try six cases](AUDIT.md), including a score change that neither forecast hash can detect. The [public address search](WINDOW.md) returned two references in 201 slots. One matches the original signed Memo. This retrospective search cannot prove a unique forecast or a complete publication history.

[**Open Fixture Ledger**](https://0xov.github.io/replay-proofs/fixture-ledger/) · [Verify a signature](https://0xov.github.io/replay-proofs/fixture-ledger/#signed) · [Take a blind test](https://0xov.github.io/replay-proofs/fixture-ledger/#blind)

[Inspect the signed forecast](https://0xov.github.io/replay-proofs/fixture-ledger/#signed), then select **Check live status** to compare the saved transaction bytes with Solana’s public Devnet RPC. [Explorer](https://explorer.solana.com/tx/2zgz8yYRn24fQ2Ame14yA3SSQWv6JcV4pSWjnjU1aJ2ganQXxmoYBAgMJJRBdo7LvYVZz938ccuCh1qgvr74YNaL?cluster=devnet) shows the Memo transaction in slot 532239333. The predictions are fictional.

This optional lookup contacts `api.devnet.solana.com` with the public transaction ID, cluster and slot queries. The RPC operator can see your IP address. Edits and review answers stay in your tab. The page makes no automatic RPC calls. A network failure leaves current status unconfirmed.

[Compare two competing commitments](https://0xov.github.io/replay-proofs/fixture-ledger/#batch) in a [simulated publication history](BATCH.md). Partial coverage keeps the outcome open. Readers can also [try a blind review](https://0xov.github.io/replay-proofs/fixture-ledger/#blind), export an answer and [recheck it offline](PILOT.md). A valid export cannot establish how many people participated.

### Four ways to review a forecast

- **Audit** compares what an editor can change under each form of record keeping.

- **Score replay** checks what happens when the source corrects a result. It uses synthetic receipt data in 16 scenarios.
- **Signature** checks the original Ed25519 signature on the saved Devnet message in your browser. Edit a probability and the digest stops matching. Change a signed byte and signature verification fails. [Reproduce the Devnet check](DEVNET.md) or [inspect a separate never-broadcast example](SIGNED.md).
- **Blind review** randomizes a fictional schedule and a forecast sheet. Identify a missing match or mark the set complete. The first answer is locked before the explanation appears. You can export your own result. There is no collection service or participant counter.

### Score replay

Can a reviewer detect a missing forecast and reproduce a score after an official result changes? This offline prototype uses four invented fixtures and one synthetic correction. The responses in the score replay are **unsigned simulations**. This replay makes no network requests.

**[Download the demo](https://github.com/0xov/replay-proofs/archive/refs/heads/main.zip)** and open `fixture-ledger/index.html` after extracting the ZIP. The HTML file contains the full example.

1. Switch between **Original** and **Corrected**. M4's home-win forecast stays at 70% while its recorded score changes from 1–2 to 2–1.
2. Under **Test the evidence**, choose **Omit a scheduled match**. The score disappears because the forecast set is incomplete.
3. Choose **Remove the block time**. The verdict becomes inconclusive. Expand the verification record to inspect the simulated inputs or download it for a Python recheck.

![Verifying the local Solana signature and matching its forecast digest](preview.png)

## Run locally

Use Python 3.9+ with the standard library. Rebuild the web demo with `python3 -B build_view.py`. The commands read the bundled JSON and modify only in-memory copies.

```sh
python3 -B verify.py
python3 -B -m unittest -v
python3 -B verify.py --help
```

| Example argument | Expected outcome | What changed |
| --- | --- | --- |
| `--case PASS` | PASS · exit 0 | All four forecasts and both score snapshots agree with the supplied records. |
| `--case MISSING_FIXTURE` | REJECTED · exit 1 | The separate schedule includes one additional match. |
| `--case CONFLICT` | REJECTED · exit 1 | A second eligible receipt contains a competing digest for this batch. |
| `--case LATE` | REJECTED · exit 1 | The reported time equals the exclusive cutoff. |
| `--case MISSING_TIME` | INCONCLUSIVE · exit 2 | The estimated block time is unavailable. |
| `--case NOT_FINALIZED` | INCONCLUSIVE · exit 2 | The status reports only confirmation. |

Only PASS releases scores. The 100 Python tests include 50 verifier tests, 20 export checks and 30 checks of the read-only Devnet utility using mocked responses. They exercise all 16 command-line scenarios, including withheld scores and a counterexample in which replacing every local checkpoint defeats verification.

## Recheck a downloaded record

Open `index.html` in a modern browser. Select any example, click **Download record**, and pass the saved JSON path to Python. For a conflict example the command is

```sh
python3 -B recheck.py ~/Downloads/fixture-ledger-conflict.json
```

Expected output is `MATCH: CONFLICT | simulated verdict: REJECTED | CONFLICT`. Use `-` as the path to read standard input.

A match (exit 0) means the browser record reproduces the named synthetic case, including a rejected or inconclusive outcome. A mismatch (exit 1) means the input, report or reference data failed verification. Python reconstructs each case from the five local files, checks their reference digest, then compares every input and report field including skipped stages, withheld scores, revision hashes and both result snapshots. Key order and spacing are immaterial. The 16 examples are public, so anyone can regenerate them. A match establishes neither authorship nor publication time. Use an independently trusted copy of this verifier.

## Review the evidence

1. **Coverage.** `schedule.json` is a separate synthetic reference for expected fixtures, home/away order, kickoffs and publisher. `manifest.json` fixes the model ID, scoring rule, declared cutoff and probabilities in thousandths. The fixture IDs and team pairs must agree exactly.
2. **Timing.** `receipts.json` holds abbreviated parsed transaction and status responses for one batch. The verifier checks the requested signature label, matching slots, successful execution, finalized status, a writable publisher as the sole transaction signer, a read-only program account and a single top-level Memo instruction. It compares the program ID and exact memo bytes. Each estimated block time must precede both the declared cutoff and the earliest kickoff. The example uses 11:45, 12:00 and 12:15 UTC respectively on 2 April 2030. Distinct qualifying commitments conflict even if one matches.
3. **History.** `events.json` records scores in [home, away] order. An amendment must refer to the latest event for that match and supply a reason. `pins.json` contains the original commitment and expected revision hashes. The first revision hashes the array [memo, event]. Later revisions hash [previous hex digest, event]. SHA-256 inputs use Python JSON sorted by key, ASCII escapes and compact separators. The candidate memo is `forecast:v1:sha256:` followed by the 64 lowercase hex characters of the manifest digest.
4. **Scoring.** Mean Brier loss averages (home-win probability − outcome)² across all four matches, with 1 for a home win and 0 otherwise. Event 5 corrects M4 from [1, 2] to [2, 1]. Its individual loss falls from 0.49 to 0.09. The original **0.245000** and revised **0.145000** both remain visible. The difference reflects a result correction, with no change to the forecast.

## Trust boundary

The example checks consistency. It performs no cryptographic signature verification or independent time attestation. All account and signature labels are fictional. The status response is assumed to have been queried for the accompanying signature. Its slot alone cannot establish that link. A transaction signer flag describes the simulated transaction and cannot prove an instruction-level signature.

A live verifier would need an independently sourced schedule, authoritative results, authenticated publisher and receipt data, coverage of competing commitments for the same batch and separately retained revision checkpoints. Solana block time is an estimate. A digest does not prove the underlying forecast was publicly available. Anyone controlling all local inputs can rewrite them together.

Reference material from Solana includes [Memo](https://www.solana-program.com/docs/memo) · [transaction structure](https://solana.com/docs/core/transactions/transaction-structure) · [parsed JSON](https://solana.com/docs/rpc/json-structures) · [getTransaction](https://solana.com/docs/rpc/http/gettransaction) · [getSignatureStatuses](https://solana.com/docs/rpc/http/getsignaturestatuses) · [estimated block time](https://solana.com/docs/rpc/http/getblocktime).
