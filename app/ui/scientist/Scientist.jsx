import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { Readout, RunRecord } from './Evidence.jsx';
import './scientist.css';

const Twin = lazy(() => import('../twin/Twin.jsx'));
const NO_EVENTS = [];
const deviceNames = {
  arm: 'Robot arm', incubator: 'Incubator', shaker: 'Shaker', reader: 'Plate reader',
  hettich: 'Hettich centrifuge', vspin: 'VSpin centrifuge', plate_stand: 'Plate stand', operator: 'Operator',
};
const statusNames = {
  starting: 'Preparing workcell', running: 'Running', waiting: 'Waiting for an operator',
  error: 'Attention needed', completed: 'Run complete', stopped: 'Run stopped',
};
const titleCase = (key) => key.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase());

function timestamp(seconds) {
  const rounded = Math.floor(Math.max(0, seconds) || 0);
  return `${Math.floor(rounded / 60)}:${String(rounded % 60).padStart(2, '0')}`;
}

function planDuration(seconds) {
  if (seconds < 60) return `${Math.ceil(seconds)} sec`;
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

function Icon({ name }) {
  const paths = {
    upload: 'M12 16V4m-5 5 5-5 5 5M4 16v4h16v-4',
    microphone: 'M9 10V5a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0Zm-3 0a6 6 0 1 0 12 0m-6 6v5m-4 0h8',
    arrow: 'M4 12h15m-6-6 6 6-6 6',
    check: 'm5 12 5 5 9-10',
    clock: 'M12 7v5l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z',
    alert: 'M12 8v5m0 3h.01M10.3 4.5a2 2 0 0 1 3.4 0l7.2 12.7a2 2 0 0 1-1.7 3H4.8a2 2 0 0 1-1.7-3Z',
  };
  return <svg className="sci-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>;
}

function Heading({ title, description, children, headingRef }) {
  return <header className="sci-heading">
    <div><h1 ref={headingRef} tabIndex={-1}>{title}</h1>{description && <p>{description}</p>}</div>
    {children && <div className="sci-heading-actions">{children}</div>}
  </header>;
}

function Archives({ archives, busy, onOpenArchive }) {
  const [query, setQuery] = useState('');
  if (!archives?.length) return null;
  const matches = archives.filter(item => `${item.label} ${item.id}`.toLowerCase().includes(query.trim().toLowerCase()));
  return <section className="sci-card sci-archive" aria-labelledby="sci-archive-heading">
    <h2 id="sci-archive-heading">Run archive</h2>
    {archives.length > 1 && <label className="sci-field">Search by name or run ID<input type="search" value={query} onChange={event => setQuery(event.target.value)} /></label>}
    {matches.length ? <ul>{matches.map(item => <li key={item.id}>
      <button type="button" className="sci-link" disabled={Boolean(busy)} onClick={() => onOpenArchive(item.id)}>{item.label}<Icon name="arrow" /></button>
    </li>)}</ul> : <p>No matching runs.</p>}
  </section>;
}

function Protocol({ bootstrap, busy, text, level, setText, setLevel, onPlan, onOpenArchive, onImportTimeline, headingRef }) {
  const [inputError, setInputError] = useState('');
  const [listening, setListening] = useState(false);
  const inputRef = useRef(null);
  const timelineRef = useRef(null);
  const speechRef = useRef(null);
  const recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const examples = bootstrap.examples ?? [];
  const demo = bootstrap.mode === 'demo';
  const normalized = text.trim().replace(/\s+/g, ' ');
  const saved = demo && normalized ? examples.find(example => example.protocol.trim().replace(/\s+/g, ' ') === normalized) : null;
  const maxLength = 50000;

  useEffect(() => () => speechRef.current?.abort(), []);

  async function upload(event) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    if (file.size > maxLength * 4 || !/\.(?:txt|md|markdown)$/i.test(file.name)) {
      setInputError('Choose a text or Markdown file under 200 KB.');
      return;
    }
    try {
      const content = await file.text();
      if (content.length > maxLength) {
        setInputError('Keep the protocol under 50,000 characters.');
        return;
      }
      setText(content);
      setInputError('');
    } catch {
      setInputError('Could not read the file. Try pasting the protocol.');
    }
  }

  async function importTimeline(event) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    if (!/\.json$/i.test(file.name) || file.size > 200000) {
      setInputError('Choose a JSON timeline under 200 KB.');
      return;
    }
    let content;
    try {
      content = await file.text();
    } catch {
      setInputError('Could not read the timeline file.');
      return;
    }
    setInputError('');
    onImportTimeline(content);
  }

  function dictate() {
    if (speechRef.current) {
      speechRef.current.stop();
      return;
    }
    const speech = new recognition();
    speechRef.current = speech;
    speech.lang = document.documentElement.lang || 'en';
    speech.onstart = () => setListening(true);
    speech.onresult = ({ results }) => {
      const spoken = Array.from(results, result => result[0].transcript).join(' ').trim();
      setText(current => `${current}${current.trim() ? '\n' : ''}${spoken}`.slice(0, maxLength));
    };
    speech.onerror = ({ error }) => {
      if (error !== 'aborted') setInputError('Dictation could not start. Enter the protocol by typing or uploading.');
    };
    speech.onend = () => {
      speechRef.current = null;
      setListening(false);
    };
    setInputError('');
    try {
      speech.start();
    } catch {
      speechRef.current = null;
      setInputError('Dictation is unavailable. Enter the protocol by typing or uploading.');
    }
  }

  return <>
    <Heading title="Prepare an experiment" headingRef={headingRef} />
    <div className="sci-intake">
      <form className="sci-card sci-protocol" onSubmit={event => {
        event.preventDefault();
        if (normalized && !busy && saved?.available_in_demo !== false) onPlan(text.trim(), saved?.level ?? level);
      }}>
        <label className="sci-field" htmlFor="sci-protocol"><span>Protocol</span></label>
        <textarea id="sci-protocol" aria-describedby={inputError ? 'sci-input-error' : undefined}
          value={text} maxLength={maxLength} onChange={event => setText(event.target.value)}
          placeholder="Paste the procedure, including any settings and the expected result." disabled={Boolean(busy)} />
        <div className="sci-input-tools">
          <input ref={inputRef} className="sci-visually-hidden" tabIndex={-1} aria-label="Upload protocol file" type="file" accept=".txt,.md,.markdown,text/plain,text/markdown" onChange={upload} />
          <button type="button" className="sci-button sci-secondary" disabled={Boolean(busy)} onClick={() => inputRef.current.click()}><Icon name="upload" /> Upload text</button>
          {recognition && <button type="button" className="sci-button sci-secondary" disabled={Boolean(busy)} aria-pressed={listening} onClick={dictate}><Icon name="microphone" /> {listening ? 'Stop dictation' : 'Dictate'}</button>}
          {onImportTimeline && <>
            <input ref={timelineRef} className="sci-visually-hidden" tabIndex={-1} aria-label="Upload timed plan file" type="file" accept=".json,application/json" onChange={importTimeline} />
            <button type="button" className="sci-button sci-secondary" disabled={Boolean(busy)} onClick={() => timelineRef.current.click()}>Import timeline</button>
          </>}
        </div>
        {inputError && <p className="sci-input-error" id="sci-input-error" role="alert">{inputError}</p>}
        <footer className="sci-form-footer">
          {!demo && <label className="sci-field">Workflow level
            <select value={level} onChange={event => setLevel(Number(event.target.value))} disabled={Boolean(busy)}>
              {examples.map(example => <option key={example.level} value={example.level}>Level {example.level} · {example.label}</option>)}
            </select>
          </label>}
          {saved && <p>{saved.label} · {saved.available_in_demo ? 'Demo' : 'Connected planner required'}</p>}
          <button className="sci-button sci-primary" type="submit" disabled={Boolean(busy) || !normalized || saved?.available_in_demo === false}>
            {busy === 'planning' ? 'Preparing plan…' : 'Prepare plan'} <Icon name="arrow" />
          </button>
        </footer>
      </form>
      <aside className="sci-intake-sidebar">
        <section className="sci-card sci-examples" aria-labelledby="sci-examples-heading">
          <h2 id="sci-examples-heading">Example protocols</h2>
          {demo && <p>Demo planning uses saved protocols.</p>}
          <ul>{examples.map(example => <li key={example.level}>
            <button type="button" className="sci-example" disabled={Boolean(busy)}
              aria-pressed={text === example.protocol} onClick={() => {
                setText(example.protocol);
                setLevel(example.level);
                setInputError('');
              }}>
              <span>{example.label}{demo && !example.available_in_demo && <small>Connected planner</small>}</span>
              <span className="sci-example-level">Level {example.level}</span>
            </button>
          </li>)}</ul>
        </section>
        <Archives archives={bootstrap.archives} busy={busy} onOpenArchive={onOpenArchive} />
      </aside>
    </div>
  </>;
}

