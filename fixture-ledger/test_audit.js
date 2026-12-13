'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const audit = require('./audit.js');
const {corrupt} = require('./signed.js');
const policy = require('./batch.js');
const source = {
  manifest:require('./manifest.json'),events:require('./events.json'),
  pins:require('./pins.json'),devnet:require('./devnet.json')
};
const {manifest,pins,devnet} = source;
const prefix = 'forecast:v1:sha256:';
const original = pins.memo.slice(prefix.length);
const m3 = r => r.rows.find(row => row.id === 'M3');

// Independent digest for the restricted public JSON fixtures.
function sha(value) {
  const text = JSON.stringify(value,(_,v) => !v || typeof v !== 'object' || Array.isArray(v)
    ? v : Object.fromEntries(Object.keys(v).sort().map(k => [k,v[k]])));
  return crypto.createHash('sha256').update(text,'ascii').digest('hex');
}

test('the saved Ed25519 signature covers the memo and the memo binds the full forecast',async() => {
  const message = Buffer.from(devnet.messageBase64,'base64');
  const wireSignature = Buffer.from(devnet.signatureBase64,'base64');
  const publicKey = crypto.createPublicKey({format:'jwk',key:{
    kty:'OKP',crv:'Ed25519',x:message.subarray(4,36).toString('base64url')
  }});
  assert.equal(message.subarray(105).toString('ascii'),prefix + sha(manifest));
  assert.equal(sha(manifest),original);
  assert.ok(crypto.verify(null,message,publicKey,wireSignature));
  const clean = await audit.run('clean',source);
  assert.equal(clean.memo.code,'PASS');
  assert.equal(clean.memo.signatureValid,true);
  assert.equal(clean.memo.transactionId,
    '2zgz8yYRn24fQ2Ame14yA3SSQWv6JcV4pSWjnjU1aJ2ganQXxmoYBAgMJJRBdo7LvYVZz938ccuCh1qgvr74YNaL');
  for (const evidence of [clean.sheet,clean.retained,clean.memo]) {
    assert.equal(evidence.digest,original);
    assert.equal(evidence.match,true);
  }
  assert.deepEqual(clean.rows[3].scoreBefore,[2,1]); // Latest M4 result wins.
  assert.deepEqual(clean.before,{brier:0.145,count:4});
  assert.deepEqual(clean.after,clean.before);
  assert.equal(clean.coverage,4);
  assert.equal(clean.matched,4);
  assert.equal(clean.revisionMatch,true);
});

for (const name of ['changed','omitted']) {
  test(name + ' and rehashed sheet passes its own checksum but fails both external comparisons',async() => {
    const r = await audit.run(name,source);
    const edited = structuredClone(manifest);
    if (name === 'changed') edited.fixtures[2].home_win = 100;
    else edited.fixtures.splice(2,1);
    assert.equal(r.sheet.digest,sha(edited));
    assert.equal(r.sheet.match,true);
    assert.equal(r.retained.match,false);
    assert.equal(r.memo.match,false);
    assert.equal(r.memo.signatureValid,true);
    assert.equal(r.memo.code,'DIGEST_MISMATCH');
    assert.equal(r.memo.digest,original);
    assert.equal(r.retained.digest,original);
    assert.equal(r.total,4);
    assert.equal(r.matched,3);
    assert.equal(r.coverage,name === 'changed' ? 4 : 3);
    assert.equal(r.after.count,r.coverage);
    assert.equal(r.after.brier,name === 'changed' ? 0.0575 : 22/300);
    assert.equal(m3(r).before,600);
    assert.equal(m3(r).after,name === 'changed' ? 100 : null);
    assert.deepEqual(m3(r).scoreAfter,name === 'changed' ? [1,1] : null);
    assert.equal(m3(r).match,false);
    assert.equal(r.revisionMatch,true);

    // A stale sheet digest catches the same edit until the publisher overwrites it.
    const stale = await audit.compare(edited,original,pins.memo,devnet);
    assert.equal(stale.sheet.match,false);
    // If the reader lets the publisher replace the retained digest too, it loses its value.
    const rewritten = await audit.compare(edited,r.sheet.digest,prefix + r.sheet.digest,devnet);
    assert.equal(rewritten.retained.match,true);
    assert.equal(rewritten.memo.match,false);
  });
}

test('the forecast comparisons cannot detect a changed result, but a separate revision chain can',async() => {
  const r = await audit.run('result',source);
  assert.equal(r.resultsCovered,false);
  assert.ok(r.sheet.match && r.retained.match && r.memo.match);
  assert.equal(r.revisionMatch,false);
  assert.equal(r.matched,4);
  assert.deepEqual(m3(r).scoreBefore,[1,1]);
  assert.deepEqual(m3(r).scoreAfter,[2,1]);
  assert.equal(r.after.brier,0.095);
  const rewritten = structuredClone(source);
  rewritten.events[2].score = [2,1];
  let head = pins.memo;
  rewritten.pins.result_revisions = rewritten.events.map(event => (head = sha([head,event])));
  const forged = await audit.run('clean',rewritten);
  assert.ok(forged.revisionMatch && forged.memo.match);
  assert.equal(forged.after.brier,r.after.brier);
});

