const paths = {
  flask: '<path d="M9 3h6m-5 0v6l-5.4 8.6A2 2 0 0 0 6.3 21h11.4a2 2 0 0 0 1.7-3.4L14 9V3M7.5 14h9"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  clipboard: '<rect x="5" y="5" width="14" height="16" rx="2"/><rect x="9" y="3" width="6" height="4" rx="1"/><path d="m9 14 2 2 4-4"/>',
  user: '<circle cx="12" cy="8" r="3"/><path d="M5 21v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.5 6M20 4v7h-7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
  arrow: '<path d="m9 6 6 6-6 6"/>',
  pulse: '<path d="M3 12h4l2-5 4 10 3-5h5"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  spark: '<path d="m12 3 2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2L12 3Z"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/>',
  edit: '<path d="m16 4 4 4M4 20l4.5-1L20 7.5 16.5 4 5 15.5 4 20Z"/>',
};

const statuses = {
  draft: 'Entwurf', pending: 'Freigabe offen', approved: 'Freigegeben', rejected: 'Abgelehnt',
  scheduled: 'Geplant', running: 'Läuft', awaiting_input: 'Eingabe nötig', completed: 'Beendet',
  failed: 'Fehlgeschlagen', cancelled: 'Abgebrochen', closed: 'Abgeschlossen',
};
const activeStatuses = ['scheduled', 'running', 'awaiting_input'];
const studioSteps = [
  ['planning', 'Protokoll übersetzen', 'spark'],
  ['review', 'Plan freigeben', 'clipboard'],
  ['building', 'Workflow erzeugen', 'layers'],
  ['checking', 'Lokal prüfen', 'check'],
  ['deploying', 'Auf UniteLabs deployen', 'pulse'],
];
const studioMessages = {
  planning: 'Der Agent ordnet das Protokoll den verfügbaren Geräten und Workflow-Schritten zu.',
  review: 'Der Vorschlag ist bereit. Prüfe die Einstellungen im Verlauf und gib ihn für die Umsetzung frei.',
  building: 'Aus dem freigegebenen Plan entsteht ein Python-Workflow-Paket.',
  checking: 'Der Workflow wird vor der Veröffentlichung geprüft.',
  deploying: 'Das geprüfte Paket wird auf UniteLabs hochgeladen.',
  deployed: 'Der Workflow ist auf UniteLabs verfügbar.',
  demo_ready: 'Der Demo-Workflow wurde lokal erzeugt und geprüft. Es gab keinen Upload.',
  rejected: 'Der Vorschlag wurde abgelehnt. Du kannst einen neuen Entwurf anfordern.',
};
const headings = {
  all: ['Experimentübersicht', 'Protokolle, Entscheidungen und Messläufe an einem Ort.'],
  review: ['Freigaben', 'Prüfe, welche Versuche auf eine Entscheidung warten.'],
  operator: ['Operator-Eingaben', 'Öffne einen Lauf, um seine Eingabe zu bearbeiten.'],
};

const $ = (selector) => document.querySelector(selector);
const escape = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);
const icon = (name) => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">${paths[name]}</svg>`;
const badge = (status) => `<span class="badge ${escape(status)}">${escape(statuses[status] ?? status)}</span>`;
const pretty = (data) => escape(JSON.stringify(data, null, 2));
const date = (stamp) => new Intl.DateTimeFormat('de-DE', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(stamp));
const details = (label, data) => `<details><summary>${label}</summary><pre>${pretty(data)}</pre></details>`;
const apiRoot = '/api/experiments';
const ui = { experiments: [], thread: null, search: '', filter: '', revision: 0, submit: null };
const main = $('#main');
const editor = $('#editor');
const demoMode = document.body.dataset.mode === 'demo';
let noticeTimer;

