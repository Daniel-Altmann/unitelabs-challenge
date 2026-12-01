"""Translate approved Studio protocols and deploy their isolated workflows."""

import json
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from threading import Thread
from time import sleep
from uuid import uuid4

from compiler import ROOT, generate
from experiments import Conflict, now, record, text_field

UV_PYTHON = ("uv", "run", "--project", "w01-hello-world", "--env-file", ".env", "python")
DEMO_PLAN = {"questions": [], "mix": {"rpm": 500, "seconds": 60}, "nm": 492,
             "threshold": 0.005, "wells": "full", "transport": "operator"}
ERRORS = {
    "planning": "Die Planung ist fehlgeschlagen. Prüfe den API-Schlüssel, die Geräte und das Protokoll.",
    "building": "Das Workflow-Paket konnte nicht erzeugt werden.",
    "checking": "Der Workflow hat die lokale Prüfung nicht bestanden.",
    "deploying": "Deployment nicht bestätigt. Prüfe zuerst in UniteLabs, ob der Workflow angelegt wurde.",
}


class PlanningIssue(ValueError):
    """A clarification returned by the protocol planner."""


class ExperimentPipeline:
    def __init__(self, store, *, demo=False, model="gpt-5-mini"):
        self.store = store
        self.demo = demo
        self.model = model

    def start(self, experiment_id, data=None, *, automatic=False):
        data = data or {}
        parent = text_field(data, "based_on_run_id") if "based_on_run_id" in data else None
        feedback = text_field(data, "feedback") if "feedback" in data else None
        job_id = uuid4().hex
        with self.store.connect(write=True) as db:
            self.store.experiment(db, experiment_id, open_only=True)
            timestamp = now()
            if feedback and not parent and not db.execute("""
                SELECT 1 FROM agent_jobs WHERE experiment_id = ? AND based_on_run_id IS NULL
                AND status = 'needs_input' ORDER BY created_at DESC LIMIT 1
            """, (experiment_id,)).fetchone():
                raise Conflict("Der Agent hat keine offene Rückfrage zum ersten Entwurf.")
            if parent:
                run = self.store.run_record(db, experiment_id, parent)
                if run["status"] != "completed":
                    raise Conflict("Ein Folgeversuch braucht einen abgeschlossenen Lauf.")
                if automatic and db.execute(
                    "SELECT 1 FROM agent_jobs WHERE experiment_id = ? AND based_on_run_id = ?",
                    (experiment_id, parent),
                ).fetchone():
                    return None
            if feedback and parent:
                db.execute("""
                    UPDATE agent_jobs SET status = 'rejected', updated_at = ?
                    WHERE experiment_id = ? AND based_on_run_id = ? AND status = 'review'
                """, (timestamp, experiment_id, parent))
                db.execute("""
                    UPDATE proposals SET status = 'rejected', decided_at = ?, decided_by = 'Studio', decision_note = ?
                    WHERE experiment_id = ? AND based_on_run_id = ? AND source = 'agent' AND status = 'pending'
                """, (timestamp, "Überarbeitung mit Feedback angefragt.", experiment_id, parent))
            try:
                db.execute("""
                    INSERT INTO agent_jobs (id, experiment_id, status, created_at, updated_at, based_on_run_id, feedback)
                    VALUES (?, ?, 'planning', ?, ?, ?, ?)
                """, (job_id, experiment_id, timestamp, timestamp, parent, feedback))
            except sqlite3.IntegrityError as error:
                raise Conflict("Für dieses Experiment läuft bereits eine Planung oder Freigabe.") from error
            self.store.touch(db, experiment_id, timestamp)
            job = record(db.execute("SELECT * FROM agent_jobs WHERE id = ?", (job_id,)).fetchone())
        self.launch(job, self.plan)
        return job

    def recover_interrupted(self):
        with self.store.connect(write=True) as db:
            timestamp = now()
            interrupted = db.execute("""
                UPDATE agent_jobs SET failed_stage = status, status = 'failed', updated_at = ?,
                    error = CASE WHEN status = 'deploying' THEN ? ELSE ? END
                WHERE status IN ('planning', 'building', 'checking', 'deploying') RETURNING experiment_id
            """, (timestamp, ERRORS["deploying"], "Der Server wurde neu gestartet. Starte den Agenten erneut.")).fetchall()
            for job in interrupted:
                self.store.touch(db, job["experiment_id"], timestamp)

    def consider_deploy(self, experiment_id, proposal_id):
        with self.store.connect() as db:
            job = db.execute("""
                SELECT * FROM agent_jobs WHERE experiment_id = ? AND proposal_id = ? AND status = 'building'
            """, (experiment_id, proposal_id)).fetchone()
        if job:
            self.launch(record(job), self.deploy)

    def launch(self, job, operation):
        Thread(target=self.run, args=(job, operation), daemon=True, name=f"studio-{job['id'][:8]}").start()

    def run(self, job, operation):
        audit = ROOT / ".weekend-runs" / "studio" / job["id"]
        try:
            audit.mkdir(parents=True, exist_ok=True)
            operation(job, audit)
        except Exception as error:
            with self.store.connect(write=True) as db:
                status = db.execute("SELECT status FROM agent_jobs WHERE id = ?", (job["id"],)).fetchone()["status"]
                message = str(error) if isinstance(error, PlanningIssue) else ERRORS.get(status, "Agent-Auftrag fehlgeschlagen.")
                timestamp = now()
                db.execute("""
                    UPDATE agent_jobs SET status = 'failed', failed_stage = ?, error = ?, updated_at = ? WHERE id = ?
                """, (status, message, timestamp, job["id"]))
                self.store.touch(db, job["experiment_id"], timestamp)

    def update(self, job, status, *, slug=None, name=None):
        timestamp = now()
        with self.store.connect(write=True) as db:
            db.execute("""
                UPDATE agent_jobs SET status = ?, updated_at = ?, workflow_slug = COALESCE(?, workflow_slug),
                    workflow_name = COALESCE(?, workflow_name) WHERE id = ?
            """, (status, timestamp, slug, name, job["id"]))
            self.store.touch(db, job["experiment_id"], timestamp)

    def plan(self, job, audit):
        experiment = self.store.detail(job["experiment_id"])
        review = {key: experiment[key] for key in ("goal", "success_criterion")}
        parent = job["based_on_run_id"]
        review["clarifications"] = [
            {"reply": previous["feedback"], "issues": previous["planning_issues"]}
            for previous in experiment["agent_jobs"]
            if previous["id"] != job["id"] and previous["based_on_run_id"] == parent
            and previous["planning_issues"]
        ]
        if job["feedback"]:
            review["feedback"] = job["feedback"]
        if parent:
            run = next(item for item in experiment["runs"] if item["id"] == parent)
            previous = next(item for item in experiment["proposals"] if item["id"] == run["proposal_id"])
            review.update(previous_plan=previous["plan"], result=run["result"], goal_met=run["goal_met"],
                          feedback=job["feedback"])
        closing = review.get("goal_met") is True
        if self.demo:
            sleep(1.1)
            plan = DEMO_PLAN.copy()
            summary = "Demo-Workflow · Platte mischen und messen"
            rationale = "Der Demo-Lauf misst alle Wells bei 492 nm und vergleicht sie mit 0,005 OD."
            if closing:
                plan = {}
                summary = "Experiment abschließen"
                rationale = "Der letzte Demo-Lauf erfüllt das Erfolgskriterium. Prüfe das Ergebnis vor dem Abschluss."
            elif parent:
                plan.update({key: value for key, value in review["previous_plan"].items() if key in plan})
                count = run["result"].get("above_threshold_count", len(run["result"].get("above_threshold", [])))
                summary = "Saubere Kontrollplatte mit denselben Einstellungen messen"
                rationale = (f"Im vorherigen Demo-Lauf lagen {count} Wells über dem Grenzwert. "
                             "Lade für den Vergleich eine separat vorbereitete, saubere Kontrollplatte. "
                             "Messmethode und Grenzwert bleiben gleich.")
                if job["feedback"]:
                    rationale += f" Operator-Hinweis für die Vorbereitung: {job['feedback']}"
        else:
            (audit / "protocol.md").write_text(experiment["protocol"], encoding="utf-8")
            (audit / "review.json").write_text(json.dumps(review), encoding="utf-8")
            try:
                self.command(*UV_PYTHON, "weekend/experiment_pipeline.py", str(audit), self.model)
            except subprocess.CalledProcessError:
                issue = audit / "clarification.txt"
                if issue.exists():
                    raise PlanningIssue(issue.read_text(encoding="utf-8")) from None
                raise
            output = json.loads((audit / "proposal.json").read_text(encoding="utf-8"))
            if issues := output.get("issues"):
                timestamp = now()
                with self.store.connect(write=True) as db:
                    db.execute("""
                        UPDATE agent_jobs SET status = 'needs_input', planning_issues = ?, updated_at = ? WHERE id = ?
                    """, (json.dumps(issues), timestamp, job["id"]))
                    self.store.touch(db, experiment["id"], timestamp)
                return
            plan, summary, rationale = (output[key] for key in ("plan", "summary", "rationale"))
        data = {
            "summary": summary, "rationale": rationale, "plan": plan, "source": "agent",
            "action": "finish" if closing else "run_again",
        }
        if parent:
            data["based_on_run_id"] = parent
        self.store.add_proposal(experiment["id"], data, agent_job_id=job["id"])

    def follow_up(self, experiment_id, run):
        if run["status"] == "completed":
            try:
                self.start(experiment_id, {"based_on_run_id": run["id"]}, automatic=True)
            except Conflict:
                # A concurrent planning job can be reviewed before requesting a follow-up manually.
                pass

    def deploy(self, job, audit):
        experiment = self.store.detail(job["experiment_id"])
        proposal = next(item for item in experiment["proposals"] if item["id"] == job["proposal_id"])
        if proposal["status"] != "approved":
            raise Conflict("Deployments require an approved plan")
        slug = f"w90-studio-{job['id'][:12]}"
        name = f"Studio {job['id'][:12]}"
        output_root = audit if self.demo else ROOT
        if self.demo:
            sleep(.9)
        workflow = generate(proposal["plan"], None if "operations" in proposal["plan"] else 1,
                            output_root, slug=slug, display_name=name)
        self.update(job, "checking", slug=slug, name=name)
        if self.demo:
            sleep(.9)
            for source in (workflow / "src").rglob("*.py"):
                compile(source.read_bytes(), str(source), "exec")
            self.update(job, "demo_ready")
            return
        self.command(*UV_PYTHON, "weekend/verify.py", slug)
        self.command(*UV_PYTHON, "weekend/inventory.py", str(workflow))
        if datetime.now(UTC) >= datetime(2026, 12, 1, 15, 15, tzinfo=UTC):
            raise PlanningIssue("Das Event-Geräteset ist ab 16:15 Uhr Berliner Zeit für die Wertung reserviert.")
        self.update(job, "deploying")
        self.command("uv", "run", "scripts/deploy.py", slug)
        self.update(job, "deployed")

    @staticmethod
    def command(*args):
        subprocess.run(args, cwd=ROOT, capture_output=True, check=True, timeout=240)


if __name__ == "__main__":
    from agent import propose

    audit_dir = Path(sys.argv[1])
    owner = json.loads((ROOT / "weekend/event.json").read_text(encoding="utf-8"))["openai_key_owner"]
    protocol = (audit_dir / "protocol.md").read_text(encoding="utf-8")
    try:
        review = json.loads((audit_dir / "review.json").read_text(encoding="utf-8"))
        propose(protocol, None, owner, sys.argv[2], audit_dir, review=review, general=True)
    except ValueError as error:
        (audit_dir / "clarification.txt").write_text(str(error)[:600], encoding="utf-8")
        raise SystemExit(1) from error
