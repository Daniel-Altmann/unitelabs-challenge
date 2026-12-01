import { useId, useRef } from 'react';

const PATHS = {
  workcell: <><path d="M3 19.5h18M5 19.5v-2m14 2v-2M7 16h10M9 16v-4l4-3 3 2.5"/><circle cx="13" cy="8" r="2"/><path d="M16 11.5v3m-2.5 0h5"/></>,
  scientist: <><path d="M9 3h6m-5 0v7l-4.1 6.8A2 2 0 0 0 7.6 20h8.8a2 2 0 0 0 1.7-3.2L14 10V3M8 15h8"/><path d="M11 17h.01m3 1h.01"/></>,
  experiments: <><rect x="5" y="4" width="14" height="16" rx="2"/><path d="M9 8h6M9 12h6m-6 4h3"/></>,
  operator: <><rect x="5" y="4" width="14" height="16" rx="2"/><path d="M9 8h6m-6 4h6m-6 4h3"/></>,
  shield: <><path d="M12 3 5 6v5c0 4.5 3 7 7 10 4-3 7-5.5 7-10V6l-7-3Z"/><path d="m9 12 2 2 4-4"/></>,
  simulated: <><path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z"/><path d="m4 7.5 8 4.5 8-4.5M12 12v9"/></>,
  connected: <><path d="M5 12a7 7 0 0 1 7-7m0 14a7 7 0 0 0 7-7m-11 0a4 4 0 0 1 4-4m0 8a4 4 0 0 0 4-4"/><circle cx="12" cy="12" r="1"/></>,
  chevron: <path d="m6 9 6 6 6-6"/>,
  check: <path d="m5 12 4 4L19 6"/>,
  info: <><circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/></>,
  warning: <><path d="M10.3 4.2 2.8 17.5A1.7 1.7 0 0 0 4.3 20h15.4a1.7 1.7 0 0 0 1.5-2.5L13.7 4.2a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4m0 3h.01"/></>,
  clock: <><circle cx="12" cy="12" r="8"/><path d="M12 7v5l3 2"/></>,
  close: <path d="m6 6 12 12M18 6 6 18"/>,
};

const RUN_STATUS = {
  starting: ['Starting', 'clock'],
  running: ['Running', 'connected'],
  waiting: ['Operator input needed', 'clock'],
  error: ['Needs attention', 'warning'],
  completed: ['Run complete', 'check'],
  stopped: ['Run stopped', 'info'],
  paused: ['Paused', 'clock'],
};

function Icon({ name }) {
  return (
    <svg aria-hidden="true" focusable="false" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      {PATHS[name]}
    </svg>
  );
}

