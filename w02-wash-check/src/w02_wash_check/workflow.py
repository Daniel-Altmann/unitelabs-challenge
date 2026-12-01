"""Level 1 wash check with operator transfer and device-derived results."""
import json

from shared.utils.plate_qc import summarize
from shared.utils.wash_settings import validate
from shared.utils.wash_phases import phase_mix, phase_read, phase_recover_read, phase_unload
from unitelabs.sdk import get_logger, workflow


@workflow(name="Level 1")
async def wash_check_flow(rpm: int = 500, seconds: int = 60, threshold: float = 0.005) -> None:
    validate(rpm, seconds, threshold)
    await phase_mix(rpm=rpm, seconds=seconds)
    try:
        barcode, readings = await phase_read()
        await phase_unload()
    except Exception:
        await phase_recover_read()
        raise
    result = summarize(barcode, readings, threshold=threshold)
    get_logger().info("RESULT " + json.dumps(result, allow_nan=False))
