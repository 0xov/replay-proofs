# Read-only Devnet receipt check

This optional Python 3.9+ utility checks **one pre-existing public Devnet transaction** against the bundled forecast. It cannot sign, fund, send or create a transaction. It has no wallet, key file, configurable endpoint or external Python dependencies. The local Ed25519 example has a dummy blockhash and provides no Devnet receipt.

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
