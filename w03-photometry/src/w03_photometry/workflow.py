from unitelabs.sdk import workflow
from .phase_01_measure import phase_mix, phase_measure

from .phase_02_spin import phase_spin

@workflow(name="Level 2")
async def photometry_flow() -> None:
    await phase_mix(800, 120)
    balance = await phase_spin("L2", {'rcf': 1000, 'rpm': 2930, 'seconds': 120, 'ramp': 9, 'brake': 9, 'cutoff': 50, 'tolerance_g': 2, 'attempts': 3, 'time_at_speed': True})
    if balance is None:
        return
    await phase_measure("L2", None, False, balance)
