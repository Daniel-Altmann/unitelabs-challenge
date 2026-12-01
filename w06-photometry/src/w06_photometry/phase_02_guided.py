from datetime import datetime, timezone
import json
from statistics import mean
from typing import Literal

from prefect.input import RunInput
from pydantic import Field
from shared.steps.photometry import extend_carrier, retract_carrier, read_plate
from shared.utils.operator_input import ask_operator
from shared.utils.bench_confirmation import confirm_handoff
from unitelabs.sdk import get_logger, phase


class Lid(RunInput):
    lid_removed: bool


class Request(Lid):
    barcode: str = Field(min_length=1, pattern=r"\S")
    initials: str = Field(min_length=1, pattern=r"\S")
    read_mode: Literal["full plate", "columns 1-6"]


class Unload(RunInput):
    plate_removed: bool
    spill: bool


class Clean(RunInput):
    cleaned: bool


def now():
    return datetime.now(timezone.utc).isoformat()


@phase(name="Guided reader session")
async def phase_guided(protocol: str, attempts: int):
    pauses, carrier = [], []

    async def form(label, prompt, schema):
        start = now()
        answer = await ask_operator(prompt, schema, description=prompt)
        pauses.append(dict(step=label, asked_at=start, answered_at=now(), answer=answer.model_dump(include=set(schema.model_fields) - set(RunInput.model_fields))))
        return answer

    async def move(action):
        command = extend_carrier if action == "extend" else retract_carrier
        await command()
        carrier.append(dict(action=action, at=now()))

    request = await form("read request", "Scan the plate barcode, enter initials, choose the well range, and confirm whether the lid is off.", Request)
    result = dict(protocol=protocol, plate=request.barcode, initials=request.initials, read_mode=request.read_mode,
                  wavelength_nm=492, readings={}, mean=None, operator_steps=pauses, spill=None,
                  carrier=carrier, carrier_retracted=True)
    ready = request.lid_removed
    for _ in range(attempts - 1):
        if ready:
            break
        ready = (await form("lid", "Remove the lid from the sample on the bench. Is the lid off?", Lid)).lid_removed
    if not ready:
        result["stopped"] = "lid"
    else:
        await move("extend")
        start = now()
        await confirm_handoff("Place the uncovered sample on the extended carrier, A1 back left. Confirm when clear.")
        pauses.append(dict(step="load plate", asked_at=start, answered_at=now(), answer={"confirmed": True}))
        await move("retract")
        readings = await read_plate(columns=6 if request.read_mode == "columns 1-6" else 12)
        await move("extend")
        spilled = False
        for _ in range(attempts):
            unload = await form("unload plate", "Remove the plate from the reader. Is the carrier empty? Did liquid spill?", Unload)
            spilled |= unload.spill
            if unload.plate_removed:
                break
        else:
            raise RuntimeError("Plate remains on extended carrier. Operator must retrieve it before retracting.")
        if spilled:
            for _ in range(attempts):
                clean = await form("cleaned", "Clean the empty carrier with 70 % ethanol on a lint-free tissue and dry it. Is it clean and dry?", Clean)
                if clean.cleaned:
                    break
            else:
                raise RuntimeError("Carrier remains extended for operator cleaning and inspection.")
        await move("retract")
        result.update(readings=readings, mean=mean(readings.values()), spill=spilled)
    get_logger().info("RESULT " + json.dumps(result, allow_nan=False))
