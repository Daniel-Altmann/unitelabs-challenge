"""Paired offline comparison of the same deployed workflow entry points from two source trees."""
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
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fixture import Fixture, HELLO_NAME, WELLS, level1_record, validate_level1_replay

BATCHES = {"Hello World": 2000, "Level 1": 10, "Level 4": 3}

def discover(root):
    workflows = {}
    for manifest in sorted(root.glob("*/pyproject.toml")):
        data = tomllib.loads(manifest.read_text(encoding="utf-8-sig"))
        item = data.get("tool", {}).get("unitelabs", {}).get("workflow", {})
        if not item:
            continue
        name = item["display_name"]
        if name in workflows:
            raise ValueError(f"duplicate workflow name: {name}")
        src = manifest.parent / "src"
        filename, entry = item["entrypoint"].split(":", 1)
        matches = list(src.glob("*/" + filename))
        if len(matches) != 1:
            raise ValueError(f"ambiguous or missing entrypoint {name} {matches}")
        path, = matches
        package = path.relative_to(src).with_suffix("")
        workflows[name] = dict(src=src, path=path, module=".".join(package.parts), entry=entry,
                               name=manifest.parent.name, manifest=manifest)
    return workflows

def fingerprint(root, entry=None):
    if entry is None:
        files = [HERE/"compare.py", HERE/"fixture.py"]
        root = HERE
    else:
        files = sorted({entry["manifest"], *entry["src"].rglob("*.py"), *(root/"shared"/"src").rglob("*.py")})
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()

def git_info(root):
    try:
        def git(*args):
            return subprocess.check_output(["git", "-C", str(root), *args], text=True, stderr=subprocess.DEVNULL).strip()
        if Path(git("rev-parse","--show-toplevel")).resolve() == root:
            return dict(commit=git("rev-parse","HEAD"), branch=git("branch","--show-current"),
                        dirty=bool(git("status","--short")))
    except (OSError, subprocess.SubprocessError):
        pass
    return dict(commit=None, branch=None, dirty=None)

def worker(root, name, replay_from_stdin=False, bundled=False):
    def offline(event, args):
        if event in {"socket.connect", "socket.bind"} and args[1][0] not in {"127.0.0.1", "::1"}:
            raise RuntimeError(f"offline fixture rejects {event}")
    root = root.resolve()
    outgoing = sys.stdout
    def send(row):
        print(json.dumps(row), file=outgoing, flush=True)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            sys.addaudithook(offline)
            entry = discover(root)[name]
            sys.path[:0] = [str(root/"shared"/"src"), str(entry["src"])]
            # The normal package initializer can read the installed distribution version.
            # Supply the two exact manifests as local metadata in lieu of installing either checkout.
            metadata_dir = tempfile.TemporaryDirectory()
            for manifest in (entry["manifest"],root/"shared"/"pyproject.toml"):
                if not manifest.is_file():
                    continue
                project = tomllib.loads(manifest.read_text(encoding="utf-8-sig"))["project"]
                normalized = project["name"].replace("-", "_")
                folder = Path(metadata_dir.name) / f"{normalized}-{project['version']}.dist-info"
                folder.mkdir()
                (folder/"METADATA").write_text(f"Metadata-Version: 2.1\nName: {project['name']}\nVersion: {project['version']}\n", encoding="utf-8")
            sys.path.insert(0,metadata_dir.name)
            fixture = Fixture()
            measured_plate = (validate_level1_replay(json.loads(sys.stdin.readline()))
                              if replay_from_stdin else fixture.level1_result)
            fixture.install()
            if bundled:
                # The event deployer puts this module in shared/ and omits the local .env.
                package = importlib.import_module("shared")
                overlay = Path(metadata_dir.name) / "bundle-shared"
                overlay.mkdir()
                (overlay / "_event.py").write_text("DEVICE_SET = 'sim-7'\n", encoding="utf-8")
                package.__path__.insert(0, str(overlay))
                os.environ.pop("DEVICE_SET", None)
                if importlib.import_module("shared.devices").current_device_set() != "sim-7":
                    raise ValueError("Bundle fixture failed to resolve sim-7")
            function = getattr(importlib.import_module(entry["module"]), entry["entry"])
            kwargs = {"recipient_name": HELLO_NAME} if name == "Hello World" else {}
            async def batch(count):
                elapsed = 0
                for _ in range(count):
                    fixture.reset()
                    start = time.perf_counter_ns()
                    await function(**kwargs)
                    elapsed += time.perf_counter_ns() - start
                    fixture.check(name)
                return elapsed / count / 1000
            loop = asyncio.new_event_loop()
            try:
                details = {}
                if name == "Level 1":
                    fixture.configure_level1(level1_record("QC-LIMIT", dict.fromkeys(WELLS, 0.005)))
                    loop.run_until_complete(batch(1))
                    fixture.configure_level1(measured_plate)
                    details["level1"] = {"complete_result_matches": True, "all_at_threshold_passes": True,
                                         "barcode": measured_plate["plate"], "wells": len(measured_plate["readings"]),
                                         "above_threshold": len(measured_plate["above_threshold"]),
                                         "mean": measured_plate["mean"], "passed": measured_plate["passed"]}
                # Perform correctness check and warm process-local data before publishing any timings.
                loop.run_until_complete(batch(min(BATCHES[name], 10)))
                warm_counts = {}
                for key in ("sdk.list_devices", "sdk.list_teach_points", "arm.joint_movement_controller.move_to_with_rail"):
                    warm_counts[key] = sum(e[0] == key for e in fixture.events)
                warm_counts["progress_messages"] = sum(line.startswith("STUDIO_STEP ") for line in fixture.logs)
                send({"ready":True, "warm_call_counts":warm_counts, **details})
                for line in sys.stdin:
                    count = int(line)
                    if count == 0:
                        break
                    send({"us_per_call": loop.run_until_complete(batch(count))})
            finally:
                loop.close()
    except Exception as exc:
        send({"error": f"{type(exc).__name__}: {exc}"})
        return 1
    return 0

