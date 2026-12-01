"""Read the team's registered devices and PF400 nest joints without connecting to instruments."""
import asyncio
import json
import math
from shared.devices import current_device_set, in_set
from unitelabs.sdk import Client


async def read_layout():
    if current_device_set() != "sim-7":
        raise ValueError("Für dieses Modell wird sim-7 erwartet.")
    client = Client()
    try:
        devices = [d for d in await client.list_devices(auto=True) if in_set(d.name or "", "sim-7")]
        robots = [d for d in devices if "PF400" in d.name.upper()]
        if len(robots) != 1:
            raise ValueError("PF400 in sim-7 nicht eindeutig gefunden.")
        points = {}
        for point in await client.list_teach_points(robots[0].id, auto=True):
            if not (point.name or "").startswith("NEST_"):
                continue
            joints = point.joints.model_dump() if hasattr(point.joints, "model_dump") else point.joints
            if isinstance(joints, dict):
                points[point.name] = {key: value for key, value in joints.items()
                                      if key in {"column", "rail", "shoulder", "elbow", "wrist", "gripper"}
                                      and isinstance(value, (float, int)) and math.isfinite(value)}
        return {"set": "sim-7", "devices": sorted(d.name for d in devices), "points": points}
    finally:
        await client.close()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(read_layout())))
