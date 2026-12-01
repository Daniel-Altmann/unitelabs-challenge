"""Read-only registration and arm-path checks for the Level 4 workflow."""
from datetime import datetime, timezone
from math import isfinite

import live
from shared.utils.lights_out import STAND

ROBOT = "PF400 750 mm, extended reach, on rail - Sim 7"
REQUIRED_DEVICES = (
    ROBOT, "BioShake 3000-T elm - Sim 7",
    "Microplate Centrifuge - Sim 7", "Infinite 200 Pro - Sim 7",
)
STATION_NAMES = (
    *(f"PLATE STAND - SIM 7 - {slot}" for slot in STAND),
    "BIOSHAKE 3000-T ELM - SIM 7", "MICROPLATE CENTRIFUGE - SIM 7 - ACCESS2 STAGE",
    "INFINITE 200 PRO - SIM 7 - CARRIER",
)
REQUIRED_POINTS = tuple(f"{kind}_{name}" for name in STATION_NAMES
                        for kind in ("SAFE", "TRANSITION", "APPROACH", "NEST"))
AXES = ("column", "rail", "shoulder", "elbow", "wrist")


def check():
    result = {
        "set": "sim-7", "state": "unavailable", "detail": "",
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "required_device_count": len(REQUIRED_DEVICES), "required_point_count": len(REQUIRED_POINTS),
        "device_count": None, "point_count": None, "devices": [], "missing_devices": [],
        "missing_points": [], "invalid_points": [], "ambiguous_devices": [], "unconnected_devices": [],
    }
    problem = live.availability()
    if problem:
        result.update(state="unconfigured", detail=problem)
        return result

    try:
        # The SDK subprocess reads the event registry and its stored robot coordinates.
        layout = live.read_layout()
    except ValueError as exc:
        # read_device_info translates subprocess failures into local messages without credentials.
        result["detail"] = str(exc)
        return result
    if (not isinstance(layout, dict) or layout.get("set") != "sim-7"
            or not isinstance(layout.get("devices"), list)
            or not isinstance(layout.get("connected_devices"), list)
            or not isinstance(layout.get("points"), dict)):
        result["detail"] = "Die Antwort enthält keine vollständige Geräteliste für sim-7."
        return result

    names = layout["devices"]
    for name in REQUIRED_DEVICES:
        matches = names.count(name)
        if matches == 0:
            result["missing_devices"].append(name)
        elif matches > 1:
            result["ambiguous_devices"].append(name)
        elif name not in layout["connected_devices"]:
            result["unconnected_devices"].append(name)
        else:
            result["devices"].append(name)
    result["device_count"] = len(result["devices"])

    if layout.get("points_read") is True:
        points = layout["points"]
        duplicates = layout.get("duplicate_points", [])
        for name in REQUIRED_POINTS:
            if name not in points:
                result["missing_points"].append(name)
                continue
            joints = points[name]
            if (name in duplicates or not isinstance(joints, dict) or
                    any(type(joints.get(axis)) not in (int, float) or not isfinite(joints[axis])
                        for axis in AXES)):
                result["invalid_points"].append(name)
        result["point_count"] = len(REQUIRED_POINTS) - len(result["missing_points"]) - len(result["invalid_points"])

    if result["device_count"] == len(REQUIRED_DEVICES) and result["point_count"] == len(REQUIRED_POINTS):
        result.update(state="registered", detail="Die Plattform bestätigt 4 Geräte mit Connector und 28 PF400-Punkte. Betriebszustand und Beladung werden im Lauf geprüft.")
    else:
        result.update(state="incomplete", detail="Die Gerätezuordnung oder der gespeicherte PF400-Pfad ist unvollständig. Details vor dem Start prüfen.")
    return result
