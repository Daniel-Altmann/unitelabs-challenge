from contextlib import asynccontextmanager
from math import isfinite
from unitelabs.sdk import Client
from shared.config.workcell import display_name
from shared.devices import DEVICE_SETS, current_device_set, check_device
from shared.utils.lights_out import STAND, ARM_STATIONS

ARM = "PF400 750 mm, extended reach, on rail"
SPINNER = "Microplate Centrifuge"
POSES = ("SAFE", "TRANSITION", "APPROACH", "NEST")


@asynccontextmanager
async def connector(model, device_set=None):
    # check_device independently resolves the active team and rejects foreign names.
    service_id = check_device(display_name(model, device_set))
    client = Client()
    try:
        yield client, service_id, await client.get_service(service_id)
    finally:
        await client.close()


async def teach_points(client, service_id, device_set=None):
    if device_set is None:
        device_set = current_device_set()
    devices = await client.list_devices(auto=True)
    robot = next(d for d in devices if service_id in (d.server_uuids or []))
    suffix = DEVICE_SETS[device_set].upper()
    names={"BIOSHAKE":f"BIOSHAKE 3000-T ELM - {suffix}",
           "READER":f"INFINITE 200 PRO - {suffix} - CARRIER",
           "VSPIN_LOADER":f"MICROPLATE CENTRIFUGE - {suffix} - ACCESS2 STAGE"}
    names.update({s:f"PLATE STAND - {suffix} - {s}" for s in STAND})
    expected = {f"{kind}_{names[station]}": (station, kind) for station in ARM_STATIONS for kind in POSES}
    points = {station: {} for station in ARM_STATIONS}
    for point in await client.list_teach_points(robot.id, auto=True):
        name = point.get("name") if isinstance(point, dict) else point.name
        if name not in expected:
            continue
        station, kind = expected[name]
        if kind in points[station]:
            raise ValueError(f"Duplicate teach point {name}")
        recorded_kind = point.get("kind") if isinstance(point, dict) else getattr(point, "kind", None)
        if getattr(recorded_kind, "value", recorded_kind) != kind:
            raise ValueError(f"Unexpected teach-point kind for {name}, expected {kind}")
        joints = point["joints"] if isinstance(point, dict) else point.joints
        if hasattr(joints, "model_dump"):
            joints = joints.model_dump()
        axes = {axis: float(joints[axis]) for axis in ("column", "shoulder", "elbow", "wrist", "rail")}
        if not all(isfinite(value) for value in axes.values()) or not -500 <= axes["rail"] <= 500:
            raise ValueError(f"Invalid joint coordinates for {name}")
        points[station][kind] = axes
    for name, (station, kind) in expected.items():
        if kind not in points[station]:
            raise ValueError(f"Missing teach point {name}")
    # String keys are preserved across the SDK's step-result serialization.
    return {"device_set": device_set, "service_id": service_id, "stations": points}


async def visit(arm, points, station, pick):
    for kind in POSES:
        await arm.joint_movement_controller.move_to_with_rail(**points[station][kind],profile=1)
    if pick:
        await arm.gripper_controller.grab(width=124.0,speed=50.0,force=10.0)
    else:
        await arm.gripper_controller.release(width=133.0,speed=50.0)
    for kind in reversed(POSES[:-1]):
        await arm.joint_movement_controller.move_to_with_rail(**points[station][kind],profile=1)
