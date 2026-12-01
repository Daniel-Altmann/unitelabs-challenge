"""Execute the L4 workflow, phases and device steps against an offline SDK fixture."""
import asyncio
import importlib.util
import json
import os
import sys
import unittest
from datetime import datetime
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "shared/src"))
from shared import devices
from shared.utils.plate_qc import WELLS


class WorkflowSimulationTests(unittest.TestCase):
    def setUp(self):
        names = {
            "arm": "PF400 750 mm, extended reach, on rail",
            "spin": "Microplate Centrifuge",
            "shaker": "BioShake 3000-T elm",
            "reader": "Infinite 200 Pro",
        }
        services = {key: AsyncMock() for key in names}
        self.arm, self.spin, self.shaker, self.reader = (services[k] for k in names)
        inventory = [(name + " - Sim 7", [key]) for key, name in names.items()]
        self.enterContext(patch.dict(os.environ, {"DEVICE_SET": "sim-7"}))
        self.enterContext(patch.dict(devices._cache, {"devices": inventory}))
        client = AsyncMock()
        self.client = client
        client.get_service.side_effect = services.__getitem__
        client.list_devices.return_value = [SimpleNamespace(id="robot", server_uuids=["arm"])]

        # Unique station and waypoint coordinates make the visited route observable.
        stations = {key: f"PLATE STAND - SIM 7 - {key}" for key in ("IN_1", "IN_2", "OUT_1", "OUT_2")}
        stations.update(BIOSHAKE="BIOSHAKE 3000-T ELM - SIM 7",
                        VSPIN_LOADER="MICROPLATE CENTRIFUGE - SIM 7 - ACCESS2 STAGE",
                        READER="INFINITE 200 PRO - SIM 7 - CARRIER")
        self.station_names = list(stations)
        client.list_teach_points.return_value = [
            SimpleNamespace(name=f"{pose}_{station}", kind=pose, joints={
                "column": i, "shoulder": j, "elbow": 0, "wrist": 0, "rail": 0})
            for i, station in enumerate(stations.values())
            for j, pose in enumerate(("SAFE", "TRANSITION", "APPROACH", "NEST"))
        ]
        self.reader.measurement_controller.read_absorbance.return_value = {
            "Wavelength": 492, "WellIds": list(WELLS), "Absorbances": [i / 1000 for i in range(96)]}
        self.logs = []
        self.operator = AsyncMock(return_value=SimpleNamespace(barcode=" P1 "))
        def decorator(**kwargs):
            return lambda function: function

        sdk = SimpleNamespace(workflow=decorator, phase=decorator, step=decorator,
                              Client=lambda: client, get_logger=lambda: SimpleNamespace(info=self.logs.append))
        self.enterContext(patch.dict(sys.modules, {
            "unitelabs.sdk": sdk, "prefect.cache_policies": SimpleNamespace(NONE=None),
            "shared.utils.operator_input": SimpleNamespace(ask_operator=self.operator),
            "shared.utils.wash_phases": SimpleNamespace(PlateLabel=SimpleNamespace),
        }))
        for key in list(sys.modules):
            if key.startswith(("shared.steps.cell4", "shared.steps.reader", "shared.steps.bioshake")):
                del sys.modules[key]
        source = ROOT / "w04-lights-out/src/w04_lights_out/workflow.py"
        spec = importlib.util.spec_from_file_location("offline_lights_out", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.workflow = module
        self.flow = module.lights_out_flow
        self.initialize = module.initialize
        self.transfer = module.transfer

    def records(self, prefix):
        return [json.loads(msg[len(prefix):]) for msg in self.logs if msg.startswith(prefix)]

    def check_run(self, mix_seconds, mix_rpm, spin_seconds, spin_rpm):
        asyncio.run(self.flow("P1", mix_seconds, mix_rpm, spin_seconds, spin_rpm))
        self.operator.assert_awaited_once()
        self.arm.movement_controller.home.assert_awaited_once()
        self.client.list_teach_points.assert_awaited_once_with("robot", auto=True)
        self.shaker.shaker_controller.start_for_time.assert_awaited_once_with(
            speed=mix_rpm, duration=mix_seconds, acceleration=5)
        self.spin.centrifuge_controller.start.assert_awaited_once_with(
            speed=spin_rpm, duration=spin_seconds, acceleration=1.0, deceleration=1.0)
        self.assertEqual(self.spin.autoloader_controller.mock_calls, [
            call.load(bucket_number=1), call.load(bucket_number=2),
            call.unload(bucket_number=1), call.unload(bucket_number=2)])
        self.assertEqual(self.shaker.clamp_controller.mock_calls, [call.secure(), call.release()])
        self.assertEqual(self.reader.carrier_controller.mock_calls,
                         [call.extend(), call.retract(), call.extend(), call.retract()])
        read = self.reader.measurement_controller.read_absorbance
        read.assert_awaited_once()
        self.assertEqual((read.await_args.kwargs["wavelength"], read.await_args.kwargs["wells"]),
                         (492, list(WELLS)))
        # Actual PF400 joint commands, including safe approaches and retreats on both ends.
        route = ["IN_1", "BIOSHAKE", "BIOSHAKE", "VSPIN_LOADER", "IN_2", "VSPIN_LOADER",
                 "VSPIN_LOADER", "READER", "VSPIN_LOADER", "OUT_2", "READER", "OUT_1"]
        moves = self.arm.joint_movement_controller.move_to_with_rail.await_args_list
        self.assertEqual([(self.station_names[int(c.kwargs["column"])], c.kwargs["shoulder"]) for c in moves],
                         [(station, pose) for station in route for pose in (0, 1, 2, 3, 2, 1, 0)])
        events = self.records("STUDIO_STEP ")
        self.assertEqual([(e["index"], e["state"]) for e in events],
                         [(i, s) for i in range(1, 19) for s in ("started", "done")])
        result, = self.records("RESULT ")
        self.assertEqual((result["protocol"], result["plate"]), ("L4", "P1"))
        self.assertEqual(result["readings"], dict(zip(WELLS, (i / 1000 for i in range(96)), strict=True)))
        self.assertAlmostEqual(result["mean"], 0.0475)
        self.assertEqual(len(result["history"]), 10)
        final = {}
        for move in result["history"]:
            self.assertIsNotNone(datetime.fromisoformat(move["at"]).utcoffset())
            final[move["plate"]] = move["to"]
        self.assertEqual(final, {"P1": "OUT_1", "CW": "OUT_2"})

    def test_reference_recipe(self):
        self.check_run(60, 500, 60, 1500)

    def test_progress_uses_this_plans_length_and_escapes_instrument_names(self):
        labels = ('move', 'PF400 "A"\\Schiene')
        for index, total in ((1, 2), (1, 18), (3, 18)):
            started, done = self.workflow.progress_messages(index, total, *labels)
            for record, state in ((started, "started"), (done, "done")):
                self.assertEqual(json.loads(record.removeprefix("STUDIO_STEP ")), {
                    "index": index, "total": total, "kind": labels[0], "device": labels[1], "state": state,
                })

    def test_alternate_recipe(self):
        self.check_run(90, 600, 45, 1200)

    def test_following_workflow_reads_new_calibration(self):
        asyncio.run(self.flow("P1"))
        for point in self.client.list_teach_points.return_value:
            point.joints["wrist"] = 11
        asyncio.run(self.flow("P1"))
        self.assertEqual(self.client.list_teach_points.await_count, 2)
        moves = self.arm.joint_movement_controller.move_to_with_rail.await_args_list
        self.assertEqual([m.kwargs["wrist"] for m in moves], [0.0] * 84 + [11.0] * 84)

    def test_bad_required_teach_point_stops_before_homing(self):
        first, *rest = self.client.list_teach_points.return_value
        data = vars(first)
        for records, error in [
            ([first, first], "Duplicate teach point"),
            ([{**data, "kind": "NEST"}], "Unexpected teach-point kind"),
            ([{"name": first.name, "joints": first.joints}], "Unexpected teach-point kind"),
            ([{**data, "joints": {**first.joints, "rail": 500.1}}], "Invalid joint coordinates"),
            ([{**data, "joints": {**first.joints, "rail": -500.1}}], "Invalid joint coordinates"),
            ([], "Missing teach point"),
        ]:
            with self.subTest(error=error, points=records), self.assertRaisesRegex(ValueError, error):
                self.client.list_teach_points.return_value = rest + records
                asyncio.run(self.flow("P1"))
        self.arm.movement_controller.home.assert_not_awaited()
        self.arm.joint_movement_controller.move_to_with_rail.assert_not_awaited()
        self.spin.device_service.initialize.assert_not_awaited()
        self.assertEqual(self.records("RESULT "), [])

    def test_valid_sdk_and_exported_points_including_rail_limits(self):
        class Kind(Enum):
            SAFE = "SAFE"

        first, second, *rest = self.client.list_teach_points.return_value
        first.kind = Kind.SAFE
        coordinates = {**first.joints, "rail": -500}
        first.joints = SimpleNamespace(model_dump=lambda: coordinates)
        exported = {**vars(second), "joints": {**second.joints, "rail": 500}}
        unused = {"name": first.name.replace("SIM 7", "SIM 8")}
        self.client.list_teach_points.return_value = [first, exported, *rest, unused, unused]
        route = asyncio.run(self.initialize())
        self.assertEqual(route["stations"]["IN_1"]["SAFE"]["rail"], -500)
        self.assertEqual(route["stations"]["IN_1"]["TRANSITION"]["rail"], 500)
        self.arm.movement_controller.home.assert_awaited_once()

    def test_serialized_route_is_bound_to_the_checked_workcell_and_arm(self):
        route = json.loads(json.dumps(asyncio.run(self.initialize()), allow_nan=False))
        for key in ("service_id", "device_set"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "workcell"):
                asyncio.run(self.transfer("IN_1", "BIOSHAKE", {**route, key: "another"}))
        move = self.arm.joint_movement_controller.move_to_with_rail
        move.assert_not_awaited()
        asyncio.run(self.transfer("IN_1", "BIOSHAKE", route))
        self.assertEqual(move.await_count, 14)
        self.client.list_teach_points.assert_awaited_once()

    def test_pinned_target_is_rechecked_before_every_instrument_connection(self):
        route = asyncio.run(self.initialize())
        self.client.get_service.reset_mock()
        target = route["device_set"]
        calls = [(self.transfer, ("IN_1", "BIOSHAKE", route)),
                 (self.workflow.load_bucket, (1, target)),
                 (self.workflow.mix_plate, (500, 60, target)),
                 (self.workflow.extend_carrier, (target,))]
        with patch.dict(os.environ, {"DEVICE_SET": "sim-8"}):
            for operation, args in calls:
                with self.subTest(operation=operation.__name__), self.assertRaisesRegex(ValueError, "not in your device set"):
                    asyncio.run(operation(*args))
        self.client.get_service.assert_not_awaited()

    def test_interrupted_transfer_stops_before_bucket_load(self):
        self.arm.gripper_controller.grab.side_effect = [None, RuntimeError("PF400 pickup interrupted")]
        with self.assertRaisesRegex(RuntimeError, "PF400 pickup interrupted"):
            asyncio.run(self.flow("P1"))
        events = self.records("STUDIO_STEP ")
        self.assertEqual([(e["index"], e["state"]) for e in events],
                         [(i, s) for i in range(1, 4) for s in ("started", "done")] + [(4, "started")])
        self.assertEqual(events[-1]["device"], "PF400")
        self.spin.autoloader_controller.load.assert_not_awaited()
        self.reader.measurement_controller.read_absorbance.assert_not_awaited()
        self.assertEqual(self.records("RESULT "), [])
