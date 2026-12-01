"""Local API for the scientist console, bench forms, and recorded replay."""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import threading
import time
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.timeline.compiler import predicted

from . import demo, experiment_history
from .common import AUDIT, ESCALATION, LIMITS, ROOT, read_json, redact, reject_secrets, trust, version

PLATFORM = os.getenv("UX_PLATFORM") == "1"
MODE = "platform" if PLATFORM else "demo"
if PLATFORM:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=False)

app = FastAPI(title="UniteLabs Workcell", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(experiment_history.router)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]", "testserver"])
review_lock = threading.Lock()
run_lock = threading.Lock()
reviews = {}
runs = {}
REVIEW_LIFETIME = 900
TIMELINE_SCHEMA = Draft202012Validator(read_json(ROOT / "app/timeline/schema.json"))


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlanRequest(Payload):
    protocol: Annotated[str, Field(min_length=1, max_length=50_000)]
    level: Annotated[int, Field(ge=1, le=8)]


class TimedPlan(Payload):
    events: Annotated[list[dict], Field(min_length=1, max_length=1000)]


class Approval(Payload):
    plan_id: Annotated[str, Field(min_length=1, max_length=100)]


class FormAnswer(Payload):
    form_id: Annotated[str, Field(min_length=1, max_length=100)]
    data: dict


class Recovery(Payload):
    action: Literal["retry", "continue", "stop", "help"]
    note: Annotated[str, Field(max_length=1000)] = ""


