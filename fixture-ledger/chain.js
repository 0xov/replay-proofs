// Read public Devnet records only on explicit request. Never send a forecast or local edit.
(() => {
  'use strict'
  const txid='2zgz8yYRn24fQ2Ame14yA3SSQWv6JcV4pSWjnjU1aJ2ganQXxmoYBAgMJJRBdo7LvYVZz938ccuCh1qgvr74YNaL'
  const publisher='8sD6G1SWqUKQHZECqc8hS54a4XkjfgErrg7QtfYUyXwe'
  const genesis='EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG'
  const slot=532239333, time=1797072819
  const endpoint='https://api.devnet.solana.com/'
  const check=(ok,message)=>{if(!ok)throw new Error(message)}
  const offline='Live status unavailable. Try the Explorer or the Python check.'
  async function rpc(method,params,signal){
    const reply=await fetch(endpoint,{
      method:'POST',mode:'cors',credentials:'omit',referrerPolicy:'no-referrer',
      redirect:'error',cache:'no-store',signal,
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({jsonrpc:'2.0',id:1,method,params})
    })
    check(reply.ok,offline)
    const data=await reply.json()
    check(data?.jsonrpc==='2.0'&&data.id===1&&!data.error&&data.result!=null,offline)
    return data.result
  }
  async function observe(fixture,manifest,verify,transport=rpc){
    const proof=await verify(fixture,manifest)
    check(proof?.ok===true && proof.transactionId===txid&&proof.publisher===publisher,'Signed forecast did not match.')
    const wire=btoa(String.fromCharCode(1)+atob(fixture.signatureBase64)+atob(fixture.messageBase64))
    const control=new AbortController()
    const timeout=setTimeout(()=>control.abort(),12500)
    const call=(method,params)=>transport(method,params,control.signal)
    try{
      check(await call('getGenesisHash',[])===genesis,'Unexpected network.')
      const tx=await call('getTransaction',[txid,{commitment:'finalized',encoding:'base64',maxSupportedTransactionVersion:0}])
      check(tx?.version==='legacy'&&tx.transaction?.[1]==='base64'&&tx.transaction[0]===wire,'Transaction bytes differ.')
      check(tx.slot===slot&&tx.meta?.err===null&&tx.meta.fee===5000,'Transaction result differs.')
      check(tx.blockTime===time,'Block time is missing or differs.')
      const result=await call('getSignatureStatuses',[[txid],{searchTransactionHistory:true}])
      const status=result?.value?.[0]
      check(result?.value?.length===1&&status?.slot===slot&&Number.isSafeInteger(result?.context?.slot)&&result.context.slot>=slot,'Signature status is unavailable or inconsistent.')
      check(status.confirmationStatus==='finalized'&&status.confirmations===null&&status.err===null&&
        (status.status===undefined||JSON.stringify(status.status)==='{"Ok":null}'),'Finalized success not confirmed.')
      check(await call('getBlockTime',[slot])===time,'Block time could not be confirmed.')
      return {txid,slot,blockTime:time,publisher,commitment:'finalized',feeLamports:tx.meta.fee}
    }finally{clearTimeout(timeout)}
  }
  const api=Object.freeze({observe,txid,publisher,slot,time,offline})
  if(typeof module!=='undefined'&&module.exports)module.exports=api
  else globalThis.FixtureChain=api
})()
