import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

WEBAPP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBAPP))
from benchmark import END, Engine, result_error, run_benchmark, summarize
from shared.utils.lights_out import preview


class BenchmarkTests(unittest.TestCase):
    def test_paired_runs_and_distinct_series_ids(self):
        report = run_benchmark(2)
        self.assertEqual(report["total_passed"], 4)
        control, variant = report["variants"]
        self.assertEqual([r["position"] for r in control["samples"]], [1, 2])
        self.assertEqual([r["position"] for r in variant["samples"]], [2, 1])
        ids = [r["series_id"] for r in control["samples"]]
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(ids, [r["series_id"] for r in variant["samples"]])
        self.assertTrue(all(r["steps_completed"] == 18 for v in report["variants"] for r in v["samples"]))
        self.assertEqual([v["programmed_s"] for v in report["variants"]], [120, 150])

    def test_missing_acknowledgement_is_failure_and_following_row_is_blocked(self):
        with patch("benchmark.Engine.tick", return_value=None):
            report = run_benchmark(1)
        self.assertEqual(report["total_attempts"], 2)
        self.assertEqual(report["total_passed"], 0)
        self.assertEqual([v["started"] for v in report["variants"]], [1, 0])
        self.assertTrue(all(v["p95_ms"] is None for v in report["variants"]))

    def test_exception_after_commit_preserves_evidence_and_next_pair_runs(self):
        tick = Engine.tick
        ticks = 0

        def interrupted_tick(engine, target):
            nonlocal ticks
            tick(engine, target)
            ticks += 1
            if ticks == 3:
                raise RuntimeError("unterbrochen")

        with patch.object(Engine, "tick", interrupted_tick):
            report = run_benchmark(2)
        reference, comparison = report["variants"]
        aborted, blocked = reference["samples"][0], comparison["samples"][0]
        self.assertIn("unterbrochen", aborted["error"])
        self.assertEqual(aborted["steps_completed"], 3)
        self.assertGreater(aborted["elapsed_ms"], 0)
        self.assertTrue(aborted["series_id"])
        self.assertEqual(aborted["series_id"], blocked["series_id"])
        self.assertFalse(blocked["started"])
        self.assertIsNone(blocked["elapsed_ms"])
        self.assertTrue(reference["samples"][1]["passed"] and comparison["samples"][1]["passed"])
        self.assertEqual(report["total_passed"], 2)

    def test_prepare_exception_marks_both_unstarted_and_retains_report(self):
        with patch.object(Engine, "prepare", side_effect=ValueError("Protokoll ungültig")):
            report = run_benchmark(1)
        reference, comparison = (v["samples"][0] for v in report["variants"])
        self.assertEqual(report["total_passed"], 0)
        self.assertIn("Vorbereitung", reference["error"])
        self.assertFalse(reference["started"] or comparison["started"])
        self.assertIsNone(reference["series_id"])
        self.assertIsNone(comparison["series_id"])

    def test_inconsistent_handoff_fails_even_with_correct_final_state(self):
        params = dict(mix_s=60, mix_rpm=500, spin_s=60, spin_rpm=1500)
        row = dict(state="completed", parameters=params, barcode="x", result=copy.deepcopy(END),
                   steps=[dict(s, state="completed") for s in preview(**params)])
        expected = {"barcode":"x","mix_s":60}
        self.assertIsNone(result_error(row, expected))
        row["steps"][1]["source"] = "READER"
        self.assertIsNotNone(result_error(row, expected))

    def test_tail_and_denominator(self):
        rows = [dict(mix_s=60, started=True, passed=True, elapsed_ms=i) for i in range(1,21)]
        rows.append(dict(mix_s=60, started=True, passed=False, elapsed_ms=900))
        stats = summarize(60, "A", rows)
        self.assertEqual((stats["attempts"], stats["passed"], stats["failed"]), (21,20,1))
        self.assertEqual((stats["p50_ms"], stats["p95_ms"]), (10.5,19))