@app.middleware("http")
async def local_requests(request: Request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin")
        same_site = request.headers.get("sec-fetch-site") in (None, "same-origin", "none")
        allowed_origin = os.getenv("UX_ORIGIN")
        native_origin = f"{request.url.scheme}://{request.headers.get('host')}"
        if not same_site or origin not in (None, native_origin, allowed_origin):
            return JSONResponse({"detail": "Open the workcell console from this address."}, status_code=403)
        if request.headers.get("content-type", "").split(";", 1)[0].strip() != "application/json":
            return JSONResponse({"detail": "Submit a JSON request."}, status_code=415)
        content_length = request.headers.get("content-length", "0")
        if not content_length.isdecimal() or int(content_length) > 256_000:
            return JSONResponse({"detail": "This request is too large."}, status_code=413)
    try:
        response = await call_next(request)
    except Exception:
        response = JSONResponse(
            {"detail": "The workcell service could not finish this request. Check the connection and try again."},
            status_code=503,
        )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(HTTPException)
async def safe_http_error(_request, error):
    return JSONResponse({"detail": redact(error.detail)}, status_code=error.status_code)


@app.exception_handler(RequestValidationError)
async def safe_validation_error(_request, _error):
    return JSONResponse({"detail": "Check the required fields and try again."}, status_code=422)


def load_planner():
    sys.path.insert(0, str(ROOT / "weekend"))
    try:
        from agent import propose
        from compiler import generate
        return propose, generate
    finally:
        sys.path.pop(0)


def rehearsal(plan, protocol, level):
    env = {
        key: value for key, value in os.environ.items()
        if key not in {"CLIENT_SECRET", "OPENAI_API_KEY", "AUTH_URL", "BASE_URL", "CLIENT_ID", "PREFECT_API_KEY", "PREFECT_API_URL"}
    }
    process = subprocess.run(
        [sys.executable, "-m", "app.timeline.rehearse", "--level", str(level)],
        input=json.dumps({"plan": plan, "protocol": protocol}), capture_output=True, text=True,
        cwd=ROOT, timeout=35, env=env,
    )
    if process.returncode:
        raise HTTPException(422, "The offline rehearsal could not verify this plan. Review the protocol and try again.")
    trace = json.loads(process.stdout)
    events = predicted(plan, trace, protocol=protocol)
    if not events:
        raise HTTPException(422, "The offline rehearsal did not report a timeline for this plan.")
    return events


@app.get("/api/bootstrap")
def bootstrap():
    with run_lock:
        restore_runs()
        platform_archives = [{"id": run.id, "label": f"Team run · Level {run.level}"} for run in runs.values() if hasattr(run, "level")]
        active = next((run.id for run in reversed(runs.values()) if (run.reserved if PLATFORM else run.active)), None)
    return redact({
        "mode": MODE, "label": "Recorded platform simulation" if not PLATFORM else "Connected team workflow",
        "examples": demo.examples(), "limits": LIMITS, "escalation": ESCALATION, "trust": trust(MODE, "idle"),
        "active_run_id": active,
        "archives": [{"id": demo.ARCHIVE_ID, "label": "Recorded Level 1 platform run"}, *platform_archives],
    })


@app.post("/api/plan")
def create_plan(body: PlanRequest):
    protocol = body.protocol.strip()
    if not protocol:
        raise HTTPException(422, "Enter a protocol first.")
    reject_secrets(protocol)
    plan_id = secrets.token_urlsafe(24)
    if PLATFORM:
        propose, _ = load_planner()
        model = os.getenv("UX_MODEL")
        if not model or not os.getenv("OPENAI_API_KEY"):
            raise HTTPException(503, "Configure the model and event API key on the server.")
        owner = read_json(ROOT / "weekend/event.json")["openai_key_owner"]
        try:
            plan = propose(protocol, body.level, owner, model, AUDIT / "proposals" / plan_id)
        except ValueError:
            staged = AUDIT / "proposals" / plan_id / "plan.json"
            if staged.is_file():
                plan = read_json(staged)
            else:
                raise HTTPException(422, "The planner could not validate the proposed plan.") from None
            if not isinstance(plan, dict) or not plan.get("questions"):
                raise HTTPException(422, "The planner could not validate the proposed plan.") from None
    else:
        plan, model = demo.example_plan(body.level, protocol)

    questions = plan.get("questions") or []
    events = [] if questions else (plan.get("events") if not PLATFORM and body.level in (6, 7) else rehearsal(plan, protocol, body.level))
    can_approve = not questions and bool(events)
    approval_reason = (
        "Resolve the questions before approving." if questions else
        "The plan has no executable steps." if not can_approve else None
    )
    review = {
        "id": plan_id, "level": body.level, "protocol": protocol, "protocol_version": version(protocol),
        "plan": plan, "model": model, "events": events, "questions": questions, "mode": MODE,
        "can_approve": can_approve, "approval_reason": approval_reason,
        "assumptions": [
            "The rehearsal uses an offline workcell. Unmeasured durations are estimates.",
            "Operator wait times depend on the person at the bench.",
        ],
        "checks": [{"label": "Offline schedule prepared", "passed": bool(events)}] if not PLATFORM and body.level in (6, 7) else [
            {"label": "Assigned devices only", "passed": None, "detail": "The team start guard checks the assigned set before deployment."},
            {"label": "Safe end state in offline rehearsal", "passed": bool(events)},
            {"label": "Operator input uses workflow forms", "passed": bool(events)},
            {"label": "Result recorded by the rehearsal", "passed": bool(events)},
        ],
    }
    with review_lock:
        now = time.monotonic()
        for key in [key for key, entry in reviews.items() if entry[0] <= now]:
            del reviews[key]
        reviews[plan_id] = (now + REVIEW_LIFETIME, review, None)
    return redact(review)


@app.post("/api/preview")
def preview_timeline(body: TimedPlan):
    reject_secrets(body.events)
    if not TIMELINE_SCHEMA.is_valid(body.events):
        raise HTTPException(422, "Choose a JSON file that matches the workcell timeline schema.")
    try:
        events = predicted({}, body.events)
    except ValueError:
        raise HTTPException(422, "Check the event times and use a unique ID for every step.") from None
    label = "Imported timeline"
    return {
        "id": secrets.token_urlsafe(24), "level": None, "imported": True, "protocol": label,
        "protocol_version": version(json.dumps(events, sort_keys=True)), "plan": {}, "model": None,
        "events": events, "questions": [], "mode": MODE, "can_approve": False,
        "approval_reason": "Imported timelines are available for inspection only.",
        "assumptions": ["Device actions and timings come from the uploaded file."], "checks": [{"label": "Offline schedule prepared", "passed": bool(events)}] if not PLATFORM and body.level in (6, 7) else [],
    }


@app.post("/api/approve")
def approve(body: Approval):
    with review_lock, run_lock:
        restore_runs()
        entry = reviews.get(body.plan_id)
        if not entry or entry[0] <= time.monotonic():
            raise HTTPException(409, "This review expired. Prepare the protocol again.")
        expires, review, started = entry
        if started:
            return safe_snapshot(runs[started])
        if not review["can_approve"]:
            raise HTTPException(409, review["approval_reason"])
        run_id = secrets.token_urlsafe(16)
        if PLATFORM:
            from .platform import PlatformRun
            _, generate = load_planner()
            run = PlatformRun(run_id, review)
            run.begin(generate)
        elif review["level"] != 1:
            run = demo.ScheduleRun(run_id, review)
        else:
            run = demo.Replay(run_id, review["protocol"])
        runs[run_id] = run
        reviews[body.plan_id] = (expires, review, run_id)
        return safe_snapshot(run)


def restore_runs():
    if not PLATFORM:
        return
    from .platform import PlatformRun
    for path in AUDIT.glob("level-*/ux-review.json"):
        saved = read_json(path)
        if saved.get("team") != os.getenv("TEAM_NAME") or saved.get("device_set") != os.getenv("DEVICE_SET"):
            continue
        if saved["run_id"] not in runs:
            run = PlatformRun(saved["run_id"], saved["review"])
            run.restore()
            runs[run.id] = run


def get_run(run_id):
    restore_runs()
    if run_id not in runs:
        raise HTTPException(404, "Run record unavailable.")
    return runs[run_id]


def safe_snapshot(run):
    try:
        return redact(run.snapshot())
    except SystemExit:
        raise HTTPException(503, "Verify the team workflow and connection, then reopen this run.") from None


@app.get("/api/runs/{run_id}")
def run_status(run_id: str):
    if run_id == demo.ARCHIVE_ID:
        return redact(demo.saved_run())
    with run_lock:
        return safe_snapshot(get_run(run_id))


@app.post("/api/runs/{run_id}/form")
def answer_form(run_id: str, body: FormAnswer):
    with run_lock:
        run = get_run(run_id)
        try:
            return redact(run.submit(body.form_id, body.data))
        except SystemExit:
            raise HTTPException(503, "Open the platform to reconcile this form before trying again.") from None


@app.post("/api/runs/{run_id}/recover")
def recover(run_id: str, body: Recovery):
    reject_secrets(body.note)
    with run_lock:
        run = get_run(run_id)
        if isinstance(run, demo.Replay):
            return redact(run.recover(body.action, body.note))
        if body.action == "help":
            return safe_snapshot(run)
        raise HTTPException(409, "Follow the current workflow form or ask the lab operator to inspect the device.")
