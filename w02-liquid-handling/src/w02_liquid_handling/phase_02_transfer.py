"""
Phase 02: Transfer

Executes column-by-column plate-to-plate liquid transfers.
Columns 1 and 2 are transferred without mixing; column 3 is transferred
with post-dispense mixing.

End state (checkpoint): All columns transferred, tips discarded,
source plate depleted in the target columns, destination plate filled.
"""

from shared.steps.liquid_handler import transfer_column_step
from unitelabs.labware import Plate
from unitelabs.labware.hamilton import HamiltonTipRack_300
from unitelabs.liquid_handling.hamilton import MicrolabSTAR
from unitelabs.sdk import get_logger, phase

COLUMNS_TO_TRANSFER = 3


@phase(name="Phase 02: Transfer")
async def transfer(
    lh: MicrolabSTAR,
    tip_rack: HamiltonTipRack_300,
    source_plate: Plate,
    dest_plate: Plate,
) -> None:
    """
    Transfer columns from source plate to destination plate.

    Columns 1-2: no mixing.
    Column 3: post-dispense mixing (3 cycles x 80 µL).

    Steps:
      1. transfer_column_step (col 0) — no mix
      2. transfer_column_step (col 1) — no mix
      3. transfer_column_step (col 2) — mix_after=True

    Args:
      lh: Initialized liquid handler.
      tip_rack: Tip rack on the deck.
      source_plate: Source BioRad PCR plate.
      dest_plate: Destination BioRad PCR plate.
    """

    logger = get_logger()
    logger.info(f"Phase 02: Transfer | columns=1-{COLUMNS_TO_TRANSFER}")

    for col in range(COLUMNS_TO_TRANSFER - 1):
        await transfer_column_step(
            lh=lh,
            tip_rack=tip_rack,
            source_plate=source_plate,
            dest_plate=dest_plate,
            column=col,
            mix_after=False,
        )

    # Final column with post-dispense mixing
    await transfer_column_step(
        lh=lh,
        tip_rack=tip_rack,
        source_plate=source_plate,
        dest_plate=dest_plate,
        column=COLUMNS_TO_TRANSFER - 1,
        mix_after=True,
    )

    logger.info(f"Phase 02 complete — {COLUMNS_TO_TRANSFER} columns transferred")
