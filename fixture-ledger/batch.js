// Simulated v2 policy only. Authenticated receipt data and window coverage are external inputs.
(() => {
  'use strict';
  const cases = Object.freeze(['clean','conflict','incomplete','changed','other']);
  const hashPattern = /^[0-9a-f]{64}$/;
  const label = v => typeof v === 'string' && /^[A-Za-z0-9_-]{1,64}$/.test(v);
  const slot = v => Number.isSafeInteger(v) && v >= 0;
  const memoPattern = /^forecast:v2:([A-Za-z0-9_-]{1,64}):sha256:([0-9a-f]{64})$/;
  const fields = (v, keys) => v && typeof v === 'object' && !Array.isArray(v) &&
    Object.keys(v).length === keys.length && keys.every(k => Object.prototype.hasOwnProperty.call(v,k));

  function example(name = 'clean') {
    if (!cases.includes(name)) throw new RangeError('Unknown simulated example');
    const scope = {publisher:'SIMULATED_PUBLISHER',batchKey:'round-04',firstSlot:9100,lastSlot:9199};
    const hash = 'a'.repeat(64), alternate = 'b'.repeat(64);
    const receipt = (slot,batchKey,digest) => ({
      publisher:scope.publisher,slot,memo:'forecast:v2:'+batchKey+':sha256:'+digest
    });
    const receipts = [receipt(9120,scope.batchKey,hash)];
    if (name === 'conflict') receipts.push(receipt(9175,scope.batchKey,alternate));
    if (name === 'other') receipts.push(receipt(9175,'round-05',alternate));
    return {scope,receipts,coverageComplete:name !== 'incomplete',
            revealedHash:name === 'changed' ? alternate : hash};
  }

  function evaluate(input) {
    const hashes = new Set();
    let inScope = 0, ignored = 0;
    const result = (verdict,reason) => ({
      verdict,reason,inScope,ignored,distinctHashes:hashes.size,simulated:true
    });
    const invalid = () => ({verdict:'REJECTED',reason:'INVALID_INPUT',inScope:0,ignored:0,
                            distinctHashes:0,simulated:true});
    if (!fields(input,['scope','receipts','coverageComplete','revealedHash'])) return invalid();
    const {scope,receipts,coverageComplete,revealedHash} = input;
    if (!fields(scope,['publisher','batchKey','firstSlot','lastSlot']) ||
        !label(scope.publisher) || !label(scope.batchKey) ||
        !slot(scope.firstSlot) || !slot(scope.lastSlot) || scope.firstSlot > scope.lastSlot ||
        typeof coverageComplete !== 'boolean' || !Array.isArray(receipts) ||
        typeof revealedHash !== 'string' || !hashPattern.test(revealedHash)) return invalid();

    for (const receipt of receipts) {
      if (!fields(receipt,['publisher','slot','memo']) ||
          !label(receipt.publisher) || !slot(receipt.slot) ||
          typeof receipt.memo !== 'string') return invalid();
      const parsed = memoPattern.exec(receipt.memo);
      if (!parsed) return invalid();
      const [,key,digest] = parsed;
      if (receipt.publisher !== scope.publisher || key !== scope.batchKey ||
          receipt.slot < scope.firstSlot || receipt.slot > scope.lastSlot) {
        ignored++;
        continue;
      }
      inScope++;
      hashes.add(digest);
    }
    // A witnessed conflict is decisive even if the remaining window has gaps.
    if (hashes.size > 1) return result('REJECTED','CONFLICT');
    if (!coverageComplete) return result('INCONCLUSIVE','INCOMPLETE_WINDOW');
    if (!hashes.size) return result('REJECTED','MISSING_COMMITMENT');
    if (!hashes.has(revealedHash)) return result('REJECTED','DIGEST_MISMATCH');
    return result('PASS','MATCH');
  }

  const api = Object.freeze({cases,example,evaluate});
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else globalThis.BatchPolicy = api;
})();
