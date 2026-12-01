import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { stateAt } from '../../timeline/state.js';
import { stationFor } from '../twin/geometry.js';
import WorkcellMap from '../twin/WorkcellMap.jsx';
import { answerFor, fieldsFor, readField } from './formSchema.js';
import './operator.css';

const BenchScene = lazy(() => import('../twin/Scene.jsx'));
const EMPTY_EVENTS = [];
const CLEANUP = [
  'Check plate custody against the run record.',
  'Check the work area for spills and follow the lab cleanup procedure.',
  'Verify instrument safe states using the bench procedure.',
];

function Icon({ name }) {
  const paths = {
    back: 'M15 5l-7 7 7 7',
    pause: 'M9 5v14m6-14v14',
    play: 'm9 5 10 7-10 7z',
    clock: 'M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0',
    check: 'm5 12 4 4L19 6',
    attention: 'M12 8v5m0 3v.1M9.8 4.3 2.9 17a1.8 1.8 0 0 0 1.6 2.7h15a1.8 1.8 0 0 0 1.6-2.7L14.2 4.3a2.5 2.5 0 0 0-4.4 0z',
    location: 'M19 10c0 5-7 10-7 10S5 15 5 10a7 7 0 0 1 14 0zM12 10h.01',
  };
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"
      strokeLinecap="round" strokeLinejoin="round" width="20" height="20">
      <path d={paths[name]} />
    </svg>
  );
}

function duration(seconds) {
  const total = Math.max(0, Math.floor(seconds));
  const minutes = Math.floor(total / 60);
  return `${minutes}:${String(total % 60).padStart(2, '0')}`;
}

