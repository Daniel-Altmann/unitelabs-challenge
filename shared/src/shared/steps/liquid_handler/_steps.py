"""
Liquid Handler Steps (@step)

Scientifically atomic units of work for the Hamilton Microlab STAR.
Each function is tracked by the workflow engine (Prefect) as a discrete step.
"""

from prefect.cache_policies import NONE
from unitelabs.labware.liquids import PredefinedLiquids
from unitelabs.labware.biorad import Biorad_96_Wellplate_200ul_PCR
from unitelabs.labware.hamilton.carriers import PLT_CAR_L5PCR_A00, TIP_CAR_480_A00
from unitelabs.labware.hamilton.liquids.liquid_classes_water import (
    HamiltonTip_300_Water_DispenseSurface_Empty,
)
from unitelabs.labware.hamilton.tips import HamiltonTip_300, HamiltonTipRack_300
from unitelabs.labware.plates import Plate
from unitelabs.liquid_handling.hamilton import MicrolabSTAR
from unitelabs.liquid_handling.testing import MicrolabSTARMock
from unitelabs.liquid_handling import DispensePipetteMode, MixingParameterSet
from unitelabs.liquid_handling.hamilton import ChannelsAspirateParameterSet, ChannelsDispenseParameterSet
from prefect import get_run_logger, task

from shared.library.labware import CustomDemoPlate


from ._helpers import create_liquid_handler

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ROW_LABELS = "ABCDEFGH"
CHANNELS = list(range(8))
TRANSFER_VOLUME = 100  # µL
MIX_VOLUME = 80  # µL
MIX_CYCLES = 3
COLUMNS_TO_TRANSFER = 3
DISPENSE_HEIGHT = 3.0  # mm above well bottom
MIX_HEIGHT = 0.5  # mm above well bottom
LIQUID_CLASS = HamiltonTip_300_Water_DispenseSurface_Empty


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------


@task(name="Step: Create Liquid Handler", log_prints=True, retries=2, retry_delay_seconds=5)
async def create_liquid_handler_step(simulate: bool, device_name: str) -> MicrolabSTAR | MicrolabSTARMock:
    """
    Instantiate, configure, and initialize the liquid handler.

    Args:
      simulate: If True, use MicrolabSTARMock (no hardware required).
      device_name: UniteLabs service name for the real instrument.

    Returns:
      Initialized MicrolabSTAR (or mock) instance.
    """
    logger = get_run_logger()
    mode = "SIMULATION" if simulate else "HARDWARE"
    logger.info(f"Creating liquid handler [{mode}] | device={device_name!r}")
    lh = await create_liquid_handler(simulate=simulate, device_name=device_name)
    pip_channels = lh.configuration.get("pip_channel_count", "N/A")
    logger.info(f"Liquid handler ready | pipette channels: {pip_channels}")
    return lh


@task(name="Step: Setup Deck", log_prints=True)
async def setup_deck_step(
    lh: MicrolabSTAR | MicrolabSTARMock,
) -> tuple[
    MicrolabSTAR | MicrolabSTARMock, HamiltonTipRack_300, Biorad_96_Wellplate_200ul_PCR, Biorad_96_Wellplate_200ul_PCR
]:
    """
    Build the deck layout: tip rack, source plate, destination plate, and custom plate.

    Args:
      lh: Initialized liquid handler instance.

    Returns:
      Tuple of (lh, tip_rack, source_plate, dest_plate).
    """
    logger = get_run_logger()
    deck = lh.deck

    # Tip carrier (tracks 1-6) with one rack of standard tips
    tip_carrier = TIP_CAR_480_A00()
    deck.add(tip_carrier, track=1)
    tip_rack = HamiltonTipRack_300()
    tip_carrier[0] = tip_rack
    tip_rack.fill(HamiltonTip_300())
    logger.info("Tip carrier on track 1 (HamiltonTipRack_300)")

    # Plate carrier (tracks 7-12)
    plate_carrier = PLT_CAR_L5PCR_A00()
    deck.add(plate_carrier, track=7)

    # Source: BioRad PCR plate, pre-filled with 200 µL water in columns 1-3
    source_plate = Biorad_96_Wellplate_200ul_PCR()
    plate_carrier[0] = source_plate
    for col in range(1, COLUMNS_TO_TRANSFER + 1):
        for row in ROW_LABELS:
            source_plate[f"{row}{col}"].container.add_liquid(PredefinedLiquids.WATER, 200)
    logger.info("Source plate (BioRad PCR) on site 0 — 200 µL water in columns 1-3")

    # Destination: BioRad PCR plate (empty)
    dest_plate = Biorad_96_Wellplate_200ul_PCR()
    plate_carrier[1] = dest_plate
    logger.info("Destination plate (BioRad PCR) on site 1 — empty")

    # Custom plate on site 2 — demonstrates custom labware on the deck
    custom_plate = CustomDemoPlate()
    plate_carrier[2] = custom_plate
    for row in ROW_LABELS:
        custom_plate[f"{row}1"].container.add_liquid(PredefinedLiquids.WATER, 150)
    logger.info("Custom demo plate (CustomDemoPlate) on site 2 — 150 µL water in column 1")

    logger.info(f"Deck layout:\n{deck.summary()}")
    return lh, tip_rack, source_plate, dest_plate


