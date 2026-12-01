"""Play the completed platform recording with one explicitly injected fault."""
from __future__ import annotations

import copy
import json
import re
import sys
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException

from app.timeline.compiler import actual, timeline_actions

from .common import ARCHIVES, ROOT, describe_result, read_json, trust, utc_iso, validate_answer, version

SECS_PER_DEMO_SECOND = 24
FORM_TIMEOUT = 90
PROMPT = "OPERATOR ACTION REQUIRED: "
HISTORY = ARCHIVES / "level-1"
TIMELINE = Path(__file__).with_name("recordings") / "level-1-timeline.json"
ARCHIVE_ID = "recorded-level-1"


def source_protocol(folder):
    for line in (folder / "transcript.jsonl").read_text().splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("role") == "user" and isinstance(row.get("content"), str):
            return row["content"]
    return None


def normalize(text):
    return " ".join(text.split())


@lru_cache
def examples():
    rows = []
    for protocol_file in sorted((ROOT / "challenges").glob("level-*.md")):
        level = int(protocol_file.stem.split("-")[1])
        archive = HISTORY if level == 1 else ROOT / "weekend-demo" / ("unseen-rehearsal" if level == 8 else f"level-{level}")
        text = source_protocol(archive) if (archive / "transcript.jsonl").is_file() else protocol_file.read_text()
        label = protocol_file.read_text().splitlines()[0].removeprefix("# ").split(": ", 1)[-1]
        rows.append({"level": level, "label": label, "protocol": text, "available_in_demo": (archive / "plan.json").is_file()})
    return rows


def example_plan(level, protocol):
    example = next((row for row in examples() if row["level"] == level), None)
    if not example or not example["available_in_demo"] or normalize(example["protocol"]) != normalize(protocol):
        raise HTTPException(422, "This recording uses the saved protocol. Choose an available example or use the connected planner.")
    directory = HISTORY if level == 1 else ROOT / "weekend-demo" / ("unseen-rehearsal" if level == 8 else f"level-{level}")
    return read_json(directory / "plan.json"), read_json(directory / "usage.json").get("model")


def operator_schemas():
    # The archived run's two native form definitions. Merely importing the phase never runs it.
    sys.path.insert(0, str(ROOT / "w02-photometry/src"))
    try:
        from shared.utils.bench_confirmation import BenchConfirmation
        from w02_photometry.phase_01_measure import Plate
        return BenchConfirmation.model_json_schema(), Plate.model_json_schema()
    finally:
        sys.path.pop(0)


def fault_event(at, end, action, label):
    return {
        "id": f"demo-{action}", "t_start": at, "t_end": end, "device": "reader",
        "action": action, "label": label, "kind": "error" if action == "injected_fault" else "operator",
        "source": "actual", "params": {"injected_demo": True}, "plate_id": None,
        "from_station": None, "to_station": None, "teachpoints": [], "protocol_line": None,
    }


@lru_cache
def archive():
    platform = read_json(HISTORY / "platform.json")
    result = read_json(HISTORY / "result.json")
    plan = read_json(HISTORY / "plan.json")
    logs = (HISTORY / "platform.log").read_text()
    timeline = read_json(TIMELINE)
    start = datetime.fromisoformat(timeline["root"]["startTime"].replace("Z", "+00:00")).timestamp()
    events = actual(timeline.get("logs", logs), timeline_actions(timeline), started=start, result=result)
    return {**platform, "started": start}, result, plan, logs, events


def record_for(protocol, plan, platform, operator_inputs=None):
    return {
        "run_id": platform["run_id"], "protocol": protocol, "protocol_version": version(protocol),
        "code_hash": platform["digest"], "model": read_json(HISTORY / "usage.json")["model"], "plan": plan,
        "operator_inputs": operator_inputs or [], "started_at": utc_iso(platform["started"]),
        "provenance": "Recorded Level 1 platform simulation",
    }


def saved_run():
    platform, result, plan, logs, events = archive()
    operator_inputs = [
        {"form_id": f"recorded-form-{index + 1}", "task": task,
         "timestamp": utc_iso(platform["started"] + end), "data": None, "source": "archived platform log"}
        for index, (_, end, task) in enumerate(archived_prompts(logs, platform["started"], events))
    ]
    return {
        "id": ARCHIVE_ID, "mode": "demo", "status": "completed", "now": max((row["t_end"] for row in events), default=0),
        "events": events, "form": None, "fault": None, "result": describe_result(result, plan),
        "record": record_for(source_protocol(HISTORY), plan, platform, operator_inputs), "trust": trust("demo", "completed"),
    }


def archived_prompts(logs, start, events):
    prompt_events = {event["label"]: event for event in events if event["kind"] == "operator"}
    day = start - start % 86400
    prompts = []
    waiting = None
    for line in logs.splitlines():
        clock, separator, message = line.partition("Z  ")
        if not separator or not re.fullmatch(r"\d\d:\d\d:\d\d", clock):
            continue
        hours, minutes, seconds = map(int, clock.split(":"))
        at = max(0, day + hours * 3600 + minutes * 60 + seconds - start)
        if message.startswith(PROMPT):
            waiting = at, message.removeprefix(PROMPT)
        elif waiting and message.startswith("Operator answered: "):
            began, label = waiting
            event = prompt_events.get(label)
            prompts.append((event["t_start"] if event else began, event["t_end"] if event else at, label))
            waiting = None
    return prompts


