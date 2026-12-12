'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const {verify, corrupt} = require('./signed.js');
const fixture = require('./signed.json');
const data = require('./manifest.json');
const pins = require('./pins.json');

function change(edit) {
  const bytes = Buffer.from(fixture.messageBase64,'base64');
  edit(bytes);
  return {...fixture, messageBase64:bytes.toString('base64')};
}

test('recognizes the offline Memo and pins the exact original manifest', async () => {
  const result = await verify(fixture,data);
  assert.equal(result.ok,true);
  assert.equal(result.code,'PASS');
  assert.equal(result.messageBytes,188);
  assert.equal(result.memo,pins.memo);
  assert.equal(result.publisher,fixture.publisher);
  assert.equal(result.programId,'MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr');
  assert.equal(result.manifestMatches,true);
  assert.equal(result.signatureValid,true);
});

test('Node Ed25519 verifier confirms original and rejects every one-bit byte change', () => {
  const bytes = Buffer.from(fixture.messageBase64, 'base64');
  const sig = Buffer.from(fixture.signatureBase64,'base64');
  const key = crypto.createPublicKey({
    format:'jwk', key:{kty:'OKP', crv:'Ed25519', x:bytes.subarray(4,36).toString('base64url')}
  });
  assert.equal(crypto.verify(null,bytes,key,sig),true);
  for (const field of [bytes,sig]) {
    for (let i=0;i<field.length;i++) {
      field[i] ^= 1;
      assert.equal(crypto.verify(null,bytes,key,sig),false);
      field[i] ^= 1;
    }
  }
});

test('changed forecast breaks the digest but preserves the detached signature', async () => {
  const changed = structuredClone(data);
  changed.fixtures[0].home_win++;
  const result = await verify(fixture,changed);
  assert.equal(result.code,'DIGEST_MISMATCH');
  assert.equal(result.signatureValid,true);
  assert.equal(result.manifestMatches,false);
});

test('reordering object keys preserves canonical digest', async () => {
  const m = Object.fromEntries(Object.entries(data).reverse());
  assert.equal((await verify(fixture,m)).code,'PASS');
});

test('reordering fixtures changes the digest', async () => {
  const changed = {...data, fixtures:data.fixtures.slice().reverse()};
  assert.equal((await verify(fixture,changed)).code,'DIGEST_MISMATCH');
});

test('well-formed replacement memo invalidates signature and digest', async () => {
  const result = await verify(corrupt(fixture,'message'), data);
  assert.equal(result.code,'INVALID_SIGNATURE');
  assert.equal(result.signatureValid,false);
  assert.equal(result.manifestMatches,false);
});

test('changed signature fails while the memo still matches', async () => {
  const result = await verify(corrupt(fixture,'signature'),data);
  assert.equal(result.code,'INVALID_SIGNATURE');
  assert.equal(result.signatureValid,false);
  assert.equal(result.manifestMatches,true);
});

test('publisher claim must match the pinned public key', async () => {
  assert.equal((await verify(corrupt(fixture,'publisher'),data)).code,'WRONG_PUBLISHER');
});

test('publisher in the actual bytes must also match the pin', async () => {
  assert.equal((await verify(change(bytes=>{bytes[4]^=1;}),data)).code,'WRONG_PUBLISHER');
});

for (const [offset,label] of [[0,'signer count'],[1,'read-only signer count'],
    [2,'read-only non-signer count'],[3,'account count'],[36,'wrong Memo program'],
    [68,'nonzero blockhash'],[100,'instruction count'],[101,'program index'],
    [102,'account reference count'],[103,'signing account index'],[104,'data length'],
    [105,'memo prefix']]) {
  test('rejects malformed profile: '+label,async () => {
    const result = await verify(change(bytes=>{bytes[offset]^=1;}),data);
    assert.equal(result.code,'INVALID_MESSAGE');
    assert.equal(result.ok,false);
  });
}

test('rejects additional bytes and stale profile labels', async () => {
  for (const changed of [
    {messageBase64:fixture.messageBase64+'AA=='}, {profile:'other'}, {finalized:true},
    {signatureBase64:'AA=='}, {publisher:undefined}
  ]) assert.equal((await verify({...fixture,...changed},data)).ok,false);
});

test('unsupported manifest value cannot compare equal',async () => {
  for (const v of [NaN,Infinity,0.1,undefined,null]) {
    assert.equal((await verify(fixture,{...data,version:v})).ok,false);
  }
});
