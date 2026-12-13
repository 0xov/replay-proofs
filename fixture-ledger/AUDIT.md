# How can a worse forecast look better?

Drop the largest error from this fictional four-match sheet and mean Brier loss falls from **0.145000 to 0.073333**. The three remaining probabilities are identical. A reviewer who saved the original digest can detect the omission, even if the publisher recalculates the checksum printed on the sheet.

This free offline exercise compares three ways to check one file. The publisher controls the editable sheet and its checksum. An independent reader is assumed to have saved the original SHA-256 digest off-chain. The third comparison uses the [saved Solana Devnet Memo](DEVNET.md) and verifies its Ed25519 signature. All three compare the full forecast manifest, including metadata and row order.

## Try six cases

| Case | Included | Unchanged forecasts | Displayed loss | Sheet checksum | Retained digest | Signed Memo |
| --- | ---: | ---: | ---: | --- | --- | --- |
| Original (`clean`) | 4/4 | 4/4 | 0.145000 | Match | Match | Match |
| Rehash after changing M3 from 60% to 10% (`changed`) | 4/4 | 3/4 | 0.057500 | Match | Mismatch | Mismatch |
| Rehash after removing M3 (`omitted`) | 3/4 | 3/4 | 0.073333 | Match | Mismatch | Mismatch |
| Change M3’s result from 1–1 to 2–1 (`result`) | 4/4 | 4/4 | 0.095000 | Match | Match | Match |
| Simulate two competing commitments (`dual`) | 4/4 | 4/4 | 0.145000 | Match | Match | Match |
| Simulate gaps in the publication record (`incomplete`) | 4/4 | 4/4 | 0.145000 | Match | Match | Match |

The denominator is the original four-row [manifest](manifest.json). Each row contributes (home-win probability − outcome)², where a home win scores 1 and any other result scores 0. The baseline uses the latest [recorded results](events.json), including the M4 correction to 2–1. M3’s draw contributes 0.60² = 0.36 out of 0.58 total loss. Removing it leaves 0.22 divided by three. The table shows what an editor could display. These illustrative scores carry no certification. The separate [score replay](README.md#score-replay) withholds a score when its checks fail.

## What each comparison establishes

- **Sheet.** A stale checksum can catch an accidental edit. The publisher can also replace it with a fresh one, as in the two rehashed examples.
- **Retained digest.** For these edits a previously saved digest detects exactly the same mismatches as the signed Memo. The bundled [pin](pins.json) stands in for an independently retained copy. Shipping it beside the sheet cannot establish independent custody.
- **Signed Memo.** A reader can verify that the pinned publisher signed the message and compare its digest with the submitted file. This offers a public transaction reference that another reader can look up. Changing the sheet preserves the original signature. The offline comparison establishes no current finality, timing, publisher identity beyond the signing address, or availability of the forecasts before a match.
- **Results.** The forecast digest excludes outcomes. A separate chain of retained result revisions detects the altered M3 result. A party who controls both the events and their checkpoints can rewrite both. A reviewer still needs a trustworthy results source.
- **History.** One matching v1 Memo cannot rule out a second commitment. The last two cases add a separate [simulated v2 batch](BATCH.md) with an invented publisher, round, slot window and digests. Two conflicting digests yield `REJECTED`. Partial evidence yields `INCONCLUSIVE`. Neither case describes an observed Devnet conflict or a search of public history. A complete four-row sheet also cannot prove that the original schedule contained every relevant match.

## Reproduce offline

Use Node.js 22.13+ from this directory. No packages, credentials, wallets or network calls are needed.

```sh
node --test test_audit.js
node <<'JS'
const audit = require('./audit.js');
const source = {
  manifest: require('./manifest.json'), events: require('./events.json'),
  pins: require('./pins.json'), devnet: require('./devnet.json')
};
(async () => {
  for (const name of audit.cases) {
    const r = await audit.run(name, source);
    console.log(name, r.before.brier, r.after.brier.toFixed(6),
      r.coverage, r.matched, r.total, r.sheet.match, r.retained.match,
      r.memo.match, r.revisionMatch, r.batch?.reason ?? '—');
  }
})();
JS
```

In a browser, load `signed.js`, `batch.js` and `audit.js` in that order. Call `await FixtureAudit.run(name, source)` with the same JSON objects. This is a fixed demonstration using trusted baseline files. It makes no attempt to import arbitrary spreadsheets.

- `coverage` counts present forecasts. `matched` counts identical forecast rows. Both use `total` as the denominator. Per-row probabilities are integer thousandths. An omitted row has null `after` and `scoreAfter`.
- `revisionMatch` checks the event chain starting from the retained original forecast. This isolates edits to outcomes from edits to probabilities. `resultsCovered` is always false for the forecast commitment. `history` is always `UNPROVEN`.
- `memo.match` is null if the verifier cannot authenticate the pinned message. `memo.code` distinguishes verification failures from a valid signature covering a different digest. Lack of SHA-256 support prevents the comparison.
- `await FixtureAudit.compare(manifest, sheetDigest, retainedMemo, devnet)` tests a supplied checksum independently. Use a 64-character lowercase SHA-256 hex string for `sheetDigest` and the full `forecast:v1:sha256:`-prefixed string for `retainedMemo`. The tests include a stale sheet checksum, compromised retained copy, forged result history and a hidden competing receipt.