class Replay:
    def __init__(self, run_id, protocol):
        self.id = run_id
        self.platform, self.result, self.plan, logs, self.events = archive()
        self.started = self.platform["started"]
        self.protocol = protocol
        self.actions = []
        self.recovery_actions = []
        self.timeline_end = max((row["t_end"] for row in self.events), default=0)
        confirm_schema, plate_schema = operator_schemas()
        self.checkpoints = [
            {
                "kind": "form", "id": f"recorded-form-{index + 1}", "at": at, "end": end,
                "task": task, "station": "shaker" if index == 0 else "reader",
                "why": (
                    "Confirm the plate is seated and the bench is clear." if index == 0 else
                    "The run ties the measured wells to the sample barcode." if index == 1 else
                    "Clear the carrier so the run can finish with it empty."
                ),
                "schema": plate_schema if index == 1 else confirm_schema,
            }
            for index, (at, end, task) in enumerate(archived_prompts(logs, self.started, self.events))
        ]
        if len(self.checkpoints) != 3:
            raise RuntimeError("The archived run does not have the expected native forms.")
        self.checkpoints.insert(2, {"kind": "fault", "at": self.checkpoints[1]["end"] + 0.1})
        self.index = 0
        self.offset = 0
        self.anchor = time.monotonic()
        self.paused_since = None
        self.recovered = False
        self.stopped = False

    def position(self):
        elapsed = max(0, time.monotonic() - self.anchor)
        if self.stopped:
            return self.offset, None, "stopped"
        if self.index == len(self.checkpoints):
            pos = min(self.offset + elapsed * SECS_PER_DEMO_SECOND, self.timeline_end)
            return pos, None, "completed" if pos >= self.timeline_end else "running"
        mark = self.checkpoints[self.index]
        pos = min(self.offset + elapsed * SECS_PER_DEMO_SECOND, mark["at"])
        if pos < mark["at"]:
            return pos, None, "running"
        if self.paused_since is None:
            self.paused_since = self.anchor + max(0, mark["at"] - self.offset) / SECS_PER_DEMO_SECOND
        if mark["kind"] == "form" and time.monotonic() - self.paused_since >= FORM_TIMEOUT:
            self.stopped = True
            self.offset = pos
            return pos, None, "stopped"
        return pos, mark, "waiting" if mark["kind"] == "form" else "error"

    def snapshot(self):
        now, mark, status = self.position()
        events = []
        for event in self.events:
            if event["t_start"] > now:
                continue
            if event["t_end"] > now:
                params = {key: value for key, value in event["params"].items() if key != "readings"}
                event = {**event, "t_end": now, "params": {**params, "in_progress": True}}
            events.append(event)
        form, fault = None, None
        if status == "waiting":
            form = {
                **{key: mark[key] for key in ("id", "task", "station", "why", "schema")},
                "opened_at": utc_iso(time.time() - (time.monotonic() - self.paused_since)),
                "timeout_seconds": FORM_TIMEOUT, "timeout_action": "Replay stops without answering the form.",
            }
        at = self.checkpoints[2]["at"]
        if now >= at:
            events.append(fault_event(at, at, "injected_fault", "Injected demo fault · reader readiness check timed out"))
        if self.recovered:
            events.append(fault_event(at, at, "demo_recovery", "Replay resumed after operator review"))
        if status == "error":
            fault = {
                "cause": "The reader readiness check timed out during this replay.",
                "safe_state": "Simulated idle", "station": "reader", "injected": True,
                "next_action": "Confirm the reader is clear, then retry the simulated check.",
                "actions": ["retry", "continue", "stop", "help"],
            }
        if status == "stopped":
            fault = {
                "cause": "The replay ended before completion.", "safe_state": "Simulated idle", "station": "reader",
                "next_action": "Inspect the timeline or reopen the record.", "injected": True, "actions": [],
            }
        return {
            "id": self.id, "mode": "demo", "status": status, "now": now,
            "events": sorted(events, key=lambda event: event["t_start"]), "form": form, "fault": fault,
            "result": describe_result(self.result, self.plan) if status == "completed" else None,
            "record": {
                **record_for(self.protocol, self.plan, self.platform, copy.deepcopy(self.actions)),
                "recovery_actions": copy.deepcopy(self.recovery_actions),
            },
            "trust": trust("demo", status, fault),
        }

    def advance(self, position):
        self.index += 1
        self.offset = position
        self.anchor = time.monotonic()
        self.paused_since = None

    def submit(self, form_id, data):
        now, mark, state = self.position()
        if state != "waiting" or mark["id"] != form_id:
            raise HTTPException(409, "This form is no longer waiting for an answer.")
        validate_answer(mark["schema"], data)
        self.actions.append({"form_id": form_id, "task": mark["task"], "timestamp": utc_iso(self.started + now), "data": data, "source": "demo"})
        if data.get("confirmed") is False:
            self.stopped = True
            self.offset = now
        else:
            self.advance(max(now, mark["end"]))
        return self.snapshot()

    def recover(self, action, note):
        now, _, state = self.position()
        if state != "error":
            raise HTTPException(409, "The replay is no longer waiting for recovery.")
        if action == "help":
            return self.snapshot()
        if action == "continue" and not note.strip():
            raise HTTPException(422, "Enter a note before continuing.")
        self.recovery_actions.append({"action": action, "timestamp": utc_iso(self.started + now), "note": note, "source": "demo"})
        if action == "stop":
            self.stopped = True
            self.offset = now
        else:
            self.recovered = True
            self.advance(now)
        return self.snapshot()
