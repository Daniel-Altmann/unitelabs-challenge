from prefect.cache_policies import NONE
from unitelabs.sdk import get_logger, step

from shared.steps.photometry._helpers import connect

MODEL = "SBS 300 Robotic"


@step(name="Present Hettich position", cache_policy=NONE)
async def present_position(position: int):
    if position not in (1, 2):
        raise ValueError("Invalid rotor position")
    async with connect(MODEL) as device:
        await device.rotor_movement_controller.move_to(position=position, fast=True)
        await device.door_controller.open()


@step(name="Close Hettich door", cache_policy=NONE)
async def close_door():
    async with connect(MODEL) as device:
        await device.door_controller.close()


@step(name="Spin balanced pair", cache_policy=NONE)
async def spin_pair(settings: dict):
    async with connect(MODEL) as device:
        control = device.centrifuge_controller
        config = await control.get_config()
        radius = config["Radius"]
        if radius != 104:
            raise ValueError("Unexpected rotor radius. Verify installed rotor before spinning.")
        await control.update(rcf_mode=True, target_rcf=settings["rcf"], target_speed=settings["rpm"],
                             radius=radius, runtime=settings["seconds"], ramp=settings["ramp"],
                             brake=settings["brake"], brake_cutoff_speed=settings["cutoff"],
                             time_at_speed=True)
        acknowledged = False
        try:
            await control.start()
        except Exception as exc:
            if "MaxCyclesPassedError" not in (type(exc).__name__,) and "MaxCyclesPassedError" not in str(exc):
                raise
            get_logger().warning("Simulator refused start at cycle limit. Acknowledging once.")
            await device.error_controller.acknowledge_max_cycles()
            acknowledged = True
            await control.start()
        return dict(rcf=settings["rcf"], runtime_s=settings["seconds"], ramp=settings["ramp"],
                    brake=settings["brake"], time_at_speed=True, brake_cutoff_speed=settings["cutoff"],
                    max_cycles_acknowledged=acknowledged)
