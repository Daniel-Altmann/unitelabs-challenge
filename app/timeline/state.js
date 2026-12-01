/** Deterministic workcell projection shared by the 3D and top-down scenes. */

export const DEVICE_LANES = [
  "arm", "incubator", "shaker", "reader", "hettich", "vspin", "plate_stand", "operator",
];

const stationDevices = {
  BIOSHAKE: "shaker", READER: "reader", HETTICH: "hettich",
  STX_TRANSFER: "incubator", VSPIN_LOADER: "vspin",
  IN_1: "plate_stand", IN_2: "plate_stand", OUT_1: "plate_stand", OUT_2: "plate_stand",
};

const byStart = (a, b) => a.t_start - b.t_start || a.id.localeCompare(b.id, "en", {numeric: true});
const byEnd = (a, b) => a.t_end - b.t_end || byStart(a, b);
const latestFirst = (a, b) => b.t_start - a.t_start || b.t_end - a.t_end || byStart(a, b);
const elapsed = (event, t) => event.t_end === event.t_start
  ? 1
  : (t - event.t_start) / (event.t_end - event.t_start);

function activeAt(event, t) {
  return event.t_start <= t && (t < event.t_end ||
    event.t_end === t && (event.t_start === t || event.params.answered === false || event.params.in_progress));
}

function idle() {
  return {status: "idle", eventId: null, action: null, progress: 0};
}

function complete(device, event) {
  if (event.kind === "error" || event.params.in_progress) return;
  const {action, params} = event;
  if (event.device === "reader") {
    if (action === "extend" || action === "extend_carrier") device.carrierExtended = true;
    if (action === "retract" || action === "retract_carrier") device.carrierExtended = false;
  }
  if (event.device === "shaker") {
    if (action === "secure" || action === "clamp") device.clampSecured = true;
    if (action === "release" || action === "unclamp") device.clampSecured = false;
  }
  if (["hettich", "vspin", "incubator"].includes(event.device)) {
    if (action === "open" || action === "open_door") device.doorOpen = true;
    if (action === "close" || action === "close_door") device.doorOpen = false;
  }
  if (event.device === "incubator" && params.slot) device.slot = params.slot;
  Object.assign(device, params.deviceState || {});
}

function exclusiveResources(event) {
  if (event.kind === "wait" || event.kind === "error" || event.t_end <= event.t_start) return [];
  const resources = Array.isArray(event.params.resources) ? event.params.resources.filter(name => typeof name === "string") : [];
  return [...new Set([event.device, ...resources])];
}

function ruleViolation(event, known) {
  const {device, action, from_station, to_station} = event;
  const reader = known.get("reader");
  const shaker = known.get("shaker");
  const centrifuge = known.get(device);
  if (device === "reader" && /^read(?:_|$)/.test(action) && reader?.carrierExtended === true) {
    return "Retract the reader carrier before taking a reading.";
  }
  if ((from_station === "READER" || to_station === "READER") && reader?.carrierExtended === false) {
    return "Extend the reader carrier before moving the plate.";
  }
  if (device === "shaker" && /^(?:shake|start_for_time|mix)$/.test(action) && shaker?.clampSecured === false) {
    return "Secure the shaker clamp before mixing.";
  }
  if (["vspin", "hettich"].includes(device) && /^(?:spin|start)$/.test(action) && centrifuge?.doorOpen === true) {
    return "Close the centrifuge door before spinning.";
  }
  return null;
}

export function timelineConflicts(events) {
  const conflicts = [];
  for (const source of new Set(events.map(event => event.source))) {
    const ordered = events.filter(event => event.source === source).sort(byStart);
    const ends = [...ordered].sort(byEnd);
    const known = new Map();
    const reserved = new Map();
    let next = 0;
    for (const event of ordered) {
      while (next < ends.length && ends[next].t_end <= event.t_start) {
        const previous = ends[next++];
        if (!known.has(previous.device)) known.set(previous.device, idle());
        complete(known.get(previous.device), previous);
      }
      const violation = ruleViolation(event, known);
      if (violation) conflicts.push({
        id: `rule-${event.id}`, kind: "rule", eventIds: [event.id], label: violation,
        t_start: event.t_start, t_end: event.t_end,
      });
      for (const resource of exclusiveResources(event)) {
        const booked = (reserved.get(resource) || []).filter(previous => previous.t_end > event.t_start);
        for (const previous of booked) conflicts.push({
          id: `overlap-${resource}-${previous.id}-${event.id}`, kind: "overlap",
          eventIds: [previous.id, event.id], label: `Two steps use ${resource.replace("_", " ")} at the same time.`,
          t_start: event.t_start, t_end: Math.min(previous.t_end, event.t_end),
        });
        reserved.set(resource, [...booked, event]);
      }
    }
  }
  return conflicts.sort(byStart);
}

