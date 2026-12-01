import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { api } from './api.js';
import labTour from '../timeline/fixtures/five-plates.json';
import Shell from './shared/Shell.jsx';
import Scientist from './scientist/Scientist.jsx';
import Experiments from './scientist/Experiments.jsx';
import Operator from './operator/Operator.jsx';
import './shared/styles.css';

const Twin = lazy(() => import('./twin/Twin.jsx'));
const TERMINAL = new Set(['completed', 'stopped']);
const currentSurface = () => {
  const view = window.location.hash.slice(1);
  return ['operator', 'experiments', 'lab'].includes(view) ? view : 'scientist';
};
const runPath = (id) => `/runs/${encodeURIComponent(id)}`;

// The single-plate route reuses the same carrier interlocks and arm teachpoints as the multi-plate tour.
const readerRoute = labTour.filter(step => step.plate_id === 'P1');
function handoff(id, station, start, label, confirmation, gesture) {
  return { id, device: 'operator', kind: 'operator', action: 'confirm_handoff', label,
    source: 'predicted', estimated: true, plate_id: 'P1', t_start: start, t_end: start + 4,
    params: { station, confirmation, gesture }, teachpoints: [] };
}
const guidedTour = [
  handoff('load', 'IN_1', 0, 'Seat plate P1 in Input 1, barcode facing out. Withdraw your hands.', 'Plate seated', 'load'),
  ...readerRoute.map(step => ({ ...step, t_start: step.t_start + 4, t_end: step.t_end + 4 })),
  handoff('collect', 'OUT_1', readerRoute.at(-1).t_end + 4, 'Collect P1 from Output 1 and verify the barcode on the tablet.', 'Collection verified', 'tablet'),
];

function Laboratory() {
  const [sequence, setSequence] = useState('guided');
  const [recording, setRecording] = useState(null);
  const [loadError, setLoadError] = useState('');
  useEffect(() => {
    if (sequence !== 'handoff' || recording) return;
    const controller = new AbortController();
    setLoadError('');
    api('/runs/recorded-level-1', undefined, controller.signal)
      .then(setRecording).catch(error => { if (!controller.signal.aborted) setLoadError(error.message); });
    return () => controller.abort();
  }, [sequence, recording]);
  const events = sequence === 'handoff' ? recording?.events : sequence === 'guided' ? guidedTour : labTour;
  return <section className="lab-explorer">
    <div className="lab-heading"><h1>Laboratory</h1>
      <label>Scenario <select value={sequence} onChange={event => setSequence(event.target.value)}>
        <option value="handoff">Operator handoff · recorded</option>
        <option value="plates">Five-plate simulation</option>
        <option value="guided">Robot + operator · guided simulation</option>
      </select></label>
    </div>
    {loadError && sequence === 'handoff' && <p role="alert">{loadError}</p>}
    {events ? <Suspense fallback={<p>Loading laboratory…</p>}><Twin key={sequence} events={events} tour guided={sequence === 'guided'} /></Suspense>
      : !loadError && <p role="status">Loading recording…</p>}
  </section>;
}

