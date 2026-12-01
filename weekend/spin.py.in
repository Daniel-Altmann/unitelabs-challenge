import json
from prefect.input import RunInput
from pydantic import Field
from shared.steps.hettich import close_door, present_position, spin_pair
from shared.utils.operator_input import ask_operator
from shared.utils.bench_confirmation import confirm_handoff
from unitelabs.sdk import phase, get_logger


class Weights(RunInput):
    sample_plate_g: float = Field(gt=0, allow_inf_nan=False)
    counterweight_g: float = Field(gt=0, allow_inf_nan=False)


class IdentifyWeights(Weights):
    barcode: str = Field(min_length=1, pattern=r"\S")


@phase(name="Balance and spin")
async def phase_spin(protocol: str, settings: dict):
    weighings = []
    barcode = ""
    for attempt in range(settings["attempts"]):
        prompt = ("Weigh the sample and water counterweight separately. Enter the sample barcode and both masses in grams."
                  if not attempt else "Adjust the counterweight, reweigh both plates and enter both masses in grams.")
        answer = await ask_operator(prompt, Weights if attempt else IdentifyWeights, description=prompt)
        if not attempt:
            barcode = answer.barcode
        weighings.append(dict(sample_plate_g=answer.sample_plate_g, counterweight_g=answer.counterweight_g))
        if abs(answer.sample_plate_g - answer.counterweight_g) <= settings["tolerance_g"]:
            break
    else:
        get_logger().warning("Balance limit exceeded. Rotor remains unloaded.")
        get_logger().info("RESULT " + json.dumps(dict(protocol=protocol, plate=barcode, weighings=weighings,
                              spin=None, wavelength_nm=492, readings={}, mean=None)))
        return None
    for pos, plate in ((1, "sample"), (2, "matched counterweight")):
        await present_position(pos)
        await confirm_handoff(f"Seat the {plate} in Hettich rotor position {pos}. Stand clear and confirm.")
        await close_door()
    spin = await spin_pair(settings)
    for pos, plate in ((2, "counterweight"), (1, "sample")):
        await present_position(pos)
        await confirm_handoff(f"Remove the {plate} from position {pos} to the bench. Stand clear and confirm.")
        await close_door()
    return dict(plate=barcode, weighings=weighings, spin=spin)
