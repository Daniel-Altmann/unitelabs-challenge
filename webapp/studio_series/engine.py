"""Durable sequential experiment series using Workcell Studio’s two-plate simulator."""
import json
import sqlite3
import threading
import time
import uuid
from contextlib import closing, contextmanager, nullcontext
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from cell_protocol import parse
from shared.utils.lights_out import Action, Workcell, preview, settings


STEP_STATES = {"pending", "running", "completed", "failed", "unreported"}
LOAD_MESSAGE = "P1 auf IN_1 und CW auf IN_2 bereitstellen, OUT_1 und OUT_2 freihalten und P1-Barcode bestätigen."


def canonical(p):
    return (f"Mische P1 für {p['mix_s']} s bei {p['mix_rpm']} rpm. "
            f"Zentrifugiere P1 mit CW für {p['spin_s']} s bei {p['spin_rpm']} rpm. "
            "Lies alle 96 Wells bei 492 nm. Lege P1 auf OUT_1 und CW auf OUT_2.")


def frame_step(frame, state):
    return {**frame, "lane": frame["device"], "action": frame["description"],
            "destination": frame["target"], "state": state}


def text_field(value, name, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{name} muss zwischen 1 und {limit} Zeichen lang sein.")
    return value.strip()


def validate(payload):
    if not isinstance(payload, dict):
        raise ValueError("Ein Serienentwurf wird benötigt.")
    source = text_field(payload.get("source"), "Protokoll", 5000)
    mode = payload.get("mode", "local")
    if mode not in ("local", "sim-7"):
        raise ValueError("Unbekanntes Ausführungsziel.")
    rows = payload.get("iterations")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 24:
        raise ValueError("Eine Serie benötigt 1 bis 24 Iterationen.")
    prepared = []
    for idx, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Iteration {idx} ist ungültig.")
        label = text_field(row.get("label", f"Iteration {idx}"), "Iterationsname", 80)
        barcode = text_field(row.get("barcode"), "Barcode", 128)
        effective = text_field(row.get("source") or source, "Iterationsprotokoll", 5000)
        if type(row.get("cycles", 1)) is not int or row.get("cycles", 1) != 1:
            raise ValueError(f"{label}: Dieses Protokoll unterstützt genau einen Messdurchgang pro Iteration.")
        original = effective
        try:
            parameters = parse(effective)
            if row.get("mix_s") is not None:
                parameters = settings(**{**parameters, "mix_s": row["mix_s"]})
                effective = canonical(parameters)
            frames = preview(**parameters)
        except ValueError as exc:
            raise ValueError(f"Iteration {idx} ({label}): {exc}") from exc
        step_state = "pending" if mode == "local" else "unreported"
        prepared.append(dict(label=label, barcode=barcode, mix_s=parameters["mix_s"], source=effective,
                             input_source=original, parameters=parameters, needs_loading=False,
                             steps=[frame_step(f, step_state) for f in frames],
                             state="queued", upstream_id=None, error=None))
    return mode, source, prepared


def update_step_statuses(frozen, observed):
    # Some Studio versions supply run-level progress only. Keep the approved plan immutable.
    if not isinstance(observed, list) or len(observed) != len(frozen):
        return
    if not all(isinstance(item, dict) and item.get("lane") == original["lane"]
               and item.get("action") == original["action"] for item, original in zip(observed, frozen)):
        return
    for original, item in zip(frozen, observed):
        state = item.get("state")
        if state in STEP_STATES:
            original["state"] = state


def apply_progress(row, marker):
    if not isinstance(marker, dict):
        return
    idx = marker.get("index")
    steps = row["steps"]
    if type(idx) is not int or not 1 <= idx <= len(steps) or marker.get("total") != len(steps):
        return
    active = steps[idx - 1]
    if marker.get("kind") != active["kind"] or marker.get("device") != active["lane"] or marker.get("state") not in ("started", "done"):
        return
    previous = row.get("progress", {})
    if previous.get("index", 0) > idx or (previous.get("index") == idx and previous.get("state") == "done"):
        return
    for earlier in steps[:idx - 1]:
        earlier["state"] = "completed"
    active["state"] = "completed" if marker["state"] == "done" else "running"
    row["progress"] = {key: marker[key] for key in ("index","kind","device","state","total")}


class Engine:
    """Adapter methods prepare, submit and status never run with a database lock held."""
    def __init__(self, db_path, adapter=None, clock=time.time):
        self.db = Path(db_path)
        self.db.parent.mkdir(parents=True, exist_ok=True)
        self.adapter = adapter
        self.clock = clock
        self._worker = threading.local()
        with self.connection() as con:
            try:
                con.execute("PRAGMA journal_mode=WAL").fetchone()
            except sqlite3.OperationalError as exc:
                # Another process may be opening or migrating the same database.
                # Both journal modes support the transactions used below.
                if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                    raise
        with self.transaction() as con:
            con.execute("""CREATE TABLE IF NOT EXISTS experiment_series
                (id TEXT PRIMARY KEY, mode TEXT NOT NULL, state TEXT NOT NULL, document TEXT NOT NULL)""")
            con.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_active_series_per_target
                ON experiment_series(mode) WHERE state='running' OR (mode='sim-7' AND state='attention')""")

    def connection(self):
        bound = getattr(self._worker, "connection", None)
        if bound is not None:
            return nullcontext(bound)
        return closing(sqlite3.connect(self.db, isolation_level=None, timeout=10))

    @contextmanager
    def worker_session(self):
        """Reuse one connection on this worker thread, without holding an open transaction."""
        previous = getattr(self._worker, "connection", None)
        with self.connection() as con:
            self._worker.connection = con
            try:
                yield
            finally:
                self._worker.connection = previous

    @contextmanager
    def transaction(self, *, active_target=None):
        with self.connection() as con:
            if active_target is not None and con.execute(
                "SELECT 1 FROM experiment_series WHERE mode=? AND state='running'", (active_target,)
            ).fetchone() is None:
                yield None
                return
            try:
                con.execute("BEGIN IMMEDIATE")
                yield con
                con.commit()
            except BaseException:
                con.rollback()
                raise

    def log(self, doc, message):
        stamp = datetime.fromtimestamp(self.clock(), timezone.utc).isoformat(timespec="seconds")
        doc["events"].append({"time": stamp, "message": message})

    @staticmethod
    def load(con, series_id):
        row = con.execute("SELECT document FROM experiment_series WHERE id=?", (series_id,)).fetchone()
        if row is None:
            raise KeyError("Serie nicht gefunden.")
        return json.loads(row[0])

    @staticmethod
    def save(con, doc):
        con.execute("UPDATE experiment_series SET state=?,document=? WHERE id=?",
                    (doc["state"], json.dumps(doc, ensure_ascii=False), doc["id"]))

    def prepare(self, payload):
        mode, source, rows = validate(payload)
        if mode == "sim-7":
            if self.adapter is None:
                raise ValueError("Für sim-7 muss eine lokale Workcell-Studio-Instanz verbunden sein.")
            plans = set()
            for idx, row in enumerate(rows, 1):
                try:
                    plan = self.adapter.prepare(row["source"], dict(row))
                except Exception as exc:
                    raise ValueError(f"Iteration {idx} ({row['label']}): Vorbereitung fehlgeschlagen. {exc}") from exc
                pid = plan.get("id") if isinstance(plan, dict) else None
                if not isinstance(pid, str) or not pid or pid in plans:
                    raise ValueError(f"Iteration {idx} ({row['label']}): Studio liefert keine eindeutige Plan-ID.")
                expected = [{k: v for k,v in item.items() if k not in ("lane","action","destination","state")}
                            for item in row["steps"]]
                if plan.get("parameters") != row["parameters"] or plan.get("frames") != expected:
                    raise ValueError(f"Iteration {idx} ({row['label']}): Der Studio-Plan weicht von der lokalen Vorschau ab.")
                plans.add(pid)
                row["upstream_id"] = pid
        doc = dict(id=uuid.uuid4().hex, source=source, mode=mode, state="ready", error=None,
                   iterations=rows, events=[])
        self.log(doc, "Serie vorbereitet.")
        with self.transaction() as con:
            con.execute("INSERT INTO experiment_series VALUES (?,?,?,?)",
                        (doc["id"], mode, "ready", json.dumps(doc, ensure_ascii=False)))
        return self.get(doc["id"])

    def active_id(self):
        con = sqlite3.connect(self.db, timeout=10)
        try:
            row = con.execute("""SELECT id FROM experiment_series WHERE state IN ('running','attention')
                                 ORDER BY (mode='sim-7') DESC, rowid DESC LIMIT 1""").fetchone()
            return row[0] if row else None
        finally:
            con.close()

    def get(self, series_id):
        con = sqlite3.connect(self.db, timeout=10)
        try:
            doc = self.load(con, series_id)
        finally:
            con.close()
        for row in doc["iterations"]:
            for key in list(row):
                if key.startswith("_"):
                    del row[key]
        return doc

    def start(self, series_id):
        draft = self.get(series_id)
        if draft["state"] == "ready" and draft["mode"] == "sim-7":
            if self.adapter is None:
                raise ValueError("Workcell Studio ist nicht verbunden.")
            check = getattr(self.adapter, "config", None)
            if check is not None:
                status = check()
                if not status.get("sim7_available"):
                    raise ValueError(status.get("sim7_detail") or "sim-7 ist nicht startbereit.")
        with self.transaction() as con:
            doc = self.load(con, series_id)
            if doc["state"] == "ready":
                busy = con.execute("""SELECT 1 FROM experiment_series WHERE mode=? AND
                      (state='running' OR (mode='sim-7' AND state='attention'))""", (doc["mode"],)).fetchone()
                if busy:
                    raise ValueError("Für dieses Ziel läuft bereits eine Serie oder ein Lauf benötigt Klärung.")
                doc["state"] = "running"
                self.log(doc, "Serie gestartet.")
                if doc["mode"] == "sim-7":
                    self.request_loading(doc, doc["iterations"][0])
                self.save(con, doc)
        return self.get(series_id)

    def request_loading(self, doc, row):
        row.update(needs_loading=True, message=LOAD_MESSAGE)
        self.log(doc, f"{row['label']}: {LOAD_MESSAGE}")

    def confirm_loading(self, series_id, index, barcode):
        if type(index) is not int or index < 0:
            raise ValueError("Gültige Iterationsnummer erforderlich.")
        with self.transaction() as con:
            doc = self.load(con, series_id)
            if doc["mode"] != "sim-7" or index >= len(doc["iterations"]):
                raise ValueError("Diese Iteration hat keine sim-7-Beladung.")
            row = doc["iterations"][index]
            if not isinstance(barcode, str) or row["barcode"] != barcode.strip():
                raise ValueError("Barcode stimmt nicht mit der vorbereiteten Iteration überein.")
            if not row.get("_loaded"):
                if doc["state"] != "running" or row["state"] != "queued" or not row["needs_loading"]:
                    raise ValueError("Diese Iteration wartet nicht auf eine Beladungsbestätigung.")
                row.update(needs_loading=False, _loaded=True)
                row.pop("message", None)
                self.log(doc, f"{row['label']}: Beladung für Barcode {row['barcode']} bestätigt.")
                self.save(con, doc)
        return self.get(series_id)

    def reconcile(self, series_id):
        """One read-only reconciliation attempt. Never rewind a submitted iteration."""
        with self.transaction() as con:
            doc = self.load(con, series_id)
            if doc["state"] == "attention" and doc["mode"] == "sim-7":
                if self.adapter is None:
                    raise ValueError("Workcell Studio ist nicht verbunden.")
                row = next(r for r in doc["iterations"] if r["state"] == "attention")
                row.update(state="running", error=None, _lease_until=0, _tries=0)
                doc.update(state="running", error=None)
                self.log(doc, f"{row['label']}: Status erneut angefordert.")
                self.save(con, doc)
        return self.get(series_id)

    def finish_row(self, doc, row, state, message):
        row["state"] = state
        row["error"] = message if state != "completed" else None
        self.log(doc, f"{row['label']}: {message}")
        if state != "completed":
            doc.update(state=state, error=message)
        elif all(item["state"] == "completed" for item in doc["iterations"]):
            doc["state"] = "completed"
            self.log(doc, "Alle Iterationen abgeschlossen.")
        elif doc["mode"] == "sim-7":
            following = next(item for item in doc["iterations"] if item["state"] == "queued")
            self.request_loading(doc, following)

    def advance_local(self, doc, row):
        if row["state"] == "queued":
            row.update(state="running", _cell=asdict(Workcell()))
            self.log(doc, f"{row['label']}: Simulationsstart mit P1 auf IN_1 und CW auf IN_2.")
        current = next(s for s in row["steps"] if s["state"] != "completed")
        cell = Workcell(**row["_cell"])
        action = Action(**{key: current[key] for key in ("kind","device","description","plate","source","target")})
        try:
            cell.apply(action)
            if (cell.plates != current["plates"] or cell.extended != current["reader_open"]
                    or any(getattr(cell, k) != current[k] for k in ("mixed", "spun", "measured"))):
                raise ValueError("Der simulierte Gerätezustand weicht vom freigegebenen Arbeitsschritt ab.")
            if current is row["steps"][-1] and (cell.plates != {"P1":"OUT_1","CW":"OUT_2"} or cell.extended or not cell.measured):
                raise ValueError("Der erwartete Endzustand wurde nicht erreicht.")
        except ValueError as exc:
            current["state"] = "failed"
            self.finish_row(doc, row, "failed", f"{current['lane']} · {current['action']}: {exc}")
            return
        current["state"] = "completed"
        row["_cell"] = asdict(cell)
        self.log(doc, f"{row['label']} · {current['lane']}: {current['action']}.")
        if current is row["steps"][-1]:
            row["result"] = {"plates":dict(cell.plates), "measured":cell.measured, "reader_open":cell.extended}
            self.finish_row(doc, row, "completed", "Simulation abgeschlossen. P1 auf OUT_1, CW auf OUT_2, Reader geschlossen.")
        else:
            next(s for s in row["steps"] if s["state"] != "completed")["state"] = "running"

    def claim(self, mode):
        with self.transaction(active_target=mode) as con:
            if con is None:
                return None
            # Another worker may have finished it after the read-only queue check.
            result = con.execute("SELECT document FROM experiment_series WHERE mode=? AND state='running'",
                                 (mode,)).fetchone()
            if result is None:
                return None
            doc = json.loads(result[0])
            index = next(i for i, r in enumerate(doc["iterations"]) if r["state"] != "completed")
            row = doc["iterations"][index]
            if mode == "local":
                self.advance_local(doc, row)
                self.save(con, doc)
                return None
            if row["state"] == "queued" and not row.get("_loaded"):
                return None
            if row.get("_lease_until", 0) > self.clock():
                return None
            # The committed intent, including its upstream plan ID, precedes the single external submit.
            # After restart, a running row only ever schedules a read of that same plan.
            command = "submit" if row["state"] == "queued" else "status"
            if self.adapter is None:
                self.finish_row(doc, row, "attention", "Studio-Verbindung fehlt. Status nach Wiederverbindung abgleichen.")
                self.save(con, doc)
                return None
            token = uuid.uuid4().hex
            row.update(state="running", _lease=token, _lease_until=self.clock() + 125)
            if command == "submit":
                self.log(doc, f"{row['label']}: Start für Studio-Plan {row['upstream_id']} angefordert.")
            self.save(con, doc)
            return doc["id"], index, token, command, row["upstream_id"]

    def tick(self, mode=None):
        if mode not in (None, "local", "sim-7"):
            raise ValueError("Unbekanntes Ausführungsziel.")
        if mode in (None, "local"):
            self.claim("local")
        if mode == "local":
            return
        work = self.claim("sim-7")
        if work is None:
            return
        series_id, idx, token, command, plan_id = work
        status = None
        error = None
        try:
            if command == "submit":
                status = self.adapter.submit(plan_id)
            else:
                status = self.adapter.status(plan_id)
            if command == "status" or status is not None:
                if not isinstance(status, dict) or status.get("state") not in {"running", "waiting", "completed", "failed", "attention"}:
                    raise ValueError("Studio hat keinen eindeutigen Laufzustand geliefert.")
        except Exception as exc:
            error = str(exc) or "Studio ist nicht erreichbar."
        with self.transaction() as con:
            doc = self.load(con, series_id)
            row = doc["iterations"][idx]
            if doc["state"] != "running" or row.get("_lease") != token:
                return
            row["_lease_until"] = self.clock() + 1
            if error and command == "submit":
                self.log(doc, f"{row['label']}: Startantwort unklar. Der Status für denselben Plan wird abgefragt. {error}")
            elif error:
                row["_tries"] = row.get("_tries", 0) + 1
                if row["_tries"] >= 3:
                    self.finish_row(doc, row, "attention", f"Studio-Status nicht lesbar: {error}")
                else:
                    row["_lease_until"] = self.clock() + 2 ** row["_tries"]
                    self.log(doc, f"{row['label']}: Statusabruf fehlgeschlagen. {error}")
            elif status:
                row["_tries"] = 0
                state = status["state"]
                for key in ("remote_run_id", "studio_status", "result"):
                    if status.get(key) is not None:
                        row[key] = status[key]
                if state == "waiting" and isinstance(status.get("form"), dict):
                    row["form"] = status["form"]
                else:
                    row.pop("form", None)
                update_step_statuses(row["steps"], status.get("steps"))
                apply_progress(row, status.get("progress"))
                detail = str(status.get("error") or status.get("message") or "")[:1200]
                if state in ("running", "waiting"):
                    if state == "waiting" and not detail:
                        detail = "Studio wartet auf eine Bedienereingabe."
                    if row.get("message") != detail and detail:
                        self.log(doc, f"{row['label']}: {detail}")
                    row["message"] = detail
                else:
                    row.pop("message", None)
                    fallback = {"completed": "Studio hat den Abschluss bestätigt.", "failed": "Studio meldet einen fehlgeschlagenen Lauf.",
                                "attention": "Startzustand in Workcell Studio prüfen."}
                    self.finish_row(doc, row, state, detail or fallback[state])
            self.save(con, doc)
