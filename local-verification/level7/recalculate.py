"""Recalculate the team's L7 schedule locally. Run with --project CHECKOUT."""
import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path


GROUPS = (("P1", "P2"), ("P3", "P4"), ("P5",))
CARRY = "Transfer counterweight from Hettich to VSpin bucket 2"
RETURN = "Return counterweight to IN_1"


def slot(plate):
    return "STX_C1_L" + plate[1:]


def batch(plates, job_by_name, spans):
    label = " and ".join(plates)
    load, settle = "Load Hettich " + label, "Settle " + label
    stage, quick = "Load VSpin " + label, "Quick spin " + label
    balanced = (*plates, "CW") if len(plates) == 1 else plates
    events = []

    def add(name, moves=(), spin_at=None):
        begin, end = spans[name]
        events.append(dict(name=name, start_s=int(begin), end_s=int(end),
                           resources=job_by_name[name].resources, moves=list(moves),
                           spin_at=spin_at))

    transfers = []
    for bucket, plate in enumerate(balanced, 1):
        if plate != "CW":
            transfers.append((plate, slot(plate), "STX_TRANSFER"))
        transfers.append((plate, "IN_1" if plate == "CW" else "STX_TRANSFER",
                          f"HETTICH_POSITION_{bucket}"))
    add(load, transfers)
    add(settle, spin_at="HETTICH_POSITION_")
    for bucket, plate in enumerate(plates, 1):
        add(f"Transfer {plate} to reader", [(plate, f"HETTICH_POSITION_{bucket}", "READER")])
        add(f"First read {plate}")
        add(f"Return {plate} to slot", [(plate, "READER", "STX_TRANSFER"),
                                         (plate, "STX_TRANSFER", slot(plate))])
    if "CW" in balanced:
        add(CARRY, [("CW", "HETTICH_POSITION_2", "VSPIN_LOADER"),
                    ("CW", "VSPIN_LOADER", "VSPIN_BUCKET_2")])
    transfers = []
    for bucket, plate in enumerate(plates, 1):
        transfers.extend([(plate, slot(plate), "STX_TRANSFER"),
                          (plate, "STX_TRANSFER", "VSPIN_LOADER"),
                          (plate, "VSPIN_LOADER", f"VSPIN_BUCKET_{bucket}")])
    add(stage, transfers)
    add(quick, spin_at="VSPIN_BUCKET_")
    for bucket, plate in enumerate(plates, 1):
        add(f"Unload {plate} to reader", [(plate, f"VSPIN_BUCKET_{bucket}", "VSPIN_LOADER"),
                                           (plate, "VSPIN_LOADER", "READER")])
        add(f"Second read {plate}")
        add(f"Store finished {plate}", [(plate, "READER", "STX_TRANSFER"),
                                         (plate, "STX_TRANSFER", slot(plate))])
    if "CW" in balanced:
        add(RETURN, [("CW", "VSPIN_BUCKET_2", "VSPIN_LOADER"), ("CW", "VSPIN_LOADER", "IN_1")])

    # Keep both rotors booked until the last physical occupant has been taken out.
    # The reader is booked continuously from delivery through return to the incubator.
    locks = defaultdict(list)
    for event in events:
        for resource in event["resources"]:
            if resource in ("arm", "STX"):
                locks[resource].append((event["start_s"], event["end_s"]))
    last_plate = plates[-1]
    h_end = CARRY if "CW" in balanced else f"Transfer {last_plate} to reader"
    v_begin = CARRY if "CW" in balanced else stage
    v_end = RETURN if "CW" in balanced else f"Unload {last_plate} to reader"
    locks["Hettich"].append((spans[load][0], spans[h_end][1]))
    locks["VSpin"].append((spans[v_begin][0], spans[v_end][1]))
    for plate in plates:
        locks["reader"].extend([(spans[f"Transfer {plate} to reader"][0], spans[f"Return {plate} to slot"][1]),
                                (spans[f"Unload {plate} to reader"][0], spans[f"Store finished {plate}"][1])])
    origin = spans[load][0]
    normalized = {k: [(int(a-origin), int(b-origin)) for a,b in v] for k,v in locks.items()}
    return events, normalized, int(origin)


def fits(left, right, offset):
    return all(b <= c + offset or d + offset <= a
               for resource, spans in left.items() for a,b in spans
               for c,d in right.get(resource, []))


def earlier_starts(batches):
    # Search integer shifts of complete batches; all internal timing is frozen.
    # Bound: the unchanged original start of batch 3 already yields a feasible solution.
    first, second, third = batches
    bound = third[2] - first[2]
    allowed = [[fits(l[1], r[1], dt) for dt in range(bound+1)]
               for l,r in ((first,second),(first,third),(second,third))]
    for c in range(bound+1):
        if allowed[1][c]:
            for b in range(c+1):
                if allowed[0][b] and allowed[2][c-b]:
                    return [first[2], first[2]+b, first[2]+c]
    raise ValueError("No feasible batch shifts")


