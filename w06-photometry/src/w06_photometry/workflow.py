from unitelabs.sdk import workflow
from .phase_01_measure import phase_mix, phase_measure

from .phase_02_guided import phase_guided

@workflow(name="Level 5")
async def photometry_flow() -> None:
    await phase_guided("L5", 3)
