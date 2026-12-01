import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "shared/src")]
import read_layout
import sim7_check as check


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.devices = [SimpleNamespace(name=name, id=index, server_uuids=["id"])
                        for index, name in enumerate(check.REQUIRED_DEVICES)]
        self.points = [SimpleNamespace(name=name, joints={key: "1.5" for key in check.AXES})
                       for name in check.REQUIRED_POINTS]
        self.client = SimpleNamespace(
            list_devices=AsyncMock(return_value=self.devices),
            list_teach_points=AsyncMock(return_value=self.points))
        self.config = self.enterContext(patch.object(check.live, "availability", return_value=""))

    def read(self):
        layout = asyncio.run(read_layout.registry_layout(self.client))
        with patch.object(check.live, "read_layout", return_value=layout):
            return check.check()

    def test_registered_counts_and_transport_are_read_only(self):
        self.devices.append(SimpleNamespace(name=check.ROBOT.replace("Sim 7", "Sim 2"), id=-1, server_uuids=["else"]))
        status = self.read()
        self.assertEqual((status["state"], status["device_count"], status["point_count"]), ("registered", 4, 28))
        self.client.list_teach_points.assert_awaited_once_with(self.devices[0].id, auto=True)
        self.assertIn("Microplate Centrifuge - Sim 7", status["devices"])

    def test_missing_robot_and_missing_registration_do_not_claim_points(self):
        self.devices.pop(0)
        self.devices[0].server_uuids = []
        status = self.read()
        self.assertEqual(status["state"], "incomplete")
        self.assertIn(check.ROBOT, status["missing_devices"])
        self.assertEqual(status["unconnected_devices"], [self.devices[0].name])
        self.assertIsNone(status["point_count"])
        self.client.list_teach_points.assert_not_awaited()

    def test_missing_duplicate_and_nonfinite_paths_are_distinct(self):
        self.points.pop(0)
        self.points[0].joints["rail"] = float("nan")
        self.points.append(self.points[1])
        self.devices.append(self.devices[-1])
        status = self.read()
        self.assertEqual(status["state"], "incomplete")
        self.assertEqual(status["point_count"], 25)
        self.assertEqual(status["missing_points"], [check.REQUIRED_POINTS[0]])
        self.assertEqual(status["invalid_points"], [check.REQUIRED_POINTS[1], check.REQUIRED_POINTS[2]])
        self.assertEqual(status["ambiguous_devices"], [self.devices[-1].name])

    def test_unknown_counts_when_no_access_or_no_reply(self):
        self.config.return_value = "Event-Zugang ergänzen."
        with patch.object(check.live, "read_layout", side_effect=ValueError("Zeitüberschreitung.")) as reader:
            self.assertEqual(check.check()["state"], "unconfigured")
            reader.assert_not_called()
            self.config.return_value = ""
            status = check.check()
            self.assertEqual((status["state"], status["point_count"]), ("unavailable",None))
