# Can a publisher pick a winning forecast after the fact?

**Offline v2 policy demonstration.** Every receipt, publisher label, slot and digest used here is invented. The existing v1 Devnet transaction commits to one digest. It contains no v2 batch key. This policy cannot establish that it was the only commitment.

## The test

A fictional publisher announces a forecast for one schedule and model run, then records digest A at slot 9120 and digest B at slot 9175. Either digest could match a file revealed after the outcome. A reviewer who looks up only the selected transaction would miss the competing forecast.

Before the first slot, an independent party fixes one publisher, one batch key and one closed interval for that particular schedule and model run. The example uses `SIMULATED_PUBLISHER`, `round-04` and slots 9100 through 9199 inclusive. After the window closes, the reviewer considers every authenticated receipt for that scope.

| Example | Evidence supplied | Verdict |
| --- | --- | --- |
| `clean` | One digest, complete coverage, matching reveal | PASS |
| `conflict` | Both A and B for the same scope | REJECTED |
| `incomplete` | A matches but coverage is incomplete | INCONCLUSIVE |
| `changed` | Complete window with only A, reveal B | REJECTED |
| `other` | A for this batch, B for a different batch | PASS |

Known conflicting digests fail even with incomplete coverage. Repeating A is still one distinct hash. A complete window with no matching-scope commitment fails. A foreign publisher, a different batch key or an outside slot cannot supply the required commitment. Malformed input rejects the entire batch.

## Reproduce

Run from this directory with Node.js. No packages, credentials or network are required.

```sh
node --test test_batch.js
node -e "const b=require('./batch.js'); for(const k of b.cases) console.log(k,b.evaluate(b.example(k)))"
```

A classic browser script exposes the same API as `globalThis.BatchPolicy`. The pure evaluator accepts plain JSON-shaped values. For example, after loading `batch.js`:

```js
const input = BatchPolicy.example('conflict');
const decision = BatchPolicy.evaluate(input);
// REJECTED, CONFLICT, two in scope, two distinct hashes
```

- `scope` supplies `publisher`, `batchKey`, `firstSlot`, and `lastSlot`. Labels are case-sensitive, 1–64 ASCII letters, digits, underscores or hyphens. Slots must be nonnegative safe integers.
- `receipts` is a list of projections with exactly `publisher`, `slot`, and `memo`. Each Memo is `forecast:v2:<batchKey>:sha256:<64 lowercase hex characters>`.
- `coverageComplete` is a Boolean supplied by the independent window reader.
- `revealedHash` is the externally computed SHA-256 digest of the revealed canonical manifest, in lowercase hex.
- The result reports `verdict`, `reason`, `inScope`, `ignored`, `distinctHashes`, and `simulated: true`. Counts describe supplied rows and distinct digests. They do not count independent publishers or readers.

## What remains unproven

This evaluator assumes someone else has checked the publisher signature, successful execution, finality, Memo program and slot of each receipt. It does not discover transactions or authenticate an input. The scope and window coverage must come from a source independent of the party choosing the reveal.

One regression test removes the second receipt while falsely claiming complete coverage. The reduced record passes. An actual pilot must withhold a completeness claim if relevant slots, pages or history cannot be checked. Fixing the batch key independently also matters. Letting a publisher choose among several batch keys after the event would recreate the original problem.
