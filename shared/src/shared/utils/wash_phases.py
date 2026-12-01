"""Reusable operator phases for blank-plate QC."""
from prefect.input import RunInput
from pydantic import Field
from unitelabs.sdk import get_logger, phase

from shared.steps.bioshake import mix_plate
from shared.steps.reader import extend_carrier, read_plate, retract_carrier
from shared.utils.operator_input import ask_operator, operator_confirm


class PlateLabel(RunInput):
    barcode: str = Field(min_length=1, pattern=r"\S")


@phase(name="01: Load and mix")
async def phase_mix(rpm: int, seconds: int) -> None:
    await operator_confirm("Move the washed plate from the bench to the BioShake. Confirm when seated and hands clear.")
    await mix_plate(rpm, seconds)


@phase(name="02: Transfer and measure")
async def phase_read() -> tuple[str, dict[str, float]]:
    await extend_carrier()
    message = ("Move the plate from the idle BioShake to the extended reader carrier, "
               "A1 at the back left. Scan its barcode and confirm your hands are clear.")
    answer = await ask_operator(message, PlateLabel, description=message)
    barcode = answer.barcode.strip()
    if not barcode:
        raise ValueError("A barcode is required before retracting the carrier.")
    await retract_carrier()
    return barcode, await read_plate()


@phase(name="03: Return plate")
async def phase_unload() -> None:
    await extend_carrier()
    await operator_confirm("Remove the plate from the reader and take it back to the bench. Confirm when hands are clear.")
    await retract_carrier()


@phase(name="Read interrupted: recover the plate")
async def phase_recover_read() -> None:
    message = ("Inspect the Infinite 200 Pro after an interrupted transfer or read. "
               "Use the local controls to recover the plate and return it to the bench. "
               "Confirm only when the carrier is empty and hands are clear.")
    get_logger().warning(message)
    await operator_confirm(message)
    await retract_carrier()
