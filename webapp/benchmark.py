"""Reproducible, offline Level 4 series benchmark. No device adapter is created."""
import argparse
import hashlib
import json
import math
import platform
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "shared" / "src"
sys.path.insert(0, str(SHARED))
from cell_protocol import EXAMPLE
from studio_series.engine import Engine

VARIANTS = ((60, "Referenz"), (90, "Vergleich"))
KINDS = "init move mix move move move move spin move extend move retract read move move extend move retract".split()
END = {"plates": {"P1": "OUT_1", "CW": "OUT_2"}, "measured": True, "reader_open": False}
SCOPE = ("Summe der 18 lokalen Engine-Schritte einschließlich SQLite. "
         "Vorbereitung, Start, Kontrollabfragen, Browser, Wartezeiten des Schedulers "
         "und Ausführung auf der Event-Workcell sind ausgenommen.")


def result_error(row, expected):
    if row["barcode"] != expected["barcode"] or row["parameters"] != {
        "mix_s": expected["mix_s"], "spin_s": 60, "mix_rpm": 500, "spin_rpm": 1500
    }:
        return "Barcode oder freigegebene Parameter unterscheiden sich."
    if row["state"] != "completed" or row.get("result") != END:
        return row.get("error") or "Endzustand der Workcell unvollständig."
    steps = row["steps"]
    if [s["kind"] for s in steps] != KINDS or any(s["state"] != "completed" for s in steps):
        return "Die 18 erwarteten Aktionen wurden nicht in Reihenfolge abgeschlossen."
    positions = {"P1": "IN_1", "CW": "IN_2"}
    for action in steps:
        if action["kind"] == "move":
            plate = action["plate"]
            if positions.get(plate) != action["source"] or action["target"] in positions.values():
                return "Eine Übergabe ist mit der vorherigen Plattenposition unvereinbar."
            positions[plate] = action["target"]
        if action["plates"] != positions:
            return "Der aufgezeichnete Plattenzustand weicht von den Übergaben ab."
        if action["kind"] == "spin" and set(positions.values()) != {"VSPIN_BUCKET_1", "VSPIN_BUCKET_2"}:
            return "Probe und Gegengewicht liegen nicht in gegenüberliegenden Aufnahmen."
        if action["kind"] == "read" and (positions["P1"] != "READER" or action["reader_open"]):
            return "Die Messung fand nicht im geschlossenen Reader mit eingelegter Probe statt."
    if positions != END["plates"]:
        return "Die dokumentierten Übergaben enden nicht auf den Ausgängen."
    return None


def measure_iteration(engine, series_id, index, expected, sample):
    elapsed_ns = 0
    sample["started"] = True
    for step_index in range(len(KINDS)):
        before = perf_counter_ns()
        try:
            engine.tick("local")
        finally:
            elapsed_ns += perf_counter_ns() - before
            sample["elapsed_ms"] = elapsed_ns / 1e6
        doc = engine.get(series_id)
        row = doc["iterations"][index]
        completed = sum(s["state"] == "completed" for s in row["steps"])
        sample["steps_completed"] = completed
        if row["state"] not in ("running", "completed") or completed != step_index + 1:
            raise ValueError(row.get("error") or "Die Serie hat den erwarteten Schritt nicht bestätigt.")
    issue = result_error(row, expected)
    if issue:
        raise ValueError(issue)
    if index + 1 == len(doc["iterations"]) and doc["state"] != "completed":
        raise ValueError("Die Serie ist nicht abgeschlossen.")
    sample["passed"] = True


RUN_ERRORS = (ValueError, RuntimeError, LookupError, sqlite3.Error, OSError)


