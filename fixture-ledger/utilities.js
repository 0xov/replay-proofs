// Enhance the four secondary exercises. The existing verifiers own all outcomes.
;(() => {
  const byId = id => document.getElementById(id);
  const el = (name, text, id) => {
    const node = document.createElement(name);
    if (text != null) node.textContent = text;
    if (id) node.id = id;
    return node;
  };
  const watch = (node, update) => {
    new MutationObserver(update).observe(node, {childList: true});
    update();
  };

  // Use the scored event stream, including the verifier's withheld state.
  const result = el('span', null, 'replay-score');
  const replay = byId('replay-hero');
  replay.querySelector('h1').replaceChildren('Silver Elm ', result);
  const description = replay.querySelector('.description');
  watch(byId('change'), () => {
    const valid = !byId('corrected').disabled;
    const first = byId('initial').getAttribute('aria-pressed') === 'true';
    result.replaceChildren();
    if (!valid) {
      description.textContent = 'Scores withheld. Check the simulated record below.';
      return;
    }
    const [oldScore, newScore] = [current.report.scores[0], current.report.scores.at(-1)]
      .map(event => event.results.M4.join('–'));
    const original = el('span', oldScore);
    const correction = el('span', newScore);
    (first ? original : correction).setAttribute('aria-current', 'true');
    result.append(original, ' → ', correction);
    description.textContent = 'The scorekeeper swapped the teams’ scores. The home-win pick stayed at 70%. Compare the average error across four fictional matches.';
    const change = byId('change');
    change.querySelector('strong').textContent = first ? 'Away win' : 'Home win';
    change.querySelector('span').textContent = first
      ? 'The first report gives Indigo Dune the win. A 70% pick for Silver Elm incurs a loss of 0.49.'
      : 'The corrected 2–1 win cuts the loss on Silver Elm’s 70% pick from 0.49 to 0.09.';
  });
  byId('next').textContent = 'Next test →';
  byId('next').setAttribute('aria-label', 'Next test');
  byId('tests').querySelector('label').textContent = 'Test a simulated record';

  // Keep the source receipt separate from local edits and network availability.
  const signature = byId('signed-hero');
  signature.querySelector('h1').textContent = 'The forecast receipt';
  signature.querySelector('.description').textContent =
    'A test key signed a hash of four fictional picks. This receipt cannot verify results, establish a real kickoff time or rule out another forecast.';
  const local = el('p', 'Local check · saved Devnet transaction', 'local-label');
  signature.querySelector('.summary-board').prepend(local);
  const anchor = byId('signed-view').querySelector('.anchor');
  const metadata = anchor.firstElementChild;
  metadata.querySelector('.note').textContent = 'Estimated block time · finalized when saved';
  const publisher = el('p', 'Test key ', 'receipt-key');
  publisher.append(el('span', signedFixture.publisher));
  metadata.append(publisher);
  const lookup = byId('chain-out');
  lookup.textContent = 'Check the original transaction with Solana’s public Devnet RPC. Your edits stay in this tab.';
  const lookupLabel = el('strong', '', 'lookup-label');
  lookup.before(lookupLabel);
  watch(lookup, () => {
    lookupLabel.textContent = ({
      checking: 'Live lookup in progress',
      verified: 'Live lookup confirmed · original only',
      unconfirmed: 'Live lookup unconfirmed · saved checks unchanged'
    })[lookup.dataset.result] || 'Live lookup not run';
  });

  const area = byId('sig-original').closest('section');
  area.querySelector('h2').textContent = 'Home-win picks';
  area.querySelector('.notice').textContent =
    'Edit the first pick or change one byte of the signed memo. Both tests run locally.';
  const table = el('table', null, 'receipt-picks');
  table.setAttribute('aria-label', 'Home-win probabilities in the original file and the local test');
  const head = table.createTHead().insertRow();
  for (const column of ['Home / Away', 'Original', 'Local test']) {
    const th = el('th', column);
    th.scope = 'col';
    head.append(th);
  }
  const rows = table.createTBody();
  area.querySelector('.actions').after(table, byId('sig-change'));
  // Read the actual last checked file. Never infer a pass from a button state.
  watch(byId('sig-record'), () => {
    const record = byId('sig-record').textContent;
    const checked = record ? JSON.parse(record).forecast.fixtures : [];
    rows.replaceChildren();
    for (const game of source.manifest.fixtures) {
      const row = rows.insertRow();
      const name = el('th', game.home);
      name.scope = 'row';
      name.append(el('span', game.away));
      row.append(name);
      row.insertCell().textContent = game.home_win / 10 + '%';
      const copy = checked.find(item => item.id === game.id);
      const value = row.insertCell();
      value.textContent = copy ? copy.home_win / 10 + '%' : '—';
      if (copy && copy.home_win !== game.home_win) row.dataset.edited = 'true';
    }
  });
  const evidence = byId('sig-record').parentElement;
  evidence.prepend(byId('sig-payload'));
  evidence.previousElementSibling.replaceChildren('Inspect hashes and signed message', el('span', 'Ed25519'));
  const batch = byId('batch-lab');
  const windowNote = el('p', null, 'history-scope');
  windowNote.append(el('b', 'Saved Devnet query'), el('span', rangeSummary),
    el('span', 'The search covered slots chosen after publication. It cannot establish a unique forecast.'));
  const studyLink = el('a', 'Query details ↗');
  studyLink.href = 'https://github.com/0xov/replay-proofs/blob/main/fixture-ledger/WINDOW.md';
  studyLink.rel = 'noreferrer';
  studyLink.target = '_blank';
  windowNote.append(studyLink);
  batch.prepend(windowNote);
  batch.querySelector('.kicker').textContent = 'Simulated receipts · separate from Devnet';
  batch.querySelector('.notice').textContent =
    'The real memo has no round identifier. In this simulation, each receipt names a round so a reader can check for competing forecasts.';
  batch.querySelector('.note').textContent =
    'The policy checks one publisher in a fixed range of slots. A gap leaves the decision open. No live search runs here.';
  if (location.hash === '#batch') batch.scrollIntoView();

  const blind = byId('blind-hero');
  blind.querySelector('h1').textContent = 'Find the missing match';
  blind.querySelector('.description').textContent =
    'Compare the schedule with the picks in a different order. One match may be missing, or the list may be complete.';
  byId('start-panel').querySelector('.notice').textContent =
    'Choose the missing match or select “Record complete”. Only your first answer counts.';
})();
