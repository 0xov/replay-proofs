# What did the public address index return?

On **12 December 2026 UTC**, Solana’s public Devnet RPC returned **two successful transactions** referencing the fixed test address within slots **532239233–532239433** inclusive. One had a Memo field containing a v1 forecast marker. It matched the pinned transaction in slot **532239333**. The other reference was in slot **532239285**. Only the pinned transaction received a full receipt and signature check.

**Completeness and uniqueness remain unproven.** This 201-slot interval was selected around an existing receipt after publication. It has no standing as an agreed publication window. The v1 Memo contains no round identifier.

| [Saved observation](window.json) | Value |
| --- | ---: |
| First available block slot reported by the endpoint | 116113408 |
| Finalized tip sampled before pagination | 532252371 |
| Pages returned | 1 of at most 3 |
| Address references | 2 of at most 32 per page |
| Successful references inside the interval | 2 |
| Successful references with a non-null Memo field | 1 |
| References with a v1 forecast marker in that field | 1 |
| Matches to the pinned transaction | 1 |

## Reproduce locally

From this directory, use Python 3.9+ and Node.js 22.13+. No packages, accounts, credentials or wallet are required.

```sh
python3 -B window.py
python3 -B -m unittest test_window -v
```

By default, the script verifies the bundled Ed25519 signature and forecast digest using [signed.js](signed.js), checks the fixed public signer and transaction ID, and validates the saved integer counts and slot boundaries. It prints the aggregate as JSON. The status line goes to standard error. The tests use synthetic pages and include a counterexample where another internally consistent set of counts passes the offline checks. The saved counts themselves have no signature.

## Optional fresh observation

```sh
python3 -B window.py --live
```

This flag makes read-only HTTPS requests to `api.devnet.solana.com`. Its operator can see your IP address, the public test address, the published transaction ID and any pagination cursors. There is no configurable address or endpoint. No raw pages, other transaction identifiers or Memo text are written. A live run prints a fresh summary and leaves the saved file untouched. A missing pinned row, unavailable bound, failed signature check or inconsistent response yields an inconclusive result and exit code 2.

1. [verify_devnet.py](verify_devnet.py) performs five fixed reads, including [getTransaction](https://solana.com/docs/rpc/http/gettransaction) and [getSignatureStatuses](https://solana.com/docs/rpc/http/getsignaturestatuses). It checks the cluster, parsed receipt, successful finalized status, forecast digest, tip and estimated block time. The pinned slot, time and Memo must agree with the [saved example](DEVNET.md). The Ed25519 check runs locally on the saved message.
2. Two further reads sample the [finalized tip](https://solana.com/docs/rpc/http/getslot) and [first available block](https://solana.com/docs/rpc/http/getfirstavailableblock). These bound the node’s reported ledger range. They cannot certify the completeness of its address index.
3. [getSignaturesForAddress](https://solana.com/docs/rpc/http/getsignaturesforaddress) returns references to the address, newest first. An address may appear without signing a transaction. The script requests finalized records, uses `minContextSlot` to require a sufficiently recent node context and filters the inclusive slot interval locally. It follows the last signature with `before` on full pages, stopping on an older slot, a short page or the three-page limit. It rejects repeated signatures and ascending slots. Same-slot entries may span pages.

The run used **8 of at most 10 reads**, stopping on a short page. At most 96 address rows are examined. Later runs can see different history, pruning, indexing gaps or a changed tip. A full page budget can expire before reaching the lower bound. A short page only describes what that endpoint returned. A Memo marker in a summary is a search hint. It cannot authenticate another forecast or establish a competing commitment. The [two-commitment demonstration](BATCH.md) uses simulated evidence only.
