/* node test_inspect.js — offline with no packages. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {test} = require("node:test");
require("./inspect.js");
const read = name => fs.readFileSync(path.join(__dirname,name),"utf8");
const start = "2026-12-05T11:00:00Z";
const fixture = read("fixtures/BTC-USD.2.json");
const rows = JSON.parse(fixture).historicalFunding.reverse();
const wrap = entries => JSON.stringify({historicalFunding:entries});
const run = (entries=rows,s=start,n=68) => inspectFunding(wrap(entries),"BTC-USD",s,n);
const single = patch => () => run([{...rows[0], ...patch}]);
const baseline = {market:"BTC-USD",start,hours:68,inputRows:68,observedHours:68,
  duplicatesIgnored:0, missingCount:0,missingHours:[],validComparisons:67,withheldComparisons:0};

test("same shape as check_window.py for complete and extended source windows",()=>{
  assert.deepEqual(inspectFunding(fixture,"BTC-USD",start,68),baseline);
  assert.deepEqual(run(rows,start,69),{...baseline,hours:69,missingCount:1,
    missingHours:["2026-12-08T07:00:00Z"],withheldComparisons:1});
});
test("all 12 checked-in pages grouped by week and market",()=>{
  for(const [prefix,from] of [["fixtures/",start],["holdout/source/","2026-11-28T11:00:00Z"]]){
    for(const ticker of ["BTC-USD","ETH-USD","SOL-USD"]){
      const series = [1,2].flatMap(i=>JSON.parse(read(prefix+ticker+"."+i+".json")).historicalFunding);
      assert.deepEqual(inspectFunding(wrap(series),ticker,from,168),{...baseline,market:ticker,
        start:from,hours:168,observedHours:168,inputRows:168,validComparisons:167});
    }
  }
});
test("elapsed UTC hours and valid timezone offsets",()=>{
  assert.deepEqual(run(rows,"2026-12-05T20:00:00+09:00"),baseline);
  assert.deepEqual(run([{...rows[0],effectiveAt:"2026-12-05T07:00:00.999999-04:00"},...rows.slice(1)]),baseline);
  assert.deepEqual(run(rows,"2026-12-05T11:00Z"),baseline);
});
test("gaps hold back only affected pairs, including boundaries",()=>{
  assert.equal(run(rows.slice(1)).withheldComparisons,1);
  assert.equal(run(rows.filter((_,i)=>i!==3)).withheldComparisons,2);
  assert.equal(run(rows.filter((_,i)=>i<5||i>6)).withheldComparisons,3);
  assert.equal(run([],start,1).missingCount,1);
  assert.equal(run([],start,1).withheldComparisons,0);
});
test("identical JSON objects deduplicate independently of key order",()=>{
  const extra=Object.fromEntries(Object.entries(rows[0]).reverse());
  assert.deepEqual(run([...rows,extra]),{...baseline,inputRows:69,duplicatesIgnored:1});
  assert.throws(()=>run([...rows,{...extra,price:"1"}]),/Conflicting/);
  assert.throws(()=>run([...rows,{...extra,rate:"-0.003"}]),/Conflicting/);
});
test("duplicate keys rejected even with escaping, quoted key text is ordinary data",()=>{
  for(const text of ['{"historicalFunding":[],"historicalFunding":[]}',
    '{"historicalFunding":[],"x":{"r\\u0061te":"1","rate":"2"}}']){
    assert.throws(()=>inspectFunding(text,"BTC-USD",start,1),/Duplicate JSON key/);
  }
  assert.deepEqual(run([{...rows[0],note:'"name":42 } \\ "name":null'},...rows.slice(1)]),baseline);
});
test("invalid dates, UTC alignment and windows",()=>{
  for(const t of ["2026-02-29T00:00:00Z","2026-12-05T24:00:00Z","2026-12-05T11:00",
      "2026-12-05T11:00:00+24:00","2026-12-05T11:00:00+00:60","2026-12-05 11:00:00Z"]){
    assert.throws(single({effectiveAt:t}),/timestamp/);
  }
  assert.throws(()=>run(rows,"2026-12-05T11:00:00.0000001Z"),/align/);
  assert.throws(()=>run(rows,start,67),/outside/);
  for(const n of [0,1.1,8785,"68",null])assert.throws(()=>run(rows,start,n),/Hours/);
});
test("invalid ticker, rate, size, shape, and heights",()=>{
  assert.throws(single({ticker:"SOL-USD"}),/market/);
  for(const rate of ["0x11","Infinity","NaN","1e99999","",3," 0.1"])assert.throws(single({rate}));
  assert.throws(()=>inspectFunding("€".repeat(1500000),"BTC-USD",start,1),/MiB/);
  for(const s of ["not json","null","[]",'{"historicalFunding":{}}'])assert.throws(()=>inspectFunding(s,"BTC-USD",start,1));
  for(const h of ["0","-1","3a","1.1",1])assert.throws(single({effectiveAtHeight:h}));
  assert.throws(()=>run([rows[0],{...rows[3],effectiveAtHeight:rows[0].effectiveAtHeight}]),/Non-increasing/);
  assert.equal(run([{...rows[0],effectiveAtHeight:"9007199254740992"},
    {...rows[1],effectiveAtHeight:"9007199254740993"}]).validComparisons,1);
});
