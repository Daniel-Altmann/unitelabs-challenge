export const DEVICES = [
  ['arm', 'Robot arm'],
  ['incubator', 'Incubator'],
  ['shaker', 'Shaker'],
  ['reader', 'Plate reader'],
  ['hettich', 'Hettich'],
  ['vspin', 'VSpin'],
  ['plate_stand', 'Plate stand'],
  ['operator', 'Operator'],
];

export const STATIONS = [
  { id: 'STX_TRANSFER', label: 'Incubator', short: 'Incubator', device: 'incubator', y: -950, rail: -500 },
  { id: 'IN_1', label: 'Input 1', short: 'In 1', device: 'plate_stand', y: -700, rail: -500 },
  { id: 'IN_2', label: 'Input 2', short: 'In 2', device: 'plate_stand', y: -565, rail: -500 },
  { id: 'OUT_1', label: 'Output 1', short: 'Out 1', device: 'plate_stand', y: -430, rail: -430 },
  { id: 'OUT_2', label: 'Output 2', short: 'Out 2', device: 'plate_stand', y: -295, rail: -295 },
  { id: 'BIOSHAKE', label: 'Shaker', short: 'Shaker', device: 'shaker', y: -110, rail: -110 },
  { id: 'READER', label: 'Plate reader', short: 'Reader', device: 'reader', y: 150, rail: 150 },
  { id: 'VSPIN_LOADER', label: 'VSpin loader', short: 'VSpin', device: 'vspin', y: 550, rail: 500 },
  { id: 'HETTICH', label: 'Hettich', short: 'Hettich', device: 'hettich', y: 950, rail: 500 },
];

const byId = Object.fromEntries(STATIONS.map(station => [station.id, station]));
const operator = { id: 'BENCH', label: 'Operator bench', short: 'Bench', device: 'operator', y: 730, rail: 500 };
const aliases = {
  INCUBATOR: 'STX_TRANSFER',
  SHAKER: 'BIOSHAKE',
  PLATE_READER: 'READER',
  VSPIN: 'VSPIN_LOADER',
  PLATE_STAND: 'IN_1',
  ARM: 'IN_1',
};

export function stationFor(id) {
  const name = String(id ?? '').trim().toUpperCase().replaceAll(' ', '_');
  if (byId[name]) return byId[name];
  if (name.startsWith('STX_') || /^C\d+_L\d+$/.test(name)) return byId.STX_TRANSFER;
  if (name.startsWith('HETTICH_')) return byId.HETTICH;
  if (name.startsWith('VSPIN_')) return byId.VSPIN_LOADER;
  if (name === 'BENCH' || name === 'OPERATOR') return operator;
  return byId[aliases[name]];
}

export function eventStation(event) {
  return stationFor(event?.to_station ?? event?.from_station ?? event?.params?.station)
    ?? stationFor(event?.device);
}

export const palette = ['#76d7f0', '#ffd28a', '#b6e783', '#e5acf7', '#ff9db7', '#c4c6ff'];

export function plateColor(id) {
  let index = 0;
  for (const char of String(id)) index = (index * 31 + char.codePointAt(0)) >>> 0;
  return palette[index % palette.length];
}

export const statusLabels = {
  idle: 'Idle',
  busy: 'Busy',
  waiting: 'Waiting for operator',
  error: 'Error',
};

export const statusIcons = { idle: '○', busy: '●', waiting: 'Ⅱ', error: '!' };

export const scale = 0.0032; // The scene uses DEVICES.md's measured rail axis and abstract instrument envelopes.
export const nestPosition = station => [station.y * scale, 0.17, station.device === 'operator' ? 0.97 : -1.02];

function interpolate(from, to, p) {
  return from.map((value, dimension) => value + (to[dimension] - value) * p);
}

function taughtPath(station) {
  const rail = station.rail * scale;
  const [x, y, z] = nestPosition(station);
  return [
    { rail, tool: [rail, 0.66, 0.18] },
    { rail, tool: [x, y + 0.120 * 4, z + 0.30] },
    { rail, tool: [x, y + 0.025 * 4, z] },
    { rail, tool: [x, y, z] },
  ];
}

const idle = { rail: 0, tool: [0, 0.66, 0.18] };

export function armPose(arm, previousStation) {
  if (!arm) {
    return previousStation ? taughtPath(previousStation)[0] : idle;
  }

  const from = stationFor(arm.from);
  const to = stationFor(arm.to);
  if (!from && !to) return idle;

  let path;
  if (from && to && from.id !== to.id) {
    const start = taughtPath(from);
    const end = taughtPath(to);
    path = [...start, ...start.slice(0, -1).reverse(), ...end, ...end.slice(0, -1).reverse()];
  } else {
    const points = taughtPath(to ?? from);
    path = [...points, ...points.slice(0, -1).reverse()];
  }
  const position = Math.min(1, Math.max(0, arm.progress)) * (path.length - 1);
  const low = Math.floor(position);
  const a = path[low];
  const b = path[Math.min(path.length - 1, low + 1)];
  const p = position - low;
  return { rail: a.rail + (b.rail - a.rail) * p, tool: interpolate(a.tool, b.tool, p) };
}

export function armElbow(rail, [x, , z]) {
  const baseZ = 0.48;
  const reach = Math.hypot(x - rail, z - baseZ);
  const angle = Math.atan2(z - baseZ, x - rail);
  const upper = 1.15;
  const lower = 1.15;
  const bend = Math.acos(Math.min(1, reach / (upper + lower)));
  return [rail + upper * Math.cos(angle + bend), baseZ + upper * Math.sin(angle + bend)];
}

export function platePose(plate, arm, pose) {
  const station = stationFor(plate.station);
  const from = stationFor(plate.from);
  const to = stationFor(plate.to);
  if (arm?.carrying === plate.id || plate.carried && arm) {
    const progress = arm.progress;
    // At either end of a combined move the gripper reaches the nest before picking or releasing.
    if (from && to && from.id !== to.id) {
      if (progress < 3 / 13) return nestPosition(from);
      if (progress > 10 / 13) return nestPosition(to);
    }
    return pose.tool;
  }
  if (from && to && from.id !== to.id && plate.progress > 0 && plate.progress < 1) {
    return interpolate(nestPosition(from), nestPosition(to), plate.progress);
  }
  return station || to || from ? nestPosition(station ?? to ?? from) : null;
}

export function formatTime(seconds) {
  const value = Number.isFinite(seconds) ? Math.max(0, seconds) : 0;
  const minutes = Math.floor(value / 60);
  return `${minutes}:${String(Math.floor(value % 60)).padStart(2, '0')}`;
}