function EventList({ events, selected, onSelect, recorded = false }) {
  return <section className="sci-card sci-steps" aria-label={recorded ? 'Run log' : 'Plan steps'}>
    <h2>{recorded ? 'Run log' : 'Plan steps'}</h2>
    {events.length ? <ol>{events.map(event => {
      const added = event.kind === 'added_by_agent';
      const operator = event.kind === 'operator';
      return <li key={event.id} className={`${added ? 'sci-step-added' : ''} ${selected === event.id ? 'sci-step-selected' : ''}`}>
        <button className="sci-step" type="button" aria-pressed={selected === event.id} onClick={() => onSelect(event)}>
          <time>{timestamp(event.t_start)}</time>
          <span>{event.label}
            {added && <small className="sci-added-label">Not in your protocol</small>}
            {operator && <small>Operator form</small>}
            {event.kind === 'error' && <small className="sci-added-label">Error</small>}
            {added && event.reason && <small className="sci-step-reason">{event.reason}</small>}
          </span>
        </button>
        {recorded && <details className="sci-log-detail"><summary>Details</summary>
          <dl><dt>Device</dt><dd>{deviceNames[event.device] ?? event.device}</dd>
            <dt>Action</dt><dd><code>{event.action}</code></dd>
            {event.plate_id && <><dt>Plate</dt><dd><code>{event.plate_id}</code></dd></>}
            {Boolean(event.teachpoints?.length) && <><dt>Teach points</dt><dd><code>{event.teachpoints.join(' → ')}</code></dd></>}
          </dl>
          {Object.keys(event.params ?? {}).length > 0 && <pre>{JSON.stringify(event.params, null, 2)}</pre>}
        </details>}
      </li>;
    })}</ol> : <p>Waiting for the first recorded action.</p>}
  </section>;
}

