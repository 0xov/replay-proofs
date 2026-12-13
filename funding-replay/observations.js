// Display only pinned outputs. No automatic requests.
;(() => {
  'use strict'
  const {incident,depth} = JSON.parse($('data').textContent)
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
  const state={single:'One event in the first minute.',empty:'No event took effect during this hour. The next change spans a gap.',multiple:'Different blocks share this hour. Keep both timestamps and withhold an hourly comparison.',offset:'One event took effect after the first minute. The hourly rule leaves this interval open.'}
  function showHour(){
    const h=incident[$('iWindow').value][market].hours[hour]
    select('iRail',hour)
    $('iWhen').textContent=stamp(h.hour)+' UTC'
    let hint=state[h.state]
    if(h.records.length>1){
      const a=h.records[0], b=h.records.at(-1)
      const d=(Date.parse(b.at)-Date.parse(a.at))/1000
      hint=h.records.length+' events over '+n(d,3)+' seconds. The rate changed by '+n(Number(b.bp)-Number(a.bp),5)+' bp from the first to the last. Each event retains its own block height.'
    }
    $('iHint').textContent=hint
    grid('iRows',h.records.length?h.records.map(row=>[row.at.slice(11,-1),row.height,n(row.bp,5)]):[['No record','—','—']])
  }
  function showWindow(){
    const d=incident[$('iWindow').value][market]
    $('iCounts').textContent=d.count+' rows  /  '+d.empty+' empty hours  /  '+d.multiple+' with multiple events'
    $('iMain').textContent=d.empty?'Twelve records, three empty hours':'Twelve hours with one record each'
    $('iLead').textContent=d.empty?'The dYdX archive shows several events in the same hour during the October 2025 outage. Check 23:00 UTC. Two of those records are just over two minutes apart.':$('iWindow').value==='lag'?'dYdX reported Indexer lag on April 17. The historical timestamps look regular. That tells us nothing about when the data first reached a client.':'This 12-hour window starts at the same time of day as the outage sample, one week '+($('iWindow').value==='prior'?'earlier.':'later.')+' Every event falls within the first minute of its hour.'
    $('iTitle').textContent=market+' · Events by UTC hour'
    $('iRail').replaceChildren()
    d.hours.forEach((h,j)=>{
      const b=cell($('iRail'),'button')
      b.dataset.kind=h.state
      b.onclick=()=>{hour=j;showHour()}
      b.setAttribute('aria-label',stamp(h.hour)+' UTC, '+h.records.length+' events')
      cell(b,'span',h.records.length).className='count'
      const bar=cell(b,'b')
      for(let k=0;k<Math.max(1,h.records.length);k++)cell(bar,'i')
      cell(b,'span',h.hour.slice(11,13))
    })
    showHour()
    const all=d.allowed===11
    const singleton=new Set(d.hours.filter(h=>h.records.length===1).map(h=>h.records[0].at))
    const adjacent=d.pairs.filter(p=>singleton.has(p.start)&&singleton.has(p.end)&&
      Math.floor(Date.parse(p.end)/3600000)-Math.floor(Date.parse(p.start)/3600000)===1)
    const looseCount=adjacent.filter(p=>p.triggered).length
    grid('iCompare',[['Read successive rows',d.pairs.length,d.flags],['Require all 12 hours',all?11:0,all?d.flags:0],['One per adjacent hour',adjacent.length,looseCount],['Also within first minute',d.allowed,d.flags-d.held]])
    grid('iPairs',d.pairs.map(p=>[compact(p.start),compact(p.end),n(p.change,5),p.allowed?(p.triggered?'Alert':'Below limit'):(p.triggered?'Held':'Ineligible')]))
    $('iRule').textContent=all?'All eleven changes meet the timing rule. All four approaches agree.':
       'Reading successive rows would trigger '+d.flags+' alerts. The first-minute rule keeps '+(d.flags-d.held)+' and holds '+d.held+' for review. Rejecting the whole file would discard the usable intervals too.'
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
  marketTabs('iMarket',name=>{market=name;showWindow()})
  marketTabs('dMarket',name=>{book=name;showBook()})
  showWindow()
  showBook()
})()
