/* Offline dYdX Indexer page inspection. No network, storage or DOM access. */
(() => {
  "use strict";
  const HOUR = 3600000, MAX_BYTES = 4 * 1024 * 1024;
  function require(ok, message) {
    if (!ok) throw new Error(message);
  }

  function read(raw) {
    require(typeof raw === "string" && raw.length <= MAX_BYTES &&
      new TextEncoder().encode(raw).byteLength <= MAX_BYTES, "Choose a JSON file up to 4 MiB.");
    let data;
    try { data = JSON.parse(raw); }
    catch { throw new Error("Invalid JSON. Use a raw historicalFunding response."); }

    // JSON.parse validates syntax but silently takes the last repeated key.
    // Walk the original tokens, skipping complete strings before reading delimiters.
    const stack = [];
    for (let i = 0; i < raw.length; i++) {
      const c = raw[i];
      if (c === "{" || c === "[") {
        require(stack.length < 20, "JSON nesting exceeds the supported limit.");
        stack.push(c === "{" ? new Set() : null);
      } else if (c === "}" || c === "]") {
        stack.pop();
      } else if (c === '"') {
        const start = i;
        while (raw[++i] !== '"') if (raw[i] === "\\") i++;
        let k = i + 1;
        while (k < raw.length && /\s/.test(raw[k])) k++;
        if (raw[k] === ":") {
          const names = stack[stack.length - 1], name = JSON.parse(raw.slice(start, i + 1));
          require(!names.has(name), "Duplicate JSON key.");
          names.add(name);
        }
      }
    }
    require(data && typeof data === "object" && !Array.isArray(data)
      && Array.isArray(data.historicalFunding), "Expected a historicalFunding array.");
    return data.historicalFunding;
  }

  function timestamp(s, label) {
    const bad = label + " requires a valid ISO timestamp ending in Z or a UTC offset.";
    require(typeof s === "string" && s.length <= 40, bad);
    const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,9}))?)?(Z|[+-]\d{2}:\d{2})$/.exec(s);
    require(match, bad);
    const [,Y,M,D,h,m,sec="0",fraction="",zone] = match;
    const date = new Date(0);
    date.setUTCFullYear(+Y,+M-1,+D);
    require(+Y > 0 && date.getUTCFullYear() === +Y && date.getUTCMonth() === +M-1 &&
      date.getUTCDate() === +D && +h < 24 && +m < 60 && +sec < 60, bad);
    date.setUTCHours(+h,+m,+sec,0);
    let ms = date.getTime();
    if (zone !== "Z") {
      const zh = Number(zone.slice(1,3)), zm = Number(zone.slice(4,6));
      require(zh < 24 && zm < 60, bad);
      ms -= (zone[0] === "+" ? 1 : -1) * (zh*60+zm)*60000;
    }
    require(ms >= -62135596800000 && ms < 253402300800000, bad);
    if (label === "Start") require(ms % HOUR === 0 && !/[1-9]/.test(fraction),
      "Start must align to a UTC hour.");
    return Math.floor(ms/HOUR);
  }
  const iso = slot => new Date(slot*HOUR).toISOString().replace(".000Z","Z");

  // Compare all fields, including optional source fields, independent of key order.
  function canonical(value) {
    if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
    if (value !== null && typeof value === "object") {
      return "{" + Object.keys(value).sort().map(k =>
        JSON.stringify(k) + ":" + canonical(value[k])).join(",") + "}";
    }
    require(typeof value !== "number" || (Number.isFinite(value) &&
      (!Number.isInteger(value) || Number.isSafeInteger(value))), "Unsupported JSON number.");
    return JSON.stringify(value);
  }

  globalThis.inspectFunding = function inspectFunding(rawText, market, startISOZ, hours) {
    require(typeof market === "string" && market.trim() === market && market.length > 0 &&
      market.length <= 128 && !/[\s\u0000-\u001f]/.test(market), "Enter a valid market ticker.");
    require(Number.isInteger(hours) && hours >= 1 && hours <= 8784, "Hours must be between 1 and 8784.");
    const start = timestamp(startISOZ, "Start");
    require((start+hours)*HOUR <= 253402300800000, "Window exceeds supported dates.");
    const rows = read(rawText), seen = new Map();
    for (const [i,row] of rows.entries()) {
      const tag = "Row " + i;
      require(row && typeof row === "object" && !Array.isArray(row) &&
        ["ticker","effectiveAt","effectiveAtHeight","rate"].every(k=>typeof row[k] === "string"),
        tag + " requires string fields ticker, effectiveAt, effectiveAtHeight and rate.");
      require(row.ticker === market, tag + " has a different market.");
      const t = timestamp(row.effectiveAt, tag);
      require(t >= start && t < start + hours, tag + " falls outside the requested window.");
      require(row.rate.length <= 128 && /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(row.rate)
        && Number.isFinite(Number(row.rate)), tag + " has an invalid funding rate.");
      require(/^\d{1,64}$/.test(row.effectiveAtHeight), tag + " has an invalid height.");
      const height = BigInt(row.effectiveAtHeight);
      require(height > 0n, tag + " requires a positive block height.");
      const exact = canonical(row);
      if (seen.has(t)) require(seen.get(t).exact === exact, "Conflicting observations at " + iso(t));
      else seen.set(t, {height, exact});
    }
    let lastHeight = 0n, validComparisons = 0;
    const missingHours = [];
    for (let t = start; t < start+hours; t++) {
      if (!seen.has(t)) {
        missingHours.push(iso(t));
        continue;
      }
      const {height} = seen.get(t);
      require(height > lastHeight, "Non-increasing block height at " + iso(t));
      lastHeight = height;
      if (seen.has(t-1)) validComparisons++;
    }
    return {market, start:iso(start), hours, inputRows:rows.length, observedHours:seen.size,
      duplicatesIgnored:rows.length-seen.size, missingCount:missingHours.length, missingHours,
      validComparisons, withheldComparisons:hours-1-validComparisons};
  };
})();
