import concurrent.futures
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from cell_protocol import EXAMPLE, parse
from shared.utils.lights_out import Workcell, preview
from studio_series.engine import Engine


class Bridge:
    def __init__(self):
        self.plans = []
        self.submissions = []
        self.replies = []

    def prepare(self, source, row):
        plan = str(len(self.plans) + 1)
        self.plans.append((source, row["barcode"]))
        params = parse(source)
        return {"id": plan, "parameters": params, "frames": preview(**params)}

    def submit(self, pid):
        self.submissions.append(pid)

    def status(self, pid):
        if not self.replies:
            return {"state":"completed", "remote_run_id":"remote-" + pid}
        result = self.replies.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class SeriesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "series.db"
        self.adapter = Bridge()
        self.now = 1700000000
        self.engine = self.reopen()

    def reopen(self):
        return Engine(self.path, self.adapter, lambda: self.now)

    def prepare(self, mode="local", *, rows=None, source=EXAMPLE):
        if rows is None:
            rows = [{"label":"Erste", "barcode":"A"}, {"label":"Zweite", "barcode":"B"}]
        return self.engine.prepare(dict(mode=mode, source=source, iterations=rows))

    def advance(self, sid, until):
        for _ in range(100):
            doc = self.engine.get(sid)
            if until(doc):
                return doc
            self.now += 3
            self.engine.tick()
        self.fail(f"Zielzustand nicht erreicht: {self.engine.get(sid)}")

    def test_complete_ordered_iterations_after_restart(self):
        alternate = EXAMPLE.replace("500 rpm", "650 rpm", 1)
        rows = [{"label":"Erste", "barcode":"A", "mix_s":30}, {"label":"Zweite", "barcode":"B", "source":alternate}]
        ready = self.prepare(rows=rows)
        a, b = ready["iterations"]
        self.assertEqual(len(a["steps"]), 18)
        self.assertEqual(a["parameters"]["mix_s"], 30)
        self.assertEqual(b["parameters"]["mix_rpm"], 650)
        self.assertEqual(a["steps"][6]["plates"], {"P1":"VSPIN_BUCKET_1","CW":"VSPIN_BUCKET_2"})
        sid = ready["id"]
        self.engine.start(sid)
        active = self.advance(sid, lambda d: d["iterations"][0]["state"] == "completed")
        self.assertEqual(active["iterations"][1]["state"], "queued")
        self.engine = self.reopen()
        final = self.advance(sid, lambda d: d["state"] == "completed")
        for row in final["iterations"]:
            self.assertTrue(all(s["state"] == "completed" for s in row["steps"]))
            self.assertEqual(row["result"], {"plates":{"P1":"OUT_1","CW":"OUT_2"},"measured":True,"reader_open":False})
        self.assertEqual(self.engine.start(sid), final)

    def test_maximum_local_series_survives_worker_restarts(self):
        variants = [{"label": f"Variante {i:02}", "barcode": f"PLATE-{i:02}", "mix_s": 30+i}
                    for i in range(1, 25)]
        ready = self.prepare(rows=variants)
        sid = ready["id"]
        expected = [(s["kind"], s["description"], s["plate"], s["source"], s["target"])
                    for row in ready["iterations"] for s in row["steps"]]
        self.assertEqual(len(expected), 432)
        self.assertEqual(sum(kind == "move" for kind, *_ in expected), 240)
        applied = []
        real_apply = Workcell.apply

        def record_apply(cell, action):
            real_apply(cell, action)
            applied.append((action.kind, action.description, action.plate, action.source, action.target))

        self.engine.start(sid)
        reader = self.reopen()
        with patch.object(Workcell, "apply", record_apply):
            # Resume mid-iteration and across boundaries, using the production worker session.
            previous = 0
            for checkpoint in (7, 18, 83, 211, 429, 432):
                with self.engine.worker_session():
                    for _ in range(previous, checkpoint):
                        self.engine.tick("local")
                self.engine = self.reopen()
                state = reader.get(sid)
                self.assertEqual(state, self.engine.get(sid))
                completed = [s for row in state["iterations"] for s in row["steps"] if s["state"] == "completed"]
                self.assertEqual(len(completed), checkpoint)
                self.assertEqual(applied, expected[:checkpoint])
                previous = checkpoint
            # An extra work cycle and a repeated start cannot replay completed steps.
            self.engine.start(sid)
            self.engine.tick("local")
        self.assertEqual(applied, expected)
        self.assertEqual(state, reader.get(sid))
        self.assertEqual(state["state"], "completed")
        self.assertIsNone(self.engine.active_id())
        for variant, row in zip(variants, state["iterations"], strict=True):
            self.assertEqual((row["barcode"], row["parameters"]["mix_s"]), (variant["barcode"], variant["mix_s"]))
            self.assertEqual(row["state"], "completed")
            self.assertEqual(row["result"], {"plates":{"P1":"OUT_1","CW":"OUT_2"},"measured":True,"reader_open":False})

    def test_idle_worker_remains_read_only_and_sees_new_work_from_another_engine(self):
        peer = self.reopen()
        sid = self.prepare()["id"]
        with self.engine.worker_session(), self.engine.connection() as worker:
            statements = []
            worker.set_trace_callback(statements.append)
            # The worker must be able to check both queues while another connection holds the writer lock.
            with peer.transaction():
                self.engine.tick()
            self.assertFalse(any(sql.startswith("BEGIN") for sql in statements))
            peer.start(sid)
            self.engine.tick("local")
            self.assertEqual(peer.get(sid)["iterations"][0]["steps"][0]["state"], "completed")
            self.assertIn("BEGIN IMMEDIATE", statements)
            self.assertFalse(worker.in_transaction)

    def test_source_guards(self):
        for source in ("abstellen", EXAMPLE + " Bonus-Schritt.", EXAMPLE.replace("mit CW ", "")):
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.prepare(source=source)
        for override in (0, 1000000, True, "30"):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.prepare(rows=[{"barcode":"A", "mix_s":override}])
        with self.assertRaises(ValueError):
            self.prepare("sim-7", rows=[{"barcode":"A", "cycles":2}])

    def test_mismatch_fails_iteration_and_keeps_following_queued(self):
        doc = self.prepare()
        self.engine.start(doc["id"])
        self.engine.tick()
        with self.engine.transaction() as con:
            faulty = self.engine.load(con, doc["id"])
            faulty["iterations"][0]["_cell"]["plates"]["P1"] = "READER"
            self.engine.save(con, faulty)
        self.engine.tick()
        failed = self.engine.get(doc["id"])
        self.assertEqual(failed["state"], "failed")
        self.assertEqual(failed["iterations"][1]["state"], "queued")
        self.assertIn("PF400", failed["error"])

    def test_only_one_series_per_target_even_for_concurrent_starts(self):
        first, second = self.prepare(), self.prepare()
        peer = self.reopen()
        barrier = threading.Barrier(2)
        def race(engine, sid):
            barrier.wait()
            try:
                return engine.start(sid)["state"]
            except ValueError:
                return "blocked"
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(race, self.engine, first["id"]), pool.submit(race, peer, second["id"])]
            self.assertCountEqual([job.result() for job in jobs], ["running", "blocked"])

    def test_timeout_after_dispatch_does_not_repeat_submit_even_after_restart(self):
        rows = [{"barcode":"B1"}, {"barcode":"B2", "mix_s":50}]
        doc = self.prepare("sim-7", rows=rows)
        self.assertEqual(self.adapter.plans, [(EXAMPLE,"B1"), (doc["iterations"][1]["source"],"B2")])
        original_submit = self.adapter.submit
        def ambiguous(pid):
            original_submit(pid)
            raise TimeoutError("Startantwort verloren")
        self.adapter.submit = ambiguous
        sid = doc["id"]
        self.engine.start(sid)
        self.engine.tick()
        self.assertEqual(self.adapter.submissions, [])
        self.engine.confirm_loading(sid, 0, "B1")
        self.engine.tick()
        self.engine = self.reopen()
        self.engine.start(sid)
        first = self.advance(sid, lambda d: d["iterations"][0]["state"] == "completed")
        self.assertTrue(first["iterations"][1]["needs_loading"])
        self.engine.confirm_loading(sid, 0, "B1")  # repeated request cannot release iteration 2
        self.engine.tick()
        self.assertEqual(self.adapter.submissions, ["1"])
        with self.assertRaises(ValueError):
            self.engine.confirm_loading(sid, 1, "B1")
        self.engine.confirm_loading(sid, 1, "B2")
        final = self.advance(sid, lambda d: d["state"] == "completed")
        self.assertEqual(self.adapter.submissions, ["1", "2"])
        self.assertEqual(final["iterations"][-1]["remote_run_id"], "remote-2")
        self.assertTrue(all(s["state"] == "unreported" for r in final["iterations"] for s in r["steps"]))

    def test_two_workers_claim_one_confirmed_simulated_bridge_submission(self):
        peer = self.reopen()
        sid = self.prepare("sim-7", rows=[{"barcode": "A"}])["id"]
        self.engine.start(sid)
        self.engine.confirm_loading(sid, 0, "A")
        gate = threading.Barrier(2)

        def claim(engine):
            with engine.worker_session():
                gate.wait()
                engine.tick("sim-7")

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(claim, (self.engine, peer)))
        self.assertEqual(self.adapter.submissions, ["1"])
        self.advance(sid, lambda doc: doc["state"] == "completed")
        self.assertEqual(self.adapter.submissions, ["1"])

    def test_crash_between_persisted_submit_intent_and_dispatch(self):
        sid = self.prepare("sim-7")["id"]
        self.engine.start(sid)
        with self.assertRaises(ValueError):
            self.engine.confirm_loading(sid, 1, "B")
        self.engine.confirm_loading(sid, 0, "A")
        self.assertEqual(self.engine.claim("sim-7")[3], "submit")
        self.engine = self.reopen()
        self.now += 130
        self.adapter.replies = [{"state":"attention", "message":"Studio meldet Vorschau."}]
        self.engine.tick()
        self.assertEqual(self.engine.get(sid)["state"], "attention")
        self.assertEqual(self.adapter.submissions, [])
        other = self.prepare("sim-7")["id"]
        with self.assertRaises(ValueError):
            self.engine.start(other)
        self.adapter.replies = [{"state":"failed", "error":"Im Studio abgebrochen."}]
        self.engine.reconcile(sid)
        self.engine.tick()
        failed = self.engine.get(sid)
        self.assertEqual(failed["state"], "failed")
        self.assertIn("abgebrochen", failed["error"])
        self.assertEqual(self.adapter.submissions, [])

    def test_poll_recover_and_preserve_operator_wait_and_result(self):
        marker = {"index":8,"total":18,"device":"VSpin","kind":"spin","state":"started"}
        self.adapter.replies = [ConnectionError("offline"),
                                {"state":"waiting","message":"Barcode bestätigen.","form":{"field":"barcode"},"progress":marker},
                                {"state":"completed", "result":{"readings":96}}]
        doc = self.prepare("sim-7", rows=[{"barcode":"A"}])
        self.engine.start(doc["id"])
        self.engine.confirm_loading(doc["id"], 0, "A")
        waiting = self.advance(doc["id"], lambda d: bool(d["iterations"][0].get("form")))
        self.assertEqual(waiting["state"], "running")
        row = waiting["iterations"][0]
        self.assertIn("Barcode", row["message"])
        self.assertEqual([s["state"] for s in row["steps"]], ["completed"] * 7 + ["running"] + ["unreported"] * 10)
        done = self.advance(doc["id"], lambda d: d["state"] == "completed")
        self.assertEqual(self.adapter.submissions, ["1"])
        self.assertEqual(done["iterations"][0]["result"]["readings"], 96)
        self.assertNotIn("form", done["iterations"][0])

    def test_all_plans_validate_before_series_exists_or_dispatches(self):
        original = self.adapter.prepare
        def prepare(source, row):
            if row["barcode"] == "B":
                raise ValueError("Fehlender Transport.")
            return original(source, row)
        self.adapter.prepare = prepare
        with self.assertRaisesRegex(ValueError, "Zweite"):
            self.prepare("sim-7")
        with self.engine.transaction() as con:
            self.assertEqual(con.execute("SELECT count(*) FROM experiment_series").fetchone()[0], 0)
        self.assertEqual(self.adapter.submissions, [])

    def test_preflight_leaves_series_ready_and_recoverable(self):
        self.adapter.config = lambda: {"sim7_available":False, "sim7_detail":"Event-Verbindung fehlt."}
        doc = self.prepare("sim-7")
        with self.assertRaisesRegex(ValueError, "Event-Verbindung"):
            self.engine.start(doc["id"])
        self.assertEqual(self.engine.get(doc["id"])["state"], "ready")
        self.assertIsNone(self.engine.active_id())
        self.adapter.config = lambda: {"sim7_available":True}
        local = self.prepare()
        self.engine.start(local["id"])
        self.assertEqual(self.engine.active_id(), local["id"])
        self.engine.start(doc["id"])
        self.assertEqual(self.engine.active_id(), doc["id"])
        self.assertEqual(self.adapter.submissions, [])

    def test_external_plan_must_match_local_preview(self):
        original = self.adapter.prepare
        def incompatible(source, row):
            plan = original(source, row)
            plan["frames"][4]["target"] = "OUT_2"
            return plan
        self.adapter.prepare = incompatible
        with self.assertRaisesRegex(ValueError, "weicht"):
            self.prepare("sim-7")
        self.assertEqual(self.adapter.submissions, [])


if __name__ == "__main__":
    unittest.main()
