// Offline counterfactuals on the four fictional forecasts in manifest.json.
(() => {
  'use strict';
  const isNode = typeof module !== 'undefined' && !!module.exports;
  const signature = isNode ? require('./signed.js') : globalThis.FixtureSignature;
  const policy = isNode ? require('./batch.js') : globalThis.BatchPolicy;
  const subtle = globalThis.crypto?.subtle || (isNode && require('node:crypto').webcrypto.subtle);
  const cases = Object.freeze(['clean','changed','omitted','result','dual','incomplete']);
  const prefix = 'forecast:v1:sha256:';
  const check = ok => { if (!ok) throw Error('Invalid audit fixture'); };

  // Same printable ASCII + integer profile as signed.js. Array order matters.
  function canonical(value) {
    if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
    if (value && typeof value === 'object' && Object.getPrototypeOf(value) === Object.prototype)
      return '{' + Object.keys(value).sort().map(k => canonical(k) + ':' + canonical(value[k])).join(',') + '}';
    check(Number.isSafeInteger(value) || (typeof value === 'string' && /^[ -~]*$/.test(value)));
    return JSON.stringify(value);
  }

  async function digest(value) {
    if (!subtle) throw Error('SHA-256 unavailable');
    const bytes = await subtle.digest('SHA-256', new TextEncoder().encode(canonical(value)));
    return Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2,'0')).join('');
  }

  // The sheet publisher and a separate reader supply their own comparison values.
  async function compare(manifest, sheetDigest, retainedMemo, devnet) {
    check(typeof sheetDigest === 'string' && /^[0-9a-f]{64}$/.test(sheetDigest));
    check(typeof retainedMemo === 'string' && /^forecast:v1:sha256:[0-9a-f]{64}$/.test(retainedMemo));
    const actual = await digest(manifest);
    const proof = devnet?.profile === 'fixture-ledger-devnet-v1'
      ? await signature.verify(devnet, manifest) : {code:'WRONG_PROFILE'};
    // The verifier returns a pinned transaction ID even on a valid signature
    // with a mismatched manifest. An untrusted signature supplies no comparison.
    const authenticated = proof.signatureValid === true && !!proof.transactionId;
    return {
      sheet:{digest:sheetDigest, match:actual === sheetDigest},
      retained:{digest:retainedMemo.slice(prefix.length), match:prefix + actual === retainedMemo},
      memo:{
        digest:authenticated ? proof.memo.slice(prefix.length) : null,
        match:authenticated ? proof.manifestMatches : null,
        signatureValid:proof.signatureValid ?? null,
        transactionId:proof.transactionId ?? null,
        code:proof.code
      }
    };
  }

  // Resolve the correction in events.json once per match. Never score both entries.
  function results(fixtures, events) {
    const ids = new Set(fixtures.map(f => f.id));
    check(ids.size === fixtures.length && ids.has('M3') && Array.isArray(events));
    const scores = new Map(), last = new Map();
    for (const [i,event] of events.entries()) {
      const {id,score,replaces,reason} = event;
      check(ids.has(id) && Array.isArray(score) && score.length === 2 &&
            score.every(x => Number.isSafeInteger(x) && x >= 0));
      if (scores.has(id)) {
        check(Object.keys(event).length === 4 && scores.size === ids.size && replaces === last.get(id) &&
              typeof reason === 'string' && reason.trim() && score.some((x,j) => x !== scores.get(id)[j]));
      } else check(Object.keys(event).length === 2);
      scores.set(id,score);
      last.set(id,i+1);
    }
    check(scores.size === ids.size);
    return scores;
  }

  // Check the event stream separately, always starting from the retained forecast.
  async function revisionsMatch(events, pins) {
    const expected = pins.result_revisions;
    if (!Array.isArray(expected) || events.length !== expected.length) return false;
    let head = pins.memo;
    for (const [i,event] of events.entries()) {
      head = await digest([head,event]);
      if (head !== expected[i]) return false;
    }
    return true;
  }

  function mean(fixtures, scores) {
    const count = fixtures.length;
    check(count > 0);
    const loss = fixtures.reduce((sum,f) => {
      const [home,away] = scores.get(f.id);
      return sum + (f.home_win - (home > away ? 1000 : 0)) ** 2;
    },0);
    return {brier:loss / (count * 1000000),count};
  }

  async function run(name, source) {
    if (!cases.includes(name)) throw new RangeError('Unknown audit example');
    const {manifest,events,pins,devnet} = structuredClone(source);
    const base = manifest.fixtures;
    check(manifest.version === 1 && manifest.rule === 'brier-home-win-permille-v1' &&
          Array.isArray(base) && base.every(f => Number.isSafeInteger(f.home_win) &&
          f.home_win >= 0 && f.home_win <= 1000));
    const originalScores = results(base,events);
    const edited = structuredClone(manifest);
    if (name === 'changed') edited.fixtures.find(f => f.id === 'M3').home_win = 100;
    if (name === 'omitted') edited.fixtures = edited.fixtures.filter(f => f.id !== 'M3');
    if (name === 'result') events.findLast(e => e.id === 'M3').score = [2,1];
    const shown = new Map(edited.fixtures.map(f => [f.id,f]));
    const scores = results(base,events);
    const rows = base.map(f => {
      const next = shown.get(f.id);
      return {
        id:f.id,home:f.home,away:f.away,before:f.home_win,after:next?.home_win ?? null,
        scoreBefore:originalScores.get(f.id),scoreAfter:next ? scores.get(f.id) : null,
        match:!!next && canonical(f) === canonical(next)
      };
    });
    // The editor can replace the adjacent checksum along with the rows.
    const sheetDigest = await digest(edited);
    const checks = await compare(edited,sheetDigest,pins.memo,devnet);
    const scenario = name === 'dual' ? 'conflict' : name === 'incomplete' ? 'incomplete' : null;
    return {
      name,before:mean(base,originalScores),after:mean(edited.fixtures,scores),
      coverage:shown.size,matched:rows.filter(r => r.match).length,total:base.length,rows,
      ...checks,revisionMatch:await revisionsMatch(events,pins),
      batch:scenario ? policy.evaluate(policy.example(scenario)) : null,
      history:'UNPROVEN',resultsCovered:false
    };
  }

  const api = Object.freeze({cases,run,compare});
  if (isNode) module.exports = api;
  else globalThis.FixtureAudit = api;
})();