function Preview({ events, predictedEvents, live, now, read, recorded = false, operatorForm, initialTime = 0 }) {
  const [selected, setSelected] = useState(null);
  const [time, setTime] = useState(initialTime);
  const current = selected ?? events.findLast(event => event.t_start <= time)?.id;
  function select(event, toEnd = false) {
    setSelected(event.id);
    setTime(toEnd ? event.t_end : event.t_start);
  }

  return <div className="sci-review-grid">
    <section className="sci-card sci-preview" aria-labelledby="sci-twin-heading">
      <header className="sci-card-heading">
        <div><h2 id="sci-twin-heading">{recorded ? 'Run timeline' : 'Workcell preview'}</h2>
          <p>{recorded ? 'Review recorded events at any point in the run.' : 'Drag the playhead to see the predicted workcell state.'}</p>
        </div>
        {read && <button type="button" className="sci-button sci-secondary" onClick={() => select(read, true)}>Go to read <Icon name="arrow" /></button>}
      </header>
      <Suspense fallback={<p className="sci-loading" role="status">Loading workcell preview…</p>}>
        <Twin operatorForm={operatorForm} events={events} predictedEvents={predictedEvents} live={live} liveTime={now}
          time={time} onTimeChange={setTime} selectedId={selected} onSelect={id => setSelected(id)} initialTime={initialTime} />
      </Suspense>
    </section>
    <EventList events={events} selected={current} onSelect={select} recorded={recorded} />
  </div>;
}

