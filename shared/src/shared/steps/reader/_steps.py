from prefect.cache_policies import NONE
from unitelabs.sdk import Client, step

from shared.utils.plate_qc import WELLS, read_wells
from ._helpers import get_reader


@step(name="Extend reader carrier", cache_policy=NONE)
async def extend_carrier(device_set: str | None = None) -> None:
    client = Client()
    try:
        reader = await get_reader(client, device_set)
        await reader.carrier_controller.extend()
    finally:
        await client.close()


@step(name="Retract reader carrier", cache_policy=NONE)
async def retract_carrier(device_set: str | None = None) -> None:
    client = Client()
    try:
        reader = await get_reader(client, device_set)
        await reader.carrier_controller.retract()
    finally:
        await client.close()


@step(name="Measure absorbance of the full plate", cache_policy=NONE)
async def read_plate(device_set: str | None = None) -> dict[str, float]:
    client = Client()
    try:
        reader = await get_reader(client, device_set)
        reply = await reader.measurement_controller.read_absorbance(
            wavelength=492, reference_wavelength=0, bandwidth=10,
            flashes=10, settle_time=0, plate_layout="96", wells=list(WELLS),
        )
        return read_wells(reply)
    finally:
        await client.close()
