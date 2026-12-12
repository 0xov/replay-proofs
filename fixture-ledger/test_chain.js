'use strict'
const test=require('node:test')
const assert=require('node:assert/strict')
const C=require('./chain')
const signature=require('./signed')
const sample=require('./devnet.json')
const manifest=require('./manifest.json')
function data(){
  return {
    getGenesisHash:'EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG',
    getTransaction:{version:'legacy',slot:C.slot,blockTime:C.time,meta:{err:null,fee:5000},
      transaction:[btoa(String.fromCharCode(1)+atob(sample.signatureBase64)+atob(sample.messageBase64)),'base64']},
    getSignatureStatuses:{context:{slot:C.slot+20},value:[{confirmationStatus:'finalized',slot:C.slot,confirmations:null,err:null,status:{Ok:null}}]},
    getBlockTime:C.time
  }
}
const run=(responses,doc=manifest)=>C.observe(sample,doc,signature.verify,async (method,params)=>{
  if(method==='getTransaction')assert.equal(params[0],C.txid)
  if(method==='getSignatureStatuses')assert.deepEqual(params[0],[C.txid])
  assert.ok(!JSON.stringify(params).includes('fixtures'))
  return responses[method]
})
test('accepts the pinned public transaction and consistent finality',async ()=>{
  const result=await run(data())
  assert.equal(result.commitment,'finalized')
  assert.equal(result.slot,C.slot)
})
for(const [name,mutate] of [
  ['wrong network',d=>d.getGenesisHash='mainnet'],
  ['no confirmed transaction',d=>d.getTransaction=null],
  ['changed bytes',d=>d.getTransaction.transaction[0]+='A'],
  ['changed fee',d=>d.getTransaction.meta.fee=10],
  ['missing metadata',d=>delete d.getTransaction.meta],
  ['failed transaction',d=>d.getTransaction.meta.err='fail'],
  ['different transaction slot',d=>d.getTransaction.slot++],
  ['inconsistent time',d=>d.getBlockTime++],
  ['unavailable block time',d=>d.getTransaction.blockTime=null],
  ['unfinalized',d=>d.getSignatureStatuses.value[0].confirmationStatus='confirmed'],
  ['failed status',d=>d.getSignatureStatuses.value[0].err='failed'],
  ['contradictory status',d=>d.getSignatureStatuses.value[0].status={Err:'failure'}],
  ['missing status',d=>d.getSignatureStatuses.value=[null]],
  ['stale context',d=>d.getSignatureStatuses.context.slot=C.slot-1],
  ['mismatching status slot',d=>d.getSignatureStatuses.value[0].slot++]
]){
  test('withholds confirmation on '+name,async()=>{const d=data();mutate(d);await assert.rejects(run(d))})
}
test('invalid local data stops before any request',async()=>{
  let called=false
  await assert.rejects(C.observe(sample,{...manifest,model:'revised'},signature.verify,async()=>{called=true}))
  assert.equal(called,false)
})