test('one valid memo looks the same under dual posting or missing history',async() => {
  const clean = await audit.run('clean',source);
  const both = await audit.run('dual',source);
  const partial = await audit.run('incomplete',source);
  assert.deepEqual(both.memo,clean.memo);
  assert.deepEqual(partial.memo,clean.memo);
  assert.equal(clean.batch,null);
  assert.equal(both.batch.simulated,true);
  assert.equal(both.batch.reason,'CONFLICT');
  assert.equal(both.batch.distinctHashes,2);
  assert.equal(partial.batch.verdict,'INCONCLUSIVE');
  assert.equal(partial.batch.reason,'INCOMPLETE_WINDOW');
  // An asserted complete window can be false. The v2 policy cannot see a hidden row.
  const hidden = policy.example('conflict');
  hidden.receipts.pop();
  assert.equal(policy.evaluate(hidden).verdict,'PASS');
  hidden.coverageComplete = false;
  assert.equal(policy.evaluate(hidden).verdict,'INCONCLUSIVE');
});

test('tampering or substitution never authenticates a comparison',async() => {
  for (const target of ['message','signature','publisher']) {
    const r = await audit.run('clean',{...source,devnet:corrupt(devnet,target)});
    assert.equal(r.memo.match,null);
    assert.equal(r.memo.digest,null);
    assert.equal(r.memo.transactionId,null);
    assert.notEqual(r.memo.signatureValid,true);
  }
  const local = await audit.run('clean',{...source,devnet:require('./signed.json')});
  assert.equal(local.memo.code,'WRONG_PROFILE');
  assert.equal(local.memo.match,null);
});

test('metadata and row order also affect the forecast digest',async() => {
  const other = {...manifest,model:'another-model'};
  const reversed = {...manifest,fixtures:[...manifest.fixtures].reverse()};
  for (const value of [other,reversed]) {
    const r = await audit.compare(value,sha(value),pins.memo,devnet);
    assert.ok(r.sheet.match);
    assert.equal(r.retained.match,false);
    assert.equal(r.memo.match,false);
  }
});

test('invalid inputs cannot produce a replay',async() => {
  await assert.rejects(audit.run('unknown',source),RangeError);
  for (const change of [
    s => s.events.pop() && s.events.pop(),
    s => {s.events[4].replaces = 2;},
    s => {s.events[2].score = [-1,2];},
    s => {s.manifest.fixtures[1].id = 'M1';},
    s => {s.manifest.fixtures[2].home_win = 1001;},
    s => {s.pins.memo = 'bad';}
  ]) {
    const copy = structuredClone(source);
    change(copy);
    await assert.rejects(audit.run('clean',copy),/Invalid audit fixture/);
  }
});

// Classic scripts in a browser-like realm. No CommonJS loader or network functions.
function browser(webcrypto) {
  const context = vm.createContext({crypto:webcrypto,TextEncoder,atob,btoa});
  vm.runInContext('globalThis.structuredClone = v => JSON.parse(JSON.stringify(v))',context);
  for (const file of ['signed.js','batch.js','audit.js'])
    vm.runInContext(fs.readFileSync(path.join(__dirname,file),'utf8'),context,{filename:file});
  return context.FixtureAudit;
}

test('classic-script and Node outputs agree without changing any source inputs',async() => {
  const web = browser(crypto.webcrypto);
  const saved = JSON.stringify(source);
  assert.deepEqual([...web.cases],['clean','changed','omitted','result','dual','incomplete']);
  for (const name of web.cases) {
    const r = await web.run(name,source);
    assert.equal(r.history,'UNPROVEN');
    assert.equal(r.resultsCovered,false);
    assert.deepEqual(JSON.parse(JSON.stringify(r)),await audit.run(name,source));
  }
  assert.equal(JSON.stringify(source),saved);
});

test('unavailable cryptography never yields a signed match',async() => {
  const digest = crypto.webcrypto.subtle.digest.bind(crypto.webcrypto.subtle);
  const r = await browser({subtle:{digest}}).run('clean',source);
  assert.equal(r.memo.code,'UNAVAILABLE');
  assert.equal(r.memo.match,null);
  assert.equal(r.memo.digest,null);
  assert.equal(r.retained.match,true);
  await assert.rejects(browser(undefined).run('clean',source),/SHA-256 unavailable/);
});
