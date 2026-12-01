"""Adapter for the existing verified run-history routes and team start guard."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from functools import lru_cache

from fastapi import HTTPException
from unitelabs.sdk.client import SyncApiClient

from app.timeline.compiler import actual, timeline_actions

from .common import AUDIT, ESCALATION, ROOT, describe_result, read_json, trust, utc_iso, validate_answer, version

WAITING = {"PAUSED", "AWAITING_INPUT"}
FAILED = {"FAILED", "CANCELLED", "CRASHED"}
TERMINAL = FAILED | {"COMPLETED"}
PROMPT = "OPERATOR ACTION REQUIRED: "
RUN_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
LOCK = AUDIT / "ux-platform.lock"


@lru_cache
def cli():
    spec = importlib.util.spec_from_file_location("ux_existing_run_cli", ROOT / "scripts/run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RunHistory:
    """Supply the SDK transport to the repository's existing history helper interface."""

    def __init__(self, client):
        self.client = client

    def get(self, route, **params):
        return self.client.get(url=route, params=params or None)


def attached_run(metadata):
    run_id = metadata.get("run_id")
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        return None
    return run_id


def local_metadata():
    files = sorted(AUDIT.glob("level-*/platform.json"))
    return [read_json(path) for path in files]


def sdk_client():
    if not all(os.getenv(key) for key in ("BASE_URL", "AUTH_URL", "CLIENT_ID", "CLIENT_SECRET", "TEAM_NAME", "DEVICE_SET")):
        raise HTTPException(503, "Configure the team platform connection on the server.")
    if not re.fullmatch(r"sim-(?:[1-9]|10)", os.getenv("DEVICE_SET", "")):
        raise HTTPException(503, "Review the configured team device set before starting.")
    return SyncApiClient(timeout=(5, 12))


def own_run(api, run_id, workflow):
    run = api.get(f"/runs/{run_id}")
    # The existing team lock reserves only the exact team workflow. Reject inconsistent metadata.
    if run.get("id") != run_id or not re.fullmatch(r"w(?:0[2-9])-photometry", workflow):
        raise HTTPException(409, "The run does not belong to the configured team's reviewed workflow.")
    return run


def result_from(logs):
    for line in reversed(logs):
        message = line.get("message", "")
        if message.startswith("RESULT "):
            try:
                result = json.loads(message[7:])
            except ValueError:
                return None
            return result if isinstance(result, dict) else None
    return None


def current_form(api, run_id, logs):
    forms = api.get(f"/runs/{run_id}/status").get("input") or {}
    if not forms:
        return None
    node, spec = next(iter(forms.items()))
    prompt = next((line for line in reversed(logs) if line.get("message", "").startswith(PROMPT)), {}) if len(forms) == 1 else {}
    schema = spec.get("schema")
    if not isinstance(schema, dict) or schema.get("type") != "object":
        return None
    task = prompt.get("message", "").removeprefix(PROMPT) or schema.get("description") or "Complete the current workflow form."
    marker = json.dumps([node, prompt.get("id"), schema], sort_keys=True)
    station = next((device for term, device in (
        ("reader", "reader"), ("bioshake", "shaker"), ("rotor", "hettich"), ("vspin", "vspin"),
        ("incubator", "incubator"), ("nest", "plate_stand"),
    ) if term in task.lower()), "operator")
    return node, {
        "id": hashlib.sha256(marker.encode()).hexdigest()[:20], "schema": schema, "task": task,
        "station": station, "opened_at": prompt.get("loggedAt"), "timeout_seconds": 3600 if prompt else None,
        "why": schema.get("description") or "The workflow is waiting for this bench action.",
        "timeout_action": (
            "After 60 minutes the workflow fails without an answer." if prompt else
            "The workflow controls timeout and sends no automatic answer."
        ),
    }


