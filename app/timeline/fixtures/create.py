"""Generate reproducible schematic fixtures for browser and reducer checks."""

import json
from pathlib import Path

from app.timeline.compiler import predicted


def plate_route(plate, initial, target, time):
    supply = "STX_TRANSFER" if initial.startswith("C") else initial
    cursor = time
    rows = []

    def step(device, action, label, seconds, **fields):
        nonlocal cursor
        row = dict(device=device, action=action, label=label, t_start=cursor, t_end=cursor + seconds,
                   plate_id=plate, estimated=True, **fields)
        rows.append(row)
        cursor += seconds

    if supply != initial:
        step("incubator", "unload", f"Present {plate} at the incubator transfer station", 2,
             from_station=initial, to_station=supply, params={"slot": initial})
    step("reader", "extend", "Extend the reader carrier", 1, kind="added_by_agent",
         reason="Provide access to load the plate.")
    for source, destination in ((supply, "READER"), ("READER", target)):
        step("arm", "transfer", f"Move {plate} to {destination}", 12,
             from_station=source, to_station=destination, protocol_line=2,
             teachpoints=[f"{point}_{station}" for station in (source, destination)
                          for point in ("SAFE", "TRANSITION", "APPROACH", "NEST")])
        if destination == "READER":
            step("reader", "retract", "Retract the carrier before the read", 1, kind="added_by_agent",
                 reason="The reader measures only with the carrier closed.")
            step("reader", "read_absorbance", f"Measure {plate}", 6, protocol_line=3,
                 params={"wavelength": 492})
            step("reader", "extend", "Extend the carrier to remove the plate", 1, kind="added_by_agent",
                 reason="Provide access to collect the plate.")
    step("reader", "retract", "Retract the empty carrier", 1, kind="added_by_agent",
         reason="Leave the reader safely parked.")
    return rows, cursor


def write_fixtures(directory):
    simple, _ = plate_route("P1", "IN_1", "OUT_1", 0)
    five = []
    end = 0
    for index, (source, target) in enumerate((
        ("IN_1", "OUT_1"), ("IN_2", "OUT_2"), ("C1_L1", "C2_L1"),
        ("C1_L2", "C2_L2"), ("C3_L5", "C2_L3"),
    ), start=1):
        steps, end = plate_route(f"P{index}", source, "STX_TRANSFER" if target.startswith("C") else target, end)
        five.extend(steps)
        if target.startswith("C"):
            five.append(dict(device="incubator", action="load", label=f"Return P{index} to cassette {target}",
                             t_start=end, t_end=end + 2, plate_id=f"P{index}", from_station="STX_TRANSFER",
                             to_station=target, params={"slot": target}, estimated=True))
            end += 2
    for filename, rows in (("simple.json", simple), ("five-plates.json", five)):
        (directory / filename).write_text(json.dumps(predicted({"events": rows}), indent=2) + "\n")


if __name__ == "__main__":
    write_fixtures(Path(__file__).parent)
