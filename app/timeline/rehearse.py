"""Generate and rehearse a workflow in a temporary directory with device doubles."""

import argparse
import asyncio
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from .compiler import normalize


PROJECT = Path(__file__).resolve().parents[2]
KINDS = ("SAFE", "TRANSITION", "APPROACH", "NEST", "APPROACH", "TRANSITION", "SAFE")


def protocol_lines(protocol):
    rows = list(enumerate((protocol or "").splitlines(), start=1))
    first = next((index for index, text in rows if re.match(r"^## (?:Procedure|Per-plate protocol)$", text)), None)
    if first is None:
        return rows
    end = next((index for index, text in rows if index > first and text.startswith("## ")), len(rows) + 1)
    return [(index, text) for index, text in rows if first < index < end]


class Trace:
    def __init__(self, plan, protocol):
        self.events = []
        self.now = 0.0
        self.plate_station = "BENCH"
        self.plan = plan
        self.lines = protocol_lines(protocol)

    def add(self, device, action, label, seconds, *, estimate=True, terms=None, reason=None, **details):
        line = next((index for index, text in self.lines if terms and re.search(terms, text, re.I)), None)
        kind = details.pop("kind", "protocol")
        if reason and line is None:
            kind = "added_by_agent"
            details["reason"] = reason
        self.events.append({
            "t_start": self.now, "t_end": self.now + seconds, "device": device,
            "action": action, "label": label, "estimated": estimate, "protocol_line": line,
            "kind": kind, **details,
        })
        self.now += seconds

    def form(self, message):
        source, target = self.plate_station, None
        station = "BENCH"
        plate = "P1"
        text = message.lower()
        if "on the idle bioshake" in text:
            target = station = "BIOSHAKE"
        elif "extended" in text and "remove" not in text:
            target = station = "READER"
        elif "remove the sample from" in text or "remove the plate from the reader" in text:
            target, station = "BENCH", "READER"
        elif "rotor position" in text:
            pos = re.search(r"position ([12])", text)
            target, station = f"HETTICH_ROTOR_{pos[1]}", "HETTICH"
            if "counterweight" in text:
                source, plate = "BENCH", "CW"
        elif "from position" in text:
            pos = re.search(r"position ([12])", text)
            source, target, station = f"HETTICH_ROTOR_{pos[1]}", "BENCH", "HETTICH"
            if "counterweight" in text:
                plate = "CW"
        self.add("operator", "form", message, 20, kind="operator", plate_id=plate if target else None,
                 params={"station": station}, from_station=source if target else None, to_station=target,
                 terms=r"operator|confirm|scan|plate")
        if target and plate == "P1":
            self.plate_station = target


def _bench_type(base, trace):
    class Bench(base):
        async def secure(self):
            await super().secure()
            trace.add("shaker", "secure", "Secure the plate clamp", 0.5,
                      terms=r"secure|clamp", reason="Keep the plate seated during mixing.")

        async def release(self):
            await super().release()
            trace.add("shaker", "release", "Release the plate clamp", 0.5,
                      terms=r"release|unclamp", reason="Free the plate for transfer after mixing.")

        async def start_for_time(self, **settings):
            await super().start_for_time(**settings)
            trace.add("shaker", "shake", "Mix the plate", settings["duration"], estimate=False,
                      plate_id="P1", terms=r"\bmix\b|\bshake\b", params=settings)

        async def extend(self):
            await super().extend()
            trace.add("reader", "extend", "Extend the reader carrier", 1, terms=r"extend",
                      reason="Provide access to load or remove the plate.")

        async def retract(self):
            await super().retract()
            trace.add("reader", "retract", "Retract the reader carrier", 1, terms=r"retract",
                      reason="Protect the carrier and keep it clear for measurement.")

        async def read_absorbance(self, **settings):
            result = await super().read_absorbance(**settings)
            params = dict(settings)
            if trace.plan.get("calibration"):
                params["plate_map"] = {
                    well: "blank" if well.endswith("1") and len(well) == 2 else
                    "standard" if well[0] in "AB" and 2 <= int(well[1:]) <= 9 else
                    "sample" if well[0] in "CDEFGH" and 2 <= int(well[1:]) <= 11 else "unused"
                    for well in settings["wells"]
                }
            trace.add("reader", "read_absorbance", "Measure plate absorbance", 6,
                      plate_id="P1", terms=r"read|absorbance", params=params)
            return result

        async def open(self):
            await super().open()
            trace.add("hettich", "open", "Open the centrifuge door", 10, terms=r"open",
                      reason="Provide access to the indexed rotor position.")

        async def close(self):
            await super().close()
            trace.add("hettich", "close", "Close the centrifuge door", 10, terms=r"close",
                      reason="Keep the rotor enclosed before positioning or spinning.")

        async def move_to(self, position, fast):
            await super().move_to(position, fast)
            trace.add("hettich", "move_to", f"Present rotor position {position}", 4,
                      reason="Center the selected rotor position before opening the door.",
                      params={"position": position, "fast": fast})

        async def update(self, **settings):
            await super().update(**settings)
            trace.add("hettich", "update", "Set centrifuge parameters", 0.5, params=settings)

        async def start(self):
            try:
                await super().start()
            except RuntimeError as error:
                if str(error) != "MaxCyclesPassedError":
                    raise
                trace.add("hettich", "cycle_limit", "Simulator maintenance check blocked the first spin",
                          0, estimate=False, kind="error")
                raise
            settings = self.settings
            ramp = 60 + 67.5 * (9 - settings["ramp"])
            brake = 60 + 67.5 * (9 - settings["brake"])
            runtime = settings["runtime"]
            total = (ramp + runtime if settings["time_at_speed"] else max(ramp, runtime))
            total += brake + settings["brake_cutoff_speed"] / 2
            trace.add("hettich", "spin", "Spin the balanced pair", total, terms=r"spin|centrifuge",
                      params=settings, plate_id="P1")

        async def acknowledge_max_cycles(self):
            await super().acknowledge_max_cycles()
            trace.add("hettich", "acknowledge", "Acknowledge the simulator maintenance check", 0.5,
                      terms=r"acknowledge|cycle limit",
                      reason="The offline rehearsal exercises the workflow's one-time simulated recovery.")

        async def confirm(self, message):
            await super().confirm(message)
            trace.form(message)

        async def form(self, message, form, **kwargs):
            result = await super().form(message, form, **kwargs)
            trace.form(message)
            return result

    return Bench