async function api(path = '', body) {
  const options = body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  };
  const response = await fetch(apiRoot + path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

function route() {
  const hash = window.location.hash;
  const match = /^#\/experimente\/([a-f\d]{32})$/.exec(hash);
  if (match) return { id: match[1], view: 'all' };
  return { id: null, view: ({ '#/freigaben': 'review', '#/operator': 'operator' })[hash] || 'all' };
}

function experimentStatus(experiment) {
  if (experiment.closed_at) return 'closed';
  if (activeStatuses.includes(experiment.latest_run_status)) return experiment.latest_run_status;
  if (experiment.pending_proposals) return 'pending';
  return experiment.latest_run_status || 'draft';
}

function syncNavigation(view, thread) {
  for (const link of document.querySelectorAll('[data-nav]')) {
    if (link.dataset.nav === view) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  const review = ui.experiments.reduce((total, item) => total + (item.closed_at ? 0 : item.pending_proposals), 0);
  const operator = ui.experiments.filter((item) => item.latest_run_status === 'awaiting_input').length;
  for (const [name, count] of [['review', review], ['operator', operator]]) {
    const counter = $(`#${name}-count`);
    counter.textContent = count;
    counter.hidden = !count;
  }
  $('#breadcrumbs').innerHTML = thread
    ? `${icon('layers')}<a href="#/">Experimente</a>${icon('arrow')}<span class="breadcrumb-current">${escape(thread.title)}</span>`
    : `${icon('layers')}<span>${view === 'all' ? 'Experimente' : headings[view][0]}</span>`;
}

function metric(name, label, count, tone) {
  return `<div class="metric"><span class="metric-icon ${tone}">${icon(name)}</span><span><strong>${count}</strong><small>${label}</small></span></div>`;
}

function overview(view) {
  const items = ui.experiments;
  const open = items.filter((item) => !item.closed_at);
  main.innerHTML = `
    <section class="hero"><div><h1>${headings[view][0]}</h1><p>${headings[view][1]}</p></div></section>
    <section class="metrics" aria-label="Zusammenfassung">
      ${metric('flask', 'Experimente', items.length, 'blue')}
      ${metric('pulse', 'Offene Experimente', open.length, 'teal')}
      ${metric('clipboard', 'Ausstehende Freigaben', open.reduce((count, item) => count + item.pending_proposals, 0), 'amber')}
      ${metric('user', 'Operator-Pausen', open.filter((item) => item.latest_run_status === 'awaiting_input').length, 'violet')}
    </section>
    <section class="panel" aria-labelledby="experiment-list-title">
      <div class="list-head"><h2 id="experiment-list-title">${view === 'all' ? 'Experimente' : headings[view][0]} <small id="row-count"></small></h2>
        <div class="filters">
          <div class="search"><span>${icon('search')}</span><input id="experiment-search" type="search" placeholder="Experimente suchen" aria-label="Experimente suchen" value="${escape(ui.search)}"></div>
          ${view === 'all' ? '<select id="status-filter" aria-label="Status filtern"><option value="">Alle Status</option><option value="open">Offen</option><option value="closed">Abgeschlossen</option></select>' : ''}
        </div>
      </div>
      <div id="experiment-table"></div>
    </section>`;
  $('#experiment-search').addEventListener('input', (event) => {
    ui.search = event.target.value;
    renderRows(view);
  });
  const filter = $('#status-filter');
  if (filter) {
    filter.value = ui.filter;
    filter.addEventListener('change', (event) => {
      ui.filter = event.target.value;
      renderRows(view);
    });
  }
  renderRows(view);
}

function renderRows(view) {
  const query = ui.search.trim().toLocaleLowerCase('de');
  const rows = ui.experiments.filter((item) => {
    if (view === 'review' && (item.closed_at || !item.pending_proposals)) return false;
    if (view === 'operator' && item.latest_run_status !== 'awaiting_input') return false;
    if (view === 'all' && ui.filter && Boolean(item.closed_at) !== (ui.filter === 'closed')) return false;
    return `${item.title} ${item.goal}`.toLocaleLowerCase('de').includes(query);
  });
  $('#row-count').textContent = rows.length;
  if (!rows.length) {
    const first = ui.experiments.length === 0 && !query && view === 'all' && !ui.filter;
    $('#experiment-table').innerHTML = `<div class="empty">${icon('folder')}<strong>${first ? 'Noch keine Experimente' : 'Keine passenden Experimente'}</strong>
      ${first ? '<p>Lege einen Thread mit Ziel, Protokoll und Erfolgskriterium an.</p><button type="button" class="button primary" data-action="new-experiment">Experiment anlegen</button>' : ''}</div>`;
    return;
  }
  $('#experiment-table').innerHTML = `<table><thead><tr><th scope="col">Experiment</th><th scope="col">Status</th><th scope="col" class="runs">Läufe</th><th scope="col" class="updated">Aktualisiert</th><th scope="col"><span class="sr-only">Öffnen</span></th></tr></thead><tbody>
    ${rows.map((item) => {
      const href = `#/experimente/${encodeURIComponent(item.id)}`;
      const status = experimentStatus(item);
      const tone = ({ awaiting_input: 'violet', pending: 'amber', closed: 'teal' })[status] || 'blue';
      return `<tr><td><a class="experiment-link" href="${href}"><span class="experiment-icon ${tone}">${icon('flask')}</span><span><strong>${escape(item.title)}</strong><small>${escape(item.goal)}</small></span></a></td>
        <td>${badge(status)}</td><td class="runs">${item.run_count}</td><td class="updated">${escape(date(item.updated_at))}</td><td><a class="row-link" href="${href}" aria-label="${escape(item.title)} öffnen">${icon('arrow')}</a></td></tr>`;
    }).join('')}</tbody></table>`;
}

function button(label, action, id = '', style = 'secondary', glyph) {
  return `<button type="button" class="button ${style}" data-action="${action}" data-id="${escape(id)}">${glyph ? icon(glyph) : ''}${label}</button>`;
}

function eventCard(marker, tone, title, status, meta, content, headerAction = '') {
  return `<li class="event"><span class="marker ${tone}">${icon(marker)}</span><div>
    <div class="event-header"><h3>${escape(title)}</h3><div class="event-controls">${badge(status)}${headerAction}</div></div><div class="event-meta">${meta}</div>${content}</div></li>`;
}

function proposalCard(proposal, thread, runLabels, busy) {
  const parent = proposal.based_on_run_id ? ` · auf Basis von ${runLabels.get(proposal.based_on_run_id)}` : '';
  const meta = `${proposal.source === 'agent' ? 'Agent' : 'Mensch'} · ${date(proposal.created_at)}${parent}`;
  const job = thread.agent_jobs.find((item) => item.proposal_id === proposal.id);
  let actions = '';
  if (!thread.closed_at && proposal.status === 'pending') {
    const approval = proposal.action === 'finish' ? 'Bestätigen & abschließen'
      : job ? (demoMode ? 'Freigeben & lokal bauen' : 'Freigeben & deployen') : 'Freigeben';
    actions = button(approval, 'approve', proposal.id, 'primary') + button('Ablehnen', 'reject', proposal.id);
    if (proposal.source === 'agent' && proposal.based_on_run_id && !busy) {
      actions += button('Feedback geben', 'feedback', proposal.based_on_run_id);
    }
  } else if (!thread.closed_at && !busy && proposal.status === 'approved' && proposal.action !== 'finish') {
    if (['deployed', 'demo_ready'].includes(job?.status)) {
      if (!thread.runs.some((run) => run.proposal_id === proposal.id && run.status === 'completed')) {
        actions = button(demoMode ? 'Demo-Lauf starten' : 'Lauf starten', 'start-run', proposal.id, 'primary');
      }
    } else if (!job) actions = button('Lauf erfassen', 'new-run', proposal.id);
  }
  if (proposal.source === 'agent' && proposal.based_on_run_id) {
    actions += button('Kommentieren', 'comment', proposal.id);
  }
  const comments = proposal.comments.map((item) => `<li><strong>${escape(item.actor)}</strong> <time datetime="${escape(item.created_at)}">${escape(date(item.created_at))}</time><p>${escape(item.comment)}</p></li>`).join('');
  return eventCard('spark', 'violet', proposal.summary, proposal.status, escape(meta), `
    <p>${escape(proposal.rationale)}</p>
    ${job?.feedback ? `<p><strong>Feedback:</strong> ${escape(job.feedback)}</p>` : ''}
    ${proposal.decided_by ? `<div class="event-meta">Entscheidung von ${escape(proposal.decided_by)}${proposal.decision_note ? ` · ${escape(proposal.decision_note)}` : ''}</div>` : ''}
    ${proposal.action !== 'finish' ? details('Einstellungen ansehen', proposal.plan) : ''}
    ${comments ? `<ul class="recommendation-comments" aria-label="Kommentare">${comments}</ul>` : ''}
    ${actions ? `<div class="event-actions">${actions}</div>` : ''}`);
}

function runCard(run, title, showResult) {
  const pending = run.status === 'awaiting_input' && run.operator_requests.find((request) => !request.answered_at);
  const history = run.operator_requests.filter((request) => request !== pending);
  const requests = history.map((request) => `<div class="request">
    <p>${escape(request.prompt)}</p>
    ${request.answered_at ? `<div class="event-meta">Antwort von ${escape(request.answered_by)}</div>${details('Antwort ansehen', request.answer)}` : '<div class="event-meta">Ohne Antwort</div>'}
  </div>`).join('');
  const count = run.result?.above_threshold?.length ?? run.result?.above_threshold_count;
  const result = run.result && showResult ? `
    ${run.goal_met === null ? '' : `<p class="result-summary">${run.goal_met ? 'Ziel erreicht' : 'Ziel verfehlt'}${Number.isInteger(count) ? ` · ${count} Wells über dem Grenzwert` : ''}${run.result.synthetic ? ' · Demo-Messdaten' : ''}</p>`}
    ${details('Messdaten ansehen', run.result)}` : '';
  const canUpdate = !run.managed && activeStatuses.includes(run.status);
  return eventCard('pulse', 'blue', title, run.status, escape(date(run.created_at)), `
    ${pending ? `<div class="request"><p>${escape(pending.prompt)}</p>${button('Eingabe beantworten', 'answer', pending.id, 'primary')}</div>` : ''}
    ${result}${run.error ? `<p class="error">${escape(run.error)}</p>` : ''}
    ${requests ? `<details><summary>Operator-Verlauf (${history.length})</summary>${requests}</details>` : ''}
    <details><summary>Workflow-Details</summary><div class="event-meta">${escape(run.workflow_ref)}${run.platform_run_id ? `<br>${escape(run.platform_run_id)}` : ''}</div></details>
    ${canUpdate ? `<div class="event-actions">${run.status === 'running' ? button('Operator-Pause erfassen', 'new-request', run.id) : ''}
      ${button(pending ? 'Abbruch erfassen' : 'Laufstatus erfassen', 'run-status', run.id)}</div>` : ''}`,
    `<button class="icon-button rename-run" type="button" data-action="rename-run" data-id="${escape(run.id)}" aria-label="Laufnamen bearbeiten" title="Laufnamen bearbeiten">${icon('edit')}</button>`);
}

function resultOverview(run, thread, runLabels, recommendation, busy, canPlan) {
  const result = run.result;
  const wells = result.readings && typeof result.readings === 'object' ? Object.keys(result.readings).length : null;
  const metrics = [
    ['Mittelwert (OD)', result.mean], ['Wells über Grenzwert', result.above_threshold?.length ?? result.above_threshold_count],
    ['Gemessene Wells', wells], ['Wellenlänge (nm)', result.wavelength_nm], ['Platte', result.plate],
  ].filter(([, value]) => value !== null && value !== undefined);
  if (!metrics.length) {
    metrics.push(...Object.entries(result).filter(([key, value]) => key !== 'protocol' && ['string', 'number'].includes(typeof value)).slice(0, 5));
  }
  const number = new Intl.NumberFormat('de-DE', { maximumSignificantDigits: 6 });
  const status = run.goal_met === null ? 'Auswertung offen' : run.goal_met ? 'Ziel erreicht' : 'Ziel verfehlt';
  const review = thread.agent_jobs.findLast((job) => job.based_on_run_id === run.id);
  const recommendationMessage = review?.status === 'planning' ? 'Der Agent wertet das Ergebnis aus …'
    : review?.failed_stage === 'planning' ? review.error : 'Es wurde noch keine Empfehlung gespeichert.';
  return `<section class="panel result-panel" aria-labelledby="result-heading">
      <div class="result-head"><div><h2 id="result-heading">Ergebnis · ${escape(runLabels.get(run.id))}</h2><p>${escape(date(run.finished_at || run.created_at))}${demoMode || result.synthetic ? ' · Demo-Messdaten' : ''}</p></div>
        <span class="badge ${run.goal_met === null ? 'draft' : run.goal_met ? 'completed' : 'pending'}">${status}</span></div>
      ${metrics.length ? `<dl class="result-metrics">${metrics.map(([label, value]) => `<div><dt>${escape(label)}</dt><dd>${escape(typeof value === 'number' ? number.format(value) : value)}</dd></div>`).join('')}</dl>` : ''}
      <div class="result-data">${details('Vollständige Messdaten ansehen', result)}</div>
      <div class="recommendation-head"><h3>Empfehlung des Agenten</h3></div>
      ${recommendation ? `<ol class="thread-items recommendation-list">${proposalCard(recommendation, thread, runLabels, busy)}</ol>
      ${canPlan && recommendation.status === 'rejected' ? `<div class="recommendation-empty">${button('Neue Empfehlung anfordern', 'feedback', run.id)}</div>` : ''}`
      : `<div class="recommendation-empty"><p aria-live="polite">${escape(recommendationMessage)}</p>
        ${canPlan ? button('Empfehlung anfordern', 'feedback', run.id) : ''}</div>`}
    </section>`;
}

function agentPanel(thread) {
  const job = thread.agent_jobs.at(-1);
  if (job?.status === 'needs_input') {
    const questions = job.planning_issues.filter((issue) => issue.kind === 'question');
    const limits = job.planning_issues.filter((issue) => issue.kind === 'unsupported');
    const list = (label, issues) => issues.length
      ? `<h3>${label}</h3><ul>${issues.map((issue) => `<li>${escape(issue.text)}</li>`).join('')}</ul>` : '';
    return `<section class="panel agent-panel" aria-labelledby="agent-heading">
      <div class="agent-head"><div class="agent-title"><span class="marker blue">${icon('spark')}</span><div>
        <h2 id="agent-heading">${questions.length ? 'Rückfragen zum Protokoll' : 'Protokoll derzeit nicht ausführbar'}</h2>
        ${list('Fehlende Angaben', questions)}${list('Grenzen der verfügbaren Abläufe', limits)}</div></div>
        ${!thread.closed_at ? button(questions.length ? 'Rückfragen beantworten' : 'Protokoll präzisieren', 'clarify', job.id, 'primary') : ''}</div>
    </section>`;
  }
  const current = job?.status === 'failed' ? job.failed_stage : job?.status;
  const activeIndex = studioSteps.findIndex(([step]) => step === current);
  const done = job?.status === 'deployed' || job?.status === 'demo_ready';
  const active = job && studioSteps.some(([step]) => step === job.status);
  const text = job?.error || (job?.status === 'planning' && job.based_on_run_id
    ? 'Der Agent wertet den vorherigen Lauf aus und entwirft einen Folgeversuch.'
    : studioMessages[job?.status]) || 'Starte den Agenten mit dem Protokoll dieses Experiments.';
  const tone = job?.status === 'failed' ? 'failed' : active ? (job.status === 'review' ? 'pending' : 'running') : 'draft';
  if (job?.based_on_run_id && (['planning', 'review', 'accepted', 'rejected'].includes(job.status) || job.failed_stage === 'planning')) return '';
  const flags = { deployed: 'Bereit auf UniteLabs', demo_ready: 'Demo fertig', rejected: 'Abgelehnt', failed: 'Fehlgeschlagen', review: 'Freigabe offen' };
  const jobLabel = flags[job?.status] || (active ? 'In Arbeit' : 'Bereit');
  return `<section class="panel agent-panel" aria-labelledby="agent-heading">
    <div class="agent-head"><div class="agent-title"><span class="marker blue">${icon('spark')}</span><div><h2 id="agent-heading">Workflow-Agent</h2><p aria-live="polite">${escape(text)}</p></div></div>
      ${!thread.closed_at && !active && !thread.runs.length ? button(job ? 'Neuen Entwurf starten' : 'Agent starten', 'start-agent', '', 'primary', 'spark') : ''}</div>
    <ol class="pipeline-steps">${studioSteps.map(([step, label, glyph], index) => {
      const completed = index < activeIndex || (done && (!demoMode || step !== 'deploying')) || (job?.status === 'rejected' && index === 0);
      const isCurrent = index === activeIndex;
      const state = completed ? 'done' : isCurrent ? tone : '';
      return `<li class="pipeline-step ${state}"${isCurrent ? ' aria-current="step"' : ''}>
        <span class="pipeline-marker">${icon(completed ? 'check' : glyph)}</span><span>${demoMode && step === 'deploying' ? 'UniteLabs-Upload (Live)' : label}</span></li>`;
    }).join('')}</ol>
    ${job ? `<div class="agent-footer"><span class="badge ${done ? 'completed' : tone}">${jobLabel}</span>
      ${job.workflow_name ? `<span>${escape(job.workflow_name)} · <code>${escape(job.workflow_slug)}</code></span>` : ''}</div>` : ''}
  </section>`;
}

function threadView(thread) {
  const busy = thread.runs.some((run) => activeStatuses.includes(run.status));
  const canPlan = !thread.closed_at && !busy && thread.agent_jobs.at(-1)?.status !== 'needs_input'
    && !thread.agent_jobs.some((job) => studioSteps.some(([stage]) => stage === job.status));
  const latestResult = thread.runs.findLast((run) => run.status === 'completed' && run.result);
  const recommendation = latestResult && thread.proposals.findLast((proposal) => proposal.source === 'agent' && proposal.based_on_run_id === latestResult.id);
  const runLabels = new Map(thread.runs.map((run, index) => [run.id, run.name || `Lauf ${index + 1}`]));
  const events = [
    ...thread.proposals.filter((proposal) => proposal !== recommendation).map((proposal) => [proposal.created_at, proposalCard(proposal, thread, runLabels, busy)]),
    ...thread.runs.map((run) => [run.created_at, runCard(run, runLabels.get(run.id), run !== latestResult)]),
  ].sort(([first], [second]) => second.localeCompare(first));
  const status = experimentStatus({
    ...thread, latest_run_status: thread.runs.at(-1)?.status,
    pending_proposals: thread.proposals.filter((proposal) => proposal.status === 'pending').length,
  });
  main.innerHTML = `<section class="experiment-head"><div>${badge(status)}<h1>${escape(thread.title)}</h1><p>${escape(thread.goal)}</p></div>
    ${!thread.closed_at && !busy && !thread.agent_jobs.some((job) => ['planning', 'building', 'checking', 'deploying'].includes(job.status)) ? button('Experiment abschließen', 'close-experiment', '', 'muted-button') : ''}</section>
    ${agentPanel(thread)}
    ${latestResult ? resultOverview(latestResult, thread, runLabels, recommendation, busy, canPlan) : ''}
    <div class="detail-grid"><section class="panel" aria-labelledby="thread-title">
      <div class="thread-head"><h2 id="thread-title">Verlauf</h2>${!thread.closed_at ? button('Vorschlag hinzufügen', 'new-proposal', '', 'secondary', 'plus') : ''}</div>
      ${events.length ? `<ol class="thread-items">${events.map((event) => event[1]).join('')}</ol>` : `<div class="empty">${icon('spark')}<strong>Noch keine Vorschläge oder Läufe</strong><p>Füge einen Vorschlag hinzu, um den ersten Versuch vorzubereiten.</p></div>`}
    </section><aside aria-label="Experimentdetails">
      <section class="panel side-card"><h2>Erfolgskriterium</h2><p>${escape(thread.success_criterion)}</p>
        <details><summary>Protokoll ansehen</summary><p class="protocol">${escape(thread.protocol)}</p></details>
      </section>
    </aside></div>`;
}

async function refresh({ force = false, quiet = false } = {}) {
  const token = ++ui.revision;
  const location = route();
  try {
    const [list, thread] = await Promise.all([api(), location.id ? api(`/${location.id}`) : null]);
    if (token !== ui.revision) return;
    const changed = JSON.stringify([ui.experiments, ui.thread]) !== JSON.stringify([list.experiments, thread]);
    ui.experiments = list.experiments;
    ui.thread = thread;
    syncNavigation(location.view, thread);
    if (force || changed || main.querySelector('.error[role="alert"]')) {
      if (thread) threadView(thread);
      else if (!quiet || !$('#experiment-table')) overview(location.view);
      else renderRows(location.view);
    }
  } catch (error) {
    if (token !== ui.revision) return;
    if (quiet) notify('Aktualisierung fehlgeschlagen.');
    else main.innerHTML = `<div class="error" role="alert"><strong>Ansicht konnte nicht geladen werden.</strong><p>${escape(error.message)}</p></div>`;
  } finally {
    if (token === ui.revision) main.setAttribute('aria-busy', 'false');
  }
}

function notify(message) {
  const notice = $('#notice');
  notice.textContent = message;
  notice.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { notice.hidden = true; }, 4300);
}

function field(label, name, { rows, value = '', required = true, type = 'text', choices, maxLength } = {}) {
  const attrs = `name="${escape(name)}"${required ? ' required' : ''}`;
  let input;
  if (choices) {
    input = `<select ${attrs}><option value="">Auswählen</option>${choices.map(([key, title]) => `<option value="${escape(key)}"${key === value ? ' selected' : ''}>${escape(title)}</option>`).join('')}</select>`;
  } else if (rows) {
    input = `<textarea ${attrs} rows="${rows}">${escape(value)}</textarea>`;
  } else {
    input = `<input ${attrs} type="${type}" value="${escape(value)}"${type === 'number' ? ' step="any"' : ''}${maxLength ? ` maxlength="${maxLength}"` : ''}>`;
  }
  return `<label class="field"><span>${escape(label)}</span>${input}</label>`;
}

function runNameField(value = '') {
  return field('Laufname (optional)', 'name', { value, required: false, maxLength: 100 });
}

function dialog(title, label, fields, submit) {
  $('#dialog-title').textContent = title;
  $('#dialog-submit').textContent = label;
  $('#dialog-fields').innerHTML = fields;
  $('#dialog-error').hidden = true;
  ui.submit = submit;
  editor.showModal();
  $('#dialog-fields').querySelector('input, select, textarea')?.focus();
}

function parseObject(text, label) {
  let value;
  try { value = JSON.parse(text); }
  catch { throw new Error(`${label} muss gültiges JSON enthalten.`); }
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error(`${label} muss ein JSON-Objekt sein.`);
  return value;
}

function newExperiment() {
  dialog('Neues Experiment', 'Experiment anlegen', [
    field('Name', 'title'), field('Ziel', 'goal', { rows: 2 }),
    field('Erfolgskriterium', 'success_criterion', { rows: 2 }), field('Protokoll', 'protocol', { rows: 4 }),
  ].join(''), async (data) => {
    const created = await api('', data);
    window.location.hash = `/experimente/${created.id}`;
    notify('Experiment angelegt.');
  });
}

function actionsFor(thread, id) {
  const base = `/${thread.id}`;
  const path = `${base}/runs/${id}`;
  const run = thread.runs.find((item) => item.id === id);
  const completed = thread.runs.filter((item) => item.status === 'completed');
  return { base, path, run, completed };
}

function answerRequest(thread, id) {
  const run = thread.runs.find((item) => item.operator_requests.some((request) => request.id === id));
  const request = run?.operator_requests.find((item) => item.id === id);
  if (!request) return;
  const schema = request.input_schema;
  const properties = Object.entries(schema.properties);
  const fieldIsJson = (spec) => !spec.enum && (spec.$ref || !['boolean', 'string', 'number', 'integer'].includes(spec.type));
  const fields = properties.map(([name, spec], index) => {
    const required = schema.required?.includes(name) ?? false;
    let options = { required };
    if (spec.enum) options.choices = spec.enum.map((item, position) => [String(position), String(item)]);
    else if (spec.type === 'boolean') options.choices = [['true', 'Ja'], ['false', 'Nein']];
    else if (['integer', 'number'].includes(spec.type)) options.type = 'number';
    else if (fieldIsJson(spec)) options.rows = 2;
    return field(spec.title ?? name, `answer_${index}`, options);
  });
  dialog('Operator-Eingabe', 'Antwort speichern', `<p>${escape(request.prompt)}</p>${fields.join('')}${field('Name', 'actor')}`, async (data) => {
    const answer = Object.create(null);
    for (const [index, [name, spec]] of properties.entries()) {
      const value = data[`answer_${index}`];
      if (value === '') continue;
      if (spec.enum) answer[name] = spec.enum[Number(value)];
      else if (['number', 'integer'].includes(spec.type)) answer[name] = Number(value);
      else if (spec.type === 'boolean' || fieldIsJson(spec)) answer[name] = JSON.parse(value);
      else answer[name] = value;
    }
    await api(`/${thread.id}/runs/${run.id}/operator-requests/${id}/answer`, { answer, actor: data.actor, source: 'human' });
    notify('Antwort gespeichert.');
  });
}

function recordStatus(path, run) {
  const waiting = run.status === 'awaiting_input' && run.operator_requests.some((item) => !item.answered_at);
  const options = [['failed', 'Fehlgeschlagen'], ['cancelled', 'Abgebrochen']];
  if (!waiting) options.unshift(['running', 'Läuft'], ['completed', 'Beendet']);
  if (run.status === 'scheduled') options.unshift(['scheduled', 'Geplant']);
  dialog('Laufstatus erfassen', 'Status speichern', [
    field('Status auf der Plattform', 'status', { choices: options }),
    field('Plattform-Run-ID', 'platform_run_id', { value: run.platform_run_id ?? '', required: false }),
    '<div id="status-fields"></div>',
  ].join(''), async (data) => {
    const body = { status: data.status };
    if (data.platform_run_id) body.platform_run_id = data.platform_run_id;
    if (data.status === 'completed') {
      body.result = parseObject(data.result, 'Messdaten');
      if (data.goal_met) body.goal_met = data.goal_met === 'yes';
    }
    if (data.status === 'failed') body.error = data.error;
    await api(`${path}/status`, body);
    notify('Laufstatus gespeichert.');
  });
  $('#editor-form [name="status"]').addEventListener('change', (event) => {
    $('#status-fields').innerHTML = event.target.value === 'completed'
      ? field('Messdaten (RESULT-JSON)', 'result', { rows: 4 }) + field('Ziel erreicht', 'goal_met', { required: false, choices: [['yes', 'Ja'], ['no', 'Nein']] })
      : event.target.value === 'failed' ? field('Fehlermeldung', 'error', { rows: 2 }) : '';
  });
}

function handleAction(action, id) {
  if (action === 'refresh') return refresh({ force: true });
  if (action === 'new-experiment') return newExperiment();
  const thread = ui.thread;
  if (!thread) return;
  const { base, path, run, completed } = actionsFor(thread, id);
  switch (action) {
    case 'new-proposal':
      dialog('Vorschlag hinzufügen', 'Vorschlag speichern', [
        field('Vorschlag', 'summary'), field('Begründung', 'rationale', { rows: 3 }),
        field('Einstellungen (JSON)', 'plan', { rows: 3, value: '{}' }),
        completed.length ? field('Basiert auf einem Lauf', 'based_on_run_id', { required: false, choices: completed.map((item) => [item.id, item.name || `Lauf ${thread.runs.indexOf(item) + 1}`]) }) : '',
      ].join(''), async (data) => {
        const body = { summary: data.summary, rationale: data.rationale, plan: parseObject(data.plan, 'Einstellungen'), source: 'human' };
        if (data.based_on_run_id) body.based_on_run_id = data.based_on_run_id;
        await api(`${base}/proposals`, body);
        notify('Vorschlag gespeichert.');
      });
      break;
    case 'approve':
    case 'reject': {
      const approve = action === 'approve';
      const proposal = thread.proposals.find((item) => item.id === id);
      const agentProposal = thread.agent_jobs.some((job) => job.proposal_id === id);
      const closing = proposal?.action === 'finish';
      const approval = closing ? 'Bestätigen & abschließen' : agentProposal ? (demoMode ? 'Freigeben & lokal bauen' : 'Freigeben & deployen') : 'Freigeben';
      const disclosure = approve && agentProposal && !closing
        ? `<p>${demoMode ? 'Die Demo erstellt ein lokales Workflow-Paket.' : 'Der Agent erzeugt und prüft den Workflow. Wenn die Prüfung erfolgreich ist, lädt er das Paket auf UniteLabs hoch.'}</p>` : '';
      dialog(approve ? 'Vorschlag freigeben' : 'Vorschlag ablehnen', approve ? approval : 'Ablehnen',
        disclosure + field('Name', 'actor') + field('Anmerkung', 'note', { rows: 2, required: false }), async (data) => {
          const body = { decision: approve ? 'approved' : 'rejected', actor: data.actor };
          if (data.note.trim()) body.note = data.note;
          await api(`${base}/proposals/${id}/decision`, body);
          notify(approve ? 'Vorschlag freigegeben.' : 'Vorschlag abgelehnt.');
        });
      break;
    }
    case 'comment':
      dialog('Empfehlung kommentieren', 'Kommentar speichern', field('Name', 'actor') + field('Kommentar', 'comment', { rows: 3 }), async (data) => {
        await api(`${base}/proposals/${id}/comments`, data);
        notify('Kommentar gespeichert.');
      });
      break;
    case 'start-agent': {
      const control = document.querySelector('[data-action="start-agent"]');
      control.disabled = true;
      api(`${base}/agent-jobs`, {}).then(() => refresh({ force: true })).catch((error) => notify(error.message))
        .finally(() => { control.disabled = false; });
      break;
    }
    case 'clarify': {
      const job = thread.agent_jobs.find((item) => item.id === id && item.status === 'needs_input');
      if (!job) break;
      const issues = `<ul>${job.planning_issues.map((issue) => `<li>${escape(issue.text)}</li>`).join('')}</ul>`;
      dialog('Protokoll präzisieren', 'Neu planen', issues + field('Antwort oder ergänzte Angaben', 'feedback', { rows: 5 }), async (data) => {
        const body = { feedback: data.feedback };
        if (job.based_on_run_id) body.based_on_run_id = job.based_on_run_id;
        await api(`${base}/agent-jobs`, body);
        notify('Antwort gespeichert. Der Agent plant erneut.');
      });
      break;
    }
    case 'start-run':
      dialog(demoMode ? 'Demo-Lauf starten' : 'Lauf auf UniteLabs starten', 'Starten',
        runNameField() + `<p>${demoMode ? 'Dieser Lauf verwendet Demo-Messdaten.' : 'Operator-Eingaben erscheinen im Verlauf.'}</p>`, async (data) => {
          await api(`${base}/proposals/${id}/start`, { name: data.name });
          notify('Lauf gestartet.');
        });
      break;
    case 'feedback': {
      const pending = thread.proposals.some((proposal) => proposal.source === 'agent' && proposal.based_on_run_id === id && proposal.status === 'pending');
      dialog(pending ? 'Vorschlag überarbeiten' : 'Folgeversuch planen', 'Entwurf anfordern',
        field('Feedback für den Agenten', 'feedback', { rows: 4, required: pending }), async (data) => {
          const body = { based_on_run_id: id };
          if (data.feedback.trim()) body.feedback = data.feedback;
          await api(`${base}/agent-jobs`, body);
          notify('Folgeentwurf angefordert.');
        });
      break;
    }
    case 'new-run':
      dialog('Lauf erfassen', 'Lauf speichern', runNameField() + field('Workflow-Version', 'workflow_ref') + field('Plattform-Run-ID (optional)', 'platform_run_id', { required: false }), async (data) => {
        const body = { proposal_id: id, workflow_ref: data.workflow_ref, name: data.name };
        if (data.platform_run_id.trim()) body.platform_run_id = data.platform_run_id;
        await api(`${base}/runs`, body);
        notify('Lauf erfasst.');
      });
      break;
    case 'rename-run':
      if (run) dialog('Laufnamen bearbeiten', 'Speichern', runNameField(run.name ?? ''), async (data) => {
        await api(`${path}/name`, { name: data.name });
        notify('Laufname gespeichert.');
      });
      break;
    case 'run-status': if (run) recordStatus(path, run); break;
    case 'answer': answerRequest(thread, id); break;
    case 'new-request':
      dialog('Operator-Pause erfassen', 'Pause speichern', field('Anweisung', 'prompt', { rows: 3 }) +
        field('Eingabefelder (JSON Schema)', 'input_schema', { rows: 4, value: '{"properties":{"confirmed":{"type":"boolean"}},"required":["confirmed"]}' }), async (data) => {
        await api(`${path}/operator-requests`, { prompt: data.prompt, input_schema: parseObject(data.input_schema, 'Eingabefelder') });
        notify('Operator-Pause gespeichert.');
      });
      break;
    case 'close-experiment':
      dialog('Experiment abschließen', 'Abschließen', '<p>Der Verlauf bleibt einsehbar. Der Thread wird für neue Vorschläge und Läufe geschlossen.</p>', async () => {
        await api(`${base}/close`, {});
        notify('Experiment abgeschlossen.');
      });
      break;
  }
}

for (const node of document.querySelectorAll('[data-icon]')) node.innerHTML = icon(node.dataset.icon);
document.addEventListener('click', (event) => {
  const control = event.target.closest('[data-action]');
  if (control) handleAction(control.dataset.action, control.dataset.id);
});
for (const selector of ['#dialog-close', '#dialog-cancel']) {
  $(selector).addEventListener('click', () => editor.close());
}
editor.addEventListener('cancel', (event) => {
  if ($('#dialog-submit').disabled) event.preventDefault();
});
$('#editor-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const submit = $('#dialog-submit');
  const error = $('#dialog-error');
  submit.disabled = $('#dialog-close').disabled = $('#dialog-cancel').disabled = true;
  error.hidden = true;
  try {
    await ui.submit(Object.fromEntries(new FormData(event.currentTarget)));
    editor.close();
    await refresh({ force: true });
  } catch (exc) {
    error.textContent = exc.message;
    error.hidden = false;
  } finally {
    submit.disabled = $('#dialog-close').disabled = $('#dialog-cancel').disabled = false;
  }
});
$('.skip-link').addEventListener('click', (event) => { event.preventDefault(); main.focus(); });
window.addEventListener('hashchange', () => {
  ui.search = '';
  ui.filter = '';
  window.scrollTo(0, 0);
  refresh({ force: true });
});
let lastPoll = 0;
setInterval(() => {
  if (editor.open || document.hidden) return;
  const status = ui.thread?.agent_jobs.at(-1)?.status;
  const activeRun = ui.thread?.runs.some((run) => run.managed && activeStatuses.includes(run.status));
  const fast = activeRun || ['planning', 'building', 'checking', 'deploying'].includes(status);
  if (!fast && Date.now() - lastPoll < 5000) return;
  lastPoll = Date.now();
  refresh({ quiet: true });
}, 800);
refresh({ force: true });
