import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { stateAt, timelineConflicts } from '../../timeline/state.js';
import WorkcellMap from './WorkcellMap.jsx';
import { makeScale } from './timelineScale.js';
import { DEVICES, STATIONS, eventStation, formatTime, plateColor, stationFor, statusIcons, statusLabels } from './geometry.js';
import './twin.css';

export { WorkcellMap };

const Scene = lazy(() => import('./Scene.jsx'));
const EMPTY = [];
const KIND = {
  protocol: 'Protocol step',
  added_by_agent: 'Added by the agent',
  operator: 'Operator input',
  wait: 'Wait',
  error: 'Error',
};

const ordered = (a, b) => a.t_start - b.t_start || a.t_end - b.t_end || String(a.id).localeCompare(String(b.id));

function Caption({ event, live, following, onFollow }) {
  return (
    <div className="twin-caption" aria-live="off">
      <div>
        <span className={`twin-kind-mark is-${event?.kind ?? 'protocol'}`}>{event
          ? event.kind === 'added_by_agent' ? 'Not in your protocol' : KIND[event.kind] ?? event.kind
          : 'Current step'}</span>
        <p>{event?.label ?? 'Move the playhead to inspect a step.'}</p>
        {event?.reason && <p className="twin-step-reason">{event.reason}</p>}
      </div>
      {live && <button className="twin-button twin-live" type="button" aria-pressed={following} onClick={onFollow}>
        {following ? '● Following live' : '↪ Back to live'}
      </button>}
    </div>
  );
}

function EventStrip({ events, scale, selected, conflicts, onSelect, overlay = false }) {
  return (
    <div className={`twin-event-strip${overlay ? ' twin-overlay-strip' : ''}`}>
      {events.map(event => {
        const start = scale.percent(event.t_start);
        const width = Math.max(0, scale.percent(event.t_end) - start);
        const conflict = conflicts.some(item => item.eventIds.includes(event.id));
        const label = `${event.label}, ${KIND[event.kind] ?? event.kind}, ${formatTime(event.t_start)}${event.estimate || event.estimated ? ', estimated' : ''}${conflict ? ', conflict' : ''}`;
        return <button key={event.id} type="button" className={`twin-event is-${event.kind}${conflict ? ' is-conflict' : ''}`}
          style={{ left: `${start}%`, width: `${width}%` }}
          aria-pressed={selected === event.id} aria-label={label} title={label}
          onClick={() => onSelect(event)}>
          {width >= 9 && <span>{event.kind === 'error' ? '! ' : event.kind === 'added_by_agent' ? '+ ' : ''}{event.label}</span>}
        </button>;
      })}
    </div>
  );
}

