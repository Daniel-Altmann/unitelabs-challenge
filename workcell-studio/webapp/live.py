"""Use the event's deploy and run tools. All writes originate from an explicit Start."""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import threading
from concurrent.futures import Future
from contextlib import closing
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLATFORM = "https://e3f8769a-5fbc-4064-a262-cc61aa974a11.academic.unitelabs.io"
DB = Path(os.getenv("LOCALAPPDATA", Path.home())) / "UniteLabs-Reagent-Studio" / "plans.sqlite3"
SLUG = "w02-wash-check"
_poll_lock = threading.Lock()
_pending_polls = {}


def connection():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE IF NOT EXISTS plans (id TEXT PRIMARY KEY, params TEXT, status TEXT, run TEXT, detail TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS results (plan TEXT PRIMARY KEY, payload TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS answers (plan TEXT, node TEXT, PRIMARY KEY(plan,node))")
    conn.execute("CREATE TABLE IF NOT EXISTS run_steps (plan TEXT PRIMARY KEY, sequence INTEGER, payload TEXT)")
    return conn


def config():
    result = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in {"TEAM_NAME","DEVICE_SET","BASE_URL","AUTH_URL","CLIENT_ID","CLIENT_SECRET","OPENAI_API_KEY","OPENAI_MODEL"}:
                result[key.strip()] = value.strip().split(" #", 1)[0].strip().strip("'\"")
    return result


def availability():
    env = config()
    if not shutil.which("uv"):
        return "Für den Workcell-Start fehlt uv."
    if env.get("TEAM_NAME") != "team-reagent" or env.get("DEVICE_SET") != "sim-7":
        return "Für den Workcell-Start TEAM_NAME=team-reagent und DEVICE_SET=sim-7 in der Projekt-.env setzen."
    if env.get("BASE_URL","").rstrip("/") != PLATFORM:
        return "BASE_URL in der Projekt-.env auf die Event-Plattform setzen."
    missing = [key for key in ("AUTH_URL","CLIENT_ID","CLIENT_SECRET") if not env.get(key)]
    if missing:
        return "Event-Zugang in der Projekt-.env ergänzen: " + ", ".join(missing) + "."
    return ""


def invoke(script, *args, timeout=150):
    return subprocess.run([shutil.which("uv") or "uv","run","scripts/"+script,*args], cwd=ROOT,
                          env={**os.environ, **config(), "PYTHONUTF8":"1"}, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout, check=True).stdout


def read_device_info(workflow, script, timeout):
    problem = availability()
    if problem:
        raise ValueError(problem)
    try:
        output = subprocess.run(
            [shutil.which("uv"), "run", "--directory", workflow, "python", str(ROOT/"webapp"/script)],
            cwd=ROOT, env={**os.environ, **config(), "PYTHONUTF8":"1"}, check=True,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
        return json.loads(output.stdout)
    except subprocess.TimeoutExpired as error:
        raise ValueError("Zeitüberschreitung beim Geräteabruf. Erreichbarkeit von sim-7 prüfen.") from error
    except subprocess.CalledProcessError as error:
        reason = (error.stderr or "").lower()
        if "failed to download" in reason or "failed to fetch" in reason:
            raise ValueError("Das UniteLabs-SDK oder eine Abhängigkeit konnte nicht geladen werden. Netzwerk zur Paketquelle prüfen.") from error
        if "unauthorized" in reason or "invalid_client" in reason:
            raise ValueError("Die Event-Anmeldung wurde abgelehnt. CLIENT_ID und CLIENT_SECRET prüfen.") from error
        raise ValueError("Geräteliste nicht bestätigt. Event-Verbindung und sim-7 prüfen.") from error
    except (OSError,ValueError) as error:
        raise ValueError("Geräteabruf fehlgeschlagen. SDK-Installation und Event-Verbindung prüfen.") from error


def probe():
    return read_device_info(SLUG, "probe_devices.py", timeout=90)


def read_layout():
    return read_device_info("w04-lights-out", "read_layout.py", timeout=45)


def latest_active():
    with closing(connection()) as c:
        row = c.execute("SELECT id FROM plans WHERE status IN ('dispatch','submitted','unknown') ORDER BY rowid DESC LIMIT 1").fetchone()
    return row[0] if row else None


def operator_answer(pid, node, field, value):
    if not isinstance(node,str) or not re.fullmatch(r"[\w.:-]{1,160}",node):
        raise ValueError("Ungültiges Operatorformular.")
    if not ((field == "confirmed" and value is True) or
            (field == "barcode" and isinstance(value,str) and 0 < len(value.strip()) <= 256)):
        raise ValueError("Bestätigung oder Barcode erforderlich.")
    with closing(connection()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT run,params FROM plans WHERE id=? AND status='submitted'",(pid,)).fetchone()
        if not row or not row[0]:
            raise ValueError("Kein aktiver Workcell-Lauf.")
        expected = json.loads(row["params"]).get("expected_barcode")
        if field == "barcode" and expected and value.strip() != expected:
            raise ValueError("Der Barcode stimmt nicht mit der vorbereiteten Probe überein. Bitte erneut scannen.")
        claimed = c.execute("INSERT OR IGNORE INTO answers VALUES (?,?)",(pid,node)).rowcount
        if not claimed:
            raise ValueError("Diese Antwort wurde bereits übergeben. Laufstatus auf der Plattform prüfen.")
    try:
        invoke("studio_run.py","answer",row[0],node,field,json.dumps(value),timeout=90)
    except subprocess.CalledProcessError as error:
        if error.returncode in (4, 5):
            with closing(connection()) as c,c:
                c.execute("DELETE FROM answers WHERE plan=? AND node=?", (pid,node))
            if error.returncode == 5:
                raise ValueError("Formular nicht erreichbar. Es wurde keine Antwort gesendet. Bitte erneut versuchen.") from error
            raise ValueError("Formular geändert. Den aktuellen Laufstatus neu laden.") from error
        raise ValueError("Antwortstatus unklar. Das aktuelle Formular auf der Event-Plattform prüfen.") from error
    except (OSError,subprocess.SubprocessError) as error:
        raise ValueError("Antwortstatus unklar. Das aktuelle Formular auf der Event-Plattform prüfen.") from error


def save_status(pid, status, message, run=None):
    with closing(connection()) as c, c:
        c.execute("UPDATE plans SET status=?,detail=?,run=COALESCE(?,run) WHERE id=?", (status,message,run,pid))


def execute(pid, params):
    params=dict(params)
    slug=params.pop("workflow",SLUG)
    if slug not in (SLUG,"w04-lights-out"):
        save_status(pid,"deploy_error","Workflow unbekannt.")
        return
    title="Lights Out" if slug=="w04-lights-out" else "Wash Check"
    try:
        invoke("deploy.py", slug)
    except (OSError, subprocess.SubprocessError):
        save_status(pid, "deploy_error", "Deployment fehlgeschlagen. Event-Zugang, Netzwerk und uv prüfen. Der Startbefehl wurde nicht gesendet.")
        return
    try:
        args = [v for k, value in params.items() for v in ("--param", f"{k}={json.dumps(value)}")]
        out = invoke("run.py", "start", slug, "--name", f"{title} {pid[:12]}", *args)
        match = re.search(r"^run ([\w-]+) started", out, re.M)
        if not match:
            raise ValueError("Keine Run-ID")
        save_status(pid, "submitted", "Lauf an die Event-Plattform übergeben.", match[1])
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # run.py prints the status on explicit HTTP rejection. A lost connection,
        # malformed receipt or server error after POST still has an unknown outcome.
        if isinstance(error, subprocess.CalledProcessError):
            output = error.stderr or ""
            denied = re.search(r"^POST /workflows/[^/\s]+/runs failed: (400|401|403|404|422)\b", output, re.M)
            if denied:
                save_status(pid, "deploy_error", f"Die Plattform hat den Start abgelehnt (HTTP {denied[1]}). Anmeldung und Workflow prüfen.")
                return
            if re.search(r"^(Login failed \((400|401)\)\.|Workflow .+ is not on the platform\. Deploy it first:)", output, re.M):
                save_status(pid, "deploy_error", "Anmeldung oder Workflow-Suche fehlgeschlagen. Es wurde kein Startauftrag gesendet.")
                return
        if isinstance(error, FileNotFoundError):
            save_status(pid, "deploy_error", "Der lokale Startprozess wurde nicht gefunden. Es wurde kein Startauftrag gesendet.")
            return
        save_status(pid, "unknown", f"Startstatus unklar. Auf der Plattform nach „{title} {pid[:12]}“ suchen. Kein automatischer Neustart.")


def start(pid, reviewed=False):
    # An earlier run may have ended while its browser tab was closed. Check the
    # known run ID outside the write transaction, then recheck the lock inside.
    with closing(connection()) as c:
        previous = c.execute(
            """SELECT id FROM plans WHERE status='submitted' AND id!=?
               AND EXISTS (SELECT 1 FROM plans WHERE id=? AND status IN ('preview', 'deploy_error')) LIMIT 1""",
            (pid, pid),
        ).fetchone()
    if previous and not availability():
        status(previous["id"], refresh=True)
    with closing(connection()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM plans WHERE id=?", (pid,)).fetchone()
        if not row:
            raise ValueError("Plan nicht gefunden.")
        if row["status"] not in ("preview", "deploy_error"):
            return
        params = json.loads(row["params"])
        if params.get("workflow") == "w04-lights-out" and reviewed is not True:
            raise ValueError("Zuerst die Simulation dieses Plans prüfen.")
        problem = availability()
        if problem:
            raise ValueError(problem)
        busy = c.execute("SELECT id FROM plans WHERE status IN ('dispatch','unknown','submitted') LIMIT 1").fetchone()
        if busy:
            raise ValueError("Ein Workcell-Auftrag ist noch offen. Zuerst seinen Status auf der Plattform prüfen.")
        c.execute("UPDATE plans SET status='dispatch',detail='Deployment und Start laufen.' WHERE id=?", (pid,))
    try:
        threading.Thread(target=execute, args=(pid,params), daemon=False).start()
    except RuntimeError as error:
        save_status(pid,"deploy_error","Lokaler Start fehlgeschlagen. Den Auftrag erneut starten.")
        raise ValueError("Lokaler Hintergrundprozess konnte nicht starten.") from error


def status(pid, refresh=False):
    if not refresh:
        return _read_status(pid, refresh=False)

    # Browser tabs and experiment series can poll the same run simultaneously.
    # Share only the active read; the next poll must see newly available results.
    key = (DB, pid)
    with _poll_lock:
        pending = _pending_polls.get(key)
        owner = pending is None
        if owner:
            pending = _pending_polls[key] = Future()

    if owner:
        try:
            pending.set_result(_read_status(pid, refresh=True))
        except BaseException as error:
            pending.set_exception(error)
            raise
        finally:
            with _poll_lock:
                del _pending_polls[key]
    return deepcopy(pending.result())


def _read_status(pid, refresh):
    with closing(connection()) as c:
        row = c.execute("SELECT status,run,detail,params FROM plans WHERE id=?", (pid,)).fetchone()
        last_step = c.execute("SELECT payload FROM run_steps WHERE plan=?", (pid,)).fetchone()
    if not row:
        raise ValueError("Unbekannter Plan.")
    data = dict(row)
    if last_step:
        data["progress"] = json.loads(last_step["payload"])
    data["workflow"] = json.loads(data.pop("params")).get("workflow", SLUG)
    if data["status"] == "completed":
        with closing(connection()) as c:
            receipt = c.execute("SELECT payload FROM results WHERE plan=?",(pid,)).fetchone()
        if receipt:
            data["result"] = json.loads(receipt[0])
            return data
    if refresh and data["status"] in ("submitted","completed") and data["run"]:
        try:
            live = json.loads(invoke("studio_run.py","snapshot",data["run"],timeout=90))
            data["remote_status"] = live["status"]
            data["detail"] = "Workcell: " + live["status"]
            if live.get("progress"):
                step = live["progress"]
                sequence = 2 * step["index"] + int(step["state"] == "done")
                with closing(connection()) as c,c:
                    c.execute("""INSERT INTO run_steps VALUES (?,?,?)
                                 ON CONFLICT(plan) DO UPDATE SET sequence=excluded.sequence, payload=excluded.payload
                                 WHERE excluded.sequence > run_steps.sequence""", (pid,sequence,json.dumps(step)))
                    latest = c.execute("SELECT payload FROM run_steps WHERE plan=?", (pid,)).fetchone()
                    data["progress"] = json.loads(latest["payload"])
            if "progress" in data:
                step = data["progress"]
                label = "abgeschlossen" if step["state"] == "done" else "begonnen"
                data["detail"] += f" · {step['device']}, Schritt {step['index']}/{step['total']} {label}."
            if live.get("form"):
                data["form"] = live["form"]
            if live.get("result") and live["status"] == "COMPLETED":
                data["result"] = live["result"]
                with closing(connection()) as c,c:
                    c.execute("INSERT OR REPLACE INTO results VALUES (?,?)",(pid,json.dumps(data["result"])))
            if live["status"] in {"COMPLETED","FAILED","CANCELLED","CRASHED"}:
                data["status"] = live["status"].lower()
                save_status(pid,data["status"],data["detail"])
        except (OSError, KeyError, ValueError, subprocess.SubprocessError):
            data["detail"] = "Run-ID bestätigt. Live-Status aktuell nicht erreichbar."
            data["refresh_error"] = True
    return data
