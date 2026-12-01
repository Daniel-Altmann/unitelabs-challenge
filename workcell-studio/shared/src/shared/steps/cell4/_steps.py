from prefect.cache_policies import NONE
from shared.devices import current_device_set
from unitelabs.sdk import step
from ._helpers import ARM, SPINNER, connector, teach_points, visit


@step(name="Initialize robot and loader",cache_policy=NONE)
async def initialize():
    device_set = current_device_set()
    async with connector(ARM, device_set) as (client, sid, arm):
        route = await teach_points(client, sid, device_set)
        await arm.movement_controller.home()
        await arm.gripper_controller.release(width=133.0,speed=50.0)
    async with connector(SPINNER, device_set) as (_,__,device):
        await device.device_service.initialize(skip_autoloader=False)
        await device.centrifuge_controller.home()
    return route


@step(name="Transfer plate with PF400",cache_policy=NONE)
async def transfer(source: str, target: str, route: dict | None = None):
    device_set = current_device_set() if route is None else route["device_set"]
    async with connector(ARM, device_set) as (client,sid,arm):
        if route is None:
            route = await teach_points(client, sid, device_set)
        if route["service_id"] != sid:
            raise ValueError("The prepared teach points belong to a different workcell or arm.")
        points = route["stations"]
        if source == target or source not in points or target not in points:
            raise ValueError("Both transfer endpoints must be distinct prepared stations.")
        await visit(arm,points,source,True)
        await visit(arm,points,target,False)


@step(name="Access2 load bucket",cache_policy=NONE)
async def load_bucket(number: int, device_set: str | None = None):
    async with connector(SPINNER, device_set) as (_,__,device):
        await device.autoloader_controller.load(bucket_number=number)


@step(name="Access2 unload bucket",cache_policy=NONE)
async def unload_bucket(number: int, device_set: str | None = None):
    async with connector(SPINNER, device_set) as (_,__,device):
        await device.autoloader_controller.unload(bucket_number=number)


@step(name="Spin balanced pair",cache_policy=NONE)
async def spin(speed: int, duration: int, device_set: str | None = None):
    async with connector(SPINNER, device_set) as (_,__,device):
        await device.centrifuge_controller.start(speed=speed,duration=duration,acceleration=1.0,deceleration=1.0)
