from prefect.cache_policies import NONE
from unitelabs.sdk import step, get_logger
from shared.steps.photometry._helpers import connect
from ._helpers import arm_connection, resolve_routes

VSPIN = "Microplate Centrifuge"


@step(name="Validate station routes and home arm", cache_policy=NONE)
async def prepare_arm(stations: list[str]):
    async with arm_connection() as (arm, client, device_id):
        routes = await resolve_routes(client, device_id, stations)
        await arm.movement_controller.home()
        await arm.gripper_controller.release(width=133.0, speed=50.0)
    return routes


@step(name="Move plate via station teach points", cache_policy=NONE)
async def move_plate(src: str, dst: str, routes: dict):
    if src == dst or src not in routes or dst not in routes:
        raise ValueError("Invalid transfer endpoints")
    async with arm_connection() as (arm, _, _id):
        for station, grabbing in ((src, True), (dst, False)):
            route = routes[station]
            stage = "enter"
            try:
                for pose in route:
                    await arm.joint_movement_controller.move_to_with_rail(**pose, profile=2)
                stage = "grip"
                if grabbing:
                    await arm.gripper_controller.grab(width=124.0, speed=50.0, force=10.0)
                else:
                    await arm.gripper_controller.release(width=133.0, speed=50.0)
                stage = "retreat"
                for pose in reversed(route[:-1]):
                    await arm.joint_movement_controller.move_to_with_rail(**pose, profile=2)
            except Exception:
                get_logger().error(f"Motion stopped during {stage} at {station}. Verify arm pose and gripper custody before supervised retreat along taught points.")
                raise


@step(name="Initialize VSpin loader", cache_policy=NONE)
async def prepare_vspin():
    async with connect(VSPIN) as device:
        await device.device_service.initialize(skip_autoloader=False)


@step(name="Transfer plate through Access2", cache_policy=NONE)
async def loader_transfer(bucket: int, load: bool):
    if bucket not in (1, 2):
        raise ValueError("Invalid VSpin bucket")
    async with connect(VSPIN) as device:
        command = device.autoloader_controller.load if load else device.autoloader_controller.unload
        await command(bucket_number=bucket)


@step(name="Spin VSpin balanced pair", cache_policy=NONE)
async def spin_vspin(rpm: int, seconds: int):
    if not 1 <= rpm <= 1875 or seconds <= 0:
        raise ValueError("Invalid VSpin settings")
    async with connect(VSPIN) as device:
        await device.centrifuge_controller.start(speed=rpm, duration=seconds, acceleration=1.0, deceleration=1.0)
