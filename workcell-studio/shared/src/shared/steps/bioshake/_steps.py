from prefect.cache_policies import NONE
from unitelabs.sdk import Client, get_logger, step

from ._helpers import get_shaker


@step(name="Mix plate in secured clamp", cache_policy=NONE)
async def mix_plate(rpm: int, duration_s: int, device_set: str | None = None) -> None:
    client = Client()
    try:
        shaker = await get_shaker(client, device_set)
        await shaker.clamp_controller.secure()
        try:
            await shaker.shaker_controller.start_for_time(speed=rpm, duration=duration_s, acceleration=5)
        except BaseException:
            # Release only after the station has acknowledged a stop.
            get_logger().warning("Mix interrupted. Stopping shaker before unclamping the plate.")
            await shaker.shaker_controller.stop()
            await shaker.clamp_controller.release()
            raise
        await shaker.clamp_controller.release()
    finally:
        await client.close()