function Preflight({ checks, assumptions }) {
  return <div className="sci-review-info">
    <section className="sci-card" aria-labelledby="sci-preflight-heading">
      <h2 id="sci-preflight-heading">Pre-flight checks</h2>
      <ul className="sci-checks">{checks.map(item => <li key={item.label}>
        <span className={`sci-check-icon is-${item.passed === true ? 'passed' : item.passed === false ? 'unverified' : 'pending'}`}>
          <Icon name={item.passed === true ? 'check' : item.passed === false ? 'alert' : 'clock'} />
        </span>
        <span>{item.label}{item.detail && <small>{item.detail}</small>}</span>
        <strong>{item.passed === true ? 'Checked' : item.passed === false ? 'Unverified' : 'At start'}</strong>
      </li>)}</ul>
    </section>
    {assumptions.length > 0 && <section className="sci-card" aria-labelledby="sci-assumptions-heading">
      <h2 id="sci-assumptions-heading">Assumptions</h2><ul className="sci-assumptions">{assumptions.map(item => <li key={JSON.stringify(item)}>{typeof item === 'string' ? item : Object.values(item).join(' · ')}</li>)}</ul>
    </section>}
  </div>;
}

function Plan({ review, busy, onApprove, onReset, headingRef }) {
  const events = review.events ?? NO_EVENTS;
  const devices = [...new Set(events.filter(event => event.device !== 'operator').map(event => deviceNames[event.device] ?? event.device))];
  const operatorCount = events.filter(event => event.kind === 'operator').length;
  const duration = Math.max(0, ...events.map(event => event.t_end));
  const estimated = events.some(event => event.estimated || event.estimate);
  const questions = review.questions ?? [];

  return <>
    <Heading title={review.imported ? 'Review imported timeline' : 'Review the plan'}
      description={review.imported ? 'Inspect the supplied timing and workcell state.' : events.length ? 'Rehearsed in a virtual workcell. Check the sequence before approving.' : undefined}
      headingRef={headingRef}>
      <button type="button" className="sci-button sci-secondary" disabled={Boolean(busy)} onClick={onReset}>{review.imported ? 'Back to protocol' : 'Edit protocol'}</button>
    </Heading>
    {questions.length > 0 && <section className="sci-card sci-questions" aria-label="Questions before approval">
      <h2><Icon name="alert" /> Clarify the protocol</h2>
      <ul>{questions.map(question => <li key={JSON.stringify(question)}>{typeof question === 'string' ? question : Object.values(question).join(' · ')}</li>)}</ul>
      <p>Add the missing details to the protocol, then prepare it again.</p>
    </section>}
    {events.length > 0 && <>
      <dl className="sci-plan-facts">
        <div><dt>Expected time</dt><dd>{estimated ? 'About ' : ''}{planDuration(duration)}</dd></div>
        <div><dt>Operator</dt><dd>{operatorCount ? `${operatorCount} ${operatorCount === 1 ? 'prompt' : 'prompts'}` : 'No prompts in preview'}</dd></div>
        <div><dt>Devices</dt><dd>{devices.join(' · ') || 'None specified'}</dd></div>
      </dl>
      <Preview key={review.id} events={events} />
      <Preflight checks={review.checks ?? []} assumptions={review.assumptions ?? []} />
    </>}
    {questions.length === 0 && <div className={`sci-approval${review.can_approve ? ' can-approve' : ''}`}>
      {!review.can_approve && <p>{review.approval_reason}</p>}
      {review.can_approve && <p>{review.mode === 'demo' ? (review.level === 1 ? 'Approval starts the recorded replay.' : 'Approval starts the local timeline simulation.') : 'Approval starts the reviewed workflow on the assigned devices.'}</p>}
      <button type="button" className="sci-button sci-primary" onClick={onApprove} disabled={Boolean(busy) || !review.can_approve}>
        {busy === 'approving' ? 'Starting…' : 'Approve and run'} <Icon name="arrow" />
      </button>
    </div>}
  </>;
}