def _robot_type(base, trace, routes):
    config = trace.plan.get("robot") or {}
    custody = {config.get("sample_in"): "P1", config.get("counter_in"): "CW"}

    class RobotCell(base):
        async def home(self):
            # The existing verifier answers its robot setup form before homing.
            trace.add("operator", "form", "Verify the sample and counterweight positions and scan the sample barcode.",
                      20, kind="operator", params={"station": config["sample_in"]},
                      terms=r"barcode|counterweight")
            await super().home()
            trace.add("arm", "home", "Home the arm", 3, terms=r"home",
                      reason="Start from the arm's defined home pose.")

        async def initialize(self, skip_autoloader):
            await super().initialize(skip_autoloader)
            trace.add("vspin", "initialize", "Initialize the plate loader", 3.7, terms=r"initializ",
                      reason="Prepare the VSpin and Access2 before loading.")

        async def load(self, bucket_number):
            await super().load(bucket_number)
            plate_id = custody.pop("VSPIN_LOADER")
            custody[f"VSPIN_BUCKET_{bucket_number}"] = plate_id
            trace.add("vspin", "load", f"Load Access2 bucket {bucket_number}", 14, plate_id=plate_id,
                      from_station="VSPIN_LOADER", to_station=f"VSPIN_BUCKET_{bucket_number}",
                      terms=r"load|bucket")

        async def unload(self, bucket_number):
            await super().unload(bucket_number)
            plate_id = custody.pop(f"VSPIN_BUCKET_{bucket_number}")
            custody["VSPIN_LOADER"] = plate_id
            trace.add("vspin", "unload", f"Unload Access2 bucket {bucket_number}", 10, plate_id=plate_id,
                      from_station=f"VSPIN_BUCKET_{bucket_number}", to_station="VSPIN_LOADER",
                      terms=r"unload|bucket")

        async def start(self, speed, duration, acceleration, deceleration):
            await super().start(speed, duration, acceleration, deceleration)
            ramp = speed / 60 * 8000 / (12903.2 * acceleration)
            trace.add("vspin", "spin", "Spin the balanced pair", duration + ramp,
                      terms=r"spin|centrifuge", params={"rpm": speed, "seconds": duration})

    async def transfer(src, dst, poses):
        await routes(src, dst, poses)
        plate_id = custody.pop(src)
        custody[dst] = plate_id
        trace.add("arm", "transfer", f"Move plate from {src} to {dst}", 14,
                  plate_id=plate_id, from_station=src, to_station=dst,
                  teachpoints=[f"{point}_{station}" for station in (src, dst) for point in KINDS],
                  terms=r"transfer|move|return")

    return RobotCell, transfer


def run(plan, level, protocol=None):
    """Reuse the local verifier and annotate its device operations in virtual time."""
    sys.path.insert(0, str(PROJECT / "weekend"))
    import verify
    import arm_mock
    from compiler import generate
    from shared.steps.workcell import _steps as arm_steps

    trace = Trace(plan, protocol)
    original_route = arm_steps.move_plate.fn
    robot, transfer = _robot_type(arm_mock.RobotCell, trace, original_route)
    # The verifier checks a virtual delay. Capture its duration separately and
    # position it immediately before the second reader call.
    if plan.get("calibration"):
        bench = _bench_type(verify.Bench, trace)
        read = bench.read_absorbance

        async def timed_read(self, **settings):
            if self.read_count:
                trace.add("reader", "wait", "Wait between reads", plan["calibration"]["delay_s"],
                          kind="wait", estimate=False, terms=r"wait|delay")
            return await read(self, **settings)

        bench.read_absorbance = timed_read
    else:
        bench = _bench_type(verify.Bench, trace)

    with tempfile.TemporaryDirectory() as directory:
        workflow = generate(plan, level, Path(directory))
        with patch.object(verify, "Bench", bench), patch.object(arm_mock, "RobotCell", robot):
            with patch.object(arm_steps, "move_plate", SimpleNamespace(fn=transfer)):
                asyncio.run(verify.verify(workflow, never_balanced=False))
    return normalize(trace.events, "predicted")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--level", required=True, type=int, choices=range(1, 9))
    args = parser.parse_args()
    payload = json.load(sys.stdin)
    with redirect_stdout(io.StringIO()):
        events = run(payload["plan"], args.level, payload.get("protocol"))
    json.dump(events, sys.stdout)
