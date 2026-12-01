import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"webapp"), str(ROOT/"shared/src")]
import live
from score_evidence import WELLS, latest
from shared.utils.lights_out import experiment


class ScoreEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(tmp)/"plans.sqlite3"
        self.enterContext(patch.object(live, "DB", self.path))
        self.params = {"workflow": "w04-lights-out", "expected_barcode": "P-TEST"}
        self.receipt = {"protocol": "L4", "plate": "P-TEST", "readings": dict.fromkeys(WELLS, 0.30),
                        "mean": 0.30, "history": [
                            {"plate": a.plate, "from": a.source, "to": a.target, "at": f"2026-12-01T10:00:{i:02}Z"}
                            for i,a in enumerate(experiment()) if a.kind == "move"]}

    def add(self, pid="one", run="abc-123", status="completed", params=None, payload=None):
        with closing(live.connection()) as conn, conn:
            conn.execute("INSERT INTO plans VALUES (?,?,?,?,?)",
                         (pid, json.dumps(self.params if params is None else params), status, run, "private details"))
            if payload is not None:
                conn.execute("INSERT INTO results VALUES (?,?)", (pid,payload))

    def checks(self):
        return {entry["key"]:entry["passed"] for entry in latest()["checks"]}

    def test_only_durable_l4_remote_run(self):
        self.assertIsNone(latest())
        self.assertFalse(self.path.exists())
        self.add(payload=json.dumps(self.receipt))
        self.add(pid="local", run=None, status="preview")
        self.add(pid="wash", run="wash-2", params={"workflow":"w02-wash-check"})
        self.add(pid="invalid", run="../bad/run")
        self.assertEqual(latest()["run_id"], "abc-123")
        self.assertTrue(all(v is True for v in self.checks().values()))
        self.assertNotIn("P-TEST", json.dumps(latest()))
        self.assertNotIn("private details", json.dumps(latest()))

    def test_missing_result_remains_unverified(self):
        self.add(status="completed")
        results = self.checks()
        self.assertTrue(results.pop("completed"))
        self.assertTrue(all(v is None for v in results.values()))
        self.add(pid="new", run="run-2", status="failed")
        self.assertFalse(self.checks()["completed"])
        self.assertEqual(latest()["run_id"], "run-2")

    def test_bad_route_order_time_barcode_and_mean(self):
        r=self.receipt
        r["history"][1],r["history"][2] = r["history"][2],r["history"][1]
        r["plate"],r["mean"] = "other",0.31
        self.add(payload=json.dumps(r))
        self.assertEqual(self.checks(), dict(completed=True,result=True,barcode=False,
                         wells=True,mean=False,transfers=False,timestamps=False))

    def test_missing_well_nonfinite_or_non_numeric(self):
        for value in (True, "0.3", float("nan"), 10**400):
            with self.subTest(value=type(value)):
                self.receipt["readings"]["A1"] = value
                self.add(pid=str(value)[:20],payload=json.dumps(self.receipt))
                self.assertFalse(self.checks()["wells"])
                self.assertIsNone(self.checks()["mean"])

    def test_duplicate_key_cannot_supply_a_valid_receipt(self):
        raw=json.dumps(self.receipt).replace('"readings": {','"readings": {"A1":0.3,')
        self.add(payload=raw)
        self.assertFalse(self.checks()["result"])
        self.assertIsNone(self.checks()["wells"])

    def test_legacy_db_without_results_remains_read_only(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("CREATE TABLE plans(id,run,status,params)")
            conn.execute("INSERT INTO plans VALUES (?,?,?,?)",("x","old", "submitted",json.dumps(self.params)))
        self.assertIsNone(self.checks()["result"])
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(conn.execute("SELECT name FROM sqlite_master").fetchall(), [("plans",)])
