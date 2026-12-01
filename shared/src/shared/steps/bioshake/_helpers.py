from shared.devices import DEVICE_SETS, check_device, current_device_set
from unitelabs.sdk import Client


async def get_shaker(client: Client):
    suffix = DEVICE_SETS[current_device_set()]
    service_id = check_device(f"BioShake 3000-T elm - {suffix}")
    return await client.get_service(service_id)
