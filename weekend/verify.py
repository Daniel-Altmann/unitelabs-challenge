"""Execute the generated workflow and SDK steps against strict offline devices."""
import asyncio
import importlib
import json
import os
import sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from compiler import validate


class Bench:
    def __init__(self):
        self.extended = self.clamped = False
        self.location = "bench"
        self.results = []
        self.moves = []
        self.rotor = {}
        self.door = self.acknowledged = False
        self.settings = {}
        self.read_count = 0
        self.weighings = 0

    async def secure(self):
        assert self.location == "shaker" and not self.clamped
        self.clamped = True

    async def release(self):
        assert self.clamped
        self.clamped = False

    async def start_for_time(self, **settings):
        assert self.clamped and settings["acceleration"] == 5
        self.moves.append((settings["speed"], settings["duration"]))

    async def extend(self):
        assert not self.extended
        self.extended = True

    async def retract(self):
        assert self.extended
        self.extended = False

    async def read_absorbance(self, **settings):
        assert self.location == "reader" and not self.extended
        assert settings["wavelength"] == 492
        self.read_count += 1
        factor = 1.5 if self.drift and self.read_count == 2 else 1
        return {"WellIds": settings["wells"], "Absorbances": [factor * index / 1000 for index in range(len(settings["wells"]))]}

    async def open(self):
        assert not self.door
        self.door = True

    async def close(self):
        assert self.door
        self.door = False

    async def move_to(self, position, fast):
        assert not self.door
        self.position = position

    async def get_config(self):
        return {"Radius": 104}

    async def update(self, **settings):
        assert settings["time_at_speed"] and settings["rcf_mode"] and not self.door
        self.settings = settings

    async def start(self):
        assert not self.door and self.rotor == {1: "sample", 2: "counterweight"} and self.settings
        if not self.acknowledged:
            raise RuntimeError("MaxCyclesPassedError")

    async def acknowledge_max_cycles(self):
        assert not self.acknowledged
        self.acknowledged = True

    def warning(self, message):
        pass

    async def confirm(self, message):
        if "--trace" in sys.argv:
            print("MOCK OPERATOR " + message)
        if "uncovered sample" in message:
            assert self.extended and self.location == "bench"
            self.location = "reader"
        elif "BioShake" in message:
            assert self.location == "bench"
            self.location = "shaker"
        elif "rotor position" in message:
            assert self.door and self.position not in self.rotor
            self.rotor[self.position] = "sample" if self.position == 1 else "counterweight"
        elif "from position" in message:
            assert self.door
            del self.rotor[self.position]
            self.location = "bench"
        elif "spun sample" in message:
            assert self.extended and not self.rotor
            self.location = "reader"
        else:
            assert self.extended and self.location == "reader"
            self.location = "operator"

    async def form(self, message, form, **kwargs):
        if "--trace" in sys.argv:
            print("MOCK FORM " + message)
        if "read_mode" in form.model_fields:
            return form(barcode="offline-plate", initials="MK", read_mode="columns 1-6", lid_removed=False)
        if "lid_removed" in form.model_fields:
            return form(lid_removed=not self.never_balanced)
        if "plate_removed" in form.model_fields:
            assert self.extended and self.location == "reader"
            self.location = "operator"
            return form(plate_removed=True, spill=True)
        if "cleaned" in form.model_fields:
            assert self.extended and self.location == "operator"
            return form(cleaned=True)
        if "read" in form.model_fields:
            assert self.drift
            return form(read="B")
        if "counterweight_g" in form.model_fields:
            self.weighings += 1
            kwargs = {"barcode": "offline-plate"} if "barcode" in form.model_fields else {}
            return form(sample_plate_g=98, counterweight_g=90 if self.weighings == 1 or self.never_balanced else 98, **kwargs)
        assert self.extended and not self.clamped and self.location in {"bench", "shaker"}
        self.location = "reader"
        return form(barcode="offline-plate")

    def info(self, message):
        assert message.startswith("RESULT ")
        self.results.append(json.loads(message[7:]))
        if "--trace" in sys.argv:
            print("REHEARSAL " + message)