function Run({ run, review, busy, onReset, onOperator, headingRef }) {
  const complete = run.status === 'completed';
  const stopped = run.status === 'stopped';
  const terminal = complete || stopped;
  const events = run.events ?? NO_EVENTS;
  const read = events.findLast(event => event.device === 'reader' && /^read(?:_|$)/.test(event.action))
    ?? events.findLast(event => event.device === 'reader' && event.params?.readings);
  const operatorNeeded = Boolean(run.form || run.fault) && !terminal;
  return <>
    <Heading title={complete ? 'Experiment result' : stopped ? 'Run stopped' : 'Workcell run'}
      description={run.record?.provenance} headingRef={headingRef}>
      {terminal && <button type="button" className="sci-button sci-secondary" disabled={Boolean(busy)} onClick={onReset}>Start another protocol</button>}
    </Heading>
    {run.result ? <Readout result={run.result} read={read} /> : <section className="sci-card sci-run-state" aria-label="Run status">
      <div>
        <h2><Icon name={run.fault ? 'alert' : complete ? 'check' : 'clock'} /> {statusNames[run.status] ?? titleCase(run.status ?? 'starting')}</h2>
        {run.fault ? <><p>{run.fault.cause}</p><p><strong>Safe state</strong> {run.fault.safe_state}. {run.fault.next_action}</p></>
          : run.form ? <p>{run.form.task}</p>
            : complete ? <p>{run.simulated_schedule ? 'Simulation complete. All scheduled steps have finished.' : 'The run completed without a recorded result.'}</p>
              : stopped ? <p>The workcell did not return a result.</p> : null}
      </div>
      {operatorNeeded && <button type="button" className="sci-button sci-primary" onClick={onOperator}>Open operator app <Icon name="arrow" /></button>}
    </section>}
    <Preview key={`${run.id}-${terminal}`} events={events} predictedEvents={review?.events} live={!terminal}
      operatorForm={run.form} now={run.now} recorded={!run.simulated_schedule} read={terminal ? read : undefined} initialTime={terminal ? read?.t_end ?? run.now ?? 0 : run.now ?? 0} />
    <RunRecord record={run.record} events={events} />
  </>;
}

export default function Scientist({ bootstrap, review, run, busy, onPlan, onApprove, onReset, onOpenArchive, onOperator, onImportTimeline }) {
  const [text, setText] = useState('');
  const [level, setLevel] = useState(bootstrap.examples?.[0]?.level ?? 1);
  const headingRef = useRef(null);
  const stage = run ? (run.status === 'completed' ? 'result' : 'run') : review ? 'review' : 'protocol';
  const previousStage = useRef(stage);
  useEffect(() => {
    if (previousStage.current !== stage) headingRef.current?.focus();
    previousStage.current = stage;
  }, [stage]);

  return <div className="sci-workspace">
    {run ? <Run run={run} review={review} busy={busy} onReset={onReset} onOperator={onOperator} headingRef={headingRef} />
      : review ? <Plan review={review} busy={busy} onApprove={onApprove} onReset={() => {
        if (!review.imported) {
          setText(review.protocol);
          setLevel(review.level);
        }
        onReset();
      }} headingRef={headingRef} />
        : <Protocol bootstrap={bootstrap} busy={busy} text={text} level={level} setText={setText} setLevel={setLevel}
          onPlan={onPlan} onOpenArchive={onOpenArchive} onImportTimeline={onImportTimeline} headingRef={headingRef} />}
  </div>;
}
