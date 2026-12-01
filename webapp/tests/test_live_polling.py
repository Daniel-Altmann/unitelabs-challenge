import json
import sys
import tempfile
import threading
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import live


class PollingTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(live, "DB", Path(directory) / "plans.db"))
        with closing(live.connection()) as conn, conn:
            conn.executemany("INSERT INTO plans VALUES (?, '{}', 'submitted', ?, 'sent')",
                             [("first", "run-1"), ("second", "run-2")])

    def test_four_parallel_polls_share_one_snapshot(self):
        # All three readers must join the pending poll before the backend responds.
        arrived = threading.Barrier(4, timeout=10)

        class JoinedPoll(Future):
            def result(self, timeout=None):
                if not self.done():
                    arrived.wait()
                return super().result(timeout)

        def snapshot(*args, **kwargs):
            arrived.wait()
            return json.dumps({"status": "PAUSED", "form": {"field": "barcode"}})

        with patch.object(live, "Future", JoinedPoll), patch.object(live, "invoke", side_effect=snapshot) as invoke:
            with ThreadPoolExecutor(max_workers=4) as pool:
                polls = [pool.submit(live.status, "first", refresh=True) for _ in range(4)]
                results = [poll.result(timeout=15) for poll in polls]
            invoke.assert_called_once_with("studio_run.py", "snapshot", "run-1", timeout=90)
        self.assertTrue(all(result == results[0] for result in results))
        results[0]["form"]["field"] = "changed"
        self.assertEqual(results[1]["form"]["field"], "barcode")

    def test_different_plans_can_poll_concurrently(self):
        both_runs = threading.Barrier(2, timeout=10)

        def snapshot(*args, **kwargs):
            both_runs.wait()
            return json.dumps({"status": "RUNNING"})

        with patch.object(live, "invoke", side_effect=snapshot) as invoke, ThreadPoolExecutor(max_workers=2) as pool:
            polls = [pool.submit(live.status, pid, refresh=True) for pid in ("first", "second")]
            self.assertEqual([poll.result(timeout=15)["remote_status"] for poll in polls], ["RUNNING"] * 2)
            self.assertCountEqual([call.args[-1] for call in invoke.call_args_list], ["run-1", "run-2"])

    def test_transient_error_and_late_receipt_are_retried(self):
        receipt = {"barcode": "P1"}
        replies = [OSError("offline"), json.dumps({"status": "COMPLETED"}),
                   json.dumps({"status": "COMPLETED", "result": receipt})]
        with patch.object(live, "invoke", side_effect=replies) as invoke:
            self.assertTrue(live.status("first", refresh=True)["refresh_error"])
            self.assertNotIn("result", live.status("first", refresh=True))
            self.assertEqual(live.status("first", refresh=True)["result"], receipt)
            self.assertEqual(live.status("first", refresh=True)["result"], receipt)
            self.assertEqual(invoke.call_count, 3)