function TrustPanel({ trust, bootstrap }) {
  const panel = useRef(null);
  const summary = useRef(null);
  const titleId = useId();
  const context = trust ?? bootstrap?.trust;
  const mode = context?.mode ?? (bootstrap?.mode === 'demo' ? 'SIMULATED' : null);
  const devices = context?.devices ?? [];
  const limits = context?.limits ?? bootstrap?.limits ?? [];
  const checklist = context?.overnight ?? [];
  const escalation = context?.escalation ?? bootstrap?.escalation;
  const unverified = devices.filter(device => !device.state || device.state.toLowerCase() === 'unverified').length;
  const hasReadinessEvidence = checklist.length > 0;
  const ready = hasReadinessEvidence && checklist.every(item => item.passed === true) && devices.length > 0 && unverified === 0;
  const deviceStatus = devices.length === 0 ? 'Device state unverified'
    : unverified > 0 ? `${unverified} device ${unverified === 1 ? 'state' : 'states'} unverified`
      : 'Device states reported';

  function handleEscape(event) {
    if (event.key === 'Escape' && panel.current?.open) {
      panel.current.open = false;
      summary.current?.focus();
    }
  }

  return (
    <div className="workcell-trust">
      <div className="workcell-trust-inner">
        <div className="workcell-trust-summary">
          <span className={`workcell-mode${mode === 'SIMULATED' ? ' is-simulation' : ''}`}>
            <Icon name={mode === 'SIMULATED' ? 'simulated' : 'connected'} />
            {mode ?? (bootstrap ? 'Mode unverified' : 'Connecting')}
          </span>
          {bootstrap?.mode === 'demo' && <span className="workcell-source">Recorded replay</span>}
          <span className="workcell-device-state"><Icon name={unverified || !devices.length ? 'info' : 'check'} />{deviceStatus}</span>
        </div>
        <details ref={panel} className="workcell-trust-details" onKeyDown={handleEscape}>
          <summary ref={summary}>
            <Icon name="shield" />
            <span>Trust &amp; readiness</span>
            <span className="workcell-chevron"><Icon name="chevron" /></span>
          </summary>
          <section aria-labelledby={titleId} className="workcell-trust-card">
            <div className="workcell-trust-card-head">
              <h2 id={titleId}>Trust &amp; readiness</h2>
              <span className={`workcell-readiness${ready ? ' is-verified' : ''}`}>
                <Icon name={ready ? 'check' : 'info'} />
                {ready ? 'Overnight checks complete' : 'Overnight readiness unverified'}
              </span>
            </div>
            <div className="workcell-trust-grid">
              <section>
                <h3>Device safe states</h3>
                {devices.length > 0 ? (
                  <ul className="workcell-device-list">
                    {devices.map(device => (
                      <li key={device.id}><span>{device.label}</span><strong>{device.state || 'Unverified'}</strong></li>
                    ))}
                  </ul>
                ) : <p>Awaiting workcell status.</p>}
              </section>
              <section className="workcell-trust-checks">
                <h3>Overnight checklist</h3>
                {hasReadinessEvidence ? (
                  <ul className="workcell-trust-list">
                    {checklist.map(item => (
                      <li key={item.label}>
                        <span className={`workcell-check-icon${item.passed ? ' is-verified' : ''}`}>
                          <Icon name={item.passed ? 'check' : 'info'} />
                        </span>
                        <span>{item.label}<small>{item.passed ? 'Confirmed' : 'Pending verification'}</small></span>
                      </li>
                    ))}
                  </ul>
                ) : <p>Awaiting readiness checks.</p>}
                {limits.length > 0 && <>
                  <h3>Run limits</h3>
                  <ul className="workcell-limit-list">
                    {limits.map(limit => <li key={limit}>{limit}</li>)}
                  </ul>
                </>}
              </section>
            </div>
            {escalation && (
              <div className="workcell-escalation"><Icon name="warning" /><p><strong>Escalation</strong>{escalation}</p></div>
            )}
          </section>
        </details>
      </div>
    </div>
  );
}

export default function Shell({ surface, onNavigate, bootstrap, trust, status, busy, error, onDismissError, children }) {
  const step = RUN_STATUS[status];
  const options = [['scientist', 'Scientist console'], ['operator', 'Operator app'], ['experiments', 'Experiments']];
  const mainContent = useRef(null);

  function jumpToContent(event) {
    event.preventDefault();
    mainContent.current?.focus();
  }

  return (
    <div className="workcell-shell">
      <a className="workcell-skip" href="#workcell-content" onClick={jumpToContent}>Skip to content</a>
      <header className="workcell-header">
        <div className="workcell-header-inner">
          <div className="workcell-brand">
            <span className="workcell-emblem"><Icon name="workcell" /></span>
            <div><strong>Workcell Review</strong><span>UniteLabs challenge</span></div>
          </div>
          <nav className="workcell-navigation" aria-label="Workcell views">
            {options.map(([id, label]) => (
              <a key={id} href={`#${id}`} aria-current={surface === id ? 'page' : undefined}
                onClick={event => {
                  if (!event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
                    event.preventDefault();
                    onNavigate(id);
                  }
                }}>
                <Icon name={id} /><span>{label}</span>
              </a>
            ))}
          </nav>
          <div className="workcell-header-status" aria-live="polite">
            {step && <span className={`workcell-run-status is-${status}`}><Icon name={step[1]} />{step[0]}</span>}
          </div>
        </div>
        <TrustPanel trust={trust} bootstrap={bootstrap} />
      </header>
      <main id="workcell-content" ref={mainContent} tabIndex={-1}
        className={`workcell-content is-${surface}`}>
        {error && (
          <div className="workcell-error" role="alert">
            <Icon name="warning" /><p>{error}</p>
            <button type="button" className="workcell-error-dismiss" aria-label="Dismiss error" onClick={onDismissError}>
              <Icon name="close" />
            </button>
          </div>
        )}
        <div className="workcell-view" aria-busy={Boolean(busy)}>{children}</div>
      </main>
    </div>
  );
}
