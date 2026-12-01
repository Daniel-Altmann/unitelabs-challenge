import json
from datetime import datetime, timezone
from functools import lru_cache
from statistics import fmean

from unitelabs.sdk import workflow, phase, get_logger
from shared.steps.cell4 import initialize, transfer, load_bucket, unload_bucket, spin
from shared.steps.bioshake import mix_plate
from shared.steps.reader import extend_carrier, retract_carrier, read_plate
from shared.utils.wash_phases import PlateLabel
from shared.utils.operator_input import ask_operator
from shared.utils.lights_out import BUCKETS, Workcell, experiment, settings


@lru_cache
def progress_messages(index: int, total: int, kind: str, device: str) -> tuple[str, str]:
    # Only plan metadata is shared. Each message is emitted at the actual step boundary.
    prefix = (f'STUDIO_STEP {{"index": {index}, "total": {total}, '
              f'"kind": {json.dumps(kind)}, "device": {json.dumps(device)}, "state": ')
    return prefix + '"started"}', prefix + '"done"}'


@phase(name="01: Confirm plates and barcode")
async def phase_setup(expected_barcode:str):
    message = (
        "Check that the BioShake, centrifuge stage and buckets, reader and OUT_1/OUT_2 are empty. "
        "Place the balanced counterweight at IN_2 and the sample at IN_1. "
        "Clear the robot area, then scan the sample barcode to confirm this setup."
    )
    answer=await ask_operator(message,PlateLabel,description=message)
    barcode=answer.barcode.strip()
    if not barcode or (expected_barcode and barcode!=expected_barcode):
        raise ValueError("Sample barcode differs from the prepared run.")
    return barcode


@phase(name="02: Process and return both plates")
async def phase_process(parameters:dict):
    cell=Workcell()
    history=[]
    readings={}
    arm_route = None
    device_set = None
    actions = experiment(**parameters)
    logger = get_logger()
    for index, action in enumerate(actions, 1):
        started, done = progress_messages(index, len(actions), action.kind, action.device)
        logger.info(started)
        cell.apply(action)
        if action.kind=="move":
            if action.device=="PF400":
                await transfer(action.source, action.target, arm_route)
            elif action.target in BUCKETS:
                await load_bucket(BUCKETS.index(action.target)+1, device_set)
            else:
                await unload_bucket(BUCKETS.index(action.source)+1, device_set)
            history.append({"plate":action.plate,"from":action.source,"to":action.target,
                            "at":datetime.now(timezone.utc).isoformat()})
        elif action.kind=="init":
            arm_route = await initialize()
            device_set = arm_route["device_set"]
        elif action.kind=="mix":
            await mix_plate(parameters["mix_rpm"],parameters["mix_s"], device_set)
        elif action.kind=="spin":
            await spin(parameters["spin_rpm"],parameters["spin_s"], device_set)
        elif action.kind=="extend":
            await extend_carrier(device_set)
        elif action.kind=="retract":
            await retract_carrier(device_set)
        elif action.kind=="read":
            readings=await read_plate(device_set)
        logger.info(done)
    return history,readings


@workflow(name="Level 4")
async def lights_out_flow(expected_barcode:str="",mix_s:int=60,mix_rpm:int=500,spin_s:int=60,spin_rpm:int=1500):
    parameters=settings(mix_s,mix_rpm,spin_s,spin_rpm)
    barcode=await phase_setup(expected_barcode)
    history,readings=await phase_process(parameters)
    result={"protocol":"L4","plate":barcode,"history":history,"readings":readings,"mean":fmean(readings.values())}
    get_logger().info("RESULT "+json.dumps(result,allow_nan=False))
