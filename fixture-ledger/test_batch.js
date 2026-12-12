'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {cases,example,evaluate} = require('./batch.js');

for (const [name,verdict,reason,inScope,ignored,distinctHashes] of [
  ['clean','PASS','MATCH',1,0,1],
  ['conflict','REJECTED','CONFLICT',2,0,2],
  ['incomplete','INCONCLUSIVE','INCOMPLETE_WINDOW',1,0,1],
  ['changed','REJECTED','DIGEST_MISMATCH',1,0,1],
  ['other','PASS','MATCH',1,1,1],
]) {
  test('simulated case: '+name, () => {
    assert.deepEqual(evaluate(example(name)), {verdict,reason,inScope,ignored,distinctHashes,simulated:true});
  });
}

test('browser API runs with no network or browser-specific dependencies', () => {
  const context = {};
  vm.runInNewContext(fs.readFileSync(require.resolve('./batch.js'),'utf8'),context);
  for (const name of cases) {
    const B=context.BatchPolicy;
    assert.equal(JSON.stringify(B.evaluate(B.example(name))),JSON.stringify(evaluate(example(name))));
  }
});

test('a publisher cannot rescue a conflict by revealing the second digest first', () => {
  const x=example('conflict');
  x.receipts.reverse();
  x.revealedHash='b'.repeat(64);
  assert.equal(evaluate(x).reason,'CONFLICT');
});

test('conflicting hashes within one slot still conflict', () => {
  const x=example('conflict');
  x.receipts[1].slot=x.receipts[0].slot;
  assert.equal(evaluate(x).reason,'CONFLICT');
});

test('known conflict remains conclusive when coverage is partial', () => {
  const x=example('conflict');
  x.coverageComplete=false;
  assert.equal(evaluate(x).reason,'CONFLICT');
});

test('same hash repeated is one distinct commitment', () => {
  const x=example();
  x.receipts.push({...x.receipts[0],slot:x.scope.lastSlot});
  const result=evaluate(x);
  assert.equal(result.verdict,'PASS');
  assert.equal(result.inScope,2);
  assert.equal(result.distinctHashes,1);
});

test('both boundary slots are included, adjacent slots excluded', () => {
  const x=example('conflict');
  for(const [slot,reason] of [[9099,'MATCH'],[9100,'CONFLICT'],[9199,'CONFLICT'],[9200,'MATCH']]) {
    x.receipts[1].slot=slot;
    assert.equal(evaluate(x).reason,reason);
  }
});

test('another publisher cannot create a conflict or supply a missing digest', () => {
  const x=example('conflict');
  x.receipts[1].publisher='OTHER_PUBLISHER';
  assert.equal(evaluate(x).reason,'MATCH');
  x.receipts.shift();
  assert.equal(evaluate(x).reason,'MISSING_COMMITMENT');
});

test('empty windows distinguish absence from uncertainty', () => {
  const x=example();
  x.receipts=[];
  assert.equal(evaluate(x).reason,'MISSING_COMMITMENT');
  x.coverageComplete=false;
  assert.equal(evaluate(x).reason,'INCOMPLETE_WINDOW');
});

test('incomplete coverage with a different reveal never passes', () => {
  const x=example('changed');
  x.coverageComplete=false;
  assert.equal(evaluate(x).verdict,'INCONCLUSIVE');
});

test('invalid interval, unsafe slot and non-boolean coverage fail closed', () => {
  for(const edit of [x=>x.scope.firstSlot=9200,x=>x.scope.lastSlot=Number.MAX_SAFE_INTEGER+1,
    x=>x.receipts[0].slot=1.3,x=>x.receipts[0].slot=-1,x=>x.coverageComplete='true',
    x=>delete x.coverageComplete,x=>x.scope.publisher='',x=>x.scope.batchKey='round:04']) {
    const x=example();
    edit(x);
    assert.equal(evaluate(x).reason,'INVALID_INPUT');
  }
});

test('no v1, malformed, uppercase or appended memo is silently ignored', () => {
  const x=example('conflict');
  const memo=x.receipts[1].memo;
  for(const bad of [memo.replace('v2','v1'),memo.toUpperCase(),memo.slice(0,-1),
                     memo+'\n',memo+'x',memo+'|'+memo,42,null]) {
    x.receipts[1].memo=bad;
    assert.equal(evaluate(x).reason,'INVALID_INPUT');
  }
});

test('unrecognized claims and reveal format cannot pass', () => {
  const x=example();
  for(const v of [null,{},[],{...x,authenticated:true},{...x,revealedHash:'x'.repeat(64)},
      {...x,receipts:[{...x.receipts[0],verified:true}]}]) {
    assert.equal(evaluate(v).reason,'INVALID_INPUT');
  }
});

test('illustrates why a false coverage assertion cannot be trusted', () => {
  const x=example('conflict');
  x.receipts.pop(); // A censor hides the second memo and leaves the false coverage flag.
  assert.equal(evaluate(x).verdict,'PASS');
  x.coverageComplete=false;
  assert.equal(evaluate(x).verdict,'INCONCLUSIVE');
});
