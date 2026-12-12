# Fixture Ledger | Offline forecast replay

Can an independent reviewer reproduce a forecast score after a result correction? This example uses four fictional matches, invented probabilities and one deliberately transposed result. Open `index.html` in a modern browser with Web Crypto support to switch revisions and test an omission. The standalone viewer embeds the sample files. Use Python 3.9+ and its standard library for an independent replay of the files on disk.

```sh
python3 -B verify.py
python3 -B -m unittest -v
```

## What to inspect

1. `manifest.json` fixes the entire fixture list, model ID, declared cutoff, scoring rule and home-win probabilities in thousandths.
2. `events.json` records the four initial scores as [home, away]. Event 5 corrects event 4 and retains its reason. New corrections must point to the latest event for that fixture.
3. `pins.json` provides the expected manifest commitment and a digest for every result revision. The first digest hashes the memo and first event as an array. Each later digest hashes the previous hex digest and next event as an array. Hashing uses SHA-256 over Python JSON with sorted keys, ASCII escaping and no whitespace.
4. `verify.py` checks coverage and history, then reports mean Brier loss over all fixtures. Each loss is (home-win probability − observed home-win indicator)². A draw counts as zero for the indicator.

**Expected replay** — 4/4 fixtures. The initial mean is 0.245000. Correcting M4 from [1, 2] to [2, 1] changes its individual loss from 0.49 to 0.09 and the revised mean to 0.145000. Both snapshots remain visible. This change reflects the synthetic correction only.

Ten tests include late edits, omissions, duplicate records, an overwritten result, a suppressed correction and the trust boundary below.

## Proposed Solana memo

The example prints this 83-byte UTF-8 payload for the [Solana Memo program](https://www.solana-program.com/docs/memo).

```text
forecast:v1:sha256:ad72d5d4a79cec627f481c1dc4d7b15e319919cc50307bba02e4af511ab74980
```

No wallet, signing, network, Devnet or Mainnet action occurs. A local digest cannot establish the original publication time. Anyone who can replace the files and checkpoints together can rewrite the history, as the last test demonstrates. An independent verifier would need a designated publisher, one externally witnessed manifest commitment per schedule before cutoff, separately retained result checkpoints and an authoritative schedule and results source. The local checks cover only the committed fixtures. They cannot establish source accuracy, complete real-world coverage or model quality.
