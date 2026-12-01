"""Read the team's registry and stored PF400 coordinates without operating instruments."""
import asyncio
import json
import math

from shared.devices import current_device_set, in_set
from sim7_check import AXES, REQUIRED_POINTS, ROBOT


async def registry_layout(client):
    devices = [d for d in await client.list_devices(auto=True) if in_set(d.name or "", "sim-7")]
    robots = [d for d in devices if d.name == ROBOT]
    result = {
        "set": "sim-7", "devices": sorted(d.name for d in devices),
        "connected_devices": sorted(d.name for d in devices if d.server_uuids and d.server_uuids[0]),
        "points": {}, "points_read": False, "duplicate_points": [],
    }
    if len(robots) != 1:
        return result
    for point in await client.list_teach_points(robots[0].id, auto=True):
        name = point.name or ""
        if name not in REQUIRED_POINTS and not name.startswith("NEST_"):
            continue
        if name in result["points"]:
            result["duplicate_points"].append(name)
        joints = point.joints.model_dump() if hasattr(point.joints, "model_dump") else point.joints
        clean = {}
        if isinstance(joints, dict):
            for axis in (*AXES, "gripper"):
                value = joints.get(axis)
                if isinstance(value, bool):
                    continue
                try:
                    number = float(value)
                except (TypeError, ValueError, OverflowError):
                    continue
                if math.isfinite(number):
                    clean[axis] = number
        result["points"][name] = clean
    result["points_read"] = True
    return result


async def read_layout():
    from unitelabs.sdk import Client

    if current_device_set() != "sim-7":
        raise ValueError("Für dieses Modell wird sim-7 erwartet.")
    client = Client()
    try:
        return await registry_layout(client)
    finally:
        await client.close()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(read_layout())))
