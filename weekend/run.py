"""One recorded start per reviewed workflow. Follow or resume using the recorded ID."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import shutil
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from compiler import ROOT, validate
from preflight import verify_sources

sys.path.insert(0, str(ROOT / "scripts"))
from usage_log import UsageLog


def command(*args, capture=False, statuses=(0,)):
    result = subprocess.run(["uv", "run", *map(str, args)], cwd=ROOT, capture_output=capture, text=True)
    if result.returncode not in statuses:
        raise SystemExit(f"{args[0]} exited {result.returncode}. Inspect the run before retrying.")
    return result


def digest(workflow):
    hashed = hashlib.sha256()
    for folder in (workflow, ROOT / "shared/src/shared"):
        for path in sorted(folder.rglob("*")):
            if path.is_file() and not {".venv", "__pycache__"}.intersection(path.parts) and path.name != "context.json":
                hashed.update(str(path.relative_to(ROOT)).encode() + b"\0" + path.read_bytes())
    return hashed.hexdigest()


def run(level, action, data):
    slug = f"w{level + 1:02}-photometry"
    workflow = ROOT / slug
    audit = ROOT / f".weekend-runs/level-{level}"
    audit.mkdir(parents=True, exist_ok=True)
    meta = audit / "platform.json"
    if action == "start":
        verify_sources(workflow)
        validate(json.loads((workflow / "plan.json").read_text()))
        if dt.datetime.now(ZoneInfo("Europe/Berlin")) >= dt.datetime(2026, 12, 1, 16, 0 if level == 8 else 15, tzinfo=ZoneInfo("Europe/Berlin")):
            raise SystemExit("Event deployment window closed")
        command("--project", "w01-hello-world", "python", "weekend/verify.py", slug)
        command("scripts/check.py")
        command("--env-file", ".env", "--project", "w01-hello-world", "python", "weekend/inventory.py", slug)
        # Exclusive reservation survives a lost HTTP response or crashed client.
        with meta.open("x") as out:
            json.dump({"workflow": slug, "digest": digest(workflow), "started": time.time(), "attempts": 1}, out)
        command("scripts/deploy.py", slug)
        output = command("scripts/run.py", "start", slug, capture=True).stdout
        match = re.search(r"^run ([\w-]+) started", output, re.M)
        if not match:
            raise SystemExit("Start outcome unknown. Reconcile platform history before another start.")
        record = json.loads(meta.read_text())
        record["run_id"] = match[1]
        temp = meta.with_suffix(".tmp")
        temp.write_text(json.dumps(record))
        temp.replace(meta)
    record = json.loads(meta.read_text())
    run_id = record["run_id"]
    print(f"Following team run {run_id}", flush=True)
    if action == "resume":
        if data is None or not isinstance(json.loads(data), dict):
            raise ValueError("Supply the actual operator answer as a JSON object")
        # The event resume CLI supplies True for omitted booleans. Require
        # explicit answers for each displayed field before handing data to it.
        description = command("scripts/run.py", "follow", run_id, capture=True, statuses=(3,)).stdout
        fields = re.search(r"Input fields: (.+)\.", description)
        if not fields:
            raise ValueError("Unable to verify pending input fields")
        required = set(re.findall(r"(?:^|, )([A-Za-z_]\w*)\s*[:(]", fields[1]))
        supplied = json.loads(data)
        if not required or not required.issubset(supplied):
            raise ValueError(f"Provide explicit answers for {fields[1]}")
        command("scripts/run.py", "resume", run_id, "--data", data)
    status = command("scripts/run.py", "follow", run_id, statuses=(0, 3)).returncode
    if status == 3:
        return status
    logs = command("scripts/run.py", "logs", run_id, capture=True).stdout
    for key in ("CLIENT_SECRET", "OPENAI_API_KEY"):
        if os.environ.get(key):
            logs = logs.replace(os.environ[key], "[redacted]")
    results = [json.loads(line.split("Z  RESULT ", 1)[1]) for line in logs.splitlines() if "Z  RESULT " in line]
    if len(results) != 1 or results[0].get("protocol") != f"L{level}":
        raise ValueError("Completed run lacks one matching RESULT")
    (audit / "result.json").write_text(json.dumps(results[0], indent=2))
    (audit / "platform.log").write_text(logs)
    usage = audit / "usage.json"
    if usage.exists():
        UsageLog(usage, level, "", "").finish(run_id)
        published = ROOT / f"timed-runs/level-{level}"
        published.mkdir(parents=True, exist_ok=True)
        for file in ("usage.json", "transcript.jsonl", "platform.json", "plan.json", "result.json", "platform.log"):
            source = audit / file
            if source.exists():
                shutil.copyfile(source, published / file)
    return 0


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("level", type=int, choices=range(1, 9))
    cli.add_argument("action", choices=["start", "follow", "resume"])
    cli.add_argument("--data")
    a = cli.parse_args()
    sys.exit(run(a.level, a.action, a.data))
