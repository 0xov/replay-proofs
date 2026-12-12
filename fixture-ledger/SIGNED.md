# Verify an offline Ed25519 signature

This document covers the separate `signed.json` control. The [browser demo](https://0xov.github.io/replay-proofs/fixture-ledger/#signed) now uses [the Devnet transaction](DEVNET.md).

A reviewer can answer two separate questions. Did the demonstration key sign these exact message bytes? Does their Memo commit to the supplied forecast? Editing the forecast alone leaves the signature intact and breaks the second check.

This example uses fictional fixtures and a **local, one-use test key**. The message has an all-zero blockhash and was never submitted. It provides no evidence of publication, time, finality, identity, or network acceptance. The 16 original receipt examples remain unsigned simulations. Their publisher labels do not describe this key.

## Reproduce the checks

Use Node.js 22.13+ with its built-in cryptography. Run from this folder. No package install or RPC endpoint is needed.

```sh
node signed.js
node --test test_signed.js
node signed.js signed.json manifest.json
```

The CLI accepts an optional signed fixture path and manifest path. A pass returns exit 0, a mismatch or malformed input returns 1 and unavailable Web Crypto returns 2. All examples assume trusted local verification code and unambiguous JSON. This is a narrow verifier for the bundled printable-ASCII, safe-integer manifest profile.

| Input | Ed25519 | Manifest digest | Verdict |
| --- | --- | --- | --- |
| Original | Valid | Matches | PASS |
| Change one probability | Valid | Differs | DIGEST_MISMATCH |
| Change one hex character in the signed Memo | Invalid | Differs | INVALID_SIGNATURE |
| Flip a signature byte | Invalid | Matches | INVALID_SIGNATURE |
| Substitute the claimed publisher | Withheld | Withheld | WRONG_PUBLISHER |

The 23 Node tests include a native signature check that flips one bit at each of 188 message byte positions and 64 signature byte positions, testing them separately. The 70 existing Python tests cover the separate simulated receipt and score replay.

## What was signed

The public fixture contains a detached 64-byte Ed25519 signature over **188 bytes of legacy Solana message format**. Web Crypto generated a non-extractable private key in memory for this example. Only its public key, message and signature were retained. The trusted demonstration public key is pinned in `signed.js`.

| Byte offsets, inclusive | Meaning |
| --- | --- |
| 0–3 | One required signer, zero read-only signers, one read-only unsigned account, two keys |
| 4–35 | Writable publisher and sole signer |
| 36–67 | Read-only Memo program |
| 68–99 | All-zero dummy blockhash |
| 100–104 | One instruction, program index 1, one account at index 0, 83 data bytes |
| 105–187 | UTF-8 string `forecast:v1:sha256:` followed by the lowercase SHA-256 digest of the compact, recursively key-sorted manifest |

The digest binds the forecast and its declared cutoff. The results, subsequent corrections, independent schedule and simulated status calls are separate inputs. The public key cannot establish the identity of a real publisher. A real service would require an independently authenticated publisher key and separate publication and timing evidence.

## Independent format check

The sample was also decoded locally using solders 0.27.1. Its parser accepted the message, the public key verified the original signature, the changed message failed, and the populated transaction passed the SDK's local structure checks. No library is bundled. If solders is already installed, this optional check reads only the public files.

```sh
python3 -B - <<'PY'
from base64 import b64decode
from solders.hash import Hash
from solders.message import Message
from solders.signature import Signature
from solders.transaction import Transaction
from verify import read, memo, PROGRAM

fixture = read('signed.json')
raw = b64decode(fixture['messageBase64'])
msg = Message.from_bytes(raw)
sig = Signature.from_bytes(b64decode(fixture['signatureBase64']))
assert str(msg.account_keys[0]) == fixture['publisher']
assert msg.recent_blockhash == Hash.default() and len(msg.instructions) == 1
ix = msg.instructions[0]
assert str(msg.account_keys[ix.program_id_index]) == PROGRAM
assert ix.accounts == bytes([0]) and msg.is_signer(0) and not msg.is_signer(1)
assert ix.data == memo(read('manifest.json')).encode('ascii')
assert sig.verify(msg.account_keys[0], raw)
assert not sig.verify(msg.account_keys[0], raw[:-1] + b'1')
local = Transaction.populate(msg, [sig])
local.sanitize()
assert local.verify_with_results() == [True]
print('Local signature and format checks passed.')
PY
```

See the Solana [legacy transaction structure](https://solana.com/docs/core/transactions/transaction-structure) and [Memo program](https://www.solana-program.com/docs/memo) references.