@task(name="Step: Transfer Column", log_prints=True, cache_policy=NONE)
async def transfer_column_step(
    lh: MicrolabSTAR | MicrolabSTARMock,
    tip_rack: HamiltonTipRack_300,
    source_plate: Plate,
    dest_plate: Plate,
    column: int,
    mix_after: bool = False,
) -> None:
    """
    Transfer one column (8 wells) from source plate to destination plate.

    Performs: pick up tips → aspirate → dispense (with optional mixing) → discard tips.
    Tips are always discarded, even on pipetting errors.

    The individual SDK operations (pick_up_tips, aspirate, dispense, discard_tips) are
    atomic hardware commands — they are not wrapped in separate @step functions because
    steps must not call other steps. They are operations, not steps.

    Args:
      lh: Initialized liquid handler instance.
      tip_rack: Tip rack to draw from.
      source_plate: Source labware.
      dest_plate: Destination labware.
      column: 0-indexed column number.
      mix_after: If True, mix after dispensing (3 cycles x 80 µL).
    """

    logger = get_run_logger()
    col_label = column + 1

    source_wells = [source_plate[f"{r}{col_label}"] for r in ROW_LABELS]
    dest_wells = [dest_plate[f"{r}{col_label}"] for r in ROW_LABELS]
    logger.info(f"Column {col_label}: transferring {TRANSFER_VOLUME} µL x 8 wells")

    # Pick up tips (operation)
    tip_spots = tip_rack.next_tips(count=len(CHANNELS))
    await lh.pipettes.pick_up_tips(channels=CHANNELS, spots=tip_spots)
    logger.info(f"Picked up {len(CHANNELS)} tips")

    try:
        # Aspirate (operation) — uses cLLD by default
        aspirate_params = ChannelsAspirateParameterSet(
            channels=CHANNELS,
            volume=TRANSFER_VOLUME,
            liquid_class=LIQUID_CLASS,
        )
        await lh.pipettes.aspirate(source=source_wells, parameters=aspirate_params)
        logger.info(f"Aspirated from {len(source_wells)} wells")

        # Dispense (operation) — with optional post-dispense mixing
        if mix_after:
            mixing = MixingParameterSet(
                cycles=MIX_CYCLES,
                volume=MIX_VOLUME,
                liquid_offset=MIX_HEIGHT,
            )
            dispense_params = ChannelsDispenseParameterSet(
                channels=CHANNELS,
                volume=TRANSFER_VOLUME,
                liquid_class=LIQUID_CLASS,
                pipette_mode=DispensePipetteMode.BOTTOM,
                lld_mode=False,
                liquid_offset=DISPENSE_HEIGHT,
                mixing=mixing,
            )
            logger.info(f"Dispensing with mixing: {MIX_CYCLES} cycles x {MIX_VOLUME} µL")
        else:
            dispense_params = ChannelsDispenseParameterSet(
                channels=CHANNELS,
                volume=TRANSFER_VOLUME,
                liquid_class=LIQUID_CLASS,
                pipette_mode=DispensePipetteMode.BOTTOM,
                lld_mode=False,
                liquid_offset=DISPENSE_HEIGHT,
            )

        await lh.pipettes.dispense(target=dest_wells, parameters=dispense_params)
        logger.info(f"Dispensed to {len(dest_wells)} wells")

    except Exception as e:
        logger.error(f"Pipetting error on column {col_label}: {e}")
        raise

    finally:
        # Always discard tips (operation)
        await lh.pipettes.discard_tips(channels=CHANNELS)
        logger.info("Tips discarded")
