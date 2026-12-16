// Separate experiments do not change the original single-hour replay or its exports.
;(() => {
  const {prior,holdoutSha,example}=JSON.parse($('data').textContent)
  const label={masked:'Missed alert',false:'False alert',quiet:'Neither flags',corroborated:'Both flag',edge:'Boundary gap'}
  const names={prior:'28 Nov – 5 Dec',recent:'5 Dec – 12 Dec'}
  const windows={prior,recent:rows}
  function cases(group,n){
    return markets.flatMap(m=>{
      const points=windows[group][m], values=points.map(bp)
      return points.slice(0,169-n).map((point,i)=>{
        const l=Math.max(0,i-1),r=Math.min(167,i+n)
        const legs=values.slice(l,r).map((v,j)=>values[l+j+1]-v)
        const count=legs.filter(x=>Math.abs(x)>=10000).length
        const span=i>0&&i+n<168?values[r]-values[l]:null
        const kind=span==null?'edge':Math.abs(span)>=10000?(count?'corroborated':'false'):(count?'masked':'quiet')
        return {market:m,week:group==='recent'?'reference':'holdout',gapHours:n,index:i,
                start:point.hour,kind,bridgeBp:fmt(span),legCrossings:count,legsBp:legs.map(fmt)}
      })
    })
  }
  const experiments={}
  for(const key in windows)experiments[key]=Object.fromEntries([1,2,4].map(n=>[n,cases(key,n)]))
  let group='prior',n=1,choice=0
  const currentList=()=>experiments[group][n]
  const short=t=>t.slice(0,16).replace('T',' ')+' UTC'
  function show(i){
    const list=currentList(),selected=list[i]
    if(!selected)return
    choice=i
    const btn=$('heatmap').querySelector('[aria-pressed=true]')
    if(btn)btn.setAttribute('aria-pressed','false')
    $('heatmap').querySelector('[data-index="'+i+'"]').setAttribute('aria-pressed','true')
    const x=selected
    const title=x.market+' · '+short(x.start)+' · '+label[x.kind]
    $('gapRange').value=i
    $('gapRange').setAttribute('aria-valuetext',title)
    const heading=document.createElement('b'),line=document.createElement('p')
    heading.textContent=title
    const delta=s=>signed(Number(s.replace('.','')))
    const bridge=x.bridgeBp===null?'Only one side of the gap is visible.':(n+1)+'-hour change '+delta(x.bridgeBp)+' bp.'
    line.textContent=bridge+' Hourly changes after recovery '+x.legsBp.map(delta).join(' / ')+' bp.'
    $('caseDetail').replaceChildren(heading,line)
  }
  function next(kind){
    const a=currentList()
    for(let j=1;j<=a.length;j++){
      const i=(choice+j)%a.length
      if(a[i].kind===kind){show(i);return}
    }
  }
  function paint(){
    const list=currentList()
    for(const b of $('length').children)b.setAttribute('aria-pressed',Number(b.dataset.size)===n)
    for(const k in windows){
      const a=experiments[k][n],button=$(k+'Week')
      const counts=t=>a.filter(x=>x.kind===t).length
      button.setAttribute('aria-pressed',k===group)
      button.innerHTML='<span class="weekTitle">'+names[k]+' · '+(k==='prior'?'Holdout':'Original')+'</span><p><span><b>'+counts('false')+'</b> false</span> <span><b>'+counts('masked')+'</b> missed</span></p><small>Out of '+(a.length-6)+' interior gaps</small>'
    }
    $('heatTitle').textContent=names[group]+' · '+list.length+' gap experiments'
    $('heatSub').textContent='Each square is one possible start. Select a tile or use the slider.'
    const heat=$('heatmap');heat.replaceChildren()
    let line=null
    for(const [i,x] of list.entries()){
      if(x.index===0){
        line=document.createElement('div');line.className='gridRow'
        const h=document.createElement('b');h.textContent=x.market.split('-')[0]
        line.append(h);heat.append(line)
      }
      const b=document.createElement('button')
      b.dataset.kind=x.kind;b.dataset.index=i;b.tabIndex=-1
      b.title=x.market+' · '+short(x.start)+' · '+label[x.kind]
      b.setAttribute('aria-label',b.title);b.onclick=()=>show(i)
      line.append(b)
    }
    $('gapRange').max=list.length-1
    $('note').textContent='1,008 source rows · 0 observed gaps · 3,000 simulated omissions across both weeks.'
    show(list.findIndex(x=>x.kind==='masked'))
  }
  for(const k in windows)$(k+'Week').onclick=()=>{group=k;paint()}
  for(const b of $('length').children)b.onclick=()=>{n=Number(b.dataset.size);paint()}
  $('nextFalse').onclick=()=>next('false')
  $('nextMasked').onclick=()=>next('masked')
  $('gapRange').oninput=e=>show(Number(e.target.value))
  function save(file,data){
    const a=document.createElement('a')
    a.download=file+'.json'
    a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'}))
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
  }
  $('saveStudy').onclick=()=>save('funding-study',{holdoutSha,thresholdBp:'0.10',experiments})
  let report=null,serial=0
  function message(title,desc='',body='',error=false){
    $('fileFlag').textContent=error?'Check stopped':report?'Local result':'Local file only'
    $('fileFlag').className=error||report?.missingCount?'tag':'tag ok'
    $('fileVerdict').textContent=title
    $('fileDesc').textContent=desc
    $('fileDetail').textContent=body
    $('saveFile').disabled=!report
  }
  function run(){
    serial++
    report=null
    try{
      const start=$('startHour').value
      if(!start)throw new Error('Select the first hour in UTC.')
      report=inspectFunding($('paste').value,$('ticker').value.trim(),start+'Z',Number($('duration').value))
      const r=report
      const missing=r.missingHours
      message(missing.length?(missing.length===1?'One missing hour':missing.length+' missing hours'):'Complete window',
        r.market+' · '+r.observedHours+' of '+r.hours+' expected hours present. '+r.duplicatesIgnored+' duplicates ignored.',
        r.validComparisons+' valid hourly comparisons\n'+r.withheldComparisons+' withheld comparisons'+(missing.length?'\n\nMissing UTC hours\n'+missing.slice(0,64).join('\n')+(missing.length>64?'\n… export for full list':''):''))
    }catch(err){report=null;message('Cannot verify this file',err.message,'',true)}
  }
  function edit(){serial++;report=null;message('Ready to check','Confirm your market, start time and number of hours.')}
  for(const id of ['duration','ticker','paste','startHour'])$(id).addEventListener('input',edit)
  function loadExample(mode){
    const page=JSON.parse(JSON.stringify(example))
    const j=page.historicalFunding.findIndex(x=>x.effectiveAt.startsWith('2026-12-12T05:'))
    if(mode==='omit')page.historicalFunding.splice(j,1)
    if(mode==='bad')page.historicalFunding.push({...page.historicalFunding[j],rate:'0.123'})
    $('ticker').value='BTC-USD';$('duration').value=24;$('startHour').value='2026-12-11T11:00'
    $('paste').value=JSON.stringify(page,null,2);$('file').value='';run()
  }
  $('open').onclick=()=>$('file').click()
  $('file').onchange=async e=>{
    const file=e.target.files[0];if(!file)return
    edit();const id=serial
    $('paste').value='';$('file').value=''
    try{
      if(file.size>4194304)throw new Error('Choose a file of 4 MiB or less.')
      const value=await file.text()
      if(id!==serial)return
      $('paste').value=value;run()
    }catch(err){if(id===serial)message('File not read',err.message,'',true)}
  }
  $('clear').onclick=()=>{$('paste').value='';$('file').value='';edit()}
  for(const id of ['pristine','omit','bad'])$(id).onclick=()=>loadExample(id)
  $('run').onclick=run
  $('saveFile').onclick=()=>{if(report)save('funding-window',report)}
  function route(){
    const hash=location.hash.slice(1),tab=['replay','stress','inspect','restart','incident','depth'].includes(hash)?hash:new URLSearchParams(location.search).has('hour')?'replay':'incident'
    for(const el of document.querySelectorAll('header.desk a[data-page]')){
      const name=el.hash.slice(1)
      $(name).hidden=name!==tab
      if(name===tab)el.setAttribute('aria-current','page')
      else el.removeAttribute('aria-current')
    }
    if(tab==='stress'&&!$('heatmap').children.length)paint()
    if(tab==='replay')draw()
    window.scrollTo(0,0)
  }
  loadExample('omit');route()
  window.addEventListener('hashchange',route)
})()
