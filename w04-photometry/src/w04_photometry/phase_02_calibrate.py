import asyncio
import json
from typing import Literal
from prefect.input import RunInput
from shared.library.calibration import disagreement, quantify
from shared.steps.photometry import extend_carrier, retract_carrier, read_plate
from shared.utils.operator_input import ask_operator
from shared.utils.bench_confirmation import confirm_handoff
from unitelabs.sdk import phase, get_logger
from .phase_01_measure import Plate


class SelectRead(RunInput):
    read: Literal["A", "B"]


@phase(name="Read, compare and quantify")
async def phase_calibrate(protocol: str, settings: dict):
    await extend_carrier()
    prompt = "Transfer the sample to the extended reader, A1 back left. Enter the plate barcode and stand clear."
    plate = await ask_operator(prompt, Plate, description=prompt)
    await retract_carrier()
    first = await read_plate()
    await asyncio.sleep(settings["delay_s"])
    second = await read_plate()
    await extend_carrier()
    await confirm_handoff("Remove the sample from the reader. Confirm the empty carrier is clear.")
    await retract_carrier()
    difference = disagreement(first, second)
    used = "mean"
    if difference is None or difference > settings["agreement_pct"]:
        reason = "undefined due to a zero standard mean" if difference is None else f"{difference:.2f}%"
        prompt = f"Standard-well read disagreement is {reason}. Select read A or B to use for quantification."
        used = (await ask_operator(prompt, SelectRead, description=prompt)).read
    result = quantify(first, second, used, settings["standard_increment"], settings["cv_limit"])
    get_logger().info("RESULT " + json.dumps(dict(protocol=protocol, plate=plate.barcode, **result), allow_nan=False))