function Lanes({ events, overlays, value, scale, selected, conflicts, duration, onSeek, onSelect }) {
  const matched = new Set([...events, ...overlays].map(event => event.device));
  const laneNames = [...DEVICES, ...[...matched].filter(device =>
    device && !DEVICES.some(([id]) => id === device)
  ).map(device => [device, device.replaceAll('_', ' ')])];
  const surface = useRef(null);
  const drag = useRef(false);
  const [offset, setOffset] = useState(0);
  const count = events.length + overlays.length;
  const minWidth = Math.min(1150, Math.max(560, count * 13 + 115));
  const tickCount = 5;

  function dragSeek(event) {
    const rect = surface.current?.getBoundingClientRect();
    if (!rect) return;
    const percent = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    onSeek(scale.inverse(percent * scale.visibleDuration));
  }

  function pointerDown(event) {
    if (event.button !== 0 || event.target.closest('button')) return;
    drag.current = true;
    event.currentTarget.setPointerCapture(event.pointerId);
    dragSeek(event);
  }

  function pointerMove(event) {
    if (drag.current) dragSeek(event);
  }

  function stopDrag() {
    drag.current = false;
  }

  return (
    <div className="twin-lane-scroll" onScroll={event => setOffset(event.currentTarget.scrollLeft)}>
      <div className="twin-lanes" style={{ minWidth }} onPointerDown={pointerDown} onPointerMove={pointerMove}
        onPointerUp={stopDrag} onPointerCancel={stopDrag} onLostPointerCapture={stopDrag}>
        <div className="twin-lane-labels" style={{ transform: offset ? `translateX(${offset}px)` : undefined }}>
          <div className="twin-lane-label twin-axis-label">Elapsed</div>
          {laneNames.map(([id, label]) => <div key={id} className="twin-lane-label">{label}</div>)}
        </div>
        <div className="twin-lane-surface" ref={surface}>
          <div className="twin-axis">
            {Array.from({ length: tickCount + 1 }, (_, index) => {
              const tick = index / tickCount * scale.visibleDuration;
              return <span key={index} style={{ left: `${index / tickCount * 100}%` }}>{formatTime(scale.inverse(tick))}</span>;
            })}
          </div>
          {laneNames.map(([id]) => {
            const primary = events.filter(event => event.device === id);
            const predicted = overlays.filter(event => event.device === id);
            return <div key={id} className={`twin-lane-row${overlays.length ? ' has-overlay' : ''}`}>
              <EventStrip events={primary} selected={selected} scale={scale} conflicts={conflicts} onSelect={onSelect} />
              {overlays.length > 0 && <EventStrip events={predicted} selected={selected} scale={scale}
                conflicts={EMPTY} onSelect={onSelect} overlay />}
            </div>;
          })}
          <div className="twin-grid" aria-hidden="true">
            {Array.from({ length: tickCount + 1 }, (_, index) => <i key={index} style={{ left: `${index / tickCount * 100}%` }} />)}
          </div>
          {scale.breaks.map(item => <i key={item.start} className="twin-axis-break"
            aria-label={`Compressed wait from ${formatTime(item.realStart)} to ${formatTime(item.realEnd)}`}
            title={`Wait compressed: ${formatTime(item.realStart)}–${formatTime(item.realEnd)}`}
            style={{ left: `${item.start / scale.visibleDuration * 100}%`, width: `${(item.end - item.start) / scale.visibleDuration * 100}%` }}>⌁</i>)}
          {conflicts.map(item => <i key={item.id} className="twin-conflict-region" title={item.label}
            style={{ left: `${scale.percent(item.t_start)}%`, width: `${scale.percent(item.t_end) - scale.percent(item.t_start)}%` }} />)}
          <div className="twin-needle" aria-hidden="true" style={{ left: `${duration ? scale.percent(value) : 0}%` }} />
        </div>
      </div>
    </div>
  );
}

function PlateDetails({ plate, id, events, onSelect, onClose }) {
  return (
    <aside className="twin-plate-details" aria-label={`Plate ${id} history`}>
      <div><i style={{ background: plateColor(id) }} /> <strong>{id}</strong> · {stationFor(plate?.station)?.label ?? plate?.station ?? 'Position unknown'}</div>
      <button type="button" className="twin-button" onClick={onClose}>Close</button>
      <ul>
        {events.filter(event => event.plate_id === id || plate?.history?.includes(event.id)).map(event =>
          <li key={event.id}><button className="twin-detail-link" type="button" onClick={() => onSelect(event)}>
            <time>{formatTime(event.t_start)}</time> {event.label}
          </button></li>
        )}
      </ul>
    </aside>
  );
}

function Deviations({ events, forecast, onSelect }) {
  const available = [...forecast];
  const deviations = [];
  for (const event of events) {
    if (event.kind === 'error') {
      deviations.push([event, event.params?.injected_demo ? 'Injected demo error' : 'Recorded error']);
      continue;
    }
    if (event.params?.in_progress || event.params?.answered === false) continue;
    const similar = (step) => step.device === event.device && step.action === event.action;
    const matchesId = (step) => step.protocol_step_id && step.protocol_step_id === event.protocol_step_id;
    const exact = available.findIndex(step => matchesId(step) || similar(step) && step.plate_id === event.plate_id);
    const match = exact >= 0 ? exact : available.findIndex(similar);
    if (match < 0) continue;
    const [expected] = available.splice(match, 1);
    const change = (event.t_end - event.t_start) - (expected.t_end - expected.t_start);
    if (Math.abs(change) >= 1) {
      deviations.push([event, `${Math.abs(change).toFixed(1)} s ${change > 0 ? 'longer' : 'shorter'}`]);
    }
  }

  return deviations.length > 0 && <details className="twin-details">
    <summary>{deviations.length} timing {deviations.length === 1 ? 'difference' : 'differences'} or errors</summary>
    <ul>{deviations.map(([event, label]) => <li key={event.id}><button className="twin-detail-link" type="button"
      onClick={() => onSelect(event)}>{event.label} · {label}</button></li>)}</ul>
  </details>;
}

