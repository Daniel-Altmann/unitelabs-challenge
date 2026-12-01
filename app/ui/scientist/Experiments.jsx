import { useEffect, useState } from 'react';
import { api } from '../api.js';

const STATUS = {
  pending: 'Awaiting decision', approved: 'Approved', rejected: 'Rejected',
  scheduled: 'Scheduled', running: 'Running', awaiting_input: 'Operator input needed',
  completed: 'Completed', failed: 'Failed', cancelled: 'Cancelled',
};
const dateFormat = new Intl.DateTimeFormat(undefined, {
  day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
  timeZone: 'Europe/Berlin', timeZoneName: 'short',
});

function stamp(iso) {
  return iso ? <time dateTime={iso}>{dateFormat.format(new Date(iso))}</time> : null;
}

function statusText(status) {
  return STATUS[status] ?? 'No run yet';
}

function useLiveLedger(path) {
  const [snapshot, setSnapshot] = useState(null);
  useEffect(() => {
    if (!path) return undefined;
    let timer;
    const controller = new AbortController();
    async function read() {
      try {
        const response = await api(path, undefined, controller.signal);
        if (!controller.signal.aborted) {
          setSnapshot({ path, data: response, error: '' });
        }
      } catch (problem) {
        if (!controller.signal.aborted) setSnapshot(current => ({
          path, data: current?.path === path ? current.data : null, error: problem.message,
        }));
      }
      if (!controller.signal.aborted) timer = window.setTimeout(read, 2000);
    }
    void read();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [path]);
  return snapshot?.path === path ? snapshot : { data: null, error: '' };
}

function Run({ run }) {
  const forms = run.operator_requests ?? [];
  const decision = typeof run.result?.passed === 'boolean' ? (run.result.passed ? ' · Acceptance passed' : ' · Acceptance failed') : '';
  return <article className="experiment-run">
    <strong>{statusText(run.status)}</strong> {stamp(run.finished_at ?? run.created_at)}
    {run.platform_run_id && <p>Platform run <code>{run.platform_run_id}</code></p>}
    {run.error && <p role="status">{run.error}</p>}
    {run.result && <details>
      <summary>Result{decision}</summary>
      <pre>{JSON.stringify(run.result, null, 2)}</pre>
    </details>}
    {forms.length > 0 && <details>
      <summary>Operator requests ({forms.length})</summary>
      <ol className="experiment-forms">{forms.map(form => <li key={form.id}>
        <strong>{form.prompt}</strong>
        <p>{form.answered_at ? <>Answered by {form.answered_by ?? 'operator'}{form.answer_source === 'demo' ? ' (demo)' : ''} · {stamp(form.answered_at)}</>
          : <>Waiting · {stamp(form.created_at)}</>}</p>
        {form.answer && <pre>{JSON.stringify(form.answer, null, 2)}</pre>}
      </li>)}</ol>
    </details>}
  </article>;
}

function Thread({ thread }) {
  return <section className="sci-card experiment-thread" aria-labelledby="experiment-thread-title">
    <h2 id="experiment-thread-title">{thread.title}</h2>
    <p>{thread.goal}</p>
    <dl className="experiment-facts">
      <div><dt>Success criterion</dt><dd>{thread.success_criterion}</dd></div>
      <div><dt>Updated</dt><dd>{stamp(thread.updated_at)}</dd></div>
    </dl>
    <details><summary>Protocol</summary><pre>{thread.protocol}</pre></details>
    <h3>Proposals</h3>
    {thread.proposals?.length ? thread.proposals.map(proposal => <details key={proposal.id}>
      <summary>{proposal.summary} · {statusText(proposal.status)}</summary>
      <p>{proposal.rationale}</p>
      {proposal.decided_by && <p>Decided by {proposal.decided_by} · {stamp(proposal.decided_at)}</p>}
      {proposal.decision_note && <p>{proposal.decision_note}</p>}
      <pre>{JSON.stringify(proposal.plan, null, 2)}</pre>
    </details>) : <p>No proposals yet.</p>}
    <h3>Runs</h3>
    {thread.runs?.length ? thread.runs.map(run => <Run key={run.id} run={run} />) : <p>No runs yet.</p>}
  </section>;
}

export default function Experiments() {
  const [selected, setSelected] = useState(null);
  const { data: overview, error: overviewError } = useLiveLedger('/experiments');
  const threads = overview?.experiments ?? [];
  const selectedId = threads.some(thread => thread.id === selected) ? selected : threads[0]?.id;
  const { data: thread, error: threadError } = useLiveLedger(selectedId ? '/experiments/' + encodeURIComponent(selectedId) : null);

  return <div className="sci-workspace">
    <header className="sci-heading">
      <div><h1>Experiments</h1><p>Follow proposals, runs and operator answers recorded by the experiment harness.</p></div>
    </header>
    {overviewError && <p role="alert">{overviewError}</p>}
    {!overview && !overviewError && <p role="status">Loading experiments…</p>}
    {overview && threads.length === 0 && <section className="sci-card"><p>No experiments are recorded in the local ledger yet.</p></section>}
    {threads.length > 0 && <div className="experiment-grid">
      <nav className="sci-card sci-examples" aria-label="Experiment threads">
        <h2>Threads</h2>
        <ul>{threads.map(item => <li key={item.id}>
          <button type="button" className="sci-example" aria-pressed={selectedId === item.id} onClick={() => setSelected(item.id)}>
            <span>{item.title}<small>{statusText(item.latest_run_status)}</small></span>
            <span className="sci-example-level">{item.run_count} {item.run_count === 1 ? 'run' : 'runs'}</span>
          </button>
        </li>)}</ul>
      </nav>
      {threadError && <p role="alert">{threadError}</p>}
      {thread ? <Thread thread={thread} /> : !threadError && <p role="status">Loading thread…</p>}
    </div>}
  </div>;
}
