"""Deterministic external SDK/device boundary for comparing checked-out workflow implementations."""
import json
import math
import os
import statistics
import sys
from types import ModuleType, SimpleNamespace

WELLS = [f"{r}{c}" for r in "ABCDEFGH" for c in range(1, 13)]
VALUES = [i / 1000 for i in range(96)]
HELLO_NAME = "comparison"
SDK_VERSION = "0.23.0-offline"
STATIONS = {"IN_1": "PLATE STAND - SIM 7 - IN_1", "IN_2": "PLATE STAND - SIM 7 - IN_2",
            "OUT_1": "PLATE STAND - SIM 7 - OUT_1", "OUT_2": "PLATE STAND - SIM 7 - OUT_2",
            "BIOSHAKE": "BIOSHAKE 3000-T ELM - SIM 7", "VSPIN_LOADER": "MICROPLATE CENTRIFUGE - SIM 7 - ACCESS2 STAGE",
            "READER": "INFINITE 200 PRO - SIM 7 - CARRIER"}
NAMES = {"arm": "PF400 750 mm, extended reach, on rail", "spin": "Microplate Centrifuge",
         "shaker": "BioShake 3000-T elm", "reader": "Infinite 200 Pro"}
ENDPOINTS = {
    "arm": ["movement_controller.home", "gripper_controller.release", "gripper_controller.grab", "joint_movement_controller.move_to_with_rail"],
    "spin": ["device_service.initialize", "centrifuge_controller.home", "centrifuge_controller.start", "autoloader_controller.load", "autoloader_controller.unload"],
    "shaker": ["clamp_controller.secure", "shaker_controller.start_for_time", "clamp_controller.release", "shaker_controller.stop"],
    "reader": ["carrier_controller.extend", "measurement_controller.read_absorbance", "carrier_controller.retract"],
}

def module(path, **entries):
    if path not in sys.modules:
        if "." in path:
            parent, sub = path.rsplit(".", 1)
            module(parent)
        item = ModuleType(path)
        sys.modules[path] = item
        if "." in path:
            setattr(sys.modules[parent], sub, item)
    sys.modules[path].__dict__.update(entries)

def require(condition, message):
    if not condition:
        raise ValueError(message)

def level1_record(barcode, readings):
    above = [well for well in WELLS if readings[well] > 0.005]
    return dict(protocol="L1", plate=barcode, wavelength_nm=492, readings=readings,
                mean=statistics.fmean(readings.values()), above_threshold=above, passed=not above)

def validate_level1_replay(record):
    """Validate an archived RESULT before feeding its well values to either workflow."""
    require(isinstance(record, dict), "Level 1 replay must be a RESULT object")
    require(record.keys() == {"protocol", "plate", "wavelength_nm", "readings", "mean", "above_threshold", "passed"},
            "Level 1 replay must contain the seven protocol result fields")
    require(record["protocol"] == "L1" and record["wavelength_nm"] == 492, "Expected protocol L1 at 492 nm")
    barcode, readings = record["plate"], record["readings"]
    require(isinstance(barcode, str) and barcode.strip() and barcode == barcode.strip(), "Expected an unpadded barcode")
    require(isinstance(readings, dict) and set(readings) == set(WELLS), "Expected all 96 unique wells A1 through H12")
    require(all(type(v) in (int, float) and math.isfinite(v) for v in readings.values()), "Non-finite or invalid absorbance")
    expected = level1_record(barcode, readings)
    require(type(record["mean"]) in (int, float) and math.isclose(record["mean"], expected["mean"], rel_tol=1e-14, abs_tol=1e-15),
            "Archived mean disagrees with the wells")
    require(record["passed"] is expected["passed"] and record["above_threshold"] == expected["above_threshold"],
            "Archived QC classification disagrees with the official 0.005 threshold or plate order")
    return record

class RunInput:
    @classmethod
    def with_initial_data(cls, **_):
        return cls

