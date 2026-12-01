"""Run approved Studio workflows and relay operator forms and results."""

import json
import os
import re
import sys
from datetime import UTC, datetime
from threading import Thread
from time import monotonic, sleep

from compiler import ROOT
from experiments import Conflict, now

PROMPT_PREFIX = "OPERATOR ACTION REQUIRED: "
SCORING_START = datetime(2026, 12, 1, 15, 15, tzinfo=UTC)


class ExperimentRunner:
    def __init__(self, pipeline):
        self.pipeline = pipeline
        self.store = pipeline.store

    def start(self, experiment_id, proposal_id, *, name=None):
        thread = self.store.detail(experiment_id)
        ready = "demo_ready" if self.pipeline.demo else "deployed"
        job = next((job for job in thread["agent_jobs"]
                    if job["proposal_id"] == proposal_id and job["status"] == ready), None)
        if job is None:
            raise Conflict("Der freigegebene Workflow muss zuerst bereitgestellt werden.")
        if not self.pipeline.demo and datetime.now(UTC) >= SCORING_START:
            raise Conflict("Das Event-Geräteset ist ab 16:15 Uhr Berliner Zeit für die Wertung reserviert.")
        run = self.store.create_run(experiment_id, {
            "proposal_id": proposal_id, "workflow_ref": job["workflow_slug"], "name": name,
        }, managed=True)
        Thread(target=self.run, args=(experiment_id, run), daemon=True, name=f"run-{run['id'][:8]}").start()
        return run

    def recover_interrupted(self):
        message = "Studio wurde während des Laufs neu gestartet."
        if not self.pipeline.demo:
            message += " Prüfe den Status in UniteLabs, bevor du erneut startest."
        timestamp = now()
        with self.store.connect(write=True) as db:
            interrupted = db.execute("""
                UPDATE runs SET status = 'failed', error = ?, finished_at = ?
                WHERE managed = 1 AND status IN ('scheduled', 'running', 'awaiting_input')
                RETURNING experiment_id
            """, (message, timestamp)).fetchall()
            for run in interrupted:
                self.store.touch(db, run["experiment_id"], timestamp)

    def run(self, experiment_id, run):
        run_id = run["id"]
        try:
            result = self.demo(experiment_id, run) if self.pipeline.demo else self.live(experiment_id, run)
            status = {"status": "completed", "result": result}
            if isinstance(result.get("passed"), bool):
                status["goal_met"] = result["passed"]
            completed = self.store.update_run(experiment_id, run_id, status)
        except (Exception, SystemExit) as error:
            message = str(error) if isinstance(error, RunIssue) else "Studio konnte den Lauf nicht weiterverfolgen. Prüfe den Laufstatus in UniteLabs."
            self.store.update_run(experiment_id, run_id, {"status": "failed", "error": message})
            return
        self.pipeline.follow_up(experiment_id, completed)

    def operator(self, experiment_id, run_id, prompt, schema, node_id=None, deadline=None):
        data = {"prompt": prompt, "input_schema": schema}
        if node_id:
            data["platform_node_id"] = node_id
        request = self.store.request_operator(experiment_id, run_id, data)
        deadline = deadline if deadline is not None else monotonic() + 3600
        while monotonic() < deadline:
            with self.store.connect() as db:
                row = db.execute("SELECT answer FROM operator_requests WHERE id = ?", (request["id"],)).fetchone()
            if row["answer"] is not None:
                return json.loads(row["answer"])
            sleep(.4)
        raise RunIssue("Die Operator-Eingabe ist abgelaufen.")

    def demo(self, experiment_id, run):
        run_id = run["id"]
        with self.store.connect() as db:
            proposal = self.store.proposal(db, experiment_id, run["proposal_id"])
        plan = proposal["plan"]
        self.store.update_run(experiment_id, run_id, {"status": "running"})
        confirmation = {"properties": {"confirmed": {"type": "boolean"}}, "required": ["confirmed"]}
        barcode_form = {"properties": {"barcode": {"type": "string", "minLength": 1}}, "required": ["barcode"]}
        prompts = []
        if plan["mix"]:
            prompts.append(("Bestätige das Einlegen der Demo-Platte auf dem BioShake.", confirmation))
        prompts.extend([
            ("Gib den Barcode der Demo-Platte für den Reader ein.", barcode_form),
            ("Bestätige die Entnahme der Demo-Platte aus dem Reader.", confirmation),
        ])
        barcode = None
        for instruction, schema in prompts:
            answer = self.operator(experiment_id, run_id, instruction, schema)
            if answer.get("confirmed") is False:
                raise RunIssue("Der Operator hat die Übergabe abgelehnt.")
            barcode = answer.get("barcode", barcode)
            self.store.update_run(experiment_id, run_id, {"status": "running"})
        threshold = plan["threshold"]
        readings = {
            f"{row}{col}": .006 if not proposal["based_on_run_id"] and row in "ABCD" and col <= 10 else .002
            for row in "ABCDEFGH" for col in range(1, 13)
        }
        result = {"synthetic": True, "protocol": "L1", "plate": barcode, "wavelength_nm": plan["nm"],
                  "readings": readings, "mean": sum(readings.values()) / len(readings)}
        if threshold is not None:
            above = [well for well, reading in readings.items() if reading > threshold]
            result.update(above_threshold=above, passed=not above)
        return result

    def live(self, experiment_id, run):
        from dotenv import dotenv_values, load_dotenv

        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from scripts.run import Api, TERMINAL, WAITING, display_name, find_workflow, logs_after

        load_dotenv(ROOT / ".env")
        team, devices = (os.environ.get(key, "").strip() for key in ("TEAM_NAME", "DEVICE_SET"))
        if not team or not re.fullmatch(r"sim-(?:[1-9]|10)", devices):
            raise RunIssue("Setze TEAM_NAME und das zugewiesene DEVICE_SET in .env.")
        event_url = dotenv_values(ROOT / ".env.example")["BASE_URL"]
        if os.environ.get("BASE_URL", "").rstrip("/") != event_url.rstrip("/"):
            raise RunIssue("Studio-Läufe verwenden den Event-Simulator.")
        api = Api()
        name = display_name(run["workflow_ref"])
        workflow_id = find_workflow(api, name)
        workflow = api.get(f"/workflows/{workflow_id}")
        if not {f"team:{team}", f"device-set:{devices}"}.issubset(workflow.get("tags") or ()):
            raise RunIssue("Das Deployment braucht das Team-Tag und das Tag des zugewiesenen Gerätesets.")
        if datetime.now(UTC) >= SCORING_START:
            raise RunIssue("Das Event-Geräteset ist für die Wertung reserviert.")
        platform_id = api.post(f"/workflows/{workflow_id}/runs", {"name": name, "parameters": {}})["id"]
        run_id = run["id"]
        path = f"/runs/{platform_id}"
        self.store.update_run(experiment_id, run_id, {"status": "scheduled", "platform_run_id": platform_id})
        seen, prompts, results = set(), [], []
        previous_status, since = None, monotonic()
        deadline = since + 7200
        while monotonic() < deadline:
            status = api.get(path)["status"]
            for line in logs_after(api, platform_id, seen):
                seen.add(line["id"])
                message = line["message"]
                if message.startswith(PROMPT_PREFIX):
                    prompts.append(message.removeprefix(PROMPT_PREFIX))
                if message.startswith("RESULT "):
                    results.append(json.loads(message.removeprefix("RESULT ")))
            if status != previous_status:
                since, previous_status = monotonic(), status
                if status == "RUNNING":
                    self.store.update_run(experiment_id, run_id, {"status": "running"})
            if status in TERMINAL:
                if status != "COMPLETED":
                    raise RunIssue(f"Der Plattformlauf endete mit Status {status}.")
                if len(results) == 1 and isinstance(results[0], dict):
                    return results[0]
                if monotonic() - since >= 15:
                    raise RunIssue("Der Plattformlauf hat kein eindeutiges RESULT-Objekt geliefert.")
            if status in WAITING:
                forms = api.get(f"{path}/status").get("input") or {}
                if len(forms) == 1 and prompts:
                    node_id, form = next(iter(forms.items()))
                    answer = self.operator(experiment_id, run_id, prompts.pop(0), form.get("schema") or {}, node_id,
                                           deadline=min(deadline, since + 3600))
                    current_forms = api.get(f"{path}/status").get("input") or {}
                    if current_forms != forms or api.get(path)["status"] not in WAITING:
                        raise RunIssue("Das Operator-Formular hat sich auf UniteLabs geändert.")
                    api.post(f"{path}/status", {"status": "RUNNING", "data": {node_id: answer}})
                    self.store.update_run(experiment_id, run_id, {"status": "running"})
                    since = monotonic()
                elif monotonic() - since >= 20:
                    raise RunIssue("Die Operator-Pause hat kein eindeutiges Formular. Prüfe den Lauf in UniteLabs.")
            sleep(2)
        raise RunIssue("Die Laufbeobachtung ist abgelaufen. Prüfe den Status in UniteLabs.")


class RunIssue(ValueError):
    """A run error suitable for showing in Studio."""
