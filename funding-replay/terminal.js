// A bar is the first effective rate in a UTC hour, never a sum or an average.
// Every event remains addressable by block, including zeroes in a repeated hour.
function fundingTerminal(choose) {
  const canvas=$('ratePlot'), ctx=canvas.getContext('2d'), tip=$('rateTip')
  const range=$('scrubber'), button=$('play'), menu=$('pickMarket')
  const panels=Array.from(document.querySelectorAll('.desk details'))
  const icons={'BTC-USD':'@@UI:btc.svg@@','ETH-USD':'@@UI:eth.svg@@','SOL-USD':'@@UI:sol.svg@@'}
  const time=row=>row.at.slice(11,19)
  const rate=value=>(Number(value)>0?'+':'')+Number(value).toFixed(5).replace('-','−')
  const tone=value=>Number(value)>0?'gain':Number(value)<0?'loss':'flat'
  const add=(parent,tag,text)=>{
    const el=document.createElement(tag)
    if(text!=null)el.textContent=text
    parent.append(el)
    return el
  }
  let hours=[], index=0, item=0, timer, axis, ticker
  function pause(){
    clearInterval(timer)
    timer=null
    button.setAttribute('aria-pressed','false')
    button.setAttribute('aria-label','Play funding replay')
  }
  button.onclick=()=>{
    if(timer)return pause()
    button.setAttribute('aria-pressed','true')
    button.setAttribute('aria-label','Pause funding replay')
    if(index===hours.length-1)choose(0)
    timer=setInterval(()=>{
      choose(index+1)
      if(index===hours.length-1)pause()
    },1350)
  }
  range.oninput=()=>{pause();choose(+range.value)}
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()})
  window.addEventListener('pagehide',pause)
  $('inspectBlocks').onclick=()=>{
    pause()
    $('iRaw').open=true
    const pane=$('iRaw').closest('.focusHour')
    pane.focus({preventScroll:true})
    pane.scrollIntoView({block:'center'})
  }
  const active=()=>$('iMarket').querySelector('[aria-pressed=true]')
  function close(){
    menu.hidden=true
    active()?.setAttribute('aria-expanded','false')
    for(const p of panels)p.open=false
  }
  window.addEventListener('hashchange',()=>{pause();close();draw()})
  document.addEventListener('click',e=>{
    if(!e.target.closest('.marketChoice,.desk .pop') || e.target.closest('.menu a'))close()
  })
  document.addEventListener('keydown',e=>{
    if(e.key!=='Escape')return
    if(!menu.hidden)active().focus()
    for(const p of panels)if(p.open)p.querySelector('summary').focus()
    close()
  })
  for(const p of panels){
    p.querySelector('summary').addEventListener('click',()=>{if(!p.open)close()})
    p.addEventListener('focusout',e=>{if(e.relatedTarget&&!p.contains(e.relatedTarget))p.open=false})
  }
  function markets(names,switchTo){
    for(const name of names){
      const b=add($('iMarket'),'button')
      b.dataset.name=name
      const img=add(b,'img')
      img.src=icons[name];img.alt=''
      add(b,'span',name)
      add(b,'i').className='icon down'
      add(b,'small','PERP')
      b.onclick=()=>{
        if(ticker!==name){close();switchTo(name);return}
        if(!menu.hidden){close();return}
        close()
        menu.hidden=false
        b.setAttribute('aria-expanded','true')
        menu.firstElementChild.focus({preventScroll:true})
      }
      const option=add(menu,'button',name)
      option.onclick=()=>{close();switchTo(name);active().focus({preventScroll:true})}
    }
    menu.addEventListener('focusout',e=>{
      if(e.relatedTarget && !menu.contains(e.relatedTarget) && !active().contains(e.relatedTarget))close()
    })
  }
  function load(data,market){
    pause()
    hours=data
    ticker=market
    $('periodLabel').textContent=$('iWindow').selectedOptions[0].textContent+' · UTC'
    for(const b of $('iMarket').children){
      const on=b.dataset.name===ticker
      b.setAttribute('aria-pressed',String(on))
      if(on)b.setAttribute('aria-expanded','false')
      else b.removeAttribute('aria-expanded')
    }
    $('events').replaceChildren()
    hours.forEach((h,j)=>h.records.forEach((record,k)=>{
      const tr=add($('events'),'tr')
      tr.dataset.hour=j
      tr.dataset.event=k
      const select=add(add(tr,'td'),'button',time(record))
      select.setAttribute('aria-label',time(record)+' UTC, block '+record.height+', '+rate(record.bp)+' basis points')
      add(tr,'td',record.height)
      add(tr,'td',rate(record.bp)).className=tone(record.bp)
      tr.onclick=()=>{pause();choose(j,k)}
      tr.onpointerenter=e=>{if(!timer&&e.pointerType==='mouse')draw(j,k)}
      tr.onpointerleave=()=>draw()
    }))
  }
  function select(j,k){
    index=j;item=k
    const h=hours[j], rows=h.records, count=rows.length
    range.value=j
    range.parentElement.style.setProperty('--position',(j/(hours.length-1)*100)+'%')
    range.setAttribute('aria-valuetext',h.hour.slice(0,10)+' '+h.hour.slice(11,16)+' UTC, '+count+(count===1?' event':' events'))
    for(const row of $('events').rows){
      const on=Number(row.dataset.hour)===j, n=Number(row.dataset.event)
      row.classList.toggle('selected',on)
      row.classList.toggle('first',on&&n===0)
      row.classList.toggle('last',on&&n===count-1)
      row.querySelector('button').setAttribute('aria-pressed',String(on&&n===item))
    }
    if(count>1){
      const seconds=(Date.parse(rows.at(-1).at)-Date.parse(rows[0].at))/1000
      $('finding').textContent=count+' blocks · '+seconds.toFixed(3)+' s '+(count===2?'apart':'span')
      $('explain').textContent='Same UTC hour. Comparison held.'
    }else{
      $('finding').textContent=count?'Block '+rows[0].height:h.hour.slice(11,16)+' UTC · No event'
      $('explain').textContent=({empty:'No rate took effect this hour.',single:'One event in the first minute.',offset:'Late event. Comparison held.'})[h.state]
    }
    $('inspectBlocks').querySelector('span').textContent=count===0?'Inspect hour':count===1?'Inspect block':'Inspect blocks'
    draw()
  }
  function scale(){
    const values=hours.flatMap(h=>h.records.map(r=>Number(r.bp)))
    const low=Math.min(0,...values),high=Math.max(0,...values)
    const step=[.025,.05,.1,.2,.25,.5,1,2,5].find(s=>(high-low)/s<=8)||1
    const bottom=Math.floor(low/step-.2), top=Math.ceil(high/step+.2)
    return {step,bottom,top}
  }
  function draw(j=index,k=item){
    const w=canvas.clientWidth,h=canvas.clientHeight
    if(!w||!h||!hours.length)return
    const ratio=window.devicePixelRatio||1
    if(canvas.width!==Math.round(w*ratio))canvas.width=Math.round(w*ratio)
    if(canvas.height!==Math.round(h*ratio))canvas.height=Math.round(h*ratio)
    ctx.setTransform(ratio,0,0,ratio,0,0)
    ctx.clearRect(0,0,w,h)
    const {step,bottom,top}=scale(), compact=w<510
    const font=compact?Math.min(13,w/27):Math.max(14,Math.min(20,w/45))
    const left=Math.round(font*(step===.025?4.25:3.8)), right=w-2
    const inset=compact?0:font*.45, unit=(right-left-inset*1.35)/hours.length
    const start=font*.72, end=h-font*2.02
    const pos=n=>start+(top-n/step)*(end-start)/(top-bottom), zero=pos(0)
    const center=i=>left+inset+unit*(i+.5)
    axis={left:left+inset,unit}
    const line=(x,y,x2,y2,color,thickness=1)=>{
      ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x2,y2);ctx.strokeStyle=color;ctx.lineWidth=thickness;ctx.stroke()
    }
    ctx.font='500 '+font+'px Inter, sans-serif'
    ctx.textAlign='right';ctx.textBaseline='middle'
    for(let i=bottom;i<=top;i++){
      const y=pos(i*step)
      line(left-5,Math.round(y)+.5,right,Math.round(y)+.5,'#48485f')
      ctx.fillStyle='#c2c2d9'
      ctx.fillText((i>0?'+':'')+(i*step).toFixed(step===.025?3:2).replace('-','−'),left-font*.83,y)
    }
    line(left,start,left,end,'#666681')
    ctx.font='500 '+font+'px "IBM Plex Mono",monospace'
    ctx.textAlign='center'
    hours.forEach((slot,i)=>{
      const x=center(i), y=end+font*1.17
      if(i===j){
        ctx.fillStyle='#493971'
        ctx.beginPath();ctx.roundRect(x-Math.min(unit*.46,font*1.24),y-font*.75,Math.min(unit*.92,font*2.48),font*1.47,Math.min(8,font*.35));ctx.fill()
      }
      ctx.fillStyle=i===j?'#fff':'#c3c3db'
      ctx.fillText(slot.hour.slice(11,13),x,y)
      if(!slot.records.length){
        line(x-unit*.1,zero+7,x+unit*.1,zero+7,'#78788e',1.5)
        return
      }
      const value=Number(slot.records[0].bp)
      if(value===0){
        ctx.fillStyle='#b0b0ca';ctx.beginPath();ctx.arc(x,zero,2.6,0,2*Math.PI);ctx.fill()
        return
      }
      ctx.fillStyle=value>0?'#51d9a5':'#fc527f'
      const dy=pos(value)-zero
      ctx.fillRect(x-unit*.43,zero,unit*.86,dy)
      // Keep subpixel rates visible with an end mark, without changing bar lengths.
      if(Math.abs(dy)<4){
        const yEnd=zero+Math.sign(dy)*Math.max(2.3,Math.abs(dy))
        line(x-unit*.43,yEnd,x+unit*.43,yEnd,value>0?'#57ecb8':'#ff6793',2.25)
      }
    })
    line(left-4,zero,right,zero,'#f6f5ff',1.55)
    const record=hours[j].records[k], x=center(j),y=pos(Number(record?.bp||0))
    ctx.setLineDash([2,7]);ctx.lineCap='round'
    line(x,start,x,end,'#c1adff',2)
    ctx.setLineDash([]);ctx.lineCap='butt'
    if(record){
      ctx.beginPath();ctx.arc(x,y,compact?4:6,0,Math.PI*2)
      ctx.fillStyle=Number(record.bp)<0?'#ff527d':Number(record.bp)>0?'#48dfb2':'#a49cff'
      ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=2;ctx.stroke()
    }
    tip.firstElementChild.textContent=(record?time(record):hours[j].hour.slice(11,16))+' UTC'
    tip.lastElementChild.textContent=record?rate(record.bp)+' bp':'No event'
    tip.lastElementChild.className=record?tone(record.bp):'flat'
    const gap=Math.min(unit*.6,40),tw=tip.offsetWidth,th=tip.offsetHeight
    const tx=x+tw+gap<=w?x+gap:x-tw-gap
    tip.style.left=Math.max(0,Math.min(w-tw,tx))+'px'
    tip.style.top=Math.min(end-th-4,Math.max(0,y-th*.68))+'px'
  }
  const locate=e=>Math.min(hours.length-1,Math.max(0,Math.floor((e.offsetX-axis.left)/axis.unit)))
  canvas.onpointermove=e=>{if(axis&&!timer&&e.pointerType==='mouse'){if(e.offsetX>=axis.left)draw(locate(e),0);else draw()}}
  canvas.onpointerleave=()=>draw()
  canvas.onclick=e=>{if(axis&&e.offsetX>=axis.left){pause();choose(locate(e))}}
  new ResizeObserver(()=>draw()).observe(canvas)
  document.fonts.ready.then(()=>draw())
  return {markets,load,select,pause}
}
