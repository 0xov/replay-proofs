# Verify a public Solana Devnet Memo

[Open the recorded transaction in Solana Explorer](https://explorer.solana.com/tx/2zgz8yYRn24fQ2Ame14yA3SSQWv6JcV4pSWjnjU1aJ2ganQXxmoYBAgMJJRBdo7LvYVZz938ccuCh1qgvr74YNaL?cluster=devnet)

The public Devnet RPC reported a successful finalized transaction in slot **532239333**, estimated block time **2026-12-12 10:53:39 UTC** (1797072819). The Memo commits to the bundled **fictional** forecast manifest. This test demonstrates publication of a digest. It establishes no historical sports performance, model accuracy, or public availability of the underlying forecasts before a real match.

## Two independent checks

**1. Recompute the signature and forecast digest offline** with Node.js 22.13+.

```sh
node signed.js devnet.json manifest.json
node --test test_signed.js test_devnet_signed.js
```

The four fields in `devnet.json` identify the profile, publisher, 188-byte legacy message and 64-byte signature. The verifier pins the Devnet publisher, transaction signature and exact nonzero recent blockhash. A test independently decodes the 253-byte wire record reconstructed with its one-byte signature count, checks it against the SHA-256 of the observed base64 RPC response after decoding and verifies Ed25519 with native Node cryptography.

Wire SHA-256 — `aa30cb77e058b33bb21dd2485c236893f4ff15d82c237f6815a229cfc26b2af2`

Changing a probability breaks the digest comparison while the signature remains valid. Editing a signed Memo character breaks the signature. The offline file contains no slot, confirmation status or timestamp. The separate `signed.json` remains a local zero-blockhash example. The 16 browser simulation cases remain fictional.

**2. Query the current public Devnet record** using Python 3.9+.

```sh
python3 -B verify_devnet.py --signature 2zgz8yYRn24fQ2Ame14yA3SSQWv6JcV4pSWjnjU1aJ2ganQXxmoYBAgMJJRBdo7LvYVZz938ccuCh1qgvr74YNaL --publisher 8sD6G1SWqUKQHZECqc8hS54a4XkjfgErrg7QtfYUyXwe
```

This read-only utility checks **one public Devnet transaction** against the bundled forecast. It cannot sign, fund, send or create a transaction. It has no wallet, key file, configurable endpoint or external Python dependencies. A local signature alone cannot establish finality. The reported block time is an estimate, and the network may later prune the record.

## Start without a transaction

```sh
python3 -B -m unittest -q test_devnet
python3 -B verify_devnet.py --smoke
```

The first command runs 30 offline tests using simulated responses. The smoke check reads only the [Devnet genesis hash](https://github.com/solana-labs/cluster/blob/master/service-env-devnet.sh), [finalized slot](https://solana.com/docs/rpc/http/getslot) and [estimated block time](https://solana.com/docs/rpc/http/getblocktime). It never looks up a signature. A successful smoke check establishes RPC connectivity only.

## Check a supplied public reference

Only use a public transaction ID and an independently known public publisher address. **Never paste private keys, seed words, credentials or wallet exports.** The example assumes two shell variables already contain these public identifiers.

```sh
python3 -B verify_devnet.py --signature "$PUBLIC_TRANSACTION_ID" --publisher "$PUBLIC_PUBLISHER"
```

An optional `--cutoff 2030-04-02T11:50:00Z` tightens the deadline. The default is the earlier of the forecast cutoff and first kickoff in the separate fictional schedule, 2 April 2030 at 12:00:00 UTC here. Equality fails. A later override is rejected before any RPC call. Do not interpret this fictional cutoff as evidence about a real event.

The CLI contacts only `https://api.devnet.solana.com/` over HTTPS, without redirects. It sends the public transaction ID to the endpoint and compares the expected publisher and memo locally. The RPC provider can observe these lookups. No lookup result is written to disk.

| Exit | Meaning |
| --- | --- |
| 0 | The requested RPC checks agree, or the explicit smoke check succeeded. |
| 1 | An input, cluster, claimed publisher, payload, cutoff or transaction profile was rejected. |
| 2 | Required evidence was unavailable, malformed or unfinalized, or the invocation was incomplete. |

## Evidence required

1. Genesis must match the full Devnet hash. [getTransaction](https://solana.com/docs/rpc/http/gettransaction) requests finalized, parsed JSON with explicit transaction version information.
2. Only legacy messages with one signature, the expected writable publisher as sole signer and the read-only [Memo program](https://www.solana-program.com/docs/memo) key qualify. Exactly one top-level Memo instruction must contain the exact manifest digest. No separate instruction account list is required from the parsed response. Extra instructions, address lookups and all-zero recent blockhashes fail this narrow profile.
3. The returned signature and slot must agree with the requested transaction and the single [getSignatureStatuses](https://solana.com/docs/rpc/http/getsignaturestatuses) result. Execution must have succeeded, status must be finalized and the finalized tip must cover that slot.
4. Transaction block time must be strictly before cutoff and agree with a separate lookup of that same slot's estimated time. Missing time or missing history cannot produce a match.

**Scope.** These checks rely on one RPC operator and the trusted local manifest, schedule, pins and code. The CLI reads signer flags from the parsed transaction. It does not independently verify wire signatures, prove when a forecast became publicly available, find competing commitments, check result accuracy or establish who owns an address. A pre-cutoff inclusion estimate does not establish when finalization occurred. Devnet history may disappear after resets.