def evaluate(batches, starts, init, team_schedule):
    operations = list(init)
    for i, (events, locks, origin) in enumerate(batches):
        for j in range(i):
            if not fits(batches[j][1], locks, starts[i]-starts[j]):
                raise ValueError("Conflicting device, arm, rotor occupancy, or transfer station")
        for e in events:
            operations.append({**e, "start_s": starts[i]+e["start_s"]-origin,
                               "end_s": starts[i]+e["end_s"]-origin})
    operations.sort(key=lambda e: (e["start_s"], e["end_s"], e["name"]))
    by_name = {e["name"]: e for e in operations}
    occupied_until = {}
    positions = {p: slot(p) for group in GROUPS for p in group}
    positions["CW"] = "IN_1"
    start_positions = dict(positions)
    history = []
    for e in operations:
        for resource in e["resources"]:
            if occupied_until.get(resource, 0) > e["start_s"]:
                raise ValueError(f"{resource} overlaps at {e['name']}")
            occupied_until[resource] = e["end_s"]
        for plate, source, target in e.get("moves", []):
            if positions[plate] != source or target in positions.values():
                raise ValueError(f"Invalid transfer in {e['name']}: {plate} from {source} to {target}")
            positions[plate] = target
            history.append({"operation": e["name"], "plate": plate, "from": source, "to": target})
        if prefix := e.get("spin_at"):
            group = next(group for group in GROUPS if e["name"].endswith(" and ".join(group)))
            partners = (*group, "CW") if len(group) == 1 else group
            for bucket, plate in enumerate(partners, 1):
                if positions[plate] != prefix + str(bucket):
                    raise ValueError("Unbalanced spin")
        if " read " in e["name"] and positions[e["name"].split()[-1]] != "READER":
            raise ValueError("Read outside reader")
    if positions != start_positions:
        raise ValueError("Plate or counterweight not returned")
    receipts = []
    for group in GROUPS:
        settle = by_name["Settle "+" and ".join(group)]
        quick = by_name["Quick spin "+" and ".join(group)]
        for plate in group:
            first = by_name["First read "+plate]["start_s"]
            second = by_name["Second read "+plate]["start_s"]
            delay, gap = first-settle["end_s"], second-first
            if not (0 <= delay <= 300 and 540 <= gap <= 660 and first < quick["start_s"] < quick["end_s"] <= second):
                raise ValueError(f"Timing violation for {plate}")
            receipts.append(dict(plate=plate, partner=next((x for x in group if x != plate), "CW"),
                                 settle_end_s=settle["end_s"], read_1_s=first, read_2_s=second,
                                 lag_after_settle_s=delay, read_gap_s=gap))
    makespan = max(e["end_s"] for e in operations)-min(e["start_s"] for e in operations)
    return dict(model=team_schedule, makespan_s=makespan, plates_per_hour=round(5*3600/makespan,3),
                equivalent_makespan_component_of_3=round(max(0,min(3,3*(4800-makespan)/3300)),3),
                plates=receipts, final_positions=positions, resource_conflicts=0, moves=len(history),
                operations=[{k:v for k,v in e.items() if k not in ("moves","spin_at")} for e in operations],
                planned_transfer_order_within_operations=history)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    sys.path.insert(0,str(args.project.resolve()))
    from weekend.scheduler.rehearse import five_plates
    from weekend.scheduler.resources import schedule
    jobs = five_plates()
    job_by_name = {j.name: j for j in jobs}
    spans = schedule(jobs)
    batches = [batch(group,job_by_name,spans) for group in GROUPS]
    init = [dict(name=j.name,start_s=int(spans[j.name][0]),end_s=int(spans[j.name][1]),resources=j.resources)
            for j in jobs if j.name.startswith(("Warm ","Initialize "))]
    baseline = evaluate(batches,[b[2] for b in batches],init,"team scheduler, unchanged")
    improved = evaluate(batches,earlier_starts(batches),init,"interleaved batches using identical job durations")
    replay = {e["name"]: (e["start_s"], e["end_s"]) for e in baseline["operations"]}
    if replay != spans or len(improved["operations"]) != len(jobs):
        raise ValueError("Lost a scheduler operation")
    inputs = ["challenges/level-7-five-plates.md","weekend/scheduler/rehearse.py","weekend/scheduler/resources.py"]
    savings = baseline["makespan_s"] - improved["makespan_s"]
    report = dict(scope="Independent local planning calculation; no device commands or platform run.",
                  contract="Five plates, one arm, one reader, one transfer station. Time zero after the barcode form.",
                  required_device_settings={"hettich": {"target_temperature_c":37,"minimum_spin_temperature_c":36.5,
                      "rcf_mode":True,"target_rcf":300,"target_speed":1600,"runtime_s":60,"time_at_speed":True,
                      "ramp":9,"brake":9,"brake_cutoff_speed":50},
                      "vspin":{"duration_at_speed_s":20,"speed_rpm":1000},
                      "incubator":{"co2_percent":5.0,"call_sync_for_before_transfer":True},
                      "reader":{"wells_per_read":96,"wavelength_nm":492}},
                  assumptions=["Both schedules use the original team's warm-up, spin, transfer and read duration assumptions.",
                               "The interleaved model retains full exclusive rotor occupancy during loading, waiting and unloading.",
                               "Macro operations summarize internal arm/loader/incubator commands. Transfer order within each macro is modeled; only macro times are known.",
                               "95 s rotor warm-up is assumed. The actual temperature, 37 C target, 5% CO2, home/init, sync_for, settings and connector acknowledgements require live evidence.",
                               "The source protocol requires two 96-well reads per plate at 492 nm. OD values, actual barcodes, temperatures, and per-well rates are unavailable offline."],
                  input_sha256={p:hashlib.sha256((args.project/p).read_bytes()).hexdigest() for p in inputs},
                  duration_saved_s=savings, duration_saved_percent=round(100*savings/baseline["makespan_s"],2),
                  original=baseline, interleaved=improved)
    text = json.dumps(report,indent=2,ensure_ascii=False)+"\n"
    if args.output:
        args.output.write_text(text,encoding="utf-8")
    else:
        print(text,end="")


if __name__ == "__main__":
    main()
