// Display only pinned outputs. No automatic requests.
;(() => {
  'use strict'
  const {incident,depth,raw} = JSON.parse($('data').textContent)
  let market='SOL-USD', hour=3, book='SOL-USD', sample=5
  const compact=x=>x.slice(11,19)
  const cell=(parent,tag,text)=>{
    const el=document.createElement(tag)
    if(text!=null)el.textContent=text
    parent.append(el)
    return el
  }
  const grid=(id,lines)=>{
    const tbody=$(id)
    tbody.replaceChildren()
    for(const line of lines){
      const row=cell(tbody,'tr')
      line.forEach(value=>cell(row,'td',value))
    }
  }
  const n=(v,k=2)=>Number(v).toLocaleString('en-US',{minimumFractionDigits:k,maximumFractionDigits:k})
  const money=v=>n(v,0)
  const stamp=x=>new Date(x).toLocaleString('en-GB',{timeZone:'UTC',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
  const select=(id,i)=>Array.from($(id).children).forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)))
  function marketTabs(id,fn){
    for(const name of markets){
      const btn=cell($(id),'button',name)
      btn.onclick=()=>{select(id,markets.indexOf(name));fn(name)}
    }
    select(id,markets.indexOf('SOL-USD'))
  }
  let combined=false
  const hh=h=>h.hour.slice(11,13)
  const terminal = fundingTerminal((index, row=0)=>{
    hour=index
    showHour(row)
  })
  function showHour(row=0){
    const key=$('iWindow').value, h=incident[key][market].hours[hour]
    terminal.select(hour,row)
    select('iRail',hour)
    $('iWhen').textContent=stamp(h.hour)+' UTC'
    const count=h.records.length
    $('iN').textContent=count+(count===1?' event':' events')
    const hint=$('iHint')
    hint.replaceChildren()
    hint.dataset.state=h.state
    if(count>1){
      const a=h.records[0], b=h.records.at(-1)
      const secs=(Date.parse(b.at)-Date.parse(a.at))/1000
      const diff=Number(b.bp)-Number(a.bp)
      cell(hint,'strong',n(secs,3)+' s')
      cell(hint,'span',(diff>0?'+':'')+n(diff,5)+' bp')
      cell(hint,'p','Hourly comparison held. '+(count===2?'Both events fall':'All '+count+' events fall')+' in the same UTC hour.'+(count>2?' Change shown from first to last.':''))
    }else{
      cell(hint,'strong',({empty:'Empty hour',single:'On time',offset:'Late in hour'})[h.state])
      cell(hint,'p',({empty:'No rate took effect. A change across this gap would span more than one hour.',single:'One event in the first minute. An hourly pair also requires an eligible adjacent hour.',offset:'This event falls outside the first minute. The strict rule skips this hour.'})[h.state])
    }
    grid('iRows',count?h.records.map(r=>[r.at.slice(11,-1),r.height,n(r.bp,5)]):[['No record','—','—']])
    $('iSource').textContent=JSON.stringify(h.records.map(r=>raw[market+'/'+r.height]),null,2)
    $('iFile').href='https://github.com/0xov/replay-proofs/blob/main/funding-replay/incident/'+key+'-'+market+'-24.json'
  }
  function showStats(){
    const series=incident[$('iWindow').value]
    const totals=[[0,0],[0,0],[0,0],[0,0]]
    for(const ticker of combined?markets:[market]){
      const d=series[ticker]
      const single=new Set(d.hours.filter(h=>h.records.length===1).map(h=>h.records[0].at))
      const adjacent=d.pairs.filter(p=>single.has(p.start)&&single.has(p.end)&&
        Math.floor(Date.parse(p.end)/3600000)-Math.floor(Date.parse(p.start)/3600000)===1)
      const sets=[[d.pairs.length,d.flags],d.empty===0?[d.pairs.length,d.flags]:[0,0],
          [adjacent.length,adjacent.filter(p=>p.triggered).length],[d.allowed,d.flags-d.held]]
      sets.forEach((a,i)=>a.forEach((v,j)=>totals[i][j]+=v))
    }
    const labels=['Successive rows','All 12 hours required','One per adjacent hour','Also in first minute']
    grid('iCompare',totals.map(([pairs,alerts],i)=>[labels[i],pairs,alerts,totals[0][1]-alerts]))
    $('iScope').firstElementChild.textContent=market
    select('iScope',Number(combined))
    $('iRule').textContent='Absolute change ≥ 0.10 bp · '+(combined?'BTC, ETH and SOL':market)
  }
  Array.from($('iScope').children).forEach((b,j)=>b.onclick=()=>{combined=Boolean(j);showStats()})
  const windows={prior:'3 Oct',outage:'10 Oct',next:'17 Oct',lag:'17 Apr'}
  function showWeeks(){
    const chosen=$('iWindow').value
    const matrix=$('iWeeks')
    matrix.replaceChildren()
    const labels=cell(matrix,'div')
    cell(labels,'span','Start')
    incident[chosen][market].hours.forEach(h=>cell(labels,'span',hh(h)))
    cell(labels,'span','Empty')
    for(const key of Object.keys(windows)){
      if(key==='lag'&&chosen!=='lag')continue
      const sample=incident[key][market]
      const b=cell(matrix,'button')
      b.setAttribute('aria-pressed',String(key===chosen))
      b.setAttribute('aria-label',windows[key]+(key==='lag'?' 2026':' 2025')+', '+sample.empty+' empty hours')
      cell(b,'span',windows[key])
      sample.hours.forEach(h=>cell(b,'span',h.records.length).dataset.kind=h.state)
      cell(b,'b',sample.empty)
      b.onclick=()=>{$('iWindow').value=key;showWindow();matrix.querySelector('[aria-pressed=true]').focus({preventScroll:true})}
    }
  }
  function showWindow(){
    const key=$('iWindow').value,d=incident[key][market]
    terminal.load(d.hours,market)
    $('iMain').textContent=market
    $('iChartTitle').textContent=({outage:'Outage',prior:'Week before',next:'Week after',lag:'Indexer lag'})[key]+' · Events per hour'
    const start=d.hours[0].hour.slice(11,16)
    const end=new Date(Date.parse(d.hours.at(-1).hour)+3600000).toISOString().slice(11,16)
    $('iSpan').textContent=start+' – '+end+' UTC'
    $('iCounts').textContent=d.count+' events · '+(12-d.empty)+' of 12 hours covered · '+d.empty+' empty'
    $('iTicker').textContent=market
    $('iLead').textContent=key==='lag'?'April 2026 is a separate Indexer lag sample. Effective times cannot show when a client first saw a record.':'Each week has 12 records. An empty hour tells us when no rate took effect. It does not prove that a payment was missed.'
    $('iRail').replaceChildren()
    d.hours.forEach((h,j)=>{
      const b=cell($('iRail'),'button')
      b.dataset.kind=h.state
      b.onclick=()=>{terminal.pause();hour=j;showHour()}
      b.setAttribute('aria-label',stamp(h.hour)+' UTC, '+h.records.length+' events')
      const bar=cell(b,'b')
      for(let k=0;k<Math.max(1,h.records.length);k++)cell(bar,'i')
      cell(bar,'span',h.records.length).className='count'
      cell(b,'span',hh(h))
    })
    showHour()
    showWeeks()
    showStats()
    $('iLog').textContent=market+' · '+d.pairs.length+' consecutive changes'
    grid('iPairs',d.pairs.map(p=>[compact(p.start),compact(p.end),n(p.change,5),p.allowed?(p.triggered?'Alert':'Below limit'):(p.triggered?'Held':'Ineligible')]))
  }
  function showBookRow(){
    const rows=depth.markets[book],v=rows[sample],first=rows[0]
    const change=k=>n(v[k],2)+'%'
    select('dChart',sample)
    $('dWhen').textContent=compact(v.fetchedAt)+' UTC · '+book
    $('dText').textContent=sample?'Compared with the first snapshot, bid depth changed by '+change('bidChangePct')+' and ask depth by '+change('askChangePct')+'.':'The first snapshot is the reference for both sides. Select a later pair of bars to compare.'
    grid('dValues',[['Bid depth',money(first.bidUsd),money(v.bidUsd),change('bidChangePct')],['Ask depth',money(first.askUsd),money(v.askUsd),change('askChangePct')],['Spread, bp',n(first.spreadBps,3),n(v.spreadBps,3),n(v.spreadBps-first.spreadBps,3)],['Mid, USD',n(first.mid,3),n(v.mid,3),n(v.mid-first.mid,3)]])
  }
  function showBook(){
    const rows=depth.markets[book]
    const maximum=Math.max(...rows.flatMap(x=>[x.bidUsd,x.askUsd]))
    $('dChart').replaceChildren()
    rows.forEach((r,i)=>{
      const b=cell($('dChart'),'button')
      b.setAttribute('aria-label',compact(r.fetchedAt)+' UTC. Bids '+money(r.bidUsd)+' USD. Asks '+money(r.askUsd)+' USD.')
      b.onclick=()=>{sample=i;showBookRow()}
      const bar=cell(b,'b')
      for(const v of [r.bidUsd,r.askUsd])cell(bar,'i').style.height=(v/maximum*100)+'%'
      cell(b,'time',compact(r.fetchedAt).slice(3))
    })
    $('dMain').textContent=book==='SOL-USD'?'Same spread, half the bid depth':book+' order book depth'
    $('dLead').textContent=book==='SOL-USD'?'Compare the first and sixth SOL snapshots. The best bid and ask were identical in both. The value of bids within 10 basis points of the midpoint fell by 52.18%.':'Each pair of bars shows the value of bids and asks within 10 basis points of the midpoint. Select a snapshot to compare with the first reading.'
    $('dTitle').textContent=book+' · Depth in USD · 11:39–11:42 UTC'
    showBookRow()
  }
  if(new URLSearchParams(location.search).get('period')==='prior')$('iWindow').value='prior'
  $('iWindow').onchange=showWindow
  terminal.markets(markets,name=>{market=name;showWindow()})
  marketTabs('dMarket',name=>{book=name;showBook()})
  showWindow()
  showBook()
})()
