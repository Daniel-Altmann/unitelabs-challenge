import json
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/"webapp"),str(ROOT/"scripts")]
from test_studio import Exchange
from setup_config import prepare
import live
import studio_run


class HandoverTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.enterContext(patch.object(live,"DB",self.root/"db"))
        self.pid="a"*32
        with closing(live.connection()) as c,c:
            c.execute("INSERT INTO plans VALUES (?,?, 'submitted','abc','test')",(self.pid,"{}"))

    def test_setup_preserves_existing_credentials(self):
        (self.root/".env.example").write_text("DEVICE_SET=\nTEAM_NAME=\nCLIENT_SECRET=\n")
        prepare(self.root)
        env=self.root/".env"
        self.assertIn("DEVICE_SET=sim-7",env.read_text())
        env.write_text("custom configuration")
        prepare(self.root)
        self.assertEqual(env.read_text(),"custom configuration")

    def test_offline_probe_sends_nothing(self):
        with patch.object(live,"config",return_value={}),patch.object(live.subprocess,"run") as process:
            self.assertEqual(Exchange("/probe",{}).code,400)
            process.assert_not_called()

    def test_existing_run_is_recoverable(self):
        self.assertEqual(Exchange("/config").json()["active"],self.pid)

    def test_form_submission_once_for_assigned_run(self):
        data={"id":self.pid,"node":"phase-1","field":"barcode","value":"PG-154"}
        with patch.object(live,"invoke") as invoke:
            self.assertEqual(Exchange("/answer",data).code,200)
            self.assertEqual(Exchange("/answer",data).code,400)
            invoke.assert_called_once_with("studio_run.py","answer","abc","phase-1","barcode",json.dumps("PG-154"),timeout=90)

    def test_changed_phase_cannot_be_confirmed(self):
        api=Mock()
        api.get.side_effect=[{"status":"AWAITING_INPUT"},{"input":{"new":{"schema":{"description":"Enter barcode","properties":{"barcode":{"type":"string"}}}}}}]
        with self.assertRaises(ValueError):
            studio_run.answer(api,"abc","old","barcode","PG-154")
        api.post.assert_not_called()

    def test_confirm_exact_node_and_answer(self):
        api=Mock()
        api.get.side_effect=[{"status":"AWAITING_INPUT"},{"input":{"node-7":{"schema":{"description":"Move plate","properties":{"confirmed":{"type":"boolean"}}}}}}]
        studio_run.answer(api,"abc","node-7","confirmed",True)
        api.post.assert_called_once_with("/runs/abc/status",{"status":"RUNNING","data":{"node-7":{"confirmed":True}}})

    def test_result_uses_real_receipt_and_survives_reload(self):
        result={"plate":"LIVE-154","mean":0.001,"above_threshold":[],"passed":True}
        api=Mock()
        api.get.side_effect=[{"status":"COMPLETED"},[{"id":"r","loggedAt":"now","message":"RESULT "+json.dumps(result)}]]
        snapshot=studio_run.snapshot(api,"abc")
        with patch.object(live,"invoke",return_value=json.dumps(snapshot)) as invoke:
            self.assertEqual(Exchange("/status/"+self.pid).json()["result"],result)
            self.assertEqual(Exchange("/status/"+self.pid).json()["result"],result)
            invoke.assert_called_once()
