"""
Workflow 02: Liquid Handling Demo

Demonstrates 8-channel plate-to-plate pipetting on a Hamilton Microlab STAR.
Transfers 100 µL of water from a BioRad PCR source plate to a BioRad PCR
destination plate across 3 columns, with post-dispense mixing on the final column.
A custom-defined plate is also placed on the deck to show how to register custom labware.

Runs in simulation by default — no hardware required.

Phases:
  01 — setup:    Create liquid handler, build deck layout, pause for operator confirmation
  02 — transfer: Execute column-by-column plate-to-plate transfers
"""

from shared.config.microlab_star import INSTRUMENT_NAME
from unitelabs.sdk import get_logger, workflow

from .phase_01_setup import setup
from .phase_02_transfer import transfer


@workflow(name="Liquid Handling Demo")
async def liquid_handling(
    simulate: bool = True,
    device_name: str = INSTRUMENT_NAME,
) -> None:
    """
    Orchestrate the full liquid handling demo.

    Args:
      simulate: If True (default), run against a mock instrument — no hardware required.
        Published to `context.workflow_parameters` by `@workflow`; `setup` reads it
        from there instead of taking it as its own argument (see AGENTS.md →
        Simulation Pattern).
      device_name: UniteLabs service name for the Hamilton Microlab STAR.
    """

    logger = get_logger()
    mode = "SIMULATION" if simulate else "HARDWARE"
    logger.info(f"Starting Liquid Handling Demo [{mode}]")

    result = await setup(device_name=device_name)

    await transfer(
        lh=result["lh"],
        tip_rack=result["tip_rack"],
        source_plate=result["source_plate"],
        dest_plate=result["dest_plate"],
    )

    logger.info("Liquid Handling Demo complete")
