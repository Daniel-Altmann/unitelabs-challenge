"""Normalize offline traces and read-only platform records for the browser."""

from datetime import datetime, timezone
from math import isfinite
import re


KINDS = {"protocol", "added_by_agent", "operator", "wait", "error"}
FIELDS = ("plate_id", "from_station", "to_station", "protocol_line")
OPTIONAL = ("estimated", "reason", "protocol_step_id")
DEVICES = {
    "BIOSHAKE": "shaker",
    "READER": "reader",
    "STX_TRANSFER": "incubator",
    "HETTICH": "hettich",
    "VSPIN_LOADER": "vspin",
    "BENCH": "operator",
    "IN_1": "plate_stand",
    "IN_2": "plate_stand",
    "OUT_1": "plate_stand",
    "OUT_2": "plate_stand",
}


def _seconds(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Timeline times must be numbers")
    if not isfinite(value) or value < 0:
        raise ValueError("Timeline times must be finite and nonnegative")
    return value


def normalize(rows, source):
    """Preserve the adapter's IDs and source links and establish stable order."""
    events = []
    ids = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError("Expected timeline event objects")
        action = row.get("action") or "inspect"
        start = _seconds(row["t_start"])
        end = _seconds(row.get("t_end", start))
        kind = row.get("kind", "protocol")
        if end < start or kind not in KINDS or not isinstance(action, str):
            raise ValueError("Invalid timeline span or kind")
        if kind == "added_by_agent" and not row.get("reason"):
            raise ValueError("Agent additions need an explanation")
        event_id = str(row.get("id") or f"{source}-{index + 1}")
        if event_id in ids:
            raise ValueError(f"Duplicate timeline event ID {event_id}")
        ids.add(event_id)
        event = {
            "id": event_id,
            "t_start": start,
            "t_end": end,
            "device": row.get("device") or "workcell",
            "action": action,
            "label": row.get("label") or action.replace("_", " ").capitalize(),
            "params": row.get("params") or {},
            "kind": kind,
            "source": source,
            "teachpoints": row.get("teachpoints") or [],
            **{name: row.get(name) for name in FIELDS},
            **{name: row[name] for name in OPTIONAL if name in row},
        }
        if not all(isinstance(event[key], str) for key in ("device", "label")):
            raise ValueError("Timeline devices and labels must be text")
        if any(event[key] is not None and not isinstance(event[key], str) for key in FIELDS[:-1]):
            raise ValueError("Plate and station IDs must be text")
        line = event["protocol_line"]
        if line is not None and not ((type(line) is int and line > 0) or (isinstance(line, str) and line)):
            raise ValueError("Protocol line must be text or a positive line number")
        if not isinstance(event["params"], dict) or not isinstance(event["teachpoints"], list):
            raise ValueError("Expected a parameters object and a teach-point list")
        if not all(isinstance(point, str) for point in event["teachpoints"]):
            raise ValueError("Teach point names must be text")
        events.append(event)
    return sorted(events, key=lambda event: event["t_start"])


def predicted(plan, trace=None, *, protocol=None):
    """Project a simulator trace or a plan already carrying timed events."""
    if trace is None:
        trace = plan.get("events")
    if trace is None:
        return []
    return normalize(trace, "predicted")


def _epoch(value):
    if value is None:
        return None
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        return value
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp.timestamp()


def _archive_rows(history, started):
    """The retained CLI archive stores seconds of day rather than full ISO dates."""
    rows = []
    day = 0 if started is None else int(started // 86400) * 86400
    previous = None
    for index, line in enumerate(history.splitlines()):
        match = re.match(r"^(\d\d):(\d\d):(\d\d)Z  (.+)$", line)
        if not match:
            continue
        hours, minutes, seconds, message = match.groups()
        stamp = day + int(hours) * 3600 + int(minutes) * 60 + int(seconds)
        if previous is None and started is not None and started - stamp > 43200:
            stamp += 86400
            day += 86400
        if previous is not None and stamp < previous:
            stamp += 86400
            day += 86400
        rows.append({"id": f"archive-{index + 1}", "loggedAt": stamp, "message": message})
        previous = stamp
    return rows


def _operator_location(message):
    text = message.lower()
    if "shaker clamp to" in text:
        return "BIOSHAKE", "READER", "READER"
    if "on the idle bioshake" in text:
        return "BENCH", "BIOSHAKE", "BIOSHAKE"
    if ("from the extended reader" in text or "from the reader" in text) and "remove" in text:
        return "READER", "BENCH", "READER"
    if "to the extended reader" in text or "on the extended carrier" in text:
        return "BENCH", "READER", "READER"
    if "rotor position" in text or "hettich" in text:
        return None, None, "HETTICH"
    return None, None, "BENCH"


def actual(history, actions=None, *, started=None, observed=None, result=None):
    """Use only recorded timestamps. Operator waits can grow in live views."""
    start = _epoch(started)
    if isinstance(history, str):
        history = _archive_rows(history, start)
    logs = [(entry, _epoch(entry["loggedAt"])) for entry in history if entry.get("loggedAt") is not None]
    logs.sort(key=lambda pair: pair[1])
    moves = list((result or {}).get("history") or [])
    structured = list(actions or [])
    absolute = [
        _epoch(row["started_at"]) for row in structured if row.get("started_at") is not None
    ]
    absolute += [_epoch(move["at"]) for move in moves if move.get("at") is not None]
    if start is None:
        start = min([stamp for _, stamp in logs] + absolute, default=0)

    def relative(stamp):
        return max(0, stamp - start)

    plate = (result or {}).get("plate") or "P1"
    rows = []
    reads = []
    for index, action in enumerate(structured):
        row = dict(action)
        row.setdefault("id", f"device-action-{index + 1}")
        if "t_start" not in row:
            row["t_start"] = relative(_epoch(action["started_at"]))
            end = _epoch(action.get("ended_at"))
            if end is None:
                end = _epoch(observed)
            if end is not None:
                row["t_end"] = max(relative(end), row["t_start"])
        rows.append(row)
        if row.get("action") == "read_absorbance" and row.get("kind") != "error":
            reads.append(row)

    raw = (result or {}).get("raw") or {}
    captured = []
    if len(reads) == 1 and (result or {}).get("readings"):
        captured = [result["readings"]]
    elif len(reads) == 2 and raw.get("A") and raw.get("B"):
        captured = [raw["A"], raw["B"]]
    for read, readings in zip(sorted(reads, key=lambda row: row["t_start"]), captured):
        read["plate_id"] = plate
        read["params"] = {**read.get("params", {}), "readings": readings}

    status = _epoch(observed)
    last_observed = relative(max([stamp for _, stamp in logs] + ([status] if status is not None else []), default=start))
    pending = []
    for entry, stamp in logs:
        when = relative(stamp)
        message = entry.get("message", "")
        event_id = f"log-{entry['id']}"
        if message.startswith("OPERATOR ACTION REQUIRED:"):
            label = message.split(":", 1)[1].strip()
            source, target, station = _operator_location(label)
            row = {
                "id": event_id, "t_start": when, "t_end": max(when, last_observed),
                "device": "operator", "action": "form", "kind": "operator", "label": label,
                "params": {"station": station, "answered": False},
                "plate_id": plate if source else None, "from_station": source, "to_station": target,
            }
            rows.append(row)
            pending.append(row)
        elif message.startswith("Operator answered:") and pending:
            answer_text = message.split(":", 1)[1].strip()
            row = next((row for row in pending if row["label"] == answer_text), pending[0])
            pending.remove(row)
            row["t_end"] = when
            row["params"]["answered"] = True
        elif message.startswith("RESULT ") and result:
            readings = result.get("readings") or {}
            rows.append({
                "id": event_id, "t_start": when, "device": "reader" if readings else "workcell",
                "action": "result", "label": "Readings reported" if readings else "Result reported",
                "plate_id": plate, "params": {"readings": readings} if readings else {},
            })
        elif str(entry.get("level", "")).upper() in {"40", "50", "ERROR", "CRITICAL"} or re.match(r"^Read failed\.", message):
            rows.append({
                "id": event_id, "t_start": when, "device": "workcell", "action": "error",
                "kind": "error", "label": "The workflow reported an error",
            })

    for index, move in enumerate(moves):
        if move.get("at") is None:
            continue
        source, target = move.get("from"), move.get("to")
        loader = any(isinstance(place, str) and place.startswith("VSPIN_BUCKET_") for place in (source, target))
        rows.append({
            "id": f"recorded-move-{index + 1}", "t_start": relative(_epoch(move["at"])),
            "device": "vspin" if loader else "arm", "action": "transfer",
            "label": f"Plate arrived at {target}", "plate_id": move.get("plate"),
            "from_station": source, "to_station": target,
        })
    return normalize(rows, "actual")


# Step names are defined in the repository's shared step modules. Unknown
# deployed steps still appear with their recorded name and timing.
PLATFORM_STEPS = (
    (re.compile(r"^mix clamped plate", re.I), "shaker", "shake"),
    (re.compile(r"^extend reader carrier", re.I), "reader", "extend"),
    (re.compile(r"^retract reader carrier", re.I), "reader", "retract"),
    (re.compile(r"^read absorbance", re.I), "reader", "read_absorbance"),
    (re.compile(r"^present hettich position", re.I), "hettich", "open"),
    (re.compile(r"^close hettich door", re.I), "hettich", "close"),
    (re.compile(r"^spin balanced pair", re.I), "hettich", "spin"),
    (re.compile(r"^spin vspin", re.I), "vspin", "spin"),
    (re.compile(r"^initialize vspin", re.I), "vspin", "initialize"),
    (re.compile(r"^transfer plate through access2", re.I), "vspin", "transfer"),
    (re.compile(r"^move plate via station teach points", re.I), "arm", "transfer"),
    (re.compile(r"^validate station routes and home arm", re.I), "arm", "home"),
)


def _child_nodes(children):
    # Platform nodes reference their already-listed children by ID. Nested
    # exports may instead embed child objects in a list or keyed object.
    collection = children.values() if isinstance(children, dict) else children or []
    return [child for child in collection if isinstance(child, dict)]


def timeline_actions(document):
    """Project recorded step nodes from the platform execution timeline."""
    rows = []
    pending = _child_nodes(document.get("children"))
    seen = set()
    while pending:
        node = pending.pop()
        node_id = node["id"]
        if node_id in seen:
            continue
        seen.add(node_id)
        pending.extend(_child_nodes(node.get("children")))
        label = node.get("name", "")
        if not label.startswith("Step: ") and str(node.get("type", "")).lower() != "step":
            continue
        start = node.get("startTime")
        if start is None:
            continue
        label = re.sub(r"-[0-9a-f]{3,8}$", "", label.removeprefix("Step: ")).strip()
        device, action = next(((device, action) for pattern, device, action in PLATFORM_STEPS
                               if pattern.search(label)), ("workcell", "step"))
        status = str(node.get("status", "UNKNOWN")).upper()
        kind = "error" if status in {"FAILED", "CRASHED", "CANCELLED"} else "protocol"
        rows.append({
            "id": f"step-{node_id}", "started_at": start, "ended_at": node.get("endTime"),
            "device": device, "action": action, "label": label, "kind": kind,
            "params": {"status": status, "in_progress": not node.get("endTime") and status == "RUNNING"},
        })
    return sorted(rows, key=lambda row: (_epoch(row["started_at"]), row["id"]))