def measure_pair(db_path, replicate):
    order = VARIANTS if replicate % 2 else tuple(reversed(VARIANTS))
    inputs = [{"label": label, "mix_s": seconds, "barcode": f"L4-{replicate:03d}-{seconds}"}
              for seconds, label in order]
    samples = [{"replicate": replicate, "position": i + 1, "barcode": row["barcode"],
                "mix_s": row["mix_s"], "series_id": None, "elapsed_ms": None,
                "steps_completed": 0, "started": False, "passed": False, "error": None}
               for i, row in enumerate(inputs)]
    index = 0
    stage = "Vorbereitung"
    try:
        engine = Engine(db_path)
        doc = engine.prepare({"mode": "local", "source": EXAMPLE, "iterations": inputs})
        series_id = doc.get("id")
        if not isinstance(series_id, str) or not re.fullmatch(r"[a-f0-9]{32}", series_id) or doc["mode"] != "local":
            raise ValueError("Die Serie trägt keine gültige lokale Kennung.")
        for sample in samples:
            sample["series_id"] = series_id
        stage = "Serienstart"
        engine.start(series_id)
        stage = "Ausführung"
        with engine.worker_session():
            for index, expected in enumerate(inputs):
                measure_iteration(engine, series_id, index, expected, samples[index])
    except RUN_ERRORS as error:
        failed = samples[index]
        failed["error"] = f"{stage}: {error}"
        if failed["started"]:
            # An exception may happen after a committed tick. Read once; never replay the tick.
            try:
                row = engine.get(failed["series_id"])["iterations"][index]
                failed["steps_completed"] = sum(s["state"] == "completed" for s in row["steps"])
            except RUN_ERRORS:
                pass  # Keep the last successfully read count.
        for blocked in samples[index+1:]:
            blocked["error"] = "Die vorherige Iteration hat die Prüfung nicht bestanden."
    return samples


def summarize(seconds, name, samples):
    rows = [r for r in samples if r["mix_s"] == seconds]
    times = sorted(r["elapsed_ms"] for r in rows if r["passed"])
    return {"name": name, "mix_s": seconds, "spin_s": 60, "programmed_s": seconds + 60,
            "attempts": len(rows), "started": sum(r["started"] for r in rows),
            "passed": len(times), "failed": len(rows) - len(times),
            "p50_ms": round(median(times), 3) if times else None,
            "p95_ms": round(times[math.ceil(0.95 * len(times)) - 1], 3) if times else None,
            "samples": rows}


def run_benchmark(repetitions=12):
    if type(repetitions) is not int or not 1 <= repetitions <= 200:
        raise ValueError("Wiederholungszahl muss zwischen 1 und 200 liegen.")
    samples = []
    with tempfile.TemporaryDirectory(prefix="workcell-benchmark-") as tmp:
        for index in range(1, repetitions + 1):
            # Each independent pair starts with an empty database. Alternate AB and BA.
            samples.extend(measure_pair(Path(tmp) / f"series-{index}.sqlite3", index))
    variants = [summarize(seconds, name, samples) for seconds, name in VARIANTS]
    paths = [HERE / "benchmark.py", HERE / "cell_protocol.py", HERE / "studio_series/engine.py",
             SHARED / "shared/utils/lights_out.py"]
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.read_bytes())
    return {"kind":"local-backend", "protocol":"L4", "recorded_at":datetime.now(timezone.utc).isoformat(),
            "repetitions":repetitions, "steps_per_iteration":len(KINDS), "timing_scope":SCOPE,
            "method":"Gepaarte Serien, abwechselnd AB und BA. Median und P95 (Nearest Rank) der bestandenen Iterationen. Bei 12 bestandenen Läufen ist P95 das Maximum.",
            "environment":{"python":platform.python_version(), "system":platform.system(),
                           "sqlite":sqlite3.sqlite_version, "source_sha256":digest.hexdigest()},
            "variants":variants, "total_attempts":len(samples),
            "total_passed":sum(v["passed"] for v in variants)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=12)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = run_benchmark(args.repetitions)
    except (ValueError, sqlite3.Error) as exc:
        parser.exit(2, f"Benchmark fehlgeschlagen: {exc}\n")
    output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    sys.exit(0 if report["total_passed"] == report["total_attempts"] else 1)
