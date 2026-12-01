from prefect.cache_policies import NONE
from unitelabs.sdk import step
from ._helpers import ARM, SPINNER, connector, teach_points, visit


@step(name="Initialize robot and loader",cache_policy=NONE)
async def initialize():
    async with connector(ARM) as (client, sid, arm):
        await teach_points(client,sid)
        await arm.movement_controller.home()
        await arm.gripper_controller.release(width=133.0,speed=50.0)
    async with connector(SPINNER) as (_,__,device):
        await device.device_service.initialize(skip_autoloader=False)
        await device.centrifuge_controller.home()


@step(name="Transfer plate with PF400",cache_policy=NONE)
async def transfer(source:str,target:str):
    async with connector(ARM) as (client,sid,arm):
        points=await teach_points(client,sid)
        await visit(arm,points,source,True)
        await visit(arm,points,target,False)


@step(name="Access2 load bucket",cache_policy=NONE)
async def load_bucket(number:int):
    async with connector(SPINNER) as (_,__,device):
        await device.autoloader_controller.load(bucket_number=number)


@step(name="Access2 unload bucket",cache_policy=NONE)
async def unload_bucket(number:int):
    async with connector(SPINNER) as (_,__,device):
        await device.autoloader_controller.unload(bucket_number=number)


@step(name="Spin balanced pair",cache_policy=NONE)
async def spin(speed:int,duration:int):
    async with connector(SPINNER) as (_,__,device):
        await device.centrifuge_controller.start(speed=speed,duration=duration,acceleration=1.0,deceleration=1.0)
