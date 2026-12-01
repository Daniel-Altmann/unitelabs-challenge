from unitelabs.sdk import workflow
from .phase_01_measure import phase_mix, phase_measure

from .phase_02_robot import phase_robot

@workflow(name="Level 4")
async def photometry_flow() -> None:
    await phase_robot("L4", {'sample_in': 'IN_1', 'counter_in': 'IN_2', 'sample_out': 'OUT_1', 'counter_out': 'OUT_2', 'rpm': 1500, 'seconds': 60}, {'rpm': 500, 'seconds': 60})
