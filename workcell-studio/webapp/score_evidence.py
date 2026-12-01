"""Read the latest locally stored Level 4 platform receipt without contacting the workcell."""
import json
import math
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from statistics import fmean

import live
from shared.utils.lights_out import experiment, settings


WELLS = {f"{row}{column}" for row in "ABCDEFGH" for column in range(1, 13)}
KNOWN_STATUSES = {"submitted", "completed", "failed", "cancelled", "crashed", "unknown"}


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Doppelter Schlüssel im Laufbeleg.")
    return record


def finite_number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def ordered_times(history):
    if not isinstance(history, list) or not history:
        return False
    previous = None
    try:
        for entry in history:
            stamp = datetime.fromisoformat(entry["at"])
            if stamp.utcoffset() is None or (previous and previous > stamp):
                return False
            previous = stamp
    except (ValueError, KeyError, TypeError, OverflowError):
        return False
    return True


def checks_for(params, payload, status):
    receipt = {}
    valid_json = None
    if payload is not None:
        try:
            receipt = json.loads(payload, object_pairs_hook=unique_fields)
            valid_json = isinstance(receipt, dict)
        except (ValueError, TypeError, RecursionError):
            valid_json = False
    if not valid_json:
        receipt = {}
    readings = receipt.get("readings")
    wells_ok = (isinstance(readings, dict) and readings.keys() == WELLS
                and all(finite_number(value) for value in readings.values()))
    mean_ok = None
    if wells_ok:
        try:
            mean = receipt.get("mean")
            mean_ok = finite_number(mean) and math.isclose(mean, fmean(readings.values()),
                                                          rel_tol=1e-9, abs_tol=1e-12)
        except OverflowError:
            mean_ok = False
    history = receipt.get("history")
    transfers_ok = None
    if valid_json:
        try:
            params_used = {key: params[key] for key in settings() if key in params}
            expected = [(s.plate, s.source, s.target) for s in experiment(**params_used) if s.kind == "move"]
        except (TypeError, ValueError):
            pass
        else:
            transfers_ok = (isinstance(history, list) and all(isinstance(e, dict) for e in history)
                            and [(e.get("plate"), e.get("from"), e.get("to")) for e in history] == expected)
    expected_barcode = params.get("expected_barcode")
    barcode_ok = None
    if valid_json and isinstance(expected_barcode, str) and expected_barcode:
        barcode_ok = receipt.get("plate") == expected_barcode
    terminal = status in {"completed", "failed", "cancelled", "crashed"}
    fields = [
        ("completed", "Plattformlauf abgeschlossen", status == "completed" if terminal else None),
        ("result", "Gespeichertes RESULT für Level 4", None if valid_json is None else valid_json and receipt.get("protocol") == "L4"),
        ("barcode", "Barcode entspricht dem vorbereiteten Plan", barcode_ok),
        ("wells", "96 gültige Messwerte von A1 bis H12", wells_ok if valid_json else None),
        ("mean", "Mittelwert aus den Well-Messwerten bestätigt", mean_ok),
        ("transfers", "Platten, Übergaben und Reihenfolge entsprechen dem Plan", transfers_ok),
        ("timestamps", "Zeitstempel jeder Übergabe in zeitlicher Folge", ordered_times(history) if valid_json else None),
    ]
    return [{"key": key, "label": label, "passed": passed} for key, label, passed in fields]


def latest():
    """Choose the most recently prepared Level 4 plan with a stored remote run ID."""
    if not live.DB.is_file():
        return None
    with closing(sqlite3.connect(live.DB.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "plans" not in tables:
            return None
        rows = conn.execute("""SELECT id,run,status,params FROM plans
                               WHERE run IS NOT NULL AND run != '' ORDER BY rowid DESC""")
        for plan_id, run_id, status, raw in rows:
            if not isinstance(run_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,160}", run_id):
                continue
            try:
                params = json.loads(raw)
            except (TypeError, ValueError, RecursionError):
                continue
            if not isinstance(params, dict) or params.get("workflow") != "w04-lights-out" or status not in KNOWN_STATUSES:
                continue
            result = None
            if "results" in tables:
                result = conn.execute("SELECT payload FROM results WHERE plan=?", (plan_id,)).fetchone()
            return {"run_id": run_id, "status": status,
                    "checks": checks_for(params, result[0] if result else None, status)}
    return None
