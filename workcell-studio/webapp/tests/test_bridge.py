"""Integration with the real Studio plan store, parser and lifecycle, isolated from the event."""
import json
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

for ancestor in Path(__file__).resolve().parents:
    if (ancestor / "webapp" / "cell_plans.py").is_file():
        sys.path[:0] = [str(ancestor / "webapp"), str(ancestor / "shared/src")]
        break

import cell_plans
import cell_protocol
import live
from studio_series.bridge import BridgeError, StudioBridge


class BridgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(live, "DB", Path(tmp.name) / "plans.sqlite"))
        self.available = self.enterContext(patch.object(live, "availability", return_value=""))
        self.start_worker = self.enterContext(patch.object(live.threading, "Thread"))
        self.s = StudioBridge()

    def prepare(self):
        return self.s.prepare(cell_protocol.EXAMPLE, {"barcode": "P-0007"})

    def test_exact_frozen_plan_reaches_studio(self):
        config = self.s.config()
        self.assertTrue(config["sim7_available"])
        self.assertEqual(config["example_studio"], cell_protocol.EXAMPLE)
        plan = self.prepare()
        self.assertEqual(len(plan["frames"]), 18)
        self.assertEqual(len(plan["steps"]), 18)
        self.assertEqual(plan["parameters"]["spin_rpm"], 1500)
        self.assertEqual(plan["steps"][7]["lane"], "VSpin")
        self.assertIn("1500", plan["steps"][7]["action"])
        transfer = next(s for s in plan["steps"] if s["kind"] == "move")
        self.assertEqual(transfer["source"], "IN_1")
        self.assertEqual(transfer["destination"], transfer["target"])
        self.assertEqual(plan["frames"][-1]["plates"], {"P1":"OUT_1", "CW":"OUT_2"})
        self.start_worker.assert_not_called()
        self.assertEqual(self.s.submit(plan["id"])["state"], "running")
        self.assertEqual(self.s.submit(plan["id"])["studio_status"], "dispatch")
        self.start_worker.assert_called_once()
        pid, payload = self.start_worker.call_args.kwargs["args"]
        self.assertEqual(pid, plan["id"])
        self.assertEqual(payload, {"workflow":cell_plans.WORKFLOW, "expected_barcode":"P-0007", **plan["parameters"]})

    def test_invalid_missing_unrelated_or_failed_plan_never_submits(self):
        for bad in (None, "/elsewhere", "5" * 32):
            with self.assertRaises((ValueError, BridgeError)):
                self.s.submit(bad)
        with self.assertRaises(ValueError):
            self.s.prepare(cell_protocol.EXAMPLE, {"barcode": " "})
        with self.assertRaises(ValueError):
            self.s.prepare("kein gültiges Protokoll", {"barcode": "X"})
        with closing(live.connection()) as conn, conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM plans").fetchone()[0], 0)
            conn.execute("INSERT INTO plans VALUES (?,?, 'preview',NULL, '')", ("5"*32, "{}"))
        with self.assertRaises(BridgeError):
            self.s.submit("5"*32)
        pid = self.prepare()["id"]
        live.save_status(pid, "deploy_error", "Deployment fehlgeschlagen.")
        self.assertEqual(self.s.submit(pid)["state"], "failed")
        self.start_worker.assert_not_called()

    def test_local_preparation_without_event_credentials(self):
        self.available.return_value = "Für den Workcell-Start fehlt uv."
        config = self.s.config()
        self.assertTrue(config["studio_available"])
        self.assertFalse(config["sim7_available"])
        pid = self.prepare()["id"]
        refused = self.s.submit(pid)
        self.assertEqual(refused["state"], "failed")
        self.assertEqual(refused["studio_status"], "preview")
        self.assertIn("uv", refused["error"])
        self.assertEqual(self.s.status(pid)["state"], "attention")
        self.start_worker.assert_not_called()

    def test_operator_prompt_actual_step_and_result(self):
        pid = self.prepare()["id"]
        live.save_status(pid, "submitted", "An die Plattform übergeben.", "abc-77")
        form = {"field":"barcode", "node":"phase-1", "prompt":"Scan the barcode."}
        progress = {"index":8, "total":18, "kind":"spin", "device":"VSpin", "state":"started"}
        with patch.object(live, "invoke", return_value=json.dumps({"status":"AWAITING_INPUT", "form":form})):
            waiting = self.s.status(pid)
            self.assertEqual(waiting["state"], "waiting")
            self.assertEqual(waiting["remote_run_id"], "abc-77")
            self.assertEqual(waiting["form"], form)
            self.assertIn(form["prompt"], waiting["message"])
        with patch.object(live, "status", return_value={"workflow":cell_plans.WORKFLOW, "status":"submitted",
                                                       "run":"abc-77", "detail":"Workcell: RUNNING", "progress":progress}):
            self.assertEqual(self.s.status(pid)["progress"], progress)
        with patch.object(live, "status", return_value={"workflow":cell_plans.WORKFLOW, "status":"submitted",
                                                       "run":"abc-77", "detail":"Workcell: PAUSED · VSpin",
                                                       "remote_status":"PAUSED", "progress":progress}):
            self.assertEqual(self.s.status(pid)["state"], "waiting")
        result = {"protocol":"L4", "plate":"P-0007", "mean":.009, "history":[], "readings":{"A1":.009}}
        with patch.object(live, "invoke", return_value=json.dumps({"status":"COMPLETED","result":result})) as invoke:
            self.assertEqual(self.s.status(pid)["result"], result)
            self.assertEqual(self.s.status(pid)["state"], "completed")
            invoke.assert_called_once()

    def test_uncertain_or_unavailable_remote_status(self):
        pid = self.prepare()["id"]
        live.save_status(pid, "unknown", "Startstatus unklar.")
        self.assertEqual(self.s.status(pid)["state"], "attention")
        with patch.object(live, "status", return_value={"status":"submitted", "workflow":cell_plans.WORKFLOW,
                                                       "run":"abc-77", "refresh_error":True}):
            with self.assertRaisesRegex(BridgeError, "Live-Status"):
                self.s.status(pid)
        self.start_worker.assert_not_called()


if __name__ == "__main__":
    unittest.main()
