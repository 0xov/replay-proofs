// Presentation only. The replay, depth readings and crash log use the embedded fixtures.
;(() => {
  'use strict'
  const {depth, recovery} = JSON.parse($('data').textContent)
  const one = selector => document.querySelector(selector)
  const add = (parent, tag, value) => {
    const el = document.createElement(tag)
    if (value != null) el.textContent = value
    parent.append(el)
    return el
  }

  // Full UTC times sit beside horizontal bars on narrow screens.
  function labelDepth() {
    const market = one('#dMarket [aria-pressed=true]').textContent
    const snapshots = depth.markets[market]
    Array.from($('dChart').children).forEach((button, i) => {
      const iso = snapshots[i].fetchedAt
      const stamp = button.querySelector('time')
      stamp.dateTime = iso
      stamp.textContent = iso.slice(11, 19)
      button.dataset.number = i + 1
      button.setAttribute('aria-label', 'Snapshot ' + (i + 1) + '. ' + button.getAttribute('aria-label'))
      for (const bar of button.querySelectorAll('i')) {
        bar.style.setProperty('--depth', bar.style.height)
        bar.style.removeProperty('height')
      }
    })
    $('dTitle').textContent = market + ' · Depth in USD · UTC'
    labelComparison()
  }
  function labelComparison() {
    const current = one('#dChart [aria-pressed=true]')
    const n = current.dataset.number
    const first = one('#dChart time').textContent
    const selected = current.querySelector('time').textContent
    $('dWhen').textContent = n === '1' ? 'Snapshot 1 · ' + first + ' UTC' : 'Snapshot 1 vs ' + n + ' · ' + selected + ' UTC'
    const headers = $('dWhich').parentElement.cells
    headers[1].textContent = first
    headers[2].textContent = selected
    $('dWhich').textContent = 'Book · UTC'
  }
  labelDepth()
  $('dMarket').addEventListener('click', e => { if (e.target.closest('button')) labelDepth() })
  $('dChart').addEventListener('click', labelComparison)

  // Keep the selected case and its JSON download separate from the pooled tests.
  const exportButton = $('export')
  exportButton.textContent = 'Export selected replay ↓'
  const about = one('#replay > .caption')
  about.classList.add('between')
  about.append(exportButton)
  const benchmark = one('#replay .benchmark')
  const title = benchmark.querySelector('h2')
  function labelThreshold() {
    title.textContent = 'All three markets at ' + $('limit').selectedOptions[0].textContent
    $('denominator').textContent = 'Only gaps with a reading on both sides count toward false and missed alerts. The six boundary hours count toward restoration only.'
  }
  labelThreshold()
  $('limit').addEventListener('change', labelThreshold)
  $('reset').addEventListener('click', labelThreshold)
  const results = document.createElement('table')
  results.id = 'pooledResults'
  results.setAttribute('aria-label', 'Single-hour tests across BTC, ETH and SOL')
  const head = results.createTHead().insertRow()
  for (const name of ['Test', 'Sample', 'Count']) add(head, 'th', name).scope = 'col'
  const body = results.createTBody()
  for (const [id, name, sample] of [
    ['recovered', 'Restored', 'All omissions'],
    ['falseCount', 'False alerts', 'Interior gaps'],
    ['missedCount', 'Missed alerts', 'Interior gaps'],
    ['crossings', 'Crossings', 'Hourly changes']
  ]) {
    const tr = body.insertRow()
    add(tr, 'th', name).scope = 'row'
    tr.insertCell().textContent = sample
    tr.insertCell().append($(id))
  }
  benchmark.querySelector('.summary').replaceWith(results)

  // One event ID is shared by both deliveries. Counts come from each run's disk state.
  one('#restart .intro h1').textContent = 'SQLite crash test · BTC-USD'
  one('#restart .intro p').textContent = 'Run 4 stopped after saving an alert but before confirming it. Run 5 retried the same alert. Select a run to inspect the saved records.'
  const trace = document.createElement('div')
  trace.id = 'retryTrace'
  add(trace, 'h3', 'Event ID shared by runs 4 and 5')
  add(trace, 'code', recovery.retriedEventId).id = 'retryId'
  one('#restart .readout').append(trace)
  const comparison = document.createElement('table')
  comparison.createCaption().textContent = 'Totals after each run'
  comparison.id = 'retryCompare'
  const row = comparison.createTHead().insertRow()
  for (const label of ['Run', 'Pending', 'Appended', 'Unique']) add(row, 'th', label).scope = 'col'
  const log = comparison.createTBody()
  for (const [i, action] of [[3, '4 · Save'], [4, '5 · Retry']]) {
    const run = recovery.stages[i]
    const tr = log.insertRow()
    add(tr, 'th', action).scope = 'row'
    for (const key of ['pending', 'naiveEffects', 'uniqueEffects']) tr.insertCell().textContent = run[key]
  }
  $('nextRun').parentElement.before(comparison)
  // Delegation runs after the current step handler, including when inserted before it.
  $('restart').addEventListener('click', e => {
    if (e.target === $('backRun') && $('backRun').disabled) $('nextRun').focus()
  })
  for (const id of ['stages', 'dChart', 'iRail']) {
    const group = $(id)
    group.addEventListener('keydown', event => {
      if (event.altKey || event.metaKey || event.ctrlKey) return
      const buttons = Array.from(group.children)
      const i = buttons.indexOf(event.target)
      if (i < 0) return
      const last = buttons.length - 1
      const next = {Home:0, End:last, ArrowUp:i-1, ArrowLeft:i-1, ArrowDown:i+1, ArrowRight:i+1}[event.key]
      if (!Number.isInteger(next)) return
      event.preventDefault()
      const target = buttons[Math.max(0, Math.min(last, next))]
      target.focus()
      target.click()
    })
  }
})()
