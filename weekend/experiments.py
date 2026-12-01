"""Persist experiment threads and enforce their lifecycle in SQLite."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

SCHEMA = """
CREATE TABLE IF NOT EXISTS experiments (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    goal TEXT NOT NULL,
    success_criterion TEXT NOT NULL,
    protocol TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    closed_at TEXT
);
CREATE TABLE IF NOT EXISTS proposals (
    id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL REFERENCES experiments(id),
    based_on_run_id TEXT REFERENCES runs(id),
    summary TEXT NOT NULL,
    rationale TEXT NOT NULL,
    plan TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('human', 'agent')),
    action TEXT NOT NULL DEFAULT 'run_again',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    decided_at TEXT,
    decided_by TEXT,
    decision_note TEXT
);
CREATE INDEX IF NOT EXISTS proposals_by_experiment ON proposals(experiment_id, created_at);
CREATE TABLE IF NOT EXISTS proposal_comments (
    id TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL REFERENCES proposals(id),
    actor TEXT NOT NULL,
    comment TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS comments_by_proposal ON proposal_comments(proposal_id, created_at);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL REFERENCES experiments(id),
    proposal_id TEXT NOT NULL REFERENCES proposals(id),
    name TEXT,
    workflow_ref TEXT NOT NULL,
    platform_run_id TEXT UNIQUE,
    managed INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'scheduled',
    result TEXT,
    goal_met INTEGER,
    error TEXT,
    created_at TEXT NOT NULL,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS runs_by_experiment ON runs(experiment_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_run_per_experiment ON runs(experiment_id)
    WHERE status IN ('scheduled', 'running', 'awaiting_input');
CREATE TABLE IF NOT EXISTS operator_requests (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    platform_node_id TEXT,
    prompt TEXT NOT NULL,
    input_schema TEXT NOT NULL,
    created_at TEXT NOT NULL,
    answer TEXT,
    answered_at TEXT,
    answered_by TEXT,
    answer_source TEXT CHECK (answer_source IN ('human', 'demo'))
);
CREATE INDEX IF NOT EXISTS requests_by_run ON operator_requests(run_id, created_at);
CREATE TABLE IF NOT EXISTS agent_jobs (
    id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL REFERENCES experiments(id),
    proposal_id TEXT UNIQUE REFERENCES proposals(id),
    based_on_run_id TEXT REFERENCES runs(id),
    feedback TEXT,
    planning_issues TEXT,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    workflow_slug TEXT,
    workflow_name TEXT,
    failed_stage TEXT,
    error TEXT
);
CREATE INDEX IF NOT EXISTS jobs_by_experiment ON agent_jobs(experiment_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_agent_job ON agent_jobs(experiment_id)
    WHERE status IN ('planning', 'review', 'building', 'checking', 'deploying');
"""


class NotFound(ValueError):
    """The requested record does not exist in this experiment."""


class Conflict(ValueError):
    """The requested transition is invalid for the current state."""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def text_field(data: dict, key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value.strip()


def object_field(data: dict, key: str) -> dict:
    value = data.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"{key} must be an object")
    return value


def run_name(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value.strip()) > 100:
        raise ValueError("Der Laufname darf höchstens 100 Zeichen lang sein.")
    return value.strip() or None


def record(row: sqlite3.Row) -> dict:
    item = dict(row)
    for key in ("plan", "result", "input_schema", "answer", "planning_issues"):
        if item.get(key) is not None:
            item[key] = json.loads(item[key])
    if item.get("goal_met") is not None:
        item["goal_met"] = bool(item["goal_met"])
    return item


def validate_operator_answer(schema: dict, answer: dict) -> None:
    properties = schema.get("properties", {})
    unknown = answer.keys() - properties.keys()
    missing = set(schema.get("required", [])) - answer.keys()
    if unknown or missing:
        raise ValueError(f"Unknown answer fields: {sorted(unknown)}. Missing fields: {sorted(missing)}")
    types = {
        "boolean": (bool,), "string": (str,), "integer": (int,), "number": (int, float),
        "object": (dict,), "array": (list,), "null": (type(None),),
    }
    for key, value in answer.items():
        specification = properties[key]
        field_type = specification.get("type")
        if isinstance(field_type, str) and field_type in types and type(value) not in types[field_type]:
            raise ValueError(f"{key} must have type {field_type}")
        if "enum" in specification and value not in specification["enum"]:
            raise ValueError(f"{key} must be one of the allowed values")


class ExperimentStore:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(SCHEMA)
        with self.connect(write=True) as db:
            for table, column, definition in (
                ("runs", "managed", "INTEGER NOT NULL DEFAULT 0"),
                ("runs", "name", "TEXT"),
                ("proposals", "action", "TEXT NOT NULL DEFAULT 'run_again'"),
                ("agent_jobs", "based_on_run_id", "TEXT REFERENCES runs(id)"),
                ("agent_jobs", "feedback", "TEXT"),
                ("agent_jobs", "planning_issues", "TEXT"),
            ):
                if column not in {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    @contextmanager
    def connect(self, *, write: bool = False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        finally:
            db.close()

    def list_experiments(self) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("""
                SELECT e.id, e.title, e.goal, e.success_criterion, e.created_at, e.updated_at, e.closed_at,
                    (SELECT COUNT(*) FROM runs WHERE experiment_id = e.id) AS run_count,
                    (SELECT status FROM runs WHERE experiment_id = e.id
                        ORDER BY created_at DESC LIMIT 1) AS latest_run_status,
                    (SELECT COUNT(*) FROM proposals WHERE experiment_id = e.id AND status = 'pending')
                        AS pending_proposals
                FROM experiments e ORDER BY e.updated_at DESC, e.id
            """)
            return [record(row) for row in rows]

    def detail(self, experiment_id: str) -> dict:
        with self.connect() as db:
            experiment = self.experiment(db, experiment_id)
            experiment["proposals"] = [record(row) for row in db.execute(
                "SELECT * FROM proposals WHERE experiment_id = ? ORDER BY created_at, id", (experiment_id,),
            )]
            proposals_by_id = {proposal["id"]: proposal for proposal in experiment["proposals"]}
            for proposal in proposals_by_id.values():
                proposal["comments"] = []
            for row in db.execute("""
                SELECT c.* FROM proposal_comments c JOIN proposals p ON c.proposal_id = p.id
                WHERE p.experiment_id = ? ORDER BY c.created_at, c.id
            """, (experiment_id,)):
                proposals_by_id[row["proposal_id"]]["comments"].append(record(row))
            experiment["runs"] = [record(row) for row in db.execute(
                "SELECT * FROM runs WHERE experiment_id = ? ORDER BY created_at, id", (experiment_id,),
            )]
            experiment["agent_jobs"] = [record(row) for row in db.execute(
                "SELECT * FROM agent_jobs WHERE experiment_id = ? ORDER BY created_at, id", (experiment_id,),
            )]
            runs_by_id = {run["id"]: run for run in experiment["runs"]}
            for run in runs_by_id.values():
                run["operator_requests"] = []
            for row in db.execute("""
                SELECT o.* FROM operator_requests o JOIN runs r ON o.run_id = r.id
                WHERE r.experiment_id = ? ORDER BY o.created_at, o.id
            """, (experiment_id,)):
                runs_by_id[row["run_id"]]["operator_requests"].append(record(row))
            return experiment

    @staticmethod
    def experiment(db, experiment_id, *, open_only=False) -> dict:
        row = db.execute("SELECT * FROM experiments WHERE id = ?", (experiment_id,)).fetchone()
        if row is None:
            raise NotFound("Experiment not found")
        if open_only and row["closed_at"]:
            raise Conflict("Experiment is closed")
        return record(row)

    @staticmethod
    def proposal(db, experiment_id, proposal_id) -> dict:
        row = db.execute(
            "SELECT * FROM proposals WHERE experiment_id = ? AND id = ?", (experiment_id, proposal_id),
        ).fetchone()
        if row is None:
            raise NotFound("Proposal not found")
        return record(row)

    @staticmethod
    def run_record(db, experiment_id, run_id) -> dict:
        row = db.execute(
            "SELECT * FROM runs WHERE experiment_id = ? AND id = ?", (experiment_id, run_id),
        ).fetchone()
        if row is None:
            raise NotFound("Run not found")
        return record(row)

    @staticmethod
    def touch(db, experiment_id, timestamp):
        db.execute("UPDATE experiments SET updated_at = ? WHERE id = ?", (timestamp, experiment_id))

    def create_experiment(self, data: dict) -> dict:
        fields = ("title", "goal", "success_criterion", "protocol")
        values = [text_field(data, field) for field in fields]
        experiment_id = uuid4().hex
        with self.connect(write=True) as db:
            timestamp = now()
            db.execute("""
                INSERT INTO experiments (id, title, goal, success_criterion, protocol, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (experiment_id, *values, timestamp, timestamp))
        return self.detail(experiment_id)

    def add_proposal(self, experiment_id: str, data: dict, *, agent_job_id: str | None = None) -> dict:
        summary, rationale = (text_field(data, key) for key in ("summary", "rationale"))
        plan = object_field(data, "plan")
        source = text_field(data, "source")
        if source not in {"agent", "human"}:
            raise ValueError("source must be agent or human")
        parent = text_field(data, "based_on_run_id") if "based_on_run_id" in data else None
        action = data.get("action", "run_again")
        if action not in ("run_again", "finish") or (action == "finish" and (not parent or plan)):
            raise ValueError("Invalid recommendation action")
        proposal_id = uuid4().hex
        with self.connect(write=True) as db:
            timestamp = now()
            self.experiment(db, experiment_id, open_only=True)
            if parent and self.run_record(db, experiment_id, parent)["status"] != "completed":
                raise Conflict("A follow-up proposal must reference a completed run")
            db.execute("""
                INSERT INTO proposals (id, experiment_id, based_on_run_id, summary, rationale, plan, source, action, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (proposal_id, experiment_id, parent, summary, rationale, json.dumps(plan), source, action, timestamp))
            if agent_job_id:
                updated = db.execute("""
                    UPDATE agent_jobs SET status = 'review', proposal_id = ?, updated_at = ?
                    WHERE id = ? AND experiment_id = ? AND status = 'planning'
                """, (proposal_id, timestamp, agent_job_id, experiment_id))
                if updated.rowcount != 1:
                    raise Conflict("Agent job is no longer planning")
            self.touch(db, experiment_id, timestamp)
            return self.proposal(db, experiment_id, proposal_id)

    def comment_on_proposal(self, experiment_id: str, proposal_id: str, data: dict) -> dict:
        actor, comment = (text_field(data, key) for key in ("actor", "comment"))
        comment_id = uuid4().hex
        with self.connect(write=True) as db:
            self.proposal(db, experiment_id, proposal_id)
            timestamp = now()
            db.execute("""
                INSERT INTO proposal_comments (id, proposal_id, actor, comment, created_at) VALUES (?, ?, ?, ?, ?)
            """, (comment_id, proposal_id, actor, comment, timestamp))
            self.touch(db, experiment_id, timestamp)
        return dict(id=comment_id, proposal_id=proposal_id, actor=actor, comment=comment, created_at=timestamp)

    def decide(self, experiment_id: str, proposal_id: str, data: dict) -> dict:
        decision, actor = (text_field(data, key) for key in ("decision", "actor"))
        if decision not in {"approved", "rejected"}:
            raise ValueError("decision must be approved or rejected")
        note = text_field(data, "note") if "note" in data else None
        with self.connect(write=True) as db:
            timestamp = now()
            self.experiment(db, experiment_id, open_only=True)
            proposal = self.proposal(db, experiment_id, proposal_id)
            if proposal["status"] != "pending":
                raise Conflict("Proposal already has a decision")
            closing = decision == "approved" and proposal["action"] == "finish"
            if closing and db.execute("""
                SELECT 1 FROM runs WHERE experiment_id = ? AND status IN ('scheduled', 'running', 'awaiting_input')
            """, (experiment_id,)).fetchone():
                raise Conflict("Finish the active run before closing this experiment")
            if closing and db.execute("""
                SELECT 1 FROM agent_jobs WHERE experiment_id = ? AND status IN ('planning', 'building', 'checking', 'deploying')
            """, (experiment_id,)).fetchone():
                raise Conflict("Wait for the agent before closing this experiment")
            db.execute("""
                UPDATE proposals SET status = ?, decided_at = ?, decided_by = ?, decision_note = ? WHERE id = ?
            """, (decision, timestamp, actor, note, proposal_id))
            job_status = "rejected" if decision == "rejected" else "accepted" if closing else "building"
            db.execute("""
                UPDATE agent_jobs SET status = ?, updated_at = ? WHERE proposal_id = ? AND status = 'review'
            """, (job_status, timestamp, proposal_id))
            if closing:
                db.execute("UPDATE experiments SET closed_at = ? WHERE id = ?", (timestamp, experiment_id))
            self.touch(db, experiment_id, timestamp)
            return self.proposal(db, experiment_id, proposal_id)

    def create_run(self, experiment_id: str, data: dict, *, managed: bool = False) -> dict:
        proposal_id, workflow_ref = (text_field(data, key) for key in ("proposal_id", "workflow_ref"))
        name = run_name(data.get("name"))
        platform_id = text_field(data, "platform_run_id") if "platform_run_id" in data else None
        run_id = uuid4().hex
        with self.connect(write=True) as db:
            timestamp = now()
            self.experiment(db, experiment_id, open_only=True)
            proposal = self.proposal(db, experiment_id, proposal_id)
            if proposal["status"] != "approved" or proposal["action"] != "run_again":
                raise Conflict("A run requires an approved proposal")
            try:
                db.execute("""
                    INSERT INTO runs (id, experiment_id, proposal_id, name, workflow_ref, platform_run_id, managed, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (run_id, experiment_id, proposal_id, name, workflow_ref, platform_id, managed, timestamp))
            except sqlite3.IntegrityError as error:
                raise Conflict("This experiment already has an active run or this platform run is registered") from error
            self.touch(db, experiment_id, timestamp)
            return self.run_record(db, experiment_id, run_id)

    def rename_run(self, experiment_id: str, run_id: str, data: dict) -> dict:
        if "name" not in data:
            raise ValueError("Gib einen Namen ein oder lass das Feld leer.")
        name = run_name(data["name"])
        with self.connect(write=True) as db:
            run = self.run_record(db, experiment_id, run_id)
            if run["name"] != name:
                db.execute("UPDATE runs SET name = ? WHERE id = ?", (name, run_id))
                self.touch(db, experiment_id, now())
                run["name"] = name
            return run

    def update_run(self, experiment_id: str, run_id: str, data: dict) -> dict:
        status = text_field(data, "status")
        terminal = status in {"completed", "failed", "cancelled"}
        if status not in {"scheduled", "running"} and not terminal:
            raise ValueError("status must be scheduled, running, completed, failed or cancelled")
        result = object_field(data, "result") if status == "completed" else None
        goal_met = data.get("goal_met")
        if goal_met is not None and (status != "completed" or type(goal_met) is not bool):
            raise ValueError("goal_met must be a boolean on a completed run")
        error = text_field(data, "error") if status == "failed" else None
        platform_id = text_field(data, "platform_run_id") if "platform_run_id" in data else None
        with self.connect(write=True) as db:
            timestamp = now()
            run = self.run_record(db, experiment_id, run_id)
            if run["status"] in {"completed", "failed", "cancelled"}:
                raise Conflict("Run is already finished")
            if status == "scheduled" and run["status"] != "scheduled":
                raise Conflict("Only a scheduled run can be updated to scheduled")
            if platform_id and run["platform_run_id"] not in {None, platform_id}:
                raise Conflict("Run is already linked to a different platform run")
            if platform_id and db.execute(
                "SELECT 1 FROM runs WHERE platform_run_id = ? AND id != ?", (platform_id, run_id),
            ).fetchone():
                raise Conflict("This platform run is already registered")
            if run["status"] == "awaiting_input" and status in {"running", "completed"} and db.execute(
                "SELECT 1 FROM operator_requests WHERE run_id = ? AND answered_at IS NULL", (run_id,),
            ).fetchone():
                raise Conflict("The operator request still needs an answer")
            db.execute("""
                UPDATE runs SET status = ?, result = ?, goal_met = ?, error = ?, finished_at = ?,
                    platform_run_id = COALESCE(platform_run_id, ?) WHERE id = ?
            """, (status, json.dumps(result) if result is not None else None, goal_met, error,
                  timestamp if terminal else None, platform_id, run_id))
            self.touch(db, experiment_id, timestamp)
            return self.run_record(db, experiment_id, run_id)

    def request_operator(self, experiment_id: str, run_id: str, data: dict) -> dict:
        prompt = text_field(data, "prompt")
        platform_node = text_field(data, "platform_node_id") if "platform_node_id" in data else None
        schema = object_field(data, "input_schema")
        properties = schema.get("properties")
        required = schema.get("required", [])
        if not isinstance(properties, dict) or not all(isinstance(spec, dict) for spec in properties.values()):
            raise ValueError("input_schema must have a properties object with field specifications")
        if any("enum" in spec and not isinstance(spec["enum"], list) for spec in properties.values()):
            raise ValueError("input_schema enum values must be arrays")
        if not isinstance(required, list) or not all(isinstance(key, str) and key in properties for key in required):
            raise ValueError("input_schema.required must list known field names")
        request_id = uuid4().hex
        with self.connect(write=True) as db:
            timestamp = now()
            if self.run_record(db, experiment_id, run_id)["status"] not in {"scheduled", "running"}:
                raise Conflict("Only a scheduled or running run can request operator input")
            db.execute("""
                INSERT INTO operator_requests (id, run_id, platform_node_id, prompt, input_schema, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (request_id, run_id, platform_node, prompt, json.dumps(schema), timestamp))
            db.execute("UPDATE runs SET status = 'awaiting_input' WHERE id = ?", (run_id,))
            self.touch(db, experiment_id, timestamp)
            return record(db.execute("SELECT * FROM operator_requests WHERE id = ?", (request_id,)).fetchone())

    def answer_operator(self, experiment_id: str, run_id: str, request_id: str, data: dict) -> dict:
        answer = object_field(data, "answer")
        actor, source = (text_field(data, key) for key in ("actor", "source"))
        if source not in {"human", "demo"}:
            raise ValueError("source must be human or demo")
        if source == "demo" and "completed" in answer:
            raise ValueError("Only a human may answer a device recovery prompt")
        with self.connect(write=True) as db:
            timestamp = now()
            run = self.run_record(db, experiment_id, run_id)
            row = db.execute("SELECT * FROM operator_requests WHERE run_id = ? AND id = ?", (run_id, request_id)).fetchone()
            if row is None:
                raise NotFound("Operator request not found")
            request = record(row)
            if run["status"] != "awaiting_input" or request["answered_at"]:
                raise Conflict("Operator request is no longer open")
            validate_operator_answer(request["input_schema"], answer)
            db.execute("""
                UPDATE operator_requests SET answer = ?, answered_by = ?, answer_source = ?, answered_at = ? WHERE id = ?
            """, (json.dumps(answer), actor, source, timestamp, request_id))
            self.touch(db, experiment_id, timestamp)
            return record(db.execute("SELECT * FROM operator_requests WHERE id = ?", (request_id,)).fetchone())

    def close(self, experiment_id: str) -> dict:
        with self.connect(write=True) as db:
            timestamp = now()
            self.experiment(db, experiment_id, open_only=True)
            if db.execute("""
                SELECT 1 FROM runs WHERE experiment_id = ? AND status IN ('scheduled', 'running', 'awaiting_input')
            """, (experiment_id,)).fetchone():
                raise Conflict("Finish the active run before closing this experiment")
            if db.execute("""
                SELECT 1 FROM agent_jobs WHERE experiment_id = ? AND status IN ('planning', 'building', 'checking', 'deploying')
            """, (experiment_id,)).fetchone():
                raise Conflict("Wait for the agent before closing this experiment")
            db.execute("UPDATE experiments SET closed_at = ?, updated_at = ? WHERE id = ?",
                       (timestamp, timestamp, experiment_id))
            return self.experiment(db, experiment_id)
