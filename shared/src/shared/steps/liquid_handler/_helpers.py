"""
Liquid Handler Helpers (SDK-level operations)

Plain async functions that wrap UniteLabs SDK calls.
NOT tracked by the workflow engine — only Steps (@task) are tracked.

Custom labware definitions (e.g., CustomDemoPlate) live in
`shared.library.labware`, not here.
"""

from unitelabs.liquid_handling.hamilton import MicrolabSTAR
from unitelabs.liquid_handling.testing import MicrolabSTARMock

# ---------------------------------------------------------------------------
# SDK Connection Helper
# ---------------------------------------------------------------------------


async def create_liquid_handler(simulate: bool, device_name: str) -> MicrolabSTAR | MicrolabSTARMock:
    """
    Instantiate, configure, and initialize the liquid handler.

    Args:
      simulate: If True, use MicrolabSTARMock (no hardware required).
      device_name: UniteLabs service name for the real instrument.

    Returns:
      Initialized liquid handler instance (real or mock).
    """

    lh = MicrolabSTARMock() if simulate else MicrolabSTAR(name=device_name)

    await lh.configure()
    await lh.initialize()
    return lh
