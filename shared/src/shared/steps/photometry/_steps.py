import math

from prefect.cache_policies import NONE
from unitelabs.sdk import step

from ._helpers import connect

READER = "Infinite 200 Pro"
WELLS = tuple(f"{row}{col}" for row in "ABCDEFGH" for col in range(1, 13))


@step(name="Mix clamped plate", cache_policy=NONE)
async def mix_plate(rpm: int, seconds: int) -> None:
    if not (100 <= rpm <= 2500 and 1 <= seconds <= 999999):
        raise ValueError("Mix outside BioShake range")
    async with connect("BioShake 3000-T elm") as device:
        await device.clamp_controller.secure()
        # A failed command can have an unknown outcome. Keep the clamp secured
        # until an operator verifies standstill in that case.
        await device.shaker_controller.start_for_time(speed=rpm, duration=seconds, acceleration=5)
        await device.clamp_controller.release()


@step(name="Extend reader carrier", cache_policy=NONE)
async def extend_carrier() -> None:
    async with connect(READER) as device:
        await device.carrier_controller.extend()


@step(name="Retract reader carrier", cache_policy=NONE)
async def retract_carrier() -> None:
    async with connect(READER) as device:
        await device.carrier_controller.retract()


@step(name="Read absorbance at 492 nm", cache_policy=NONE)
async def read_plate(columns: int = 12) -> dict[str, float]:
    if columns not in (6, 12):
        raise ValueError("Select the full plate or first six columns")
    wells = [w for w in WELLS if int(w[1:]) <= columns]
    async with connect(READER) as device:
        raw = await device.measurement_controller.read_absorbance(
            wavelength=492, reference_wavelength=0, bandwidth=10, flashes=10,
            settle_time=0, plate_layout="96", wells=wells,
        )
    ids, values = raw["WellIds"], raw["Absorbances"]
    if len(ids) != len(wells) or set(ids) != set(wells):
        raise ValueError("Reader returned an incomplete or duplicate well map")
    readings = dict(zip(ids, values, strict=True))
    if not all(type(v) in (float, int) and math.isfinite(v) for v in readings.values()):
        raise ValueError("Reader returned invalid absorbance")
    return readings
