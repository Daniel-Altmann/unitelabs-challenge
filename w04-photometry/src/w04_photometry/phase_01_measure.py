import json
from statistics import mean

from prefect.input import RunInput
from pydantic import Field
from shared.steps.photometry import extend_carrier, mix_plate, read_plate, retract_carrier
from shared.utils.operator_input import ask_operator
from shared.utils.bench_confirmation import confirm_handoff
from unitelabs.sdk import get_logger, phase


class Plate(RunInput):
    barcode: str = Field(min_length=1, pattern=r"\S")


@phase(name="01: Mix")
async def phase_mix(rpm: int, seconds: int) -> None:
    await confirm_handoff("Place the sample plate on the idle BioShake, seat it flat and withdraw your hands.")
    await mix_plate(rpm, seconds)


@phase(name="02: Read and return")
async def phase_measure(protocol: str, threshold: float | None, mixed: bool, balance: dict | None = None) -> None:
    await extend_carrier()
    source = "released shaker clamp" if mixed else "bench"
    prompt = f"Move the sample from the {source} to the extended reader, A1 back left. Enter its barcode and stand clear."
    if balance:
        await confirm_handoff("Move the spun sample from the bench to the extended reader, A1 back left. Stand clear.")
        barcode = balance["plate"]
    else:
        plate = await ask_operator(prompt, Plate, description=prompt)
        barcode = plate.barcode
    await retract_carrier()
    try:
        readings = await read_plate()
    except Exception:
        get_logger().error("Read failed. Verify reader is idle and retrieve the plate under operator control.")
        raise
    await extend_carrier()
    await confirm_handoff("Remove the sample from the extended reader carrier. Confirm the empty carrier is clear.")
    await retract_carrier()
    result = dict(protocol=protocol, plate=barcode, wavelength_nm=492, readings=readings, mean=mean(readings.values()))
    if balance:
        result.update(balance)
    if threshold is not None:
        above = [well for well, od in readings.items() if od > threshold]
        result.update(above_threshold=above, passed=not above)
    get_logger().info("RESULT " + json.dumps(result, allow_nan=False))
