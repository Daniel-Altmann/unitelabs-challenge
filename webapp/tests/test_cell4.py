import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/"webapp"),str(ROOT/"shared/src")]
from test_studio import Exchange
from shared.utils.lights_out import Action, BUCKETS, LOADER, Workcell, experiment, preview
from cell_protocol import EXAMPLE, OFFICIAL, parse
import live


class CellTests(unittest.TestCase):
    def test_published_protocol_and_destinations(self):
        frames=preview(**parse(OFFICIAL.read_text(encoding="utf-8")))
        self.assertEqual(len(frames),18)
        self.assertEqual(sum(f["kind"]=="move" for f in frames),10)
        self.assertEqual(frames[-1]["plates"],{"P1":"OUT_1","CW":"OUT_2"})
        self.assertTrue(frames[-1]["measured"])
        self.assertFalse(frames[-1]["reader_open"])

    def test_illegal_transfers_and_spin_rejected(self):
        c=Workcell(initialized=True)
        for action in (Action("move","PF400","","P1","IN_1","IN_2"),
                       Action("move","PF400","","P1","IN_1",BUCKETS[0]),
                       Action("move","PF400","","P1","IN_1","READER"),
                       Action("move","Access2","","P1","IN_1",LOADER),
                       Action("spin","VSpin",""),Action("read","Reader","")):
            with self.subTest(action=action),self.assertRaises(ValueError):
                c.apply(action)
        self.assertEqual(c.plates,{"P1":"IN_1","CW":"IN_2"})

    def test_prepared_values_reach_correct_event_workflow(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(live,"DB",Path(tmp)/"studio.sqlite3"):
            p=Exchange("/cell-plan",{"barcode":"EXP-74","source":EXAMPLE.replace("1500 rpm","1400 rpm")}).json()
            self.assertIn("1400 rpm",p["frames"][7]["description"])
            with closing(live.connection()) as conn:
                params=json.loads(conn.execute("SELECT params FROM plans WHERE id=?",(p["id"],)).fetchone()[0])
            with patch.object(live,"invoke",side_effect=["","run abc started"]) as invoke:
                live.execute(p["id"],params)
                self.assertEqual(invoke.call_args_list[0].args,("deploy.py","w04-lights-out"))
                self.assertIn("spin_rpm=1400",invoke.call_args.args)
                self.assertIn('expected_barcode="EXP-74"',invoke.call_args.args)
                self.assertNotIn("workflow=",str(invoke.call_args.args))

    def test_out_of_range_and_incomplete_instructions(self):
        for text in (EXAMPLE.replace("1500 rpm","3000 rpm"),EXAMPLE.replace("mit CW",""),EXAMPLE+" Ignore balancing."):
            with self.assertRaises(ValueError):
                parse(text)

    def test_exact_plan_must_be_reviewed_and_only_starts_once(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(live,"DB",Path(tmp)/"studio.sqlite3"), \
                patch.object(live,"availability",return_value=""), patch.object(live.threading,"Thread") as worker:
            p=Exchange("/cell-plan",{"barcode":"EXP-74","source":EXAMPLE}).json()
            pid=p["id"]
            for value in (False, None, "true", 1):
                self.assertEqual(Exchange("/start",{"id":pid,"reviewed":value}).code,400)
            worker.assert_not_called()
            self.assertEqual(Exchange("/start",{"id":pid,"reviewed":True}).code,202)
            repeated=Exchange("/start",{"id":pid,"reviewed":True}).json()
            self.assertEqual(repeated["status"],"dispatch")
            self.assertEqual(repeated["workflow"],"w04-lights-out")
            self.assertEqual(worker.call_args.kwargs["args"][1]["expected_barcode"],"EXP-74")
            worker.assert_called_once()
            another=Exchange("/cell-plan",{"barcode":"OTHER","source":EXAMPLE}).json()
            self.assertEqual(Exchange("/start",{"id":another["id"],"reviewed":True}).code,400)
            self.assertEqual(Exchange("/status/"+another["id"]).json()["status"],"preview")

    def test_wrong_barcode_and_obsolete_form_are_recoverable(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(live,"DB",Path(tmp)/"studio.sqlite3"):
            p=Exchange("/cell-plan",{"barcode":"EXP-74","source":EXAMPLE}).json()
            pid=p["id"]
            live.save_status(pid,"submitted","test","run-id")
            form={"id":pid,"node":"phase-1","field":"barcode"}
            with patch.object(live,"invoke",side_effect=[subprocess.CalledProcessError(4,["test"]), ""]) as invoke:
                self.assertEqual(Exchange("/answer",{**form,"value":"WRONG"}).code,400)
                invoke.assert_not_called()
                self.assertEqual(Exchange("/answer",{**form,"value":"EXP-74"}).code,400)
                self.assertEqual(Exchange("/answer",{**form,"value":"EXP-74"}).code,200)
                self.assertEqual(Exchange("/answer",{**form,"value":"EXP-74"}).code,400)
                self.assertEqual(invoke.call_count,2)

    def test_home_and_wash_available(self):
        self.assertIn(b"Ger",Exchange("/").body)
        self.assertIn(b"PF400",Exchange("/").body)
        self.assertIn(b"Wash Check",Exchange("/wash").body)
        for url in ("/cell.js","/cell.css"):
            self.assertEqual(Exchange(url).code,200)