async def verify_sequence(plan, bench, package, flow, stack, steps):
    protocol = importlib.import_module(package + ".phase_01_protocol")
    for name in ("phase_mix", "phase_wait", "phase_read", "phase_report"):
        stack.enter_context(patch.object(flow, name, getattr(protocol, name).fn))
    for name in ("extend_carrier", "retract_carrier", "mix_plate", "read_plate"):
        stack.enter_context(patch.object(protocol, name, getattr(steps, name).fn))

    async def confirm(message):
        if message.startswith("Seat plate"):
            assert bench.location == "bench"
            bench.location = "shaker"
        elif "released BioShake clamp" in message:
            assert bench.location == "shaker" and not bench.clamped
            bench.location = "bench"
        else:
            assert bench.location == "reader" and bench.extended
            bench.location = "bench"

    waits = []

    async def delay(seconds):
        assert bench.location == "bench" and not bench.clamped and not bench.extended
        waits.append(seconds)

    for name, value in (("confirm_handoff", confirm), ("ask_operator", bench.form),
                        ("get_logger", lambda: bench), ("asyncio", SimpleNamespace(sleep=delay))):
        stack.enter_context(patch.object(protocol, name, value))
    await flow.photometry_flow.fn()
    assert bench.location == "bench" and not bench.extended and not bench.clamped
    assert len(bench.results) == 1
    result = bench.results[0]
    reads = [item for item in plan["operations"] if item["type"] == "read"]
    assert [(item["label"], len(item["readings"])) for item in result["measurements"]] == [
        (item["plate"], item["columns"] * 8) for item in reads
    ]
    assert bench.moves == [(item["rpm"], item["seconds"]) for item in plan["operations"] if item["type"] == "mix"]
    assert waits == [item["seconds"] for item in plan["operations"] if item["type"] == "wait"]
    print("Offline rehearsal passed: custom operations and measurements on the mock bench.")


