import './twin.css';
import {
  STATIONS, armElbow, armPose, nestPosition, plateColor, platePose, scale, stationFor,
  statusIcons, statusLabels,
} from './geometry.js';

const x = value => 405 + 117 * value;
const y = value => 166 + 68 * value;
const safeState = { arm: null, devices: {}, plates: {} };

function activate(event, action) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    event.stopPropagation();
    action();
  }
}

function deviceShape(device) {
  if (device === 'plate_stand') return <rect x="-16" y="-13" width="32" height="26" rx="4" />;
  if (device === 'hettich' || device === 'vspin') return <><circle r="23" /><circle r="15" className="twin-map-detail" /><path d="M-12 0H12" /></>;
  if (device === 'reader') return <><rect x="-30" y="-23" width="60" height="39" rx="6" /><rect x="-15" y="12" width="30" height="15" rx="3" /></>;
  if (device === 'incubator') return <><rect x="-32" y="-28" width="64" height="54" rx="7" /><path className="twin-map-detail" d="M-21 -12h42m-42 9h42m-42 9h42" /></>;
  return <><rect x="-26" y="-17" width="52" height="34" rx="6" /><rect x="-16" y="-11" width="32" height="22" rx="5" className="twin-map-detail" /></>;
}

export default function WorkcellMap({ state = safeState, focusStation, selectedStation, previousArmStation, onHit, plateId }) {
  const arm = armPose(state.arm, previousArmStation);
  const [toolX, , toolZ] = arm.tool;
  const [elbowX, elbowZ] = armElbow(arm.rail, arm.tool);
  const focused = stationFor(focusStation);
  const hit = target => onHit?.(target);
  const actionable = Boolean(onHit);
  const plateGroups = new Map();
  for (const plate of Object.values(state.plates)) {
    const point = platePose(plate, state.arm, arm);
    if (!point) continue;
    const [px, , pz] = point;
    const key = `${px}:${pz}`;
    const group = plateGroups.get(key) ?? [];
    group.push({ plate, cx: x(px), cy: y(pz) });
    plateGroups.set(key, group);
  }
  const plateMarkers = [...plateGroups.values()].flatMap(group => group.map((item, index) => ({
    ...item, cy: item.cy + (index - (group.length - 1) / 2) * 21, grouped: group.length > 1,
  })));
  return (
    <svg className="twin-map" viewBox="0 0 810 260" role="group" aria-label="Top-down schematic workcell">
      <rect x="25" y="51" width="760" height="183" rx="12" fill="#163640" stroke="#396573" />
      <line x1={x(-500 * scale)} y1={y(0.48)} x2={x(500 * scale)} y2={y(0.48)} stroke="#87a8b2" strokeWidth="10" strokeLinecap="round" />
      <line x1={x(-500 * scale)} y1={y(0.48)} x2={x(500 * scale)} y2={y(0.48)} stroke="#294c58" strokeWidth="3" />
      {STATIONS.map(station => {
        const [sx, , sz] = nestPosition(station);
        const status = state.devices[station.device]?.status ?? 'idle';
        const selected = station.id === selectedStation || station.id === focused?.id;
        return (
          <g key={station.id} className={`twin-map-station ${selected ? 'is-selected' : ''} is-${status}`}
            transform={`translate(${x(sx)} ${y(sz)})`} role={actionable ? 'button' : undefined}
            tabIndex={actionable ? 0 : undefined} aria-label={`${station.label}, ${statusLabels[status]}`}
            onClick={() => hit({ station: station.id })} onKeyDown={event => activate(event, () => hit({ station: station.id }))}>
            <circle className="twin-map-focus" r={station.device === 'plate_stand' ? 22 : 34} />
            <g className="twin-map-shape">{deviceShape(station.device)}</g>
            <text textAnchor="middle" y={-46}>{station.short}</text>
            <text className="twin-map-status" textAnchor="middle" y="44">{statusIcons[status]}</text>
          </g>
        );
      })}
      <g className="twin-map-arm" role={actionable ? 'button' : undefined} tabIndex={actionable ? 0 : undefined}
        onClick={() => hit({ device: 'arm' })} onKeyDown={event => activate(event, () => hit({ device: 'arm' }))}
        aria-label="Robot arm on 1 m rail">
        <rect x={x(arm.rail) - 13} y={y(0.48) - 11} width="26" height="22" rx="4" fill="#f3a464" />
        <path d={`M${x(arm.rail)} ${y(0.48)}L${x(elbowX)} ${y(elbowZ)}L${x(toolX)} ${y(toolZ)}`}
          fill="none" stroke="#e6efeb" strokeWidth="12" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx={x(elbowX)} cy={y(elbowZ)} r="6" fill="#799ca5" />
        <circle cx={x(toolX)} cy={y(toolZ)} r="6" fill="#ffd28a" />
      </g>
      {plateMarkers.map(({ plate, cx, cy, grouped }) => {
        const fill = plateColor(plate.id);
        const matched = plate.id === plateId;
        return (
          <g key={plate.id} className="twin-map-plate" role={actionable ? 'button' : undefined} tabIndex={actionable ? 0 : undefined}
            aria-label={`Plate ${plate.id}`} onClick={() => hit({ plateId: plate.id })}
            onKeyDown={event => activate(event, () => hit({ plateId: plate.id }))}>
            <rect x={cx - 12} y={cy - 8} width="24" height="16" rx="3"
              fill={fill} stroke={matched ? '#fff' : '#1f3942'} strokeWidth={matched ? 3 : 1} />
            <text x={grouped ? cx + 16 : cx} y={cy + (grouped ? 4 : 22)}
              textAnchor={grouped ? 'start' : 'middle'} fill={fill}>{plate.id}</text>
          </g>
        );
      })}
      {focused?.device === 'operator' && <g aria-label="Operator bench">
        <circle cx={x(focused.y * scale)} cy={y(0.93)} r="10" fill="#f3a464" />
        <text x={x(focused.y * scale) - 18} y={y(0.93) + 4} textAnchor="end" fill="#ffd28a">Operator bench</text>
      </g>}
      <text x="54" y="214" fill="#9dc0c8">1 m rail</text>
    </svg>
  );
}