class Fixture:
    def __init__(self):
        self.events = []
        self.logs = []
        self.configure_level1(level1_record("P1", dict(zip(WELLS, VALUES))))
        self.logger = SimpleNamespace(info=self.logs.append, warning=self.logs.append)
        self.services = {}
        self.inventory = [SimpleNamespace(id=key, name=name + " - Sim 7", server_uuids=[key])
                          for key, name in NAMES.items()]
        self.points = [SimpleNamespace(name=f"{pose}_{name}", kind=pose, joints=dict(
            column=i, shoulder=j, elbow=0, wrist=0, rail=0))
            for i, name in enumerate(STATIONS.values())
            for j, pose in enumerate(("SAFE", "TRANSITION", "APPROACH", "NEST"))]
        for service, methods in ENDPOINTS.items():
            obj = self.services[service] = SimpleNamespace()
            for method in methods:
                controller, name = method.split(".")
                if not hasattr(obj, controller):
                    setattr(obj, controller, SimpleNamespace())
                setattr(getattr(obj, controller), name, self.method(service + "." + method))

    def configure_level1(self, record):
        self.level1_result = record
        self.barcode = record["plate"]
        self.absorbances = [record["readings"][well] for well in WELLS]

    def method(self, key):
        async def call(*args, **kwargs):
            self.events.append((key, args, kwargs))
            if key == "reader.measurement_controller.read_absorbance":
                return dict(Wavelength=492, WellIds=WELLS.copy(), Absorbances=self.absorbances.copy())
        return call

    def install(self):
        async def services(key):
            return self.services[key]
        async def noop(*args, **kwargs):
            return None
        async def inventory(*args, **kwargs):
            self.events.append(("sdk.list_devices", (), {}))
            return self.inventory
        async def points(*args, **kwargs):
            self.events.append(("sdk.list_teach_points", (), {}))
            return self.points
        async def ask(**kwargs):
            form = kwargs["wait_for_input"]
            event = "operator.confirm" if "confirmed" in getattr(form, "__annotations__", {}) else "operator.scan"
            self.events.append((event, (), {}))
            return SimpleNamespace(barcode=self.barcode, confirmed=True)
        async def confirm(*args, **kwargs):
            self.events.append(("operator.confirm", (), {}))
            return True
        def decorator(**kwargs):
            return lambda f: f
        client = SimpleNamespace(get_service=services, list_devices=inventory, list_teach_points=points, close=noop)
        module("unitelabs.sdk", Client=lambda: client, workflow=decorator, phase=decorator, step=decorator,
               get_logger=lambda: self.logger, __version__=SDK_VERSION, operator_confirm=confirm)
        module("unitelabs.sdk.automate.hitl", OperatorConfirmation=RunInput)
        module("prefect", pause_flow_run=ask)
        module("prefect.input", RunInput=RunInput)
        module("prefect.cache_policies", NONE=None)
        module("pydantic", Field=lambda *args, **kwargs: None)
        os.environ["DEVICE_SET"] = "sim-7"

    def reset(self):
        self.events.clear()
        self.logs.clear()

    def check(self, name):
        if name == "Hello World":
            require(self.logs == [f"Hello, {HELLO_NAME}!", f"UniteLabs SDK: {SDK_VERSION}"], "Greeting/SDK log mismatch")
            require(not self.events, "Unexpected device call")
            return
        names = [e[0] for e in self.events]
        results = [json.loads(v.removeprefix("RESULT ")) for v in self.logs if v.startswith("RESULT ")]
        require(len(results) == 1, "Exactly one RESULT required")
        result = results[0]
        if name == "Level 1":
            require(result == self.level1_result and result["passed"] is self.level1_result["passed"],
                    "Level 1 RESULT differs from the complete expected record")
        else:
            require(result.get("plate") == "P1" and result.get("readings") == dict(zip(WELLS, VALUES)) and abs(result["mean"] - 0.0475) < 1e-12, "Plate or 96-well result mismatch")
        def only(key):
            calls = [e for e in self.events if e[0] == key]
            require(len(calls) == 1, f"Expected one {key}, saw {len(calls)}")
            return calls[0][2]
        read = only("reader.measurement_controller.read_absorbance")
        require(read.get("wavelength") == 492 and read.get("wells") == WELLS, "Reader command mismatch")
        mix = only("shaker.shaker_controller.start_for_time")
        require(mix.get("speed") == 500 and mix.get("duration") == 60, "Shaker command mismatch")
        required = ["shaker.clamp_controller.secure", "shaker.shaker_controller.start_for_time", "shaker.clamp_controller.release",
                    "reader.carrier_controller.extend", "reader.carrier_controller.retract", "reader.measurement_controller.read_absorbance",
                    "reader.carrier_controller.extend", "reader.carrier_controller.retract"]
        require([v for v in names if v in required] == required, "Mix/read/unload sequence mismatch")
        require(names.count("operator.scan") == 1, "Barcode confirmation missing")
        if name == "Level 1":
            ordered = ["operator.confirm", *required[:4], "operator.scan", *required[4:7],
                       "operator.confirm", required[7]]
            require([v for v in names if v in ordered] == ordered, "Wash device/operator handoff order mismatch")
            return
        require(result.get("protocol") == "L4", "L4 record missing")
        spin = only("spin.centrifuge_controller.start")
        require(spin.get("speed") == 1500 and spin.get("duration") == 60, "Spin command mismatch")
        access = [(key.rsplit(".", 1)[-1], k.get("bucket_number"))
                  for key, _, k in self.events if key.startswith("spin.autoloader_controller.")]
        require(access == [("load", 1), ("load", 2), ("unload", 1), ("unload", 2)], "Bucket order mismatch")
        positions = {"P1": "IN_1", "CW": "IN_2"}
        moves = result.get("history", [])
        require(len(moves) == 10, "Missing handoff")
        for move in moves:
            plate, source, target = move["plate"], move["from"], move["to"]
            require(positions[plate] == source and target not in positions.values(), "Invalid plate handoff")
            positions[plate] = target
        require(positions == {"P1":"OUT_1", "CW":"OUT_2"}, "Wrong final plate locations")
        # Either output handoff may happen first when both plates are returned.
        route = [station for m in moves if m["from"] in STATIONS and m["to"] in STATIONS
                 for station in (m["from"], m["to"])]
        require(len(route) == 12, "Six arm transfers required")
        process = [v for v in names if v in {"spin.autoloader_controller.load", "spin.centrifuge_controller.start",
                                             "spin.autoloader_controller.unload", "reader.measurement_controller.read_absorbance"}]
        require(process[:4] == ["spin.autoloader_controller.load", "spin.autoloader_controller.load",
                                "spin.centrifuge_controller.start", "spin.autoloader_controller.unload"],
                "Balanced centrifugation must precede reading")
        visits = [(list(STATIONS)[int(k["column"])], k["shoulder"]) for name, _, k in self.events
                  if name == "arm.joint_movement_controller.move_to_with_rail"]
        require(visits == [(station, pose) for station in route for pose in (0,1,2,3,2,1,0)], "Robot waypoint sequence mismatch")