async def verify(workflow, never_balanced=False, drift=False):
    from shared.steps.photometry import _helpers, _steps
    import shared.devices as devices

    plan = json.loads((workflow / "plan.json").read_text())
    validate(plan)
    sys.path.insert(0, str(workflow / "src"))
    package = workflow.name.replace("-", "_")
    flow = importlib.import_module(package + ".workflow")
    bench = Bench()
    bench.never_balanced = never_balanced
    bench.drift = drift
    from arm_mock import RobotCell
    cell = RobotCell(plan, bench) if "robot" in plan else None
    inventory = [(model + " - Sim 10", [model]) for model in ("Infinite 200 Pro", "BioShake 3000-T elm", "SBS 300 Robotic","PF400 750 mm, extended reach, on rail","Microplate Centrifuge")]

    class Client:
        async def list_devices(self, auto):
            return [SimpleNamespace(id="own-arm", server_uuids=["PF400 750 mm, extended reach, on rail"])]
        async def list_teach_points(self, device_id, auto):
            assert device_id == "own-arm"
            return cell.points
        async def get_service(self, name):
            assert name in {row[1][0] for row in inventory}
            if name == "Microplate Centrifuge":
                return cell.vspin
            if name.startswith("PF400"):
                return cell.arm
            if name == "Infinite 200 Pro":
                return SimpleNamespace(carrier_controller=bench, measurement_controller=bench)
            if name == "SBS 300 Robotic":
                return SimpleNamespace(door_controller=bench, rotor_movement_controller=bench,
                                       centrifuge_controller=bench, error_controller=bench)
            return SimpleNamespace(shaker_controller=bench, clamp_controller=bench)

        async def close(self):
            pass

    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, DEVICE_SET="sim-10"))
        stack.enter_context(patch.object(devices, "platform_devices", return_value=inventory))
        stack.enter_context(patch.object(_helpers, "Client", Client))
        if "operations" in plan:
            await verify_sequence(plan, bench, package, flow, stack, _steps)
            return
        phases = importlib.import_module(package + ".phase_01_measure")
        for name in ("extend_carrier", "retract_carrier", "mix_plate", "read_plate"):
            stack.enter_context(patch.object(phases, name, getattr(_steps, name).fn))
        for name in ("phase_mix", "phase_measure"):
            stack.enter_context(patch.object(flow, name, getattr(phases, name).fn))
        for name, value in (("confirm_handoff", bench.confirm), ("ask_operator", bench.form), ("get_logger", lambda: bench)):
            stack.enter_context(patch.object(phases, name, value))
        if "spin" in plan:
            from shared.steps.hettich import _steps as rotor_steps
            spin = importlib.import_module(package + ".phase_02_spin")
            for name in ("close_door", "present_position", "spin_pair"):
                stack.enter_context(patch.object(spin, name, getattr(rotor_steps, name).fn))
            stack.enter_context(patch.object(flow, "phase_spin", spin.phase_spin.fn))
            for name, value in (("confirm_handoff", bench.confirm), ("ask_operator", bench.form), ("get_logger", lambda: bench)):
                stack.enter_context(patch.object(spin, name, value))
            stack.enter_context(patch.object(rotor_steps, "get_logger", lambda: bench))
        if cell:
            from shared.steps.workcell import _helpers as arm_helpers, _steps as arm_steps
            module = importlib.import_module(package + ".phase_02_robot")
            stack.enter_context(patch.object(arm_helpers, "Client", Client))
            stack.enter_context(patch.object(flow, "phase_robot", module.phase_robot.fn))
            for name in ("prepare_arm","move_plate","prepare_vspin","spin_vspin","loader_transfer"):
                stack.enter_context(patch.object(module, name, getattr(arm_steps,name).fn))
            for name in ("extend_carrier","retract_carrier","read_plate","mix_plate"):
                stack.enter_context(patch.object(module, name, getattr(_steps,name).fn))
            async def setup(message, form, **kwargs):
                return form(barcode="offline-plate")
            stack.enter_context(patch.object(module, "ask_operator", setup))
            stack.enter_context(patch.object(module, "get_logger", lambda:bench))
        if "guided" in plan:
            module = importlib.import_module(package + ".phase_02_guided")
            stack.enter_context(patch.object(flow, "phase_guided", module.phase_guided.fn))
            for name in ("extend_carrier", "retract_carrier", "read_plate"):
                stack.enter_context(patch.object(module, name, getattr(_steps, name).fn))
            for name, value in (("confirm_handoff", bench.confirm), ("ask_operator", bench.form), ("get_logger", lambda: bench)):
                stack.enter_context(patch.object(module, name, value))
        if "calibration" in plan:
            module = importlib.import_module(package + ".phase_02_calibrate")
            stack.enter_context(patch.object(flow, "phase_calibrate", module.phase_calibrate.fn))
            for name in ("extend_carrier", "retract_carrier", "read_plate"):
                stack.enter_context(patch.object(module, name, getattr(_steps, name).fn))
            async def delay(seconds):
                assert seconds == plan["calibration"]["delay_s"]
            for name, value in (("confirm_handoff", bench.confirm), ("ask_operator", bench.form),
                                ("get_logger", lambda: bench), ("asyncio", SimpleNamespace(sleep=delay))):
                stack.enter_context(patch.object(module, name, value))
        await flow.photometry_flow.fn()
    if "spin" in plan:
        result = bench.results[0]
        if never_balanced or plan["spin"]["attempts"] == 1:
            assert result["spin"] is None and not result["readings"] and not bench.settings and not bench.rotor
            assert bench.weighings == plan["spin"]["attempts"] and not bench.door
            print("Offline rehearsal passed: unbalanced pair stopped before spinning.")
            return
        assert result["spin"]["max_cycles_acknowledged"] and bench.weighings == 2 and not bench.door and not bench.rotor
    if cell:
        result = bench.results[0]
        assert cell.at == {plan["robot"]["sample_out"]:"P1", plan["robot"]["counter_out"]:"CW"}
        assert not cell.grip and not cell.path and not bench.extended and not bench.clamped
        assert result["plate"] == "offline-plate" and result["mean"] == 0.0475
        assert len(result["history"]) == (10 if plan["mix"] else 9)
        print("Offline rehearsal passed: complete taught routes, balanced buckets and both output plates.")
        return
    if "guided" in plan:
        result = bench.results[0]
        if never_balanced or plan["guided"]["attempts"] == 1:
            assert result["stopped"] == "lid" and not result["carrier"] and not result["readings"]
        else:
            assert len(result["readings"]) == 48 and result["spill"] and bench.location == "operator"
            assert [step["step"] for step in result["operator_steps"]] == ["read request", "lid", "load plate", "unload plate", "cleaned"]
            assert [e["action"] for e in result["carrier"]] == ["extend", "retract", "extend", "retract"]
        assert not bench.extended
        print("Offline rehearsal passed: guided read with conditional lid and cleanup forms.")
        return
    assert bench.location == "operator" and not bench.extended and not bench.clamped
    assert len(bench.results) == 1
    result = bench.results[0]
    assert result["plate"] == "offline-plate"
    if "calibration" in plan:
        assert result["used"] == ("B" if drift else "mean")
        assert abs(result["read_difference_pct"] - (40 if drift else 0)) < 1e-8
        assert len(result["raw"]["A"]) == len(result["raw"]["B"]) == 96
        assert len(result["samples"]) == 30 and result["fit"]["slope"] > 0
        print("Offline rehearsal passed: two reads, operator decision, 30 duplicate sample estimates.")
        return
    assert result["mean"] == 0.0475
    assert len(result["readings"]) == 96
    if plan["threshold"] is not None:
        above = [k for k, v in result["readings"].items() if v > plan["threshold"]]
        assert result["above_threshold"] == above and result["passed"] == (not above)
    assert bench.moves == ([(plan["mix"]["rpm"], plan["mix"]["seconds"])] if plan["mix"] else [])
    print("Offline rehearsal passed: 96 wells, operator handback, empty carrier retracted.")


if __name__ == "__main__":
    workflow = Path(sys.argv[1]).resolve()
    asyncio.run(verify(workflow))
    if {"spin", "guided"} & json.loads((workflow / "plan.json").read_text()).keys():
        asyncio.run(verify(workflow, never_balanced=True))
    if "calibration" in json.loads((workflow / "plan.json").read_text()):
        asyncio.run(verify(workflow, drift=True))
