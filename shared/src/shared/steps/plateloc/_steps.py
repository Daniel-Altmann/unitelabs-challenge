"""
PlateLoc Steps (@task)

Scientifically atomic units of work for the PlateLoc Thermal Microplate Sealer.
Each function is tracked by the workflow engine (Prefect) as a discrete step.
"""

from prefect import get_run_logger, task
from prefect.cache_policies import NONE

from ._helpers import get_plateloc_service


@task(name="Step: Connect to PlateLoc", log_prints=True, retries=3, retry_delay_seconds=5)
async def connect_to_plateloc(device_name: str = "PlateLoc Thermal Microplate Sealer"):
    """Connect to the PlateLoc device and return the service handle.

    Args:
        device_name: UniteLabs service name for the PlateLoc device.

    Returns:
        Tuple of (plateloc_service, client).
    """
    logger = get_run_logger()
    logger.info(f"Connecting to PlateLoc: {device_name!r}")
    plateloc, client = await get_plateloc_service(device_name)
    logger.info(f"Connected | available modules: {list(plateloc.modules.keys())}")
    return plateloc, client


@task(
    name="Step: Open PlateLoc Stage",
    log_prints=True,
    cache_policy=NONE,
    retries=3,
    retry_delay_seconds=5,
)
async def open_plateloc_stage(plateloc) -> None:
    """Move the PlateLoc stage to the OUT (open) position.

    Args:
        plateloc: Connected PlateLoc service instance.
    """
    logger = get_run_logger()
    logger.info("Moving stage OUT (opening)...")
    await plateloc.stage_controller.actions["move_stage_out"]()
    logger.info("Stage is now in OUT position")


@task(
    name="Step: Close PlateLoc Stage",
    log_prints=True,
    cache_policy=NONE,
    retries=3,
    retry_delay_seconds=5,
)
async def close_plateloc_stage(plateloc) -> None:
    """Move the PlateLoc stage to the IN (closed/sealed) position.

    Args:
        plateloc: Connected PlateLoc service instance.
    """
    logger = get_run_logger()
    logger.info("Moving stage IN (closing)...")
    await plateloc.stage_controller.actions["move_stage_in"]()
    logger.info("Stage is now in IN position — plate sealed")
