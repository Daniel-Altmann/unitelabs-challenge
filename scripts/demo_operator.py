# /// script
# requires-python = ">=3.12"
# dependencies = ["requests>=2.34.1", "python-dotenv>=1.2.2", "jsonschema>=4.23"]
# ///
"""Start a deployed challenge on the event simulator and answer its operator prompts."""

import argparse
import json
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path

from dotenv import dotenv_values, load_dotenv
from jsonschema import Draft202012Validator
from requests import RequestException

from run import REPO_ROOT, TERMINAL, WAITING, Api, describe_field, display_name, find_workflow, logs_after

DEFAULT_WORKFLOW = "w02-photometry"
PROMPT_PREFIX = "OPERATOR ACTION REQUIRED:"
LEVEL_TIMEOUT_MINUTES = {1: 15, 2: 15, 3: 15, 4: 15, 5: 15, 6: 45, 7: 65, 8: 25}
FORM_GRACE_SECONDS = 20


def plate_barcodes(barcode: str) -> dict[str, str]:
    return {f"barcode_{number}": f"{barcode}-{number}" for number in range(1, 6)}


def demo_answer(level: int, barcode: str, schema: dict, previous: list[dict]) -> dict:
    fields = schema.get("properties", {})
    values = {"barcode": barcode}
    if level == 2:
        reweighing = any("counterweight_g" in answer for answer in previous)
        values.update(sample_plate_g=92.4, counterweight_g=92.0 if reweighing else 88.9)
    if level == 3:
        values["read"] = "A"
    if level == 5:
        values.update(
            initials="DE",
            read_mode="columns 1-6",
            lid_removed=any("lid_removed" in answer for answer in previous),
            plate_removed=True,
            spill=True,
            cleaned=True,
        )
    if level == 7:
        values.update(plate_barcodes(barcode))

    definitions = schema.get("$defs", {})
    return {
        field: values.get(field, True)
        for field, spec in fields.items()
        if field in values or describe_field(spec, definitions) == "boolean"
    }


def validate_answer(schema: dict, answer: dict) -> None:
    fields = schema.get("properties", {})
    if not fields:
        msg = "The pending operator form has no fields"
        raise ValueError(msg)
    if "completed" in fields:
        msg = "A device command needs manual inspection before resuming"
        raise ValueError(msg)
    unknown = answer.keys() - fields.keys()
    missing = set(schema.get("required", [])) - answer.keys()
    if unknown or missing:
        msg = f"Operator input mismatch (missing: {sorted(missing)}, unknown: {sorted(unknown)})"
        raise ValueError(msg)
    error = next(Draft202012Validator(schema).iter_errors(answer), None)
    if error is not None:
        msg = f"Invalid operator input: {error.message}"
        raise ValueError(msg)


def validate_result(level: int, barcode: str, results: list[dict]) -> dict:
    if len(results) != 1 or not isinstance(results[0], dict):
        msg = "Expected one RESULT JSON object"
        raise ValueError(msg)
    result = results[0]
    if level != 8 and result.get("protocol") != f"L{level}":
        msg = f"The result does not match Level {level}"
        raise ValueError(msg)
    if level <= 6 and result.get("plate") != barcode:
        msg = "The result does not match the demo barcode"
        raise ValueError(msg)
    if level == 7:
        plates = result.get("plates")
        expected = {f"P{number}": value for number, value in enumerate(plate_barcodes(barcode).values(), 1)}
        if not isinstance(plates, list) or len(plates) != 5 or not all(isinstance(plate, dict) for plate in plates):
            msg = "The result does not contain five demo plates"
            raise ValueError(msg)
        if {plate.get("plate"): plate.get("barcode") for plate in plates} != expected:
            msg = "The result does not match the five demo barcodes"
            raise ValueError(msg)
    return result