function Details({ event }) {
  if (!event) return null;
  const params = event.params ?? {};
  const teachpoints = event.teachpoints ?? EMPTY;
  return (
    <details className="twin-details">
      <summary>Step details</summary>
      <dl>
        <dt>Device</dt><dd>{DEVICES.find(([id]) => id === event.device)?.[1] ?? event.device}</dd>
        <dt>Action</dt><dd>{event.action}</dd>
        <dt>Timing</dt><dd>{formatTime(event.t_start)}–{formatTime(event.t_end)} · {event.source}{event.estimated || event.estimate ? ' · estimated' : ''}</dd>
        {event.protocol_line != null && <><dt>Protocol</dt><dd>{event.protocol_line}</dd></>}
        {event.plate_id && <><dt>Plate</dt><dd>{event.plate_id}</dd></>}
        {teachpoints.length > 0 && <><dt>Teachpoints</dt><dd>{teachpoints.map(point => typeof point === 'string' ? point : point.name).join(' → ')}</dd></>}
      </dl>
      {Object.keys(params).length > 0 && <pre>{JSON.stringify(params, null, 2)}</pre>}
    </details>
  );
}

export default function Twin({
  events = EMPTY, predictedEvents = EMPTY, selectedId, onSelect, time, onTimeChange,
  live = false, liveTime, compact = false, tour = false, guided = false, operatorForm, focusStation, initialTime = 0,
}) {
  const sequence = useMemo(() => [...events].sort(ordered), [events]);
  const forecast = useMemo(() => [...predictedEvents].sort(ordered), [predictedEvents]);
  const [internalTime, setTime] = useState(initialTime);
  const [internalSelect, setSelect] = useState(null);
  const [view, setView] = useState(guided ? 'guided' : 'overview');
  const [speed, setSpeed] = useState(1);
  const [playing, setPlaying] = useState(() => tour && !window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const [collected, setCollected] = useState(false);
  const [following, setFollowing] = useState(live);
  const [autoFollow, setAuto] = useState(false);
  const [compress, setCompress] = useState(false);
  const [inspect, setInspect] = useState(false);
  const [overlay, setOverlay] = useState(false);
  const [fallback, setFallback] = useState(false);
  const [mapView, showMap] = useState(false);
  const [plateId, setPlate] = useState(null);

  const actualEnd = Math.max(0, ...sequence.map(event => event.t_end));
  const now = Number.isFinite(liveTime) ? liveTime : actualEnd;
  const runEnd = Math.max(actualEnd, live ? now : 0);
  const duration = Math.max(runEnd, ...(overlay ? forecast.map(event => event.t_end) : []));
  const lineTime = Math.max(0, Math.min(duration, live && following ? now : time ?? internalTime));
  const conflicts = useMemo(() => timelineConflicts(sequence), [sequence]);
  const state = useMemo(() => stateAt(sequence, lineTime, conflicts), [sequence, lineTime, conflicts]);
  const overlaid = overlay ? forecast : EMPTY;
  const scale = useMemo(() => makeScale(overlaid.length ? [...sequence, ...overlaid] : sequence, duration, compress),
    [sequence, overlaid, duration, compress]);
  const allEvents = useMemo(() => [...sequence, ...overlaid].sort(ordered), [sequence, overlaid]);
  const explicit = selectedId === undefined ? internalSelect : selectedId;
  const event = explicit ? allEvents.find(item => item.id === explicit) ?? state.selected : state.selected;
  const activeLane = focusStation ?? (view.startsWith('station:') ? view.slice(8) : undefined);
  const previousArmStation = useMemo(() => {
    const completed = sequence.findLast(item => item.device === 'arm' && item.t_end <= lineTime && (item.to_station || item.from_station));
    return stationFor(completed?.to_station ?? completed?.from_station);
  }, [sequence, lineTime]);

  const actions = useRef({ onTimeChange, onSelect });
  actions.current = { onTimeChange, onSelect };
  const publish = useCallback(seconds => {
    setTime(seconds);
    actions.current.onTimeChange?.(seconds);
  }, []);

  useEffect(() => {
    if (live) setFollowing(true);
  }, [live]);

  const lastLiveSync = useRef(null);
  useEffect(() => {
    if (live && following && now !== lastLiveSync.current) {
      lastLiveSync.current = now;
      publish(now);
    }
  }, [live, following, now, publish]);

  const previousSelection = useRef(selectedId);
  useEffect(() => {
    const next = sequence.find(item => item.id === selectedId) ?? forecast.find(item => item.id === selectedId);
    if (next && previousSelection.current !== selectedId) {
      setFollowing(false);
      if (time === undefined) publish(next.t_start);
    }
    previousSelection.current = selectedId;
  }, [selectedId, sequence, forecast, publish, time]);

  const playback = useRef(lineTime);
  playback.current = lineTime;
  useEffect(() => {
    if (!playing) return undefined;
    let frame;
    let previous = null;
    const tick = stamp => {
      if (previous != null) {
        const target = scale.inverse(Math.min(scale.visibleDuration,
          scale.forward(playback.current) + (stamp - previous) / 1000 * speed));
        const handoff = guided && sequence.find(step => step.params?.confirmation
          && playback.current < step.t_end && target >= step.t_start + 1);
        if (handoff) {
          publish(Math.max(playback.current, handoff.t_start + 1));
          setPlaying(false);
          return;
        }
        publish(Math.min(duration, target));
        if (target >= duration - 0.0001) {
          setPlaying(false);
          return;
        }
      }
      previous = stamp;
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, speed, duration, publish, scale, guided, sequence]);

  function seek(value, clear = true) {
    setPlaying(false);
    setFollowing(false);
    publish(Math.max(0, Math.min(duration, value)));
    if (guided && value < duration) setCollected(false);
    if (clear) {
      setSelect(null);
      actions.current.onSelect?.(null, null);
    }
  }

  function select(step) {
    setSelect(step.id);
    actions.current.onSelect?.(step.id, step);
    seek(step.t_start, false);
  }

  function play() {
    if (!duration) return;
    setFollowing(false);
    if (playing) {
      setPlaying(false);
    } else {
      if (lineTime >= duration) { setCollected(false); publish(0); }
      setSelect(null);
      actions.current.onSelect?.(null, null);
      setPlaying(true);
    }
  }

  const next = sequence.find(step => step.t_start > lineTime + 0.01);
  const prev = sequence.findLast(step => step.t_start < lineTime - 0.01);
  const alert = sequence.find(step => step.t_start > lineTime + 0.01 && ['operator', 'error'].includes(step.kind));
  const toolEvent = state.active.find(step => step.kind === 'operator');
  const unmappedEvent = event && !eventStation(event) && event.kind !== 'operator' ? event : null;
  const webgl = !fallback && !mapView && !compact;
  const failWebgl = useCallback(() => setFallback(true), []);

  function hit({ plateId: id, station, device }) {
    if (id) {
      setPlate(id);
      const current = state.active.find(step => step.plate_id === id);
      if (current) select(current);
      return;
    }
    const match = stationFor(station);
    const matches = step => match ? eventStation(step)?.id === match.id : step.device === device;
    const current = state.active.find(matches);
    const nextStep = current ?? sequence.find(step => step.t_start >= lineTime && matches(step)) ?? sequence.findLast(matches);
    if (nextStep) select(nextStep);
    else if (match) setView(`station:${match.id}`);
  }

  function handleKey(event) {
    if (event.altKey || event.metaKey || event.ctrlKey || event.target.closest('button, select, input, summary, [role=button]')) return;
    if (event.key === ' ') play();
    else if (event.key === 'ArrowLeft') seek(lineTime - (event.shiftKey ? 10 : 1));
    else if (event.key === 'ArrowRight') seek(lineTime + (event.shiftKey ? 10 : 1));
    else return;
    event.preventDefault();
  }

  const map = <WorkcellMap state={state} focusStation={activeLane} selectedStation={eventStation(event)?.id}
    previousArmStation={previousArmStation} onHit={hit} plateId={plateId} />;

  return (
    <section className={`lab-twin${compact ? ' is-compact' : ''}`} aria-label="Workcell preview and timeline" tabIndex={0} onKeyDown={handleKey}>
      {!compact && <div className="twin-scene-tools">
        <label>Camera <select className="twin-select" aria-label="Camera preset" value={view} onChange={event => setView(event.target.value)} disabled={!webgl}>
          {guided && <option value="guided">Guided camera</option>}
          <option value="overview">Overview</option>
          <option value="top">Top-down</option>
          <option value="arm">Follow arm</option>
          {STATIONS.map(station => <option key={station.id} value={`station:${station.id}`}>{station.label}</option>)}
        </select></label>
        <label className="twin-check"><input type="checkbox" checked={autoFollow} disabled={!webgl} onChange={event => setAuto(event.target.checked)} /> Follow active device</label>
        <button type="button" className="twin-button twin-map-toggle" onClick={() => showMap(!mapView)} disabled={fallback}>
          {webgl ? 'Show 2D map' : fallback ? '2D fallback' : 'Show 3D view'}
        </button>
      </div>}
      <div className="twin-scene">
        {webgl ? <Suspense fallback={map}><Scene operatorForm={live && following ? operatorForm : undefined} state={state} view={view === 'arm' ? 'arm' : view.startsWith('station:') ? 'close' : view}
          focusStation={activeLane} autoFollow={autoFollow} onFailure={failWebgl} onHit={hit} selectedEvent={event}
          previousArmStation={previousArmStation} /></Suspense> : map}
        <span className="twin-schematic">{tour && webgl ? 'Drag to rotate · Scroll to zoom' : 'Schematic laboratory model'}</span>
        {toolEvent && !guided && <div className="twin-task-callout"><span aria-hidden="true">Ⅱ</span> {toolEvent.label}</div>}
        {!toolEvent && unmappedEvent && <div className="twin-task-callout"><span aria-hidden="true">◇</span> {unmappedEvent.label}</div>}
      </div>
      {!compact && <>
        <div className="twin-controls">
          <button type="button" className="twin-button" aria-label="Previous step" title="Previous step" disabled={!prev}
            onClick={() => prev && select(prev)}>‹</button>
          <button type="button" className="twin-button twin-play" disabled={!duration} onClick={play}>{playing ? 'Ⅱ Pause' : '▶ Play'}</button>
          <button type="button" className="twin-button" aria-label="Next step" title="Next step" disabled={!next}
            onClick={() => next && select(next)}>›</button>
          <label>Speed <select aria-label="Playback speed" className="twin-select" value={speed} onChange={event => setSpeed(Number(event.target.value))}>
            {[1, 2, 5, 10, 25, 50, 100].map(rate => <option key={rate} value={rate}>{rate}×</option>)}
          </select></label>
          {alert && <button type="button" className="twin-button" onClick={() => select(alert)}>Next alert</button>}
          <span className="twin-time">{formatTime(lineTime)} / {formatTime(duration)}</span>
        </div>
        <label className="twin-seek">
          <span className="twin-visually-hidden">Timeline playhead</span>
          <input type="range" min="0" max={scale.visibleDuration} step="any"
            value={scale.forward(lineTime)} disabled={!duration} aria-valuetext={formatTime(lineTime)}
            onChange={event => seek(scale.inverse(Number(event.target.value)))} />
        </label>
        {guided && toolEvent?.params.confirmation ? <div className="guided-handoff">
          <div><small>Operator handoff · {stationFor(toolEvent.params.station)?.label}</small>
            <p>{toolEvent.label}</p></div>
          <button type="button" className="twin-button" onClick={() => {
            seek(toolEvent.t_end);
            setCollected(toolEvent.t_end === duration);
            setPlaying(toolEvent.t_end < duration);
          }}>{toolEvent.params.confirmation}</button>
        </div> : guided && collected && lineTime === duration
          ? <div className="guided-handoff" role="status"><div><small>Simulation complete</small>
            <p>Plate P1 collected at Output 1.</p></div><button type="button" className="twin-button" onClick={play}>Replay</button></div>
          : <Caption event={event} live={live} following={following} onFollow={() => { setPlaying(false); setFollowing(true); setSelect(null); actions.current.onSelect?.(null, null); publish(now); }} />}
        {tour && <button className="lab-inspect" aria-expanded={inspect} onClick={() => setInspect(!inspect)}>Timeline &amp; devices <span aria-hidden="true">{inspect ? '−' : '+'}</span></button>}
        {(!tour || inspect) && <>
        <Lanes events={sequence} overlays={overlaid} value={lineTime} scale={scale}
          selected={event?.id} duration={duration} onSeek={seek} onSelect={select} conflicts={state.conflicts} />
        <div className="twin-options">
          <label className="twin-check"><input type="checkbox" checked={compress} onChange={event => setCompress(event.target.checked)} /> Compress long idle waits</label>
          {forecast.length > 0 && <label className="twin-check"><input type="checkbox" checked={overlay} onChange={event => setOverlay(event.target.checked)} /> Overlay prediction</label>}
          <span className="twin-overlay-note">{overlay ? 'Dashed bars are predicted; solid bars are recorded.' : sequence.some(step => step.estimate || step.estimated) ? 'Some timings are estimated.' : ''}</span>
        </div>
        <div className="twin-key" aria-label="Timeline legend">
          {Object.entries(KIND).map(([id, label]) => <span key={id} className={`twin-kind-mark is-${id}`}>{label}</span>)}
        </div>
        {state.conflicts.length > 0 && <aside className="twin-conflicts" aria-label="Timeline conflicts">
          <strong>! {state.conflicts.length} {state.conflicts.length === 1 ? 'conflict' : 'conflicts'}</strong>
          <ul>{state.conflicts.map(item => <li key={item.id}><button type="button" className="twin-detail-link"
            onClick={() => seek(item.t_start)}>{formatTime(item.t_start)} · {item.label}</button></li>)}</ul>
        </aside>}
        {overlay && <Deviations events={sequence} forecast={forecast} onSelect={select} />}
        <Details event={event} />
        </>}
      </>}
      {(!tour || inspect) && <>
      <div className="twin-statuses" aria-label="Device activity">
        {DEVICES.map(([id, label]) => {
          const status = state.devices[id]?.status ?? 'idle';
          return <button type="button" key={id} className={`twin-device is-${status}`} onClick={() => hit({ device: id })}
            title={`${label}: ${statusLabels[status]}`}>
            <span aria-hidden="true">{statusIcons[status]}</span> {label}<span className="twin-status-word"> {statusLabels[status]}</span>
          </button>;
        })}
      </div>
      {Object.keys(state.plates).length > 0 && <div className="twin-plates" aria-label="Tracked plates">
        {Object.keys(state.plates).map(id => <button key={id} type="button" className="twin-button"
          aria-pressed={plateId === id} onClick={() => setPlate(plateId === id ? null : id)}><i style={{ background: plateColor(id) }} />{id}</button>)}
      </div>}
      </>}
      {plateId && <PlateDetails id={plateId} plate={state.plates[plateId]} events={sequence} onSelect={select} onClose={() => setPlate(null)} />}
    </section>
  );
}
