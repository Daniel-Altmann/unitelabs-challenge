from shared.devices import DEVICE_SETS, check_device, current_device_set
from unitelabs.sdk import Client


async def get_reader(client: Client):
    suffix = DEVICE_SETS[current_device_set()]
    service_id = check_device(f"Infinite 200 Pro - {suffix}")
    return await client.get_service(service_id)