/**
 * Pass only the active scene source. Preview and actual events can share a
 * timeline display while maintaining separate scene positions.
 */
export function stateAt(events, time, conflicts = timelineConflicts(events)) {
  const t = Math.max(0, Number.isFinite(time) ? time : 0);
  const devices = new Map(DEVICE_LANES.map(lane => [lane, idle()]));
  const plates = new Map();
  const ordered = [...events].sort(byStart);
  let arm = null;

  for (const event of ordered) {
    if (!devices.has(event.device)) devices.set(event.device, idle());
    if (event.plate_id && !plates.has(event.plate_id)) {
      plates.set(event.plate_id, {
        id: event.plate_id, station: event.from_station || event.params.station || null,
        from: null, to: null, progress: 0, carried: false, eventId: null,
        history: [], readings: null, plateMap: null,
      });
    }
    const plate = plates.get(event.plate_id);
    if (plate && plate.station === null) {
      plate.station = event.from_station || event.params.station || null;
    }
  }

  for (const event of ordered.filter(event => event.t_end <= t && !event.params.in_progress).sort(byEnd)) {
    complete(devices.get(event.device), event);
    if (event.device === "arm" && event.kind !== "error" && (event.to_station || event.from_station)) {
      arm = {from: event.from_station, to: event.to_station, progress: 1, carrying: null,
        teachpoints: event.teachpoints, eventId: event.id};
    }
    const plate = plates.get(event.plate_id);
    if (!plate || event.kind === "error" || event.params.answered === false) continue;
    if (event.to_station) plate.station = event.to_station;
    if (event.params.readings) plate.readings = event.params.readings;
    if (event.params.plate_map) plate.plateMap = event.params.plate_map;
    plate.eventId = event.id;
  }

  const active = ordered.filter(event => activeAt(event, t));
  for (const event of ordered) {
    if (event.t_start > t) break;
    plates.get(event.plate_id)?.history.push(event.id);
  }

  for (const event of [...active].reverse()) {
    const progress = elapsed(event, t);
    const device = devices.get(event.device);
    let status = "busy";
    if (event.kind === "error") status = "error";
    else if (event.kind === "operator" || event.kind === "wait") status = "waiting";
    Object.assign(device, {status, eventId: event.id, action: event.action, progress});
    if (event.params.slot) device.slot = event.params.slot;
    const stationDevice = stationDevices[event.params.station];
    if (event.kind === "operator" && stationDevice && devices.get(stationDevice).status === "idle") {
      Object.assign(devices.get(stationDevice), {status, eventId: event.id, action: event.action, progress});
    }

    const plate = plates.get(event.plate_id);
    const moving = plate && event.from_station && event.to_station &&
      !["error", "operator"].includes(event.kind);
    const carried = moving && event.device === "arm";
    if (moving) {
      Object.assign(plate, {station: progress === 1 ? event.to_station : event.from_station,
        from: event.from_station, to: event.to_station, progress, carried, eventId: event.id});
    }
    if (event.device === "arm" && (event.from_station || event.to_station)) {
      arm = {from: event.from_station, to: event.to_station, progress, carrying: carried ? event.plate_id : null,
        teachpoints: event.teachpoints, eventId: event.id};
    }
  }

  const selected = [...active].sort(latestFirst)[0] ||
    ordered.filter(event => event.t_start <= t).sort(latestFirst)[0] || null;
  return {t, devices: Object.fromEntries(devices), plates: Object.fromEntries(plates), arm, active, selected, conflicts};
}
