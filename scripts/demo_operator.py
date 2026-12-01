# /// script
# requires-python = ">=3.12"
# dependencies = ["requests>=2.34.1", "python-dotenv>=1.2.2"]
# ///
"""Start Level 1 on the event simulator and answer its three operator prompts."""

import argparse
import json
import os
import re
import time
from datetime import UTC, datetime

from dotenv import dotenv_values, load_dotenv
from requests import RequestException

from run import REPO_ROOT, TERMINAL, WAITING, Api, find_workflow, logs_after

PROMPT_PREFIX = "OPERATOR ACTION REQUIRED: "
PAUSES = (
    (
        "Place the sample plate on the idle BioShake, seat it flat and withdraw your hands.",
        "confirmed",
        "boolean",
    ),
    (
        "Move the sample from the released shaker clamp to the extended reader, A1 back left. "
        "Enter its barcode and stand clear.",
        "barcode",
        "string",
    ),
    (
        "Remove the sample from the extended reader carrier. Confirm the empty carrier is clear.",
        "confirmed",
        "boolean",
    ),
)


def follow_demo(api: Api, run_id: str, barcode: str, poll: float = 3) -> None:
    path = f"/runs/{run_id}"
    seen = set()
    prompts = []
    results = []
    answered = 0
    last_status = None
    status_since = time.monotonic()
    deadline = status_since + 600

    while time.monotonic() < deadline:
        status = api.get(path)["status"]
        for line in logs_after(api, run_id, seen):
            seen.add(line["id"])
            message = line["message"]
            if message.startswith(PROMPT_PREFIX):
                prompts.append(message.removeprefix(PROMPT_PREFIX))
            if message.startswith("RESULT "):
                results.append(json.loads(message.removeprefix("RESULT ")))
        if status != last_status:
            print(f"Status: {status}", flush=True)
            last_status = status
            status_since = time.monotonic()
        if status in TERMINAL:
            if status != "COMPLETED":
                raise ValueError(f"The demo run ended with {status}")
            if not results and time.monotonic() - status_since < 15:
                time.sleep(poll)
                continue
            if answered != len(PAUSES) or len(results) != 1:
                raise ValueError("The run completed without all three demo answers and one result")
            result = results[0]
            if result.get("protocol") != "L1" or result.get("plate") != barcode:
                raise ValueError("The result does not match Level 1 and the demo barcode")
            print("RESULT " + json.dumps(result), flush=True)
            return
        if status in WAITING:
            forms = api.get(f"{path}/status").get("input") or {}
            if len(forms) > 1:
                raise ValueError("Multiple operator forms are waiting")
            if forms and len(prompts) > answered:
                if answered == len(PAUSES) or len(prompts) != answered + 1:
                    raise ValueError("Unexpected extra operator prompts")
                prompt, field, field_type = PAUSES[answered]
                if prompts[answered] != prompt:
                    raise ValueError(f"Unexpected operator prompt: {prompts[answered]}")
                node_id, form = next(iter(forms.items()))
                properties = (form.get("schema") or {}).get("properties", {})
                if set(properties) != {field} or properties[field].get("type") != field_type:
                    raise ValueError(f"Unexpected operator fields: {', '.join(properties) or '(none)'}")
                value = barcode if field == "barcode" else True
                print(f"Demo operator: {prompt}\nAnswer: {field}={value}", flush=True)
                api.post(f"{path}/status", {"status": "RUNNING", "data": {node_id: {field: value}}})
                answered += 1
                status_since = time.monotonic()
            elif time.monotonic() - status_since >= 15:
                raise ValueError("The run is paused without a new matching operator prompt and form")
        time.sleep(poll)
    raise ValueError("Demo polling timed out")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--barcode", default="DEMO-001", help="Test barcode (default: DEMO-001)")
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

    run_id = None
    try:
        api = Api()
        name = f"[{team}] Level 1"
        workflow_id = find_workflow(api, name)
        workflow = api.get(f"/workflows/{workflow_id}")
        if not {f"team:{team}", f"device-set:{device_set}"}.issubset(workflow.get("tags") or ()):
            raise ValueError("The deployed workflow must have your team and simulator tags")
        run = api.post(f"/workflows/{workflow_id}/runs", {"name": f"{name} Demo", "parameters": {}})
        run_id = run["id"]
        print(f"Demo run {run_id} ({device_set})", flush=True)
        follow_demo(api, run_id, args.barcode)
    except (RequestException, ValueError) as error:
        print(f"Demo stopped: {error}", flush=True)
        if run_id:
            print(f"Inspect the run with: uv run scripts/run.py follow {run_id}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
