from unitelabs.sdk import workflow
from .phase_01_measure import phase_mix, phase_measure

from .phase_02_calibrate import phase_calibrate

@workflow(name="Level 3")
async def photometry_flow() -> None:
    await phase_mix(600, 60)
    await phase_calibrate("L3", {'delay_s': 120, 'agreement_pct': 5, 'standard_increment': 10, 'cv_limit': 20, 'layout': 'paired_8_standards_30_samples'})