def follow_demo(
    api: Api,
    run_id: str,
    barcode: str,
    poll: float = 3,
    *,
    level: int = 1,
    scripted_answers: list[dict] | None = None,
) -> None:
    path = f"/runs/{run_id}/status"
    seen: set[str] = set()
    prompts: list[str] = []
    results: list[dict] = []
    answers: list[dict] = []
    answered_pauses: set[tuple[str, str]] = set()
    last_status = None
    status_since = time.monotonic()
    deadline = status_since + LEVEL_TIMEOUT_MINUTES[level] * 60

    while time.monotonic() < deadline:
        current = api.get(path)
        status = current["status"]
        status_key = status, current["statusSince"]
        for line in logs_after(api, run_id, seen):
            if line["id"] in seen:
                continue
            seen.add(line["id"])
            message = line["message"]
            if message.startswith(PROMPT_PREFIX):
                prompts.append(message.removeprefix(PROMPT_PREFIX).lstrip())
            elif message.startswith("RESULT "):
                results.append(json.loads(message.removeprefix("RESULT ")))
        if status_key != last_status:
            print(f"Status: {status}", flush=True)
            last_status = status_key
            status_since = time.monotonic()

        if status in TERMINAL:
            if status != "COMPLETED":
                msg = f"The demo run ended with {status}"
                raise ValueError(msg)
            if results and len(prompts) == len(answers):
                if scripted_answers is not None and len(answers) != len(scripted_answers):
                    msg = "The run completed before all scripted answers were used"
                    raise ValueError(msg)
                print("RESULT " + json.dumps(validate_result(level, barcode, results)), flush=True)
                return
            if time.monotonic() - status_since >= FORM_GRACE_SECONDS:
                msg = "The completed run lacks a RESULT or has unanswered prompts"
                raise ValueError(msg)

        if status in WAITING:
            forms = current.get("input") or {}
            if len(forms) > 1:
                msg = "Multiple operator forms are waiting"
                raise ValueError(msg)
            if forms:
                node_id, form = next(iter(forms.items()))
                pause = current["statusSince"], node_id
                if pause not in answered_pauses and len(prompts) == len(answers) + 1:
                    schema = form.get("schema") or {}
                    if scripted_answers is None:
                        answer = demo_answer(level, barcode, schema, answers)
                    elif len(answers) < len(scripted_answers):
                        answer = scripted_answers[len(answers)]
                    else:
                        msg = f"No scripted answer for prompt {prompts[-1]!r}"
                        raise ValueError(msg)
                    validate_answer(schema, answer)
                    print(f"Demo operator: {prompts[-1]}\nAnswer: {json.dumps(answer)}", flush=True)
                    api.post(path, {"status": "RUNNING", "data": {node_id: answer}})
                    answers.append(answer)
                    answered_pauses.add(pause)
                    status_since = time.monotonic()
            if time.monotonic() - status_since >= FORM_GRACE_SECONDS:
                msg = "The run is paused without a new matching operator prompt and form"
                raise ValueError(msg)
        time.sleep(poll)
    msg = f"Demo polling timed out after {LEVEL_TIMEOUT_MINUTES[level]} minutes"
    raise ValueError(msg)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", nargs="?", default=DEFAULT_WORKFLOW, help="Deployed challenge workflow slug")
    parser.add_argument("--barcode", default="DEMO-001", help="Demo barcode or Level 7 barcode prefix")
    parser.add_argument("--answers", type=Path, help="Level 8 JSON file with one answer object per prompt, in order")
    args = parser.parse_args()
    if not args.barcode.strip():
        parser.error("--barcode must contain a non-whitespace character")

    load_dotenv(REPO_ROOT / ".env")
    event_url = dotenv_values(REPO_ROOT / ".env.example")["BASE_URL"]
    team = os.environ.get("TEAM_NAME", "").strip()
    device_set = os.environ.get("DEVICE_SET", "").strip()
    if os.environ.get("BASE_URL", "").rstrip("/") != event_url.rstrip("/"):
        parser.error("The demo operator requires the event simulator tenant")
    if not team or not re.fullmatch(r"sim-(?:[1-9]|10)", device_set):
        parser.error("Set TEAM_NAME and the assigned simulator DEVICE_SET in .env")
    if datetime.now(UTC) >= datetime(2026, 12, 1, 15, 15, tzinfo=UTC):
        parser.error("The event simulator is reserved for scoring from 16:15 Berlin time")

    name = display_name(args.workflow)
    match = re.fullmatch(r"Level ([1-8])", name.removeprefix(f"[{team}] "))
    if match is None:
        parser.error("The workflow display name must be Level 1 through Level 8")
    level = int(match[1])
    if (level == 8) != (args.answers is not None):
        parser.error("--answers is required for Level 8 and only applies to that level")
    scripted_answers = None
    if args.answers is not None:
        try:
            scripted_answers = json.loads(args.answers.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            parser.error(f"Could not read --answers: {error}")
        if not isinstance(scripted_answers, list) or not all(isinstance(answer, dict) for answer in scripted_answers):
            parser.error("--answers must contain a JSON array of answer objects")
        if any("completed" in answer for answer in scripted_answers):
            parser.error("--answers cannot answer device recovery prompts with the field 'completed'")

    run_id = None
    try:
        api = Api()
        workflow_id = find_workflow(api, name)
        deployed = api.get(f"/workflows/{workflow_id}")
        if not {f"team:{team}", f"device-set:{device_set}"}.issubset(deployed.get("tags") or ()):
            msg = "The deployed workflow must have your team and simulator tags"
            raise ValueError(msg)
        run = api.post(f"/workflows/{workflow_id}/runs", {"name": f"{name} Demo", "parameters": {}})
        run_id = run["id"]
        print(f"Demo run {run_id} ({device_set})", flush=True)
        follow_demo(api, run_id, args.barcode, level=level, scripted_answers=scripted_answers)
    except (RequestException, ValueError, SystemExit) as error:
        print(f"Demo stopped: {error}", flush=True)
        if run_id:
            print(f"Inspect the run with: uv run scripts/run.py follow {run_id}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
