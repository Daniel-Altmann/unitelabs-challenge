import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { stateAt, timelineConflicts } from "./state.js";

function fixture(name) {
  return JSON.parse(readFileSync(new URL(`./fixtures/${name}.json`, import.meta.url), "utf8"));
}

test("scrubbing reproduces identical state independent of direction and input order", () => {
  const events = fixture("simple");
  const middle = stateAt(events, 7);
  const end = stateAt(events, 35);
  assert.equal(middle.plates.P1.from, "IN_1");
  assert.equal(middle.plates.P1.to, "READER");
  assert.equal(middle.arm.carrying, "P1");
  assert.equal(end.plates.P1.station, "OUT_1");
  assert.deepEqual(stateAt([...events].reverse(), 7), middle);
  assert.equal(stateAt(events, 0).plates.P1.station, "IN_1");
});

test("five plates retain IDs and unique custody throughout the fixture", () => {
  const events = fixture("five-plates");
  const end = events.at(-1).t_end;
  for (const t of [0, 7, 110, end]) {
    const { plates } = stateAt(events, t);
    assert.deepEqual(Object.keys(plates), ["P1", "P2", "P3", "P4", "P5"]);
    assert.equal(new Set(Object.values(plates).map(plate => plate.station)).size, 5);
  }
  assert.equal(stateAt(events, end).plates.P5.station, "C2_L3");
});

test("flags arm overlap and a read while the carrier is still extended", () => {
  const events = fixture("simple");
  const transfer = events.find(event => event.device === "arm");
  const read = events.find(event => event.action === "read_absorbance");
  const unsafe = events.filter(event => event.action !== "retract");
  unsafe.push({ ...transfer, id: "overlap", t_start: transfer.t_start + 1 });
  const conflicts = timelineConflicts(unsafe);
  assert.ok(conflicts.some(conflict => conflict.kind === "overlap"));
  assert.ok(conflicts.some(conflict => conflict.kind === "rule" && conflict.eventIds.includes(read.id)));
  assert.equal(timelineConflicts(events).length, 0);
});

test("an unanswered operator wait preserves the plate position", () => {
  const [event] = fixture("simple").filter(event => event.device === "arm");
  const wait = {...event, device: "operator", kind: "operator", params: {station: "READER", answered: false}};
  assert.equal(stateAt([wait], wait.t_end + 1).plates.P1.station, "IN_1");
  assert.equal(stateAt([wait], wait.t_start + 1).devices.reader.status, "waiting");
});

test('an open device action remains active at the live playhead', () => {
  const extend = {id: 'extend', device: 'reader', source: 'actual', kind: 'protocol',
    action: 'extend', t_start: 4, t_end: 5, params: {in_progress: true}};
  const during = stateAt([extend], 5);
  assert.equal(during.devices.reader.status, 'busy');
  assert.equal(during.devices.reader.carrierExtended, undefined);
  const after = stateAt([{...extend, params: {}}], 5);
  assert.equal(after.devices.reader.carrierExtended, true);
});
