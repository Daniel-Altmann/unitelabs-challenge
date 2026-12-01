"""Compare the first verified Level 4 invocation in fresh processes from three checkouts."""
import argparse
import asyncio
import contextlib
import hashlib
import importlib
import itertools
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from compare import discover, fingerprint, git_info
from fixture import Fixture

WORKFLOW = "Level 4"
ROLES = ("reference", "previous", "candidate")
METRICS = ("workflow_import_ns", "first_call_ns", "import_plus_first_call_ns")


def offline(event, args):
    # Windows asyncio creates a loopback socket pair for its event loop.
    if event in {"socket.connect", "socket.bind"} and args[1][0] not in {"127.0.0.1", "::1"}:
        raise RuntimeError(f"Offline fixture rejected {event}")


async def first_call(function):
    start = time.perf_counter_ns()
    await function()
    return time.perf_counter_ns() - start


def measure(root, environment):
    sys.addaudithook(offline)
    entry = discover(root)[WORKFLOW]
    sys.path[:0] = [str(root / "shared/src"), str(entry["src"])]
    fixture = Fixture()
    fixture.install()
    with tempfile.TemporaryDirectory(prefix="workcell-cold-") as tmp, asyncio.Runner() as runner:
        scratch = Path(tmp)
        # All three source trees follow the same bytecode policy, including reused checkouts.
        sys.pycache_prefix = str(scratch / "pycache")
        if not environment:
            (scratch / "_event.py").write_text("DEVICE_SET = 'sim-7'\n", encoding="utf-8")
            importlib.import_module("shared").__path__.insert(0, str(scratch))
            os.environ.pop("DEVICE_SET", None)
        runner.get_loop()
        start = time.perf_counter_ns()
        function = getattr(importlib.import_module(entry["module"]), entry["entry"])
        imported = time.perf_counter_ns() - start
        elapsed = runner.run(first_call(function))
        fixture.check(WORKFLOW)
        if importlib.import_module("shared.devices").current_device_set() != "sim-7":
            raise ValueError("Unexpected device set")
        if not environment and Path(sys.modules["shared._event"].__file__) != scratch / "_event.py":
            raise ValueError("Deploy-style metadata did not come from the supplied bundle")
        calls = [event[0] for event in fixture.events]
        return {
            "workflow_import_ns": imported, "first_call_ns": elapsed,
            "import_plus_first_call_ns": imported + elapsed,
            "list_devices": calls.count("sdk.list_devices"),
            "list_teach_points": calls.count("sdk.list_teach_points"),
            "arm_waypoints": calls.count("arm.joint_movement_controller.move_to_with_rail"),
            "progress_messages": sum(line.startswith("STUDIO_STEP ") for line in fixture.logs),
        }


def child(root, environment):
    command = [sys.executable, "-I", "-B", str(HERE / "cold.py"), "--worker", str(root)]
    if environment:
        command.append("--environment")
    try:
        result = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, timeout=60, check=False)
        row = json.loads(result.stdout)
        if result.returncode and "error" not in row:
            raise ValueError(f"Worker exited with code {result.returncode}")
        return row
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)}


def source(root):
    entry = discover(root)[WORKFLOW]
    return {**git_info(root), "entry": entry["path"].relative_to(root).as_posix() + ":" + entry["entry"],
            "source_tree_sha256": fingerprint(root, entry)}


def summarize(blocks):
    result = {}
    for role in ROLES:
        metrics = {}
        for metric in METRICS:
            values = sorted(block["samples"][role][metric] / 1e6 for block in blocks)
            metrics[metric.removesuffix("_ns")] = {
                "median_ms": statistics.median(values), "p95_ms": values[math.ceil(0.95 * len(values)) - 1],
            }
        result[role] = metrics
    return result


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        try:
            with contextlib.redirect_stdout(sys.stderr):
                row = measure(Path(sys.argv[2]).resolve(), "--environment" in sys.argv[3:])
        except Exception as exc:
            row = {"error": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(row))
        return int("error" in row)

    parser = argparse.ArgumentParser(description=__doc__)
    for role in ROLES:
        parser.add_argument("--" + role, required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--blocks", default=18, type=int, help="Positive multiple of six")
    parser.add_argument("--environment", action="store_true", help="Use the local DEVICE_SET fixture instead of bundle metadata")
    args = parser.parse_args()
    if args.blocks < 6 or args.blocks % 6:
        parser.error("--blocks must be a positive multiple of six")
    roots = {role: getattr(args, role).resolve() for role in ROLES}
    sources = {role: source(root) for role, root in roots.items()}
    orders = list(itertools.permutations(ROLES))
    blocks = []
    for number in range(args.blocks):
        order = orders[number % len(orders)]
        blocks.append({"block": number + 1, "order": order,
                       "samples": {role: child(roots[role], args.environment) for role in order}})
    changed = [role for role in ROLES if sources[role] != source(roots[role])]
    passed = sum("error" not in sample for block in blocks for sample in block["samples"].values())
    valid = passed == args.blocks * len(ROLES) and not changed
    report = {
        "workflow": WORKFLOW, "device_set_source": "environment" if args.environment else "bundle",
        "python": sys.version, "platform": platform.platform(), "recorded_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "method": "Each verified first workflow invocation runs in its own isolated Python process. "
                  "Every six blocks include all six checkout orders. Import and coroutine times use perf_counter_ns. "
                  "Their sum excludes interpreter startup, fixture and event-loop setup, and validation. "
                  "The deployed shared namespace is set up before timing. Source imports ignore existing bytecode. "
                  "The OS filesystem cache is not cleared. External SDK, operator and devices use the common offline fixture.",
        "statistics": "Median and nearest-rank P95 per checkout. With 18 observations, P95 is the sample maximum.",
        "harness_sha256": hashlib.sha256((HERE / "cold.py").read_bytes()).hexdigest(),
        "common_harness_sha256": fingerprint(HERE), "sources": sources, "blocks": blocks,
        "verified_calls": passed, "expected_calls": args.blocks * len(ROLES), "changed_sources": changed,
        "status": "passed" if valid else "failed",
    }
    if valid:
        report["summary"] = summarize(blocks)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{passed}/{report['expected_calls']} verified cold calls; report {args.output}")
    return int(not valid)


if __name__ == "__main__":
    raise SystemExit(main())
