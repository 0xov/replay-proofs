'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const {verify,corrupt} = require('./signed.js');
const dev = require('./devnet.json');
const local = require('./signed.json');
const manifest = require('./manifest.json');
const pins = require('./pins.json');
const id = '2zgz8yYRn24fQ2Ame14yA3SSQWv6JcV4pSWjnjU1aJ2ganQXxmoYBAgMJJRBdo7LvYVZz938ccuCh1qgvr74YNaL';
const from64 = s => Buffer.from(s,'base64');

// Independent reader for the observed wire shape. It consumes the vector lengths.
test('253-byte transaction matches the observed RPC wire SHA-256 and native Ed25519 verification', () => {
  const wire = Buffer.concat([Buffer.from([1]),from64(dev.signatureBase64),from64(dev.messageBase64)]);
  assert.equal(wire.length,253);
  assert.equal(crypto.createHash('sha256').update(wire).digest('hex'),
    'aa30cb77e058b33bb21dd2485c236893f4ff15d82c237f6815a229cfc26b2af2');
  let offset=0;
  function take(n) {
    assert(offset+n <= wire.length);
    const data=wire.subarray(offset,offset+n);
    offset+=n;
    return data;
  }
  const count = () => { const n=take(1)[0]; assert(n<128); return n; };
  assert.equal(count(),1);
  const sig=take(64), message=wire.subarray(offset);
  assert.deepEqual([...take(3)],[1,0,1]);
  const keys=Array.from({length:count()},()=>take(32));
  assert.equal(keys.length,2);
  const hash=take(32);
  assert(hash.some(Boolean));
  assert.equal(count(),1);
  assert.equal(take(1)[0],1);
  assert.deepEqual([...take(count())],[0]);
  assert.equal(take(count()).toString('ascii'),pins.memo);
  assert.equal(offset,wire.length);
  const key=crypto.createPublicKey({format:'jwk',key:{
    kty:'OKP',crv:'Ed25519',x:keys[0].toString('base64url')
  }});
  assert(crypto.verify(null,message,key,sig));
});

test('Devnet signature and manifest match their pinned transaction',async()=>{
  const r=await verify(dev,manifest);
  assert(r.ok && r.signatureValid && r.manifestMatches);
  assert.equal(r.transactionId,id);
  assert.equal(r.messageBytes,188);
  assert.equal(r.memo,pins.memo);
});

test('local profile has no transaction ID',async()=>{
  const r=await verify(local,manifest);
  assert(r.ok);
  assert.equal(r.transactionId,undefined);
});

test('changing the signed memo breaks the signature',async()=>{
  const r=await verify(corrupt(dev,'message'),manifest);
  assert.equal(r.code,'INVALID_SIGNATURE');
  assert.equal(r.transactionId,undefined);
  assert.equal(r.signatureValid,false);
});

test('changing the forecast preserves the signature but fails comparison',async()=>{
  const changed=structuredClone(manifest);
  changed.fixtures[0].home_win=990;
  const r=await verify(dev,changed);
  assert.equal(r.code,'DIGEST_MISMATCH');
  assert.equal(r.transactionId,id);
  assert.equal(r.signatureValid,true);
  assert.equal(r.manifestMatches,false);
});

test('replacement signature cannot claim the pinned ID',async()=>{
  const r=await verify(corrupt(dev,'signature'),manifest);
  assert.equal(r.code,'INVALID_SIGNATURE');
  assert.equal(r.transactionId,undefined);
});

test('cross-profile relabeling cannot substitute either test key',async()=>{
  for (const [a,b] of [[dev,local],[local,dev]]) {
    const r=await verify({...a,profile:b.profile,publisher:b.publisher},manifest);
    assert.equal(r.code,'WRONG_PUBLISHER');
  }
});

test('both zero blockhash and alternate nonzero blockhash fail the Devnet profile',async()=>{
  for (const replacement of [0,1]) {
    const bytes=from64(dev.messageBase64);
    bytes.fill(replacement,68,100);
    const r=await verify({...dev,messageBase64:bytes.toString('base64')},manifest);
    assert.equal(r.code,'INVALID_MESSAGE');
    assert.equal(r.ok,false);
  }
});

test('a local file cannot add its own finality claim',async()=>{
  const r=await verify({...dev,confirmationStatus:'finalized'},manifest);
  assert.equal(r.ok,false);
  assert.equal(r.transactionId,undefined);
});
