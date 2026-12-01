# Local workflow verification

The team recorded seven platform run IDs in [SUBMISSION.md](../SUBMISSION.md). The root repository contains deployable workflow packages for Levels 1–5. The original timed evidence provided for Level 1 is in [timed-runs/level-1](../timed-runs/level-1). The checks below use simulated instruments or calculated schedules.

| Level | Local verification or archived evidence |
|---|---|
| 1 · Wash Check | Archived platform run with 96 readings. The studio replay reproduced the 40 wells above threshold. [Evidence](../timed-runs/level-1/) |
| 2 · Settle Spin | Six checks of the canonical workflow, including an unresolved rotor imbalance. [Results for Levels 2, 3 and 5](levels-235.json) |
| 3 · Calibration | Six checks of the canonical workflow, including a flat calibration and the operator's drift decision. [Results](levels-235.json) |
| 4 · Lights Out | Local three-version benchmark, independent cold-start tests and a 24-iteration series. [Benchmark report](../workcell-studio/benchmarks/Level-4-Release.md) |
| 5 · Guided Run | Six checks of the canonical workflow, including spill handling, a closed lid and an unconfirmed plate return. [Results](levels-235.json) |
| 6 · Kinetic Read | Local timeline and independent model. Five reads, 480 synthetic values, 96 calculated slopes, maximum deviation 14 seconds. A read 31 seconds late was rejected. [Result](level6/offline-level6.json) |
| 7 · Five Plates | Local resource scheduler. All five plates met their read windows. Across 65 modeled transfers, the revised schedule took 35:30 versus 44:40 for the baseline. [Result](level7/result.json) |
| 8 · Unseen | Twelve offline development cases passed on the team's practice request. The organizers' actual request and result schema were unavailable. [Practice result](level8/rehearsal-results.json) |

## Reproduce the local checks

Run these commands from the extracted repository root with Python 3.12. The canonical workflow checks for Levels 2, 3 and 5 and the Level 8 practice check require Pydantic 2. Level 6 and Level 7 use the Python standard library. Each command writes a new local report.

```sh
python local-verification/verify_levels_235.py . check-235.json
python local-verification/level6/rehearse_level6.py --repo . --output check-6.json
python local-verification/level7/recalculate.py --project . --output check-7.json
python local-verification/level8/verify_rehearsal.py --checkout . --output check-8-practice.json
```
