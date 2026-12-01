from contextlib import asynccontextmanager
from math import isfinite
from unitelabs.sdk import Client
from shared.config.workcell import display_name
from shared.devices import DEVICE_SETS, current_device_set, check_device
from shared.utils.lights_out import STAND, ARM_STATIONS

ARM = "PF400 750 mm, extended reach, on rail"
SPINNER = "Microplate Centrifuge"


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
    saved = {p.name:p for p in await client.list_teach_points(robot.id,auto=True)}
    suffix = DEVICE_SETS[device_set].upper()
    names={"BIOSHAKE":f"BIOSHAKE 3000-T ELM - {suffix}",
           "READER":f"INFINITE 200 PRO - {suffix} - CARRIER",
           "VSPIN_LOADER":f"MICROPLATE CENTRIFUGE - {suffix} - ACCESS2 STAGE"}
    names.update({s:f"PLATE STAND - {suffix} - {s}" for s in STAND})
    points = {}
    for station in ARM_STATIONS:
        points[station] = {}
        for kind in ("SAFE","TRANSITION","APPROACH","NEST"):
            point = saved[f"{kind}_{names[station]}"]
            joints = point.joints
            if hasattr(joints,"model_dump"):
                joints=joints.model_dump()
            axes = {axis: float(joints[axis]) for axis in ("column", "shoulder", "elbow", "wrist", "rail")}
            if not all(isfinite(value) for value in axes.values()):
                raise ValueError(f"Invalid joint coordinates for {point.name}")
            points[station][kind] = axes
    # String keys are preserved across the SDK's step-result serialization.
    return {"device_set": device_set, "service_id": service_id, "stations": points}


async def visit(arm, points, station, pick):
    path=("SAFE","TRANSITION","APPROACH","NEST")
    for kind in path:
        await arm.joint_movement_controller.move_to_with_rail(**points[station][kind],profile=1)
    if pick:
        await arm.gripper_controller.grab(width=124.0,speed=50.0,force=10.0)
    else:
        await arm.gripper_controller.release(width=133.0,speed=50.0)
    for kind in reversed(path[:-1]):
        await arm.joint_movement_controller.move_to_with_rail(**points[station][kind],profile=1)