function FormClock({ form, onExpire }) {
  const [now, setNow] = useState(Date.now);
  const opened = Date.parse(form.opened_at);
  const hasOpened = Number.isFinite(opened);
  const hasTimeout = Number.isFinite(form.timeout_seconds) && form.timeout_seconds > 0;
  const elapsed = hasOpened ? Math.max(0, (now - opened) / 1000) : 0;
  const remaining = hasTimeout && hasOpened ? Math.max(0, Math.ceil(form.timeout_seconds - elapsed)) : null;

  useEffect(() => {
    if (!hasOpened) return undefined;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [hasOpened]);

  useEffect(() => {
    onExpire(remaining === 0);
  }, [onExpire, remaining]);

  return (
    <div className="bench-timer">
      <Icon name="clock" />
      <div>
        <p>{hasOpened ? `Waiting ${duration(elapsed)}` : 'Waiting for an answer'}
          {remaining !== null && <> <span aria-hidden="true">·</span> {duration(remaining)} remaining</>}
        </p>
        {form.timeout_action && <small>{form.timeout_action}</small>}
      </div>
    </div>
  );
}

function BenchMap({ run, focusStation, fault }) {
  const [fallback, setFallback] = useState(false);
  const station = stationFor(focusStation);
  const events = run?.events ?? EMPTY_EVENTS;
  const state = stateAt(events, run?.now ?? 0);
  const plateEvent = events.findLast((event) => event.kind === 'operator' && event.plate_id &&
    event.label === run?.form?.task && event.t_start <= state.t);
  const plateId = plateEvent?.plate_id;
  if (station && fault && state.devices[station.device]) state.devices[station.device].status = 'error';
  return (
    <aside className="bench-map" aria-label="Workcell location">
      <div className="bench-map-label"><Icon name="location" /><div><span>Task location</span><strong>{station?.label ?? 'Operator bench'}</strong></div></div>
      {fallback ? <WorkcellMap state={state} focusStation={station?.id} plateId={plateId} />
        : <div className="bench-scene"><Suspense fallback={<WorkcellMap state={state} focusStation={station?.id} plateId={plateId} />}>
          <BenchScene state={state} view="operator" focusStation={station?.id ?? 'BENCH'} operatorForm={run?.form}
            onFailure={() => setFallback(true)} onHit={() => {}} />
        </Suspense></div>}
    </aside>
  );
}

function DisplayField({ field, raw, error, onChange, onBlur, inputRef }) {
  const { rule, label, name, choices, required } = field;
  const id = `bench-input-${name}`;
  const descriptionId = rule.description ? `${id}-description` : null;
  const errorId = error ? `${id}-error` : null;
  const describedBy = [descriptionId, errorId].filter(Boolean).join(' ') || undefined;
  const common = { id, name, ref: inputRef, onBlur, 'aria-invalid': error ? true : undefined, 'aria-describedby': describedBy };
  const numeric = rule.type === 'number' || rule.type === 'integer';
  const optionChoices = choices ?? (rule.type === 'boolean' ? [true, false, ...(rule.nullable ? [null] : [])] : null);
  const selected = optionChoices?.findIndex((value) => Object.is(value, raw)) ?? -1;

  return (
    <div className="bench-field">
      <label htmlFor={id}>{label}{!required && <span className="bench-optional">Optional</span>}</label>
      {descriptionId && <p className="bench-field-help" id={descriptionId}>{rule.description}</p>}
      {optionChoices ? (
        <select {...common} value={selected < 0 ? '' : String(selected)} required={required}
          onChange={(event) => onChange(event.target.value === '' ? undefined : optionChoices[Number(event.target.value)])}>
          <option value="">Choose an answer</option>
          {optionChoices.map((choice, index) => <option key={index} value={index}>
            {choice === null ? 'No value' : choice === true ? 'Yes' : choice === false ? 'No' : choice === '' ? 'Empty text' : String(choice)}
          </option>)}
        </select>
      ) : (
        <input {...common} type={numeric ? 'number' : 'text'} value={raw ?? ''}
          disabled={raw === null}
          step={numeric ? rule.multipleOf || (rule.type === 'integer' ? 1 : 'any') : undefined}
          inputMode={numeric ? (rule.type === 'integer' ? 'numeric' : 'decimal') : 'text'}
          min={numeric ? rule.minimum : undefined} max={numeric ? rule.maximum : undefined}
          maxLength={numeric ? undefined : rule.maxLength} required={required}
          autoComplete="off" spellCheck={false} onChange={(event) => onChange(event.target.value)} />
      )}
      {rule.nullable && !optionChoices && <label className="bench-null-option">
        <input type="checkbox" checked={raw === null} onChange={(event) => onChange(event.target.checked ? null : undefined)} />
        Enter no value
      </label>}
      {errorId && <p id={errorId} className="bench-field-error" role="alert">{error}</p>}
    </div>
  );
}

function NativeForm({ form, busy, onSubmit }) {
  const [draft, setDraft] = useState({});
  const [touched, setTouched] = useState({});
  const [paused, setPaused] = useState(false);
  const [expired, setExpired] = useState(false);
  const [declining, setDeclining] = useState(false);
  const [sending, setSending] = useState(false);
  const submissionLock = useRef(false);
  const inputs = useRef({});
  const fields = fieldsFor(form.schema);
  const disabled = Boolean(busy || sending || expired);
  const confirmOnly = fields?.length === 1 && fields[0].name === 'confirmed' &&
    fields[0].rule.type === 'boolean' && !fields[0].rule.nullable && !fields[0].choices && fields[0].required;

  async function submit(values) {
    if (disabled || paused || submissionLock.current || !fields) return;
    const { data, errors } = answerFor(fields, values);
    const firstError = Object.keys(errors)[0];
    if (firstError) {
      setTouched(Object.fromEntries(fields.map((field) => [field.name, true])));
      inputs.current[firstError]?.focus();
      return;
    }
    submissionLock.current = true;
    setSending(true);
    try {
      await onSubmit(form.id, data);
    } finally {
      submissionLock.current = false;
      setSending(false);
    }
  }

  return (
    <>
      <FormClock form={form} onExpire={setExpired} />
      {expired && <p className="bench-notice" role="status">The response window has ended. Waiting for the run status to update.</p>}
      {paused ? (
        <div className="bench-form-pause">
          <p>Answer form paused on this screen. The workflow is still waiting and its timer continues.</p>
          <button type="button" className="button button--primary" onClick={() => setPaused(false)} autoFocus>
            <Icon name="play" /> Return to answer
          </button>
        </div>
      ) : fields ? (
        <form className="bench-form" noValidate onSubmit={(event) => {
          event.preventDefault();
          if (!declining) void submit(confirmOnly ? { confirmed: true } : draft);
        }}>
          {!confirmOnly && fields.map((field) => <DisplayField key={field.name} field={field} raw={draft[field.name]}
            error={touched[field.name] || (draft[field.name] !== undefined && draft[field.name] !== '')
              ? readField(field, draft[field.name]).error : undefined}
            inputRef={(input) => { inputs.current[field.name] = input; }}
            onChange={(value) => setDraft((current) => ({ ...current, [field.name]: value }))}
            onBlur={() => setTouched((current) => ({ ...current, [field.name]: true }))} />)}
          {declining ? (
            <div className="bench-confirmation">
              <p>Declining may end this run. Send a decline only if the handoff is unsafe or incomplete.</p>
              <div className="bench-actions">
                <button type="button" className="button bench-danger" disabled={disabled}
                  onClick={() => void submit({ confirmed: false })}>Send decline</button>
                <button type="button" className="button button--quiet" onClick={() => setDeclining(false)} autoFocus>Go back</button>
              </div>
            </div>
          ) : (
            <div className="bench-actions">
              <button type="submit" className="button button--primary" disabled={disabled}>
                <Icon name="check" /> {sending ? 'Submitting…' : confirmOnly ? 'Confirm handoff' : 'Submit answer'}
              </button>
              {confirmOnly && <button type="button" className="button button--quiet" disabled={disabled}
                onClick={() => setDeclining(true)}>Decline handoff</button>}
              <button type="button" className="button button--quiet" disabled={Boolean(busy || sending)}
                onClick={() => setPaused(true)} aria-label="Pause form entry"><Icon name="pause" /> Pause entry</button>
            </div>
          )}
        </form>
      ) : (
        <p className="bench-notice" role="status">Open the pending operator form in UniteLabs to answer it.</p>
      )}
    </>
  );
}

function Recovery({ fault, escalation, busy, onRecover }) {
  const [detail, setDetail] = useState('');
  const [note, setNote] = useState('');
  const [sending, setSending] = useState(false);
  const lock = useRef(false);
  const allowed = fault.actions ?? [];
  const disabled = Boolean(busy || sending);

  async function recover(action) {
    if (disabled || lock.current || !allowed.includes(action) || (action === 'continue' && !note.trim())) return;
    lock.current = true;
    setSending(true);
    try {
      await onRecover(action, action === 'continue' ? note.trim() : undefined);
    } finally {
      lock.current = false;
      setSending(false);
    }
  }

  return (
    <>
      <div className="bench-safety"><Icon name="attention" /><p><strong>Safe state</strong><span>{fault.safe_state ?? 'Unverified'}</span></p></div>
      <p className="bench-why"><strong>Next action</strong>{fault.next_action ?? escalation}</p>
      {detail === 'help' && <p className="bench-notice" role="status">{escalation || 'Contact the lab lead and provide the run ID.'}</p>}
      {detail === 'continue' && (
        <div className="bench-field bench-recovery-detail">
          <label htmlFor="bench-recovery-note">Recovery note</label>
          <textarea id="bench-recovery-note" value={note} onChange={(event) => setNote(event.target.value)}
            maxLength={1000} rows={2} autoFocus />
          <div className="bench-actions">
            <button type="button" className="button button--primary" disabled={disabled || !note.trim()}
              onClick={() => void recover('continue')}>Submit note and continue</button>
            <button type="button" className="button button--quiet" disabled={disabled} onClick={() => setDetail('')}>Cancel</button>
          </div>
        </div>
      )}
      {detail === 'stop' && (
        <div className="bench-confirmation bench-recovery-detail">
          <p>Stopping ends this replay. The recorded run remains available.</p>
          <div className="bench-actions">
            <button type="button" className="button bench-danger" disabled={disabled}
              onClick={() => void recover('stop')}>Confirm stop</button>
            <button type="button" className="button button--quiet" disabled={disabled}
              onClick={() => setDetail('')} autoFocus>Cancel</button>
          </div>
        </div>
      )}
      {detail !== 'continue' && detail !== 'stop' && allowed.length > 0 && (
        <div className="bench-actions bench-recovery-detail">
          {allowed.includes('retry') && <button type="button" className="button button--primary" disabled={disabled}
            onClick={() => void recover('retry')}>{sending ? 'Retrying…' : 'Retry'}</button>}
          {allowed.includes('continue') && <button type="button" className="button" disabled={disabled}
            onClick={() => setDetail('continue')}>Continue with a note</button>}
          {allowed.includes('stop') && <button type="button" className="button button--quiet" disabled={disabled}
            onClick={() => setDetail('stop')}>Stop safely</button>}
          {allowed.includes('help') && <button type="button" className="button button--quiet" disabled={disabled}
            aria-expanded={detail === 'help'} onClick={() => setDetail(detail === 'help' ? '' : 'help')}>Call for help</button>}
        </div>
      )}
    </>
  );
}

function Cleanup({ demo, onBack }) {
  const [done, setDone] = useState({});
  return (
    <div className="bench-cleanup">
      <p>{demo ? 'Rehearse the bench handback checklist.' : 'Check the bench before handing it back.'}</p>
      {CLEANUP.map((item, index) => (
        <label key={item} className="bench-check-row">
          <input type="checkbox" checked={Boolean(done[index])} onChange={(event) => {
            setDone({ ...done, [index]: event.target.checked });
          }} />{item}
        </label>
      ))}
      {CLEANUP.every((_, index) => done[index]) && <p className="bench-cleanup-done" role="status">
        <Icon name="check" /> Checklist complete on this device
      </p>}
      <button type="button" className="button" onClick={onBack}>Return to run record</button>
    </div>
  );
}

function screenFor(run) {
  if (run?.fault) return run.status === 'stopped' ? ['Run ended', 'Run stopped', 'attention']
    : [run.fault.injected ? 'Injected demo fault' : 'Attention needed', 'Review the interruption', 'attention'];
  if (run?.form) return ['Waiting for you', 'Operator task', 'clock'];
  if (run?.status === 'completed') return ['Run complete', 'Bench cleanup', 'check'];
  if (run?.status === 'waiting') return ['Waiting', 'Run is held', 'clock'];
  if (run?.status === 'starting') return ['Starting', 'Workcell is preparing', 'clock'];
  if (run?.status === 'running') return ['Running', 'No action needed', 'clock'];
  return ['Ready', 'No operator task', 'check'];
}

export default function Operator({ run, bootstrap, busy, onSubmit, onRecover, onBack }) {
  const heading = useRef(null);
  const [status, title, icon] = screenFor(run);
  const formId = run?.form?.id;
  const faultType = run?.fault?.cause;
  const demo = (run?.mode ?? bootstrap?.mode) === 'demo';
  const station = run?.fault?.station ?? run?.form?.station;
  const escalation = run?.trust?.escalation ?? bootstrap?.escalation;
  const key = `${run?.id ?? ''}:${formId ?? faultType ?? title}`;

  useEffect(() => {
    heading.current?.focus();
  }, [key]);

  return (
    <section className="bench" aria-labelledby="bench-heading">
      <div className="bench-topbar">
        <button type="button" className="button button--quiet bench-back" onClick={onBack}><Icon name="back" /> Back to scientist</button>
        <span className={`bench-status ${run?.fault ? 'bench-status--fault' : ''}`} role="status"><Icon name={icon} />{status}</span>
      </div>
      <div className={`bench-layout${station ? ' bench-layout--with-map' : ''}`}>
        <div className="panel bench-card">
          <h1 id="bench-heading" tabIndex={-1} ref={heading}>{title}</h1>
          {run?.fault ? (
            <div key={key}>
              <p className="bench-task">{run.fault.cause}</p>
              <Recovery fault={run.fault} escalation={escalation} busy={busy} onRecover={onRecover} />
            </div>
          ) : run?.form ? (
            <>
              <p className="bench-task">{run.form.task}</p>
              {run.form.why && run.form.why.trim() !== run.form.task?.trim() && <p className="bench-why">{run.form.why}</p>}
              <NativeForm key={formId} form={run.form} busy={busy} onSubmit={onSubmit} />
            </>
          ) : run?.status === 'completed' ? <Cleanup key={run.id} demo={demo} onBack={onBack} /> : (
            <p className="bench-task">
              {run?.status === 'waiting' ? 'The workflow is waiting. The form will appear here when the platform provides it.'
                : run?.status === 'starting' || run?.status === 'running' ? 'The next bench action will appear here when the workflow asks for it.'
                : 'Tasks appear when an approved run requests bench input.'}
            </p>
          )}
        </div>
        {station && <BenchMap run={run} focusStation={station} fault={run?.fault} />}
      </div>
    </section>
  );
}
