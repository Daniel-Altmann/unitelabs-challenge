import math
from contextlib import asynccontextmanager

from shared.devices import check_device, current_device_set
from unitelabs.sdk import Client

KINDS = ("SAFE", "TRANSITION", "APPROACH", "NEST")
STATIONS = {
    **{s: "PLATE STAND - SIM {n} - " + s for s in ("IN_1", "IN_2", "OUT_1", "OUT_2")},
    "BIOSHAKE": "BIOSHAKE 3000-T ELM - SIM {n}",
    "READER": "INFINITE 200 PRO - SIM {n} - CARRIER",
    "VSPIN_LOADER": "MICROPLATE CENTRIFUGE - SIM {n} - ACCESS2 STAGE",
    "STX_TRANSFER": "STX110-HCBT - SIM {n} - TRANSFER STATION",
    "HETTICH": "SBS 300 ROBOTIC - SIM {n} - ROTOR DOOR",
}


@asynccontextmanager
async def arm_connection():
    number = current_device_set().split("-")[1]
    sid = check_device(f"PF400 750 mm, extended reach, on rail - Sim {number}")
    client = Client()
    try:
        arm = next(d for d in await client.list_devices(auto=True) if sid in (d.server_uuids or []))
        yield await client.get_service(sid), client, arm.id
    finally:
        await client.close()


async def resolve_routes(client, device_id, stations):
    points = {}
    for point in await client.list_teach_points(device_id, auto=True):
        if point.name in points:
            raise ValueError(f"Duplicate teach point {point.name}")
        points[point.name] = point
    n = current_device_set().split("-")[1]
    routes = {}
    for station in stations:
        route = []
        for kind in KINDS:
            name = kind + "_" + STATIONS[station].format(n=n)
            point = points.get(name)
            if point is None or point.kind != kind:
                raise ValueError(f"Missing or mismatched teach point {name}")
            joints = {k: point.joints[k] for k in ("column", "shoulder", "elbow", "wrist", "rail")}
            if not all(math.isfinite(x) for x in joints.values()) or abs(joints["rail"]) > 500:
                raise ValueError(f"Invalid joint values for {name}")
            route.append(joints)
        routes[station] = route
    return routes
