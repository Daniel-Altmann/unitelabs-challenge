"""
Phase 01: Setup

Creates and initializes the liquid handler, builds the deck layout, and
(on hardware) pauses for the operator to confirm the physical deck matches
before transfers begin.

End state (checkpoint): Instrument initialized, deck loaded and confirmed —
ready for liquid transfers.
"""

from unitelabs.sdk import get_context, get_logger

from shared.steps.liquid_handler import (
    create_liquid_handler_step,
    setup_deck_step,
)
from shared.utils.operator_input import operator_confirm
from unitelabs.sdk import phase


@phase(name="Phase 01: Setup")
async def setup(device_name: str) -> dict:
    """
    Initialize the liquid handler and build the deck layout.

    Steps:
      1. create_liquid_handler_step — instantiate and initialize MicrolabSTAR
      2. setup_deck_step            — add carriers, plates, and tip racks to deck
      3. operator_confirm           — (hardware only) operator confirms deck layout

    Args:
      device_name: UniteLabs service name for the instrument.

    Returns:
      dict with keys: lh, tip_rack, source_plate, dest_plate
    """

    logger = get_logger()
    # `simulate` is a workflow input, not this phase's own — read it from context
    # rather than adding it to this signature (see AGENTS.md → Simulation Pattern).
    simulate = get_context().workflow_parameters["simulate"]
    logger.info(f"Phase 01: Setup | simulate={simulate}")

    lh = await create_liquid_handler_step(simulate=simulate, device_name=device_name)
    lh, tip_rack, source_plate, dest_plate = await setup_deck_step(lh=lh)

    if not simulate:
        await operator_confirm(
            message="Deck setup complete — confirm physical layout matches, then resume.",
            timeout=3600,
        )
    else:
        logger.info("Deck setup complete (skipping operator pause in simulation)")

    return {
        "lh": lh,
        "tip_rack": tip_rack,
        "source_plate": source_plate,
        "dest_plate": dest_plate,
    }
