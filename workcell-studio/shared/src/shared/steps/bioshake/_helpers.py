from shared.config.workcell import display_name
from shared.devices import check_device
from unitelabs.sdk import Client


async def get_shaker(client: Client, device_set: str | None = None):
    service_id = check_device(display_name("BioShake 3000-T elm", device_set))
    return await client.get_service(service_id)
