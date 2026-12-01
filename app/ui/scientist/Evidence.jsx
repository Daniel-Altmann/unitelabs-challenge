import { useMemo, useState } from 'react';

const wells = /^[A-H](?:[1-9]|1[0-2])$/i;
const rowOrder = 'ABCDEFGH';
const columns = Array.from({ length: 12 }, (_, index) => index + 1);
const numberFormat = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 5 });
const label = key => key.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase());
const asTime = value => new Date(value).toLocaleString();
const reading = value => typeof value === 'number' && Number.isFinite(value);
const display = value => reading(value) ? numberFormat.format(value) : String(value);

function findPlates(result, read) {
  const plateMap = read?.params?.plate_map ?? result.plate_map ?? {};
  const manual = read?.params?.readings;
  const direct = result.readings ?? result.wells;
  const input = direct && typeof direct === 'object' && !Array.isArray(direct) ? direct : null;
  const plates = [];
  function collect(value, name) {
    if (!value || typeof value !== 'object') return;
    if (Array.isArray(value)) {
      value.forEach((item, index) => collect(item, item?.barcode ?? item?.plate ?? `${name} ${index + 1}`));
      return;
    }
    const entries = Object.entries(value);
    const points = entries.filter(([well, od]) => wells.test(well) && reading(od));
    if (points.length) plates.push({ name, points: Object.fromEntries(points.map(([well, od]) => [well.toUpperCase(), od])), plateMap });
    else for (const [nestedName, data] of entries) collect(data, `${name} · ${label(nestedName)}`);
  }
  if (input) collect(input, result.plate ?? 'Recorded wells');
  else collect(result.raw ?? result.plates ?? manual, 'Read');
  return plates;
}

function category(map, well) {
  const item = map[well];
  const text = typeof item === 'object' && item !== null ? item.kind ?? item.type ?? '' : item ?? '';
  if (/standard/i.test(text)) return 'Standard';
  if (/sample/i.test(text)) return 'Sample';
  if (/blank/i.test(text)) return 'Blank';
  return '';
}

function Heatmap({ plates, result }) {
  const [selected, setSelected] = useState(0);
  const [focused, setFocused] = useState(null);
  const plate = plates[selected] ?? plates[0];
  const values = Object.values(plate.points);
  const low = Math.min(...values);
  const high = Math.max(...values);
  const flagged = new Set(result.above_threshold ?? []);
  const current = focused && Object.hasOwn(plate.points, focused) ? focused : Object.keys(plate.points)[0];
  function moveWell(event, row, column) {
    const offset = { ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0] }[event.key];
    if (!offset) return;
    event.preventDefault();
    let targetRow = rowOrder.indexOf(row) + offset[0];
    let targetColumn = column + offset[1];
    while (targetRow >= 0 && targetRow < rowOrder.length && targetColumn >= 1 && targetColumn <= columns.length) {
      const target = `${rowOrder[targetRow]}${targetColumn}`;
      if (Object.hasOwn(plate.points, target)) {
        event.currentTarget.closest('table').querySelector(`[data-well="${target}"]`)?.focus();
        setFocused(target);
        return;
      }
      targetRow += offset[0];
      targetColumn += offset[1];
    }
  }
  return <figure className="sci-heatmap">
    <figcaption className="sci-card-heading">
      <div><h2>Measured wells</h2><p>{result.wavelength_nm ? `${result.wavelength_nm} nm · optical density` : 'Recorded optical density'}</p></div>
      {plates.length > 1 && <label className="sci-field">Read
        <select value={selected} onChange={event => { setSelected(Number(event.target.value)); setFocused(null); }}>
          {plates.map(({ name }, index) => <option value={index} key={`${name}-${index}`}>{name}</option>)}
        </select>
      </label>}
    </figcaption>
    <div className="sci-wells-scroll">
      <table className="sci-wells" aria-label="Well measurements">
        <thead><tr><td /><th scope="col">1</th>{columns.slice(1).map(column => <th key={column} scope="col">{column}</th>)}</tr></thead>
        <tbody>{[...rowOrder].map(row => <tr key={row}><th scope="row">{row}</th>{columns.map(col => {
          const well = `${row}${col}`;
          const value = plate.points[well];
          const type = category(plate.plateMap, well);
          const hot = reading(value) ? (value - low) / (high - low || 1) : 0;
          const description = [well, reading(value) ? `${display(value)} OD` : 'Unmeasured', type, flagged.has(well) ? 'Above limit' : ''].filter(Boolean).join(' · ');
          return <td key={well}>{reading(value) ? <button type="button" title={description} aria-label={description}
            aria-pressed={current === well} data-well={well} tabIndex={current === well ? 0 : -1}
            onKeyDown={event => moveWell(event, row, col)} className={`sci-well ${flagged.has(well) ? 'is-flagged' : ''}`}
            style={{ '--density': Math.round(94 - 50 * hot) + '%' }} onClick={() => setFocused(well)}>
            {flagged.has(well) ? '!' : type ? type[0] : ''}
          </button> : <span className="sci-well is-empty" title={description} />}</td>;
        })}</tr>)}</tbody>
      </table>
    </div>
    <div className="sci-well-summary" aria-live="polite">
      <span><strong>{current}</strong> · {display(plate.points[current])} OD {category(plate.plateMap, current)}{flagged.has(current) ? ' · Above limit' : ''}</span>
      <small>{display(low)}–{display(high)} OD{flagged.size ? ' · ! Above limit' : ''}</small>
    </div>
  </figure>;
}

