from datetime import datetime, timezone
from statistics import mean
import json

from shared.steps.photometry import mix_plate, extend_carrier, retract_carrier, read_plate
from shared.steps.workcell import prepare_arm, move_plate, prepare_vspin, spin_vspin, loader_transfer
from shared.utils.operator_input import ask_operator
from unitelabs.sdk import phase, get_logger
from .phase_01_measure import Plate


@phase(name="Transfer, process and return plates")
async def phase_robot(protocol: str, config: dict, mix: dict | None):
    prompt = (f"Verify the sample at {config['sample_in']} and its balanced counterweight at {config['counter_in']}. "
              "Ensure the workcell is clear and scan the sample barcode.")
    plate = await ask_operator(prompt, Plate, description=prompt)
    places = {"P1": config["sample_in"], "CW": config["counter_in"]}
    history = []
    stations = [*places.values(), config["sample_out"], config["counter_out"], "VSPIN_LOADER", "READER"]
    if mix:
        stations.append("BIOSHAKE")
    routes = await prepare_arm(stations)
    await prepare_vspin()

    async def transfer(label, target):
        source = places[label]
        if target in places.values():
            raise ValueError(f"Occupied destination {target}")
        if target.startswith("VSPIN_BUCKET_") and source == "VSPIN_LOADER":
            await loader_transfer(int(target[-1]), True)
        elif source.startswith("VSPIN_BUCKET_") and target == "VSPIN_LOADER":
            await loader_transfer(int(source[-1]), False)
        else:
            await move_plate(source, target, routes)
        places[label] = target
        history.append(dict(plate=label, **{"from": source, "to": target}, at=datetime.now(timezone.utc).isoformat()))

    if mix:
        await transfer("P1", "BIOSHAKE")
        await mix_plate(mix["rpm"], mix["seconds"])
    for bucket, label in enumerate(("P1", "CW"), 1):
        await transfer(label, "VSPIN_LOADER")
        await transfer(label, f"VSPIN_BUCKET_{bucket}")
    if set(places.values()) != {"VSPIN_BUCKET_1", "VSPIN_BUCKET_2"}:
        raise RuntimeError("Both rotor positions must be loaded")
    await spin_vspin(config["rpm"], config["seconds"])
    await transfer("P1", "VSPIN_LOADER")
    await extend_carrier()
    await transfer("P1", "READER")
    await retract_carrier()
    readings = await read_plate()
    await extend_carrier()
    await transfer("P1", config["sample_out"])
    await retract_carrier()
    await transfer("CW", "VSPIN_LOADER")
    await transfer("CW", config["counter_out"])
    get_logger().info("RESULT " + json.dumps(dict(protocol=protocol, plate=plate.barcode, history=history,
                          readings=readings, mean=mean(readings.values())), allow_nan=False))
