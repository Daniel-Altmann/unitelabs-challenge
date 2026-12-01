"""Use the Studio plan store and its team-bound simulation runner in process."""
import re

import cell_plans
import cell_protocol
import live


class BridgeError(RuntimeError):
    """The adapter could not identify or read the requested prepared run."""


class StudioBridge:
    url = ""

    def config(self):
        block = live.availability()
        return {
            "studio_available": True, "sim7_available": not block,
            "example_studio": cell_protocol.EXAMPLE,
            "sim7_detail": block or (
                "Der Event-Zugang für sim-7 ist lokal konfiguriert. "
                "Der Gerätestatus wird beim Workcell-Lauf ermittelt."
            ),
        }

    def prepare(self, effective_source, iteration):
        plan = cell_plans.prepare(effective_source, iteration.get("barcode"))
        steps = [{**frame, "lane": frame["device"], "action": frame["description"],
                  "destination": frame["target"]} for frame in plan["frames"]]
        return {**plan, "steps": steps}

    def _read(self, plan_id, refresh=False):
        if not isinstance(plan_id, str) or not re.fullmatch(r"[a-f0-9]{32}", plan_id):
            raise BridgeError("Ungültige Studio-Plan-ID.")
        return self._status(live.status(plan_id, refresh=refresh))

    def submit(self, plan_id):
        # Only send new, prepared Level 4 plans. A reconciled run is never deployed twice.
        snapshot = self._read(plan_id)
        if snapshot["studio_status"] == "preview":
            try:
                live.start(plan_id, reviewed=True)
            except ValueError as error:
                # The Studio transaction commits dispatch before it starts a worker.
                # On a synchronous rejection an unchanged preview never reached it.
                snapshot = self._read(plan_id)
                if snapshot["studio_status"] == "preview":
                    snapshot.update(state="failed", error=str(error), message=str(error))
                return snapshot
            return self._read(plan_id)
        return snapshot

    def status(self, plan_id):
        return self._read(plan_id, refresh=True)

    @staticmethod
    def _status(data):
        if data.get("workflow") != cell_plans.WORKFLOW:
            raise BridgeError("Der Studio-Lauf gehört nicht zum vorbereiteten Level-4-Workflow.")
        if data.get("refresh_error"):
            raise BridgeError("Der Live-Status ist derzeit nicht erreichbar. Die Run-ID bleibt dem Plan zugeordnet.")
        value = data.get("status")
        detail = data.get("detail", "")
        if not isinstance(detail, str):
            raise BridgeError("Studio meldet einen ungültigen Status.")
        if value in ("dispatch", "submitted"):
            waiting = (data.get("form") or data.get("remote_status") in ("PAUSED", "AWAITING_INPUT")
                       or detail in ("Workcell: PAUSED", "Workcell: AWAITING_INPUT"))
            state = "waiting" if waiting else "running"
        elif value == "completed":
            state = "completed"
        elif value in ("failed", "cancelled", "crashed", "deploy_error"):
            state = "failed"
        elif value in ("preview", "unknown"):
            state = "attention"
        else:
            raise BridgeError("Studio meldet einen unbekannten Laufstatus.")
        snapshot = {"state": state, "studio_status": value, "detail": detail, "message": detail}
        run = data.get("run")
        if isinstance(run, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,160}", run):
            snapshot["run"] = snapshot["remote_run_id"] = run
        form = data.get("form")
        if isinstance(form, dict) and form.get("field") in ("confirmed", "barcode"):
            snapshot["form"] = {k: form[k] for k in ("node", "field", "prompt") if isinstance(form.get(k), str)}
        if state == "waiting":
            prompt = snapshot.get("form", {}).get("prompt", "")
            snapshot["message"] = "Bedienereingabe in Workcell Studio erforderlich." + (" " + prompt if prompt else "")
        progress = data.get("progress")
        if isinstance(progress, dict):
            index, total = progress.get("index"), progress.get("total")
            if (type(index) is int and type(total) is int and 1 <= index <= total
                    and progress.get("state") in ("started", "done")
                    and all(isinstance(progress.get(k), str) and progress[k] for k in ("kind","device"))):
                snapshot["progress"] = {k: progress[k] for k in ("index","total","kind","device","state")}
        if state == "completed" and isinstance(data.get("result"), dict):
            result = data["result"]
            snapshot["result"] = {k: result[k] for k in ("protocol", "plate", "history", "readings", "mean") if k in result}
        if state == "failed":
            snapshot["error"] = data.get("detail") or "Der Studio-Lauf ist fehlgeschlagen."
        return snapshot
