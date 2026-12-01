"""Shared data, form validation, and response sanitization."""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / ".weekend-runs"
ARCHIVES = ROOT / "timed-runs"
OUTPUT_SECRET = re.compile(
    r"(?i)(\b(?:client_secret|openai_api_key|access_token|authorization)\s*[:=]\s*['\"]?)([^\s'\",}]+)"
    r"|\b(?:sk-[a-zA-Z0-9_-]{16,}|Bearer [a-zA-Z0-9_.-]{16,})\b"
)
SECRET_KEYS = {"client_secret", "openai_api_key", "access_token", "authorization"}
DEVICES = {
    "arm": "Robot arm", "incubator": "Incubator", "shaker": "Shaker", "reader": "Plate reader",
    "hettich": "Hettich centrifuge", "vspin": "VSpin centrifuge", "plate_stand": "Plate stand",
}
LIMITS = [
    "A person must load, inspect, or clear a plate when the workflow asks.",
    "The twin is schematic. Confirm clearance and device condition at the bench.",
    "A finished run is not proof of a safe device state.",
]
ESCALATION = "If a prompt expires or the state is unknown, contact the lab operator. Inspect before restarting."


def read_json(path: Path):
    with path.open() as handle:
        return json.load(handle)


def utc_iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


def version(protocol: str) -> str:
    return hashlib.sha256(protocol.encode()).hexdigest()


def configured_secrets() -> list[str]:
    return [os.environ[key] for key in ("CLIENT_SECRET", "OPENAI_API_KEY") if os.environ.get(key)]


def redact(value):
    if isinstance(value, str):
        for secret in configured_secrets():
            value = value.replace(secret, "[redacted]")
        return OUTPUT_SECRET.sub(lambda match: (match[1] or "") + "[redacted]", value)
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, dict):
        return {key: redact(item) for key, item in value.items() if key.lower() not in SECRET_KEYS}
    return value


def reject_secrets(value):
    if redact(value) != value:
        raise HTTPException(422, "Remove credentials from the input and try again.")


def validate_answer(schema: dict, data: dict):
    # These are run-scoped platform schemas. Local-only references avoid accidental network retrieval.
    pending = [schema]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            if "$ref" in item and not str(item["$ref"]).startswith("#/"):
                raise HTTPException(409, "Open this form on the platform to answer it.")
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)

    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError:
        raise HTTPException(409, "Open this form on the platform to answer it.") from None

    fields = schema.get("properties", {})
    unknown = set(data) - set(fields)
    if unknown:
        raise HTTPException(422, "Use only the fields on the current form.")
    errors = sorted(Draft202012Validator(schema).iter_errors(data), key=lambda error: str(error.path))
    if errors:
        field = next(iter(errors[0].path), None)
        if field in fields:
            title = fields[field].get("title", field.replace("_", " ")).lower()
            raise HTTPException(422, f"Check the {title} and try again.")
        raise HTTPException(422, "Complete all required fields and try again.")
    reject_secrets(data)


def trust(mode: str, status: str, fault: dict | None = None):
    safe = fault.get("safe_state") if fault else None
    device = fault.get("station") if fault else None
    return {
        "mode": "SIMULATED" if mode == "demo" or os.getenv("DEVICE_SET", "").startswith("sim-") else "REAL",
        "devices": [
            {"id": key, "label": label, "state": safe if key == device else "Unverified"}
            for key, label in DEVICES.items()
        ],
        "limits": LIMITS,
        "escalation": ESCALATION,
        "overnight": [
            {"label": "Device safe states verified", "passed": False},
            {"label": "Operator escalation path documented", "passed": True},
            {"label": "Workflow completed", "passed": status == "completed"},
        ],
    }


def describe_result(result: dict | None, plan: dict) -> dict | None:
    if result is None:
        return None
    threshold = plan.get("threshold")
    calibration = plan.get("calibration")
    if threshold is not None:
        rule = f"Pass if every well is at or below {threshold:g} OD."
    elif calibration:
        rule = f"Use the mean of both reads when the standard readings agree within {calibration['agreement_pct']:g}%."
    else:
        rule = "No pass/fail threshold specified in the reviewed plan."
    return {**result, "acceptance_rule": rule}
