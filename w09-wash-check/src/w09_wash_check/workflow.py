from unitelabs.sdk import workflow
from .phase_01_measure import phase_mix, phase_measure



@workflow(name="Wash Check Demo")
async def photometry_flow() -> None:
    await phase_mix(500, 60)
    await phase_measure("L1", 0.005, True)