def response(proc):
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError(f"worker exited unexpectedly: {proc.poll()}")
    return json.loads(line)

def compare_workflow(name, roots, entries, repetitions, level1_replay=None, bundled=False):
    metadata = {k: {"entry": v["path"].relative_to(roots[k]).as_posix()+":"+v["entry"],
                    "workflow_sha256":hashlib.sha256(v["path"].read_bytes()).hexdigest(),
                    "workflow_text_sha256":hashlib.sha256(v["path"].read_text(encoding="utf-8-sig").encode()).hexdigest(),
                    "source_tree_sha256":fingerprint(roots[k],v)} for k,v in entries.items()}
    orders = list(itertools.permutations(roots))
    row = dict(name=name, sources=metadata, repetitions=repetitions, batch=BATCHES.get(name), order=orders, samples=[])
    if set(entries) != set(roots):
        return {**row, "status":"absent", "missing_from":sorted(set(roots) - set(entries))}
    if name not in BATCHES:
        return {**row, "status":"no correctness oracle"}
    row["workflow_text_identical"] = metadata["reference"]["workflow_text_sha256"] == metadata["candidate"]["workflow_text_sha256"]
    workers = {}
    try:
        check = {}
        for role, root in roots.items():
            worker_args = [sys.executable, "-I", "-B", str(HERE/"compare.py"), "--worker", str(root), name]
            if bundled:
                worker_args.append("--bundle-metadata")
            replay = level1_replay if name == "Level 1" else None
            if replay is not None:
                worker_args.append("--replay-stdin")
            proc = subprocess.Popen(worker_args,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, cwd=root)
            workers[role] = proc
            if replay is not None:
                proc.stdin.write(json.dumps(replay) + "\n")
                proc.stdin.flush()
            check[role] = response(proc)
        row["correctness"] = check
        if not all(r.get("ready") for r in check.values()):
            return {**row, "status":"validation failed"}
        for n in range(repetitions):
            pair = {}
            for role in orders[n % len(orders)]:
                proc = workers[role]
                proc.stdin.write(str(BATCHES[name])+"\n")
                proc.stdin.flush()
                result = response(proc)
                if "error" in result:
                    return {**row, "status":"sample failed", "failure":{"version":role, "pair":n+1, **result}}
                pair[role] = result["us_per_call"]
            row["samples"].append(pair)
        stats = {}
        for role in roots:
            values = sorted(p[role] for p in row["samples"])
            stats[role] = dict(median_us=statistics.median(values),p95_us=values[math.ceil(0.95*len(values))-1],
                               verified_calls=BATCHES[name]*repetitions)
        comparisons = {}
        for baseline in roots:
            if baseline == "candidate":
                continue
            differences = [sample["candidate"] - sample[baseline] for sample in row["samples"]]
            comparisons[baseline] = {
                "candidate_faster_blocks": sum(delta < 0 for delta in differences),
                "median_paired_difference_us": statistics.median(differences),
                "median_paired_reduction_percent": statistics.median(
                    100 * (sample[baseline] - sample["candidate"]) / sample[baseline]
                    for sample in row["samples"]),
            }
        return {**row, "status":"passed", "summary":stats, "candidate_vs":comparisons}
    finally:
        for proc in workers.values():
            if proc.poll() is None:
                try:
                    proc.stdin.write("0\n")
                    proc.stdin.flush()
                except (BrokenPipeError, OSError):
                    pass
            proc.wait(timeout=10)
            proc.stdin.close()
            proc.stdout.close()

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        return worker(Path(sys.argv[2]), sys.argv[3], "--replay-stdin" in sys.argv[4:],
                      "--bundle-metadata" in sys.argv[4:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--previous", type=Path, help="Also compare the previous candidate in each timed block")
    parser.add_argument("--bundle-metadata", action="store_true",
                        help="Resolve the workcell from deployment-style shared/_event.py instead of the local environment")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pairs", type=int, help="Number of measurement blocks (32 for two checkouts, 72 for three)")
    parser.add_argument("--level1-replay", type=Path, metavar="RESULT.json",
                        help="Measure the official wash check using this archived Level 1 result's barcode and 96 absorbances")
    parser.add_argument("--reference-revision", help="Externally verified SHA when using a GitHub export")
    parser.add_argument("--candidate-revision", help="Externally verified SHA when using a GitHub export")
    args = parser.parse_args()
    if args.pairs is None:
        args.pairs = 72 if args.previous else 32
    if args.pairs < 2:
        parser.error("Use two or more pairs for both run orders")
    if args.previous and args.pairs % 6:
        parser.error("Use a multiple of six blocks to balance every order across the three checkouts")
    replay = None
    replay_source = None
    if args.level1_replay:
        try:
            data = args.level1_replay.read_bytes()
            replay = validate_level1_replay(json.loads(data))
        except (ValueError, OSError, OverflowError) as error:
            parser.error(f"Invalid Level 1 replay: {error}")
        replay_source = {"file": args.level1_replay.name, "sha256": hashlib.sha256(data).hexdigest()}
    roots = {"reference":args.reference.resolve(),"candidate":args.candidate.resolve()}
    if args.previous:
        roots["previous"] = args.previous.resolve()
    all_entries = {k:discover(v) for k,v in roots.items()}
    revisions = dict(reference=args.reference_revision, candidate=args.candidate_revision)
    info = {}
    for k,root in roots.items():
        info[k] = git_info(root)
        supplied = revisions.get(k)
        if supplied and info[k]["commit"] and info[k]["commit"] != supplied:
            parser.error(f"{k} supplied SHA differs from checkout")
        info[k]["externally_supplied_revision"] = supplied
    names = sorted(set.union(*(set(v) for v in all_entries.values())))
    report = {"python":sys.version, "platform":platform.platform(), "harness_sha256":fingerprint(HERE),
              "sources":info,"method":"Sequential blocks cycle through every permutation of the checkouts on one interpreter installation. One isolated warmed worker per version/workflow. Batch mean time per awaited workflow call, median and nearest-rank P95 across blocks. Fixture reset, validation, process setup and operator/device wait excluded. Every measured call checked. SDK and physical I/O replaced with the same in-process fixture. No HTTP, SQLite or live timing.",
              "device_set_source":"bundle" if args.bundle_metadata else "environment",
              "level1_replay":replay_source, "workflows":[]}
    for name in names:
        entries = {k:v[name] for k,v in all_entries.items() if name in v}
        report["workflows"].append(compare_workflow(name,roots,entries,args.pairs,replay,args.bundle_metadata))
    args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n", encoding="utf-8")
    print([(w["name"],w["status"]) for w in report["workflows"]])
    if not any(w["status"] == "passed" for w in report["workflows"]):
        return 2
    return int(any(w["status"] in {"validation failed","sample failed"} for w in report["workflows"]))

if __name__ == "__main__":
    raise SystemExit(main())