function App() {
  const [surface, setSurface] = useState(currentSurface);
  const [bootstrap, setBootstrap] = useState(null);
  const [review, setReview] = useState(null);
  const [run, setRun] = useState(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const mutation = useRef(false);

  function navigate(next) {
    window.location.hash = next;
    setSurface(next);
  }

  useEffect(() => {
    const update = () => setSurface(currentSurface());
    window.addEventListener('hashchange', update);
    return () => window.removeEventListener('hashchange', update);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    async function initialize() {
      try {
        setBootstrap(await api('/bootstrap', undefined, controller.signal));
        const lastId = sessionStorage.getItem('workcell.run');
        if (lastId && !mutation.current) {
          const lastRun = await api(runPath(lastId), undefined, controller.signal).catch(() => null);
          if (lastRun && !mutation.current) setRun((current) => current ?? lastRun);
        }
      } catch (problem) {
        if (!controller.signal.aborted) setError(problem.message);
      }
    }
    initialize();
    return () => controller.abort();
  }, [refresh]);

  const runId = run?.id;
  const status = run?.status;
  useEffect(() => {
    if (surface !== 'operator' || runId || !bootstrap) return;
    const controller = new AbortController();
    let timer;
    async function findRun() {
      try {
        const { active_run_id: activeId } = await api('/bootstrap', undefined, controller.signal);
        if (activeId) {
          const snapshot = await api(runPath(activeId), undefined, controller.signal);
          if (!controller.signal.aborted && !mutation.current) setRun((current) => current ?? snapshot);
          return;
        }
      } catch (problem) {
        if (!controller.signal.aborted) setError(problem.message);
      }
      if (!controller.signal.aborted) timer = window.setTimeout(findRun, 1800);
    }
    findRun();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [surface, runId, bootstrap]);
  useEffect(() => {
    if (!runId || TERMINAL.has(status) || busy) return;
    let timer;
    const controller = new AbortController();
    async function poll() {
      try {
        const snapshot = await api(runPath(runId), undefined, controller.signal);
        if (!controller.signal.aborted && !mutation.current) {
          setRun((current) => current?.id === runId ? snapshot : current);
          setError('');
        }
      } catch (problem) {
        if (!controller.signal.aborted && !mutation.current) setError(problem.message);
      }
      if (!controller.signal.aborted) timer = window.setTimeout(poll, 800);
    }
    timer = window.setTimeout(poll, 800);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [runId, status, busy]);

  async function perform(label, operation) {
    if (mutation.current) return false;
    mutation.current = true;
    setError('');
    setBusy(label);
    try {
      await operation();
      return true;
    } catch (problem) {
      setError(problem.message);
      return false;
    } finally {
      mutation.current = false;
      setBusy('');
    }
  }

  function storeRun(snapshot) {
    setRun(snapshot);
    sessionStorage.setItem('workcell.run', snapshot.id);
  }

  const makePlan = (protocol, level) => perform('planning', async () => {
    setReview(await api('/plan', { protocol, level }));
    setRun(null);
    sessionStorage.removeItem('workcell.run');
  });
  const importTimeline = (text) => perform('planning', async () => {
    let payload;
    try { payload = JSON.parse(text); }
    catch { throw new Error('Choose a valid JSON timeline file.'); }
    setReview(await api('/preview', { events: Array.isArray(payload) ? payload : payload?.events }));
    setRun(null);
    sessionStorage.removeItem('workcell.run');
  });
  const approve = () => perform('approving', async () => {
    storeRun(await api('/approve', { plan_id: review.id }));
  });
  const submitForm = (formId, data) => perform('answering', async () => {
    storeRun(await api(`${runPath(runId)}/form`, { form_id: formId, data }));
  });
  const recover = (action, note) => perform('recovering', async () => {
    storeRun(await api(`${runPath(runId)}/recover`, { action, ...(note ? { note } : {}) }));
  });
  const openArchive = (id) => perform('opening', async () => {
    const snapshot = await api(runPath(id));
    setReview(null);
    storeRun(snapshot);
    navigate('scientist');
  });
  function reset() {
    setReview(null);
    setRun(null);
    setError('');
    sessionStorage.removeItem('workcell.run');
  }

  return (
    <Shell
      surface={surface} onNavigate={navigate} bootstrap={bootstrap} trust={run?.trust}
      status={status} busy={busy} error={error} onDismissError={() => setError('')}
    >
      {!bootstrap ? (
        <section className="panel app-loading" aria-live="polite">
          <h1>{error ? 'Workcell service is unavailable' : 'Connecting to the workcell'}</h1>
          {error && <button className="button" onClick={() => { setError(''); setRefresh(refresh + 1); }}>Try again</button>}
        </section>
      ) : surface === 'lab' ? (
        <Laboratory />
      ) : surface === 'experiments' ? (
        <Experiments />
      ) : surface === 'operator' ? (
        <Operator run={run} bootstrap={bootstrap} busy={busy} onSubmit={submitForm}
          onRecover={recover} onBack={() => navigate('scientist')} />
      ) : (
        <Scientist bootstrap={bootstrap} review={review} run={run} busy={busy}
          onPlan={makePlan} onImportTimeline={importTimeline} onApprove={approve} onReset={reset} onOpenArchive={openArchive}
          onOperator={() => navigate('operator')} />
      )}
    </Shell>
  );
}

createRoot(document.getElementById('root')).render(<App />);