function csvField(value) {
  let text = String(value ?? '');
  if (typeof value === 'string' && /^[=+\-@\t\r\n]/.test(value.trimStart())) text = `'${text}`;
  return `"${text.replaceAll('"', '""')}"`;
}

function exportResults(result, plates) {
  const rows = plates.length
    ? [['Read', 'Well', 'Optical density', 'Well type'], ...plates.flatMap(plate => Object.entries(plate.points)
      .map(([well, value]) => [plate.name, well, value, category(plate.plateMap, well)]))]
    : [['Metric', 'Value'], ...Object.entries(result).map(([name, value]) => [name, typeof value === 'object' ? JSON.stringify(value) : value])];
  const csv = rows.map(row => row.map(csvField).join(',')).join('\r\n');
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'workcell-result.csv';
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function Readout({ result, read }) {
  const plates = useMemo(() => findPlates(result, read), [result, read]);
  const outcome = result.passed === true ? 'Pass' : result.passed === false ? 'Fail' : null;
  const value = reading(result.mean) ? { number: result.mean, unit: 'OD', name: 'Mean optical density' }
    : reading(result.mean_rate) ? { number: result.mean_rate, unit: '', name: 'Mean rate' }
      : reading(result.read_difference_pct) ? { number: result.read_difference_pct, unit: '%', name: 'Difference between reads' } : null;
  const flagged = result.above_threshold?.length;
  return <div className={`sci-evidence${plates.length ? ' sci-with-heatmap' : ''}`}>
    <section className="sci-card sci-result" aria-label="Result summary">
      {outcome && <span className={`sci-outcome is-${outcome.toLowerCase()}`}><span aria-hidden="true">{outcome === 'Pass' ? '✓' : '!'}</span> {outcome}</span>}
      {value ? <><div className="sci-result-value">{display(value.number)} {value.unit && <span>{value.unit}</span>}</div><p>{value.name}</p></>
        : <h2>{result.stop_reason ? 'Stopped before measurement' : 'Result recorded'}</h2>}
      {flagged !== undefined && <p><strong>{flagged}</strong> {flagged === 1 ? 'well' : 'wells'} above the limit</p>}
      {result.acceptance_rule && <div className="sci-rule"><strong>Acceptance rule</strong><p>{result.acceptance_rule}</p></div>}
      <div className="sci-result-actions"><button type="button" className="sci-button sci-secondary" onClick={() => exportResults(result, plates)}>Export CSV</button></div>
      <details className="sci-source"><summary>Source data</summary><pre>{JSON.stringify(result, null, 2)}</pre></details>
    </section>
    {plates.length > 0 && <section className="sci-card" aria-label="Plate evidence"><Heatmap plates={plates} result={result} /></section>}
  </div>;
}

export function RunRecord({ record, events }) {
  if (!record) return null;
  const { run_id: id, protocol_version: version, code_hash: hash, model, started_at: started, operator_inputs: inputs = [], recovery_actions: recovery = [] } = record;
  const failures = events.filter(event => event.kind === 'error');
  return <details className="sci-card sci-record">
    <summary>Run record <span>{id}</span></summary>
    <dl className="sci-record-facts">
      <dt>Run ID</dt><dd><code>{id ?? 'Pending'}</code></dd>
      <dt>Started</dt><dd>{started ? <time dateTime={started}>{asTime(started)}</time> : 'Pending'}</dd>
      <dt>Protocol version</dt><dd><code>{version ?? 'Unavailable'}</code></dd>
      <dt>Code hash</dt><dd><code>{hash ?? 'Unavailable'}</code></dd>
      <dt>Planning model</dt><dd>{model ? <code>{model}</code> : 'Unavailable'}</dd>
    </dl>
    {record.protocol && <details><summary>Reviewed protocol</summary><pre>{record.protocol}</pre></details>}
    {record.plan && <details><summary>Approved plan</summary><pre>{JSON.stringify(record.plan, null, 2)}</pre></details>}
    <details><summary>Operator inputs ({inputs.length})</summary>
      {inputs.length ? <ul className="sci-record-list">{inputs.map((input, index) => <li key={`${input.form_id}-${index}`}>
        <strong>{input.task ?? 'Operator form'}</strong>
        {input.timestamp && <time dateTime={input.timestamp}>{asTime(input.timestamp)}</time>}
        {input.source && <small>{input.source}</small>}
        {input.data && <pre>{JSON.stringify(input.data, null, 2)}</pre>}
      </li>)}</ul> : <p>No operator inputs recorded.</p>}
    </details>
    <details><summary>Device and operator actions ({events.length})</summary>
      <ul className="sci-record-list">{events.map(event => <li key={event.id}>
        <strong>{event.label}</strong><span>{display(event.t_start)}–{display(event.t_end)} s · {label(event.device)}</span>
      </li>)}</ul>
    </details>
    <details><summary>Errors and recovery ({failures.length + recovery.length})</summary>
      {failures.length > 0 && <ul className="sci-record-list">{failures.map(event => <li key={event.id}>{event.label} · {display(event.t_start)} s</li>)}</ul>}
      {recovery.length > 0 && <ul className="sci-record-list">{recovery.map((action, index) => <li key={index}><strong>{label(action.action ?? 'Recovery')}</strong>
        {action.timestamp && <time dateTime={action.timestamp}>{asTime(action.timestamp)}</time>}{action.note && <p>{action.note}</p>}
      </li>)}</ul>}
    </details>
  </details>;
}
