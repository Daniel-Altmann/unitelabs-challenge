from contextlib import asynccontextmanager

from shared.devices import check_device, current_device_set
from unitelabs.sdk import Client


@asynccontextmanager
async def connect(model):
    suffix = current_device_set().split("-")[1]
    service_id = check_device(f"{model} - Sim {suffix}")
    client = Client()
    try:
        yield await client.get_service(service_id)
    finally:
        await client.close()
