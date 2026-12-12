// Verify only two fixed Fixture Ledger profiles offline. No wallet or RPC access.
(() => {
  'use strict';
  const KIND = 'fixture-ledger-local-v1';
  const DEVNET = 'fixture-ledger-devnet-v1';
  const DEVNET_PUBLISHER = '8sD6G1SWqUKQHZECqc8hS54a4XkjfgErrg7QtfYUyXwe';
  const DEVNET_SIGNATURE = '2zgz8yYRn24fQ2Ame14yA3SSQWv6JcV4pSWjnjU1aJ2ganQXxmoYBAgMJJRBdo7LvYVZz938ccuCh1qgvr74YNaL';
  const DEVNET_BLOCKHASH = 'Gey6PHuZEV5JozaN6VMmSU2iC1kCLo2iFAWsbfA4iK89';
  const PUBLISHER = '8TRRh3fkyw1Dt7cxXRXbmKSW1dHFqgA5CXm2Pj13ve36';
  const PROGRAM = 'MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr';
  const PREFIX = 'forecast:v1:sha256:';
  const alphabet = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
  const isNode = typeof module !== 'undefined' && !!module.exports;
  const subtle = globalThis.crypto?.subtle || (isNode && require('node:crypto').webcrypto.subtle);

  function base58(bytes) {
    let n = 0n, result = '';
    for (const b of bytes) n = 256n * n + BigInt(b);
    while (n) {
      result = alphabet[Number(n % 58n)] + result;
      n /= 58n;
    }
    for (const b of bytes) {
      if (b !== 0) break;
      result = '1' + result;
    }
    return result;
  }

  function decode(input, size) {
    if (typeof input !== 'string' || input.length !== Math.ceil(size / 3) * 4)
      throw Error('invalid length');
    const raw = atob(input);
    if (raw.length !== size || btoa(raw) !== input) throw Error('noncanonical base64');
    return Uint8Array.from(raw, ch => ch.charCodeAt(0));
  }

  // The bundled manifest uses only printable ASCII, arrays, records and safe integers.
  function canonical(v) {
    if (Array.isArray(v)) return '[' + v.map(canonical).join(',') + ']';
    if (v && typeof v === 'object' && Object.getPrototypeOf(v) === Object.prototype)
      return '{' + Object.keys(v).sort().map(k => canonical(k) + ':' + canonical(v[k])).join(',') + '}';
    if (Number.isSafeInteger(v) || (typeof v === 'string' && /^[ -~]*$/.test(v)))
      return JSON.stringify(v);
    throw Error('outside fixture profile');
  }

  async function verify(fixture, manifest) {
    const result = {ok:false, code:'INVALID_MESSAGE', publisher:'', programId:'', memo:'',
                    signatureValid:null, manifestMatches:null, messageBytes:0};
    const reject = code => ({...result,code});
    let message, signature, canonicalBytes, devnet;
    try {
      const profile = fixture.profile;
      devnet = profile === DEVNET;
      const publisher = devnet ? DEVNET_PUBLISHER : PUBLISHER;
      if ((!devnet && profile !== KIND) || Object.keys(fixture).sort().join(',') !==
        'messageBase64,profile,publisher,signatureBase64') return result;
      message = decode(fixture.messageBase64, 188);
      result.messageBytes = message.length;
      signature = decode(fixture.signatureBase64, 64);
      // Legacy header [one signer, zero read-only signers, one read-only unsigned]
      // followed by compact account count 2, payer, Memo program and profile-specific blockhash.
      if (!([1,0,1,2].every((v,i) => message[i] === v))) return result;
      result.publisher = base58(message.slice(4,36));
      result.programId = base58(message.slice(36,68));
      if (result.publisher !== publisher || fixture.publisher !== publisher)
        return reject('WRONG_PUBLISHER');
      const blockhash = message.slice(68,100);
      if (result.programId !== PROGRAM) return result;
      if (devnet ? base58(blockhash) !== DEVNET_BLOCKHASH : blockhash.some(Boolean)) return result;
      // Exactly one instruction, program index 1, one signer at index 0, 83 data bytes.
      if (!([1,1,1,0,83].every((v,i) => message[100+i] === v))) return result;
      result.memo = String.fromCharCode(...message.slice(105));
      if (!/^forecast:v1:sha256:[0-9a-f]{64}$/.test(result.memo)) return result;
      canonicalBytes = new TextEncoder().encode(canonical(manifest));
    } catch { return result; }

    if (!subtle) return reject('UNAVAILABLE');
    try {
      const digest = new Uint8Array(await subtle.digest('SHA-256', canonicalBytes));
      const hex = Array.from(digest, b => b.toString(16).padStart(2,'0')).join('');
      result.manifestMatches = result.memo === PREFIX + hex;
      const key = await subtle.importKey('raw', message.slice(4,36), 'Ed25519', false, ['verify']);
      result.signatureValid = await subtle.verify('Ed25519', key, signature, message);
    } catch { return reject('UNAVAILABLE'); }
    if (!result.signatureValid) return reject('INVALID_SIGNATURE');
    if (devnet) {
      const id = base58(signature);
      if (id !== DEVNET_SIGNATURE) return reject('UNEXPECTED_TRANSACTION');
      result.transactionId = id;
    }
    if (!result.manifestMatches) return reject('DIGEST_MISMATCH');
    return {...result, ok:true, code:'PASS'};
  }

  function corrupt(fixture, target) {
    const out = {...fixture};
    if (target === 'publisher') {
      out.publisher = '1' + out.publisher.slice(1);
    } else if (target === 'signature' || target === 'message') {
      const field = target + 'Base64';
      const bytes = decode(out[field], target === 'signature' ? 64 : 188);
      if (target === 'signature') bytes[0] ^= 1;
      else bytes[187] = bytes[187] === 48 ? 49 : 48;
      out[field] = btoa(String.fromCharCode(...bytes));
    } else throw Error('unknown corruption case');
    return out;
  }

  const api = Object.freeze({verify, corrupt});
  if (isNode) {
    module.exports = api;
    if (require.main === module) {
      const path = require('node:path');
      const fs = require('node:fs');
      const read = filename => JSON.parse(fs.readFileSync(filename, 'utf8'));
      const main = async () => {
        const [file=path.join(__dirname,'signed.json'), source=path.join(__dirname,'manifest.json')] =
          process.argv.slice(2);
        const fixture = read(file);
        const result = await verify(fixture, read(source));
        console.log(fixture.profile === DEVNET
          ? 'OFFLINE DEVNET COPY | use verify_devnet.py for the current RPC status'
          : 'OFFLINE TEST KEY | zero blockhash | no chain timestamp');
        console.log(JSON.stringify(result, null, 2));
        process.exitCode = result.ok ? 0 : result.code === 'UNAVAILABLE' ? 2 : 1;
      };
      main().catch(() => { console.error('Invalid local input.'); process.exitCode = 1; });
    }
  } else globalThis.FixtureSignature = api;
})();
