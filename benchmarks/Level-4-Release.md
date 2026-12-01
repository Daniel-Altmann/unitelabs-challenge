# Lights Out performance and correctness

The optimized Level 4 workflow completed every measured iteration on Windows with Python 3.12.10. Three clean checkouts ran on the same machine with the same simulated instruments. The experiment compared GitHub `main` at `5022f9e`, the previously published `Niklas` at `59ac3d2` and the optimized workflow at `2b299f8`.

## Repeated Level 4 runs

| How the workflow resolves its workcell | main median / P95 | Previous Niklas median / P95 | Optimized Niklas median / P95 | Optimized faster than main / previous |
|---|---:|---:|---:|---:|
| Local environment variable | 16.423 / 27.221 ms | 17.959 / 32.970 ms | **8.804 / 15.057 ms** | 72 of 72 / 72 of 72 blocks |
| Device set embedded as in a deployment bundle | 0.459 / 0.602 ms | 0.401 / 0.583 ms | **0.340 / 0.492 ms** | 57 of 72 / 49 of 72 blocks |

Within matched blocks, the median reduction in Level 4 workflow time was **47.1% against main** and **52.7% against the previous Niklas** with the local environment setting. With the embedded device set, the corresponding reductions were **17.6%** and **14.9%**. The first configuration repeatedly attempts to import a module that is only present in a deployment bundle. Avoiding redundant workcell lookups therefore helps local runs more.

Each configuration used 72 blocks of three Level 4 calls per checkout. All six possible checkout orders occurred twelve times. Workers were warmed before measurement. Times cover the real Python workflow with simulated device responses. They exclude SDK orchestration, network, instrument motion and operator time. No Level 4 end-to-end time or official Sim 7 score was recorded. [Local measurements](L4-Release-Lokal.json) · [Bundle measurements](L4-Release-Bundle.json)

## What each run had to get right

The oracle checked the barcode, a balanced spin, a single 492 nm read, all 96 well values, ten plate transfers and all 84 expected robot moves. The sample had to end on `OUT_1` and the counterweight on `OUT_2`. Separate regression tests checked the 36 step messages, arrival of new calibration data between runs, stopping on invalid teach points and remaining at the failed step after a gripper error.

The same harness exercised both versions of the Level 1 Wash Check against the team's archived Sim 7 plate data. All 720 calls per checkout per configuration reproduced the complete platform result, including the 40 wells above threshold. In the local configuration, Level 1 recorded medians of 4.288 ms on main, 3.710 ms on the previous Niklas and 4.050 ms on the optimized checkout. The measured improvement concerns Level 4.

The local series engine also completed its maximum batch of 24 distinct barcodes and mixing durations. All 432 steps and 240 transfers followed the prepared order through six checkpoints that reopened the SQLite database. A second start after completion and an extra worker cycle produced zero additional steps. [Maximum-series regression test](../webapp/tests/test_engine.py)

## The first run in a fresh process

| Median across 18 fresh processes per checkout | main | Previous Niklas | Optimized Niklas |
|---|---:|---:|---:|
| First Level 4 workflow call | 30.63 ms | 22.01 ms | 23.52 ms |
| Workflow module import and first call | **82.65 ms** | 92.86 ms | 106.37 ms |

All 54 trials passed. Each trial used embedded deployment metadata and the same instrument responses. Each of the six checkout orders ran three times. These timings start within the fresh Python process and exclude interpreter startup. The optimization benefits repeated runs. For a first execution including imports, main had the lowest median. With 18 observations, the nearest-rank P95 is the sample maximum. [Cold-start measurements](L4-Release-Kaltstart.json)

## Repeat the comparison

From a checkout containing the benchmark harness, create three worktrees and write the reports outside them. Python 3.12 and Git are sufficient.

```sh
git worktree add --detach ../bench-main 5022f9e776ebe02fd1fa01e268d560b86af6bfe1
git worktree add --detach ../bench-previous 59ac3d2317c7a0730c656d3026102b15f9359fd1
git worktree add --detach ../bench-release 2b299f8932952256f3a402b4e537772b07113024
python benchmarks/workflow_comparison/compare.py --reference ../bench-main --previous ../bench-previous --candidate ../bench-release --pairs 72 --level1-replay ../bench-main/timed-runs/level-1/result.json --output ../release-local.json
python benchmarks/workflow_comparison/compare.py --reference ../bench-main --previous ../bench-previous --candidate ../bench-release --pairs 72 --bundle-metadata --level1-replay ../bench-main/timed-runs/level-1/result.json --output ../release-bundle.json
python benchmarks/workflow_comparison/cold.py --reference ../bench-main --previous ../bench-previous --candidate ../bench-release --blocks 18 --output ../release-cold.json
```