class PlatformRun:
    def __init__(self, run_id, review):
        self.id = run_id
        self.review = review
        self.level = review["level"]
        self.folder = AUDIT / f"level-{self.level}"
        self.slug = f"w{self.level + 1:02}-photometry"
        self.reserved = False
        self.process = None
        self.started = time.time()
        self.form_history = self.folder / "ux-operator.jsonl"
        self.workflow = ROOT / self.slug

    def begin(self, generate):
        AUDIT.mkdir(exist_ok=True)
        try:
            with LOCK.open("x") as handle:
                json.dump({"id": self.id, "level": self.level, "started": self.started}, handle)
        except FileExistsError:
            raise HTTPException(409, "The workcell is reserved. Reconcile the active run before starting again.") from None
        self.reserved = True
        try:
            for metadata in local_metadata():
                prior = attached_run(metadata)
                if metadata.get("workflow") == self.slug:
                    raise HTTPException(409, "This level already has a start reservation. Open its existing run record.")
                if not prior:
                    raise HTTPException(409, "Another start is unresolved. Reconcile it before reserving this workcell.")
                with sdk_client() as client:
                    run = own_run(RunHistory(client), prior, metadata["workflow"])
                if run.get("status") not in TERMINAL:
                    raise HTTPException(409, "A team run already occupies this workcell.")
            if self.workflow.exists():
                if read_json(self.workflow / "plan.json") != self.review["plan"]:
                    raise HTTPException(409, "A different workflow already exists for this level. Use a fresh checkout.")
            else:
                generate(self.review["plan"], self.level)
            self.folder.mkdir(parents=True, exist_ok=True)
            proposal = AUDIT / "proposals" / self.review["id"]
            for name in ("plan.json", "transcript.jsonl", "usage.json"):
                candidate = proposal / name
                if candidate.is_file():
                    shutil.copyfile(candidate, self.folder / name)
            saved = self.folder / "ux-review.json"
            temp = saved.with_suffix(".tmp")
            temp.write_text(json.dumps({
                "run_id": self.id, "review": self.review, "started": self.started,
                "team": os.environ.get("TEAM_NAME"), "device_set": os.environ.get("DEVICE_SET"),
            }))
            temp.replace(saved)
            operation = [
                sys.executable, "-u", str(ROOT / "weekend/run.py"), str(self.level), "start",
            ]
            self.process = subprocess.Popen(
                operation, cwd=ROOT, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except (Exception, SystemExit):
            self.release()
            raise

    def restore(self):
        saved = read_json(self.folder / "ux-review.json")
        self.started = saved["started"]
        self.reserved = LOCK.exists() and read_json(LOCK).get("id") == self.id

    def release(self):
        if self.reserved and LOCK.exists() and read_json(LOCK).get("id") == self.id:
            LOCK.unlink()
            self.reserved = False

    def metadata(self):
        path = self.folder / "platform.json"
        if path.exists():
            try:
                return read_json(path)
            except json.JSONDecodeError:
                pass  # The existing runner creates its reservation before it writes the JSON.
        return {}

    def record(self, metadata):
        actions = []
        if self.form_history.exists():
            actions = [json.loads(line) for line in self.form_history.read_text().splitlines()]
        return {
            "run_id": metadata.get("run_id"), "protocol": self.review["protocol"],
            "protocol_version": version(self.review["protocol"]), "code_hash": metadata.get("digest"),
            "model": self.review["model"], "plan": self.review["plan"],
            "operator_inputs": actions, "started_at": utc_iso(metadata.get("started", self.started)),
            "provenance": "Team workflow · UniteLabs platform run history",
        }

    def snapshot(self):
        metadata = self.metadata()
        run_id = attached_run(metadata)
        if not run_id:
            return self.start_status(metadata)
        with sdk_client() as client:
            api = RunHistory(client)
            run = own_run(api, run_id, self.slug)
            logs = cli().logs_after(api, run_id, set())
            timeline = api.get(f"/runs/{run_id}/timeline")
            state = run.get("status")
            current = current_form(api, run_id, logs) if state in WAITING else None
        result = result_from(logs)
        started = timestamp(run.get("startTime"), metadata.get("started", self.started))
        observed = timestamp(run.get("endTime"), time.time())
        events = actual(logs, timeline_actions(timeline), started=started, observed=observed, result=result)
        fault = None
        if state in FAILED:
            fault = {
                "cause": "The platform ended the run before completion.", "safe_state": "Unverified",
                "station": "operator", "next_action": ESCALATION, "injected": False, "actions": ["help"],
            }
        status = (
            "completed" if state == "COMPLETED" else "error" if fault else
            "waiting" if state in WAITING else "starting" if state == "SCHEDULED" else "running"
        )
        if state in TERMINAL:
            self.release()
        return {
            "id": self.id, "mode": "platform", "status": status, "now": max(0, observed - started),
            "events": events, "form": current[1] if current else None, "fault": fault,
            "result": describe_result(result, self.review["plan"]), "record": self.record(metadata),
            "trust": trust("platform", status, fault),
        }

    def start_status(self, metadata):
        failed = self.process is None or self.process.poll() is not None
        status = "error" if failed else "starting"
        fault = None
        if failed:
            reserved = self.process is None or (self.folder / "platform.json").exists()
            if not reserved:
                self.release()
            fault = {
                "cause": "The platform start outcome is unknown." if reserved else "The workflow did not pass startup checks.",
                "safe_state": "Unverified", "station": "operator", "injected": False, "actions": ["help"],
                "next_action": "Reconcile the reservation in platform history." if reserved else "Check setup and the local pre-flight before trying again.",
            }
        return {
            "id": self.id, "mode": "platform", "status": status, "now": 0, "events": [],
            "form": None, "fault": fault, "result": None, "record": self.record(metadata),
            "trust": trust("platform", status, fault),
        }

    def submit(self, form_id, data):
        metadata = self.metadata()
        run_id = attached_run(metadata)
        if not run_id:
            raise HTTPException(409, "The platform run is still starting.")
        if any(entry["form_id"] == form_id for entry in self.record(metadata)["operator_inputs"]):
            raise HTTPException(409, "An answer was already sent or needs reconciliation in the platform.")
        with sdk_client() as client:
            api = RunHistory(client)
            run = own_run(api, run_id, self.slug)
            current = current_form(api, run_id, cli().logs_after(api, run_id, set())) if run.get("status") in WAITING else None
            if not current or current[1]["id"] != form_id:
                raise HTTPException(409, "This form is no longer waiting for an answer.")
            node, form = current
            validate_answer(form["schema"], data)
            # Do not let the CLI fill omitted booleans. Submit precisely the validated operator answer.
            entry = {
                "form_id": form_id, "task": form["task"], "timestamp": utc_iso(time.time()),
                "data": data, "source": "platform", "status": "sending",
            }
            with self.form_history.open("a") as handle:
                handle.write(json.dumps(entry) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            outcome = "submitted"
            try:
                client.post(url=f"/runs/{run_id}/status", json={"status": "RUNNING", "data": {node: data}})
            except Exception:
                # The SDK requires JSON even on a successful empty 201 response.
                # Observe the transition without repeating the operator's write.
                outcome = "transition_observed"
                for _ in range(4):
                    run = own_run(api, run_id, self.slug)
                    if run.get("status") and run["status"] not in WAITING:
                        break
                    pending = current_form(api, run_id, cli().logs_after(api, run_id, set()))
                    if pending and pending[1]["id"] != form_id:
                        break
                    time.sleep(0.5)
                else:
                    raise HTTPException(503, "Verify this answer in the platform before trying again.") from None
            entries = self.form_history.read_text().splitlines()
            entries[-1] = json.dumps({**entry, "status": outcome})
            temp = self.form_history.with_suffix(".tmp")
            temp.write_text("\n".join(entries) + "\n")
            temp.replace(self.form_history)
        return self.snapshot()


def timestamp(value, fallback):
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
    return fallback
