# Submission: team-reagent

The table reproduces the run IDs recorded by team-reagent on its integration branch. Evidence coverage is described below.
Times are ISO 8601 in UTC.

Device set: sim-7

## Levels

| Level | Workflow slug | ID of a completed run |
|---|---|---|
| 1 | w02-photometry | 38aa7143-e0e9-4c5c-93eb-ab8e739e48f2 |
| 2 | w03-photometry | 621251c4-28af-4431-887c-815141813c3e |
| 3 | w04-photometry | aeb0d411-292c-4b88-abae-9b77d66726bd |
| 4 | w05-photometry | e9343bd4-88e5-421d-99d3-9db20991958c |
| 5 | w06-photometry | 2444eec8-cded-4068-902f-3ae2fab21be1 |
| 6 | | 1c0298b0-578a-43a9-b3c5-b40c9cbc044b |
| 7 | | ea7fd4cd-ef2c-4bad-8ada-e94663f445d5 |
| 8 | | |

## Timed runs

| Level | Platform run ID | Started (UTC) | Files |
|---|---|---|---|
| 1 | 38aa7143-e0e9-4c5c-93eb-ab8e739e48f2 | 2026-12-01T11:19:52Z | `timed-runs/level-1/` |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |
| 6 | | | |
| 7 | | | |
| 8 | | | |

The Level 1 usage record and transcript come from the original timed agent run. Other timed-run rows are empty because no matching usage record and transcript were available in the team checkout.

## Your agent

- Agent and device instructions live in `weekend/agent.py`, `weekend/compiler.py` and `weekend/CARDS.md`.
- OpenAI Chat Completions API. The caller selects the model with `--model`.
- From the repo root, list connected team devices with `uv run --project w01-hello-world --env-file .env python weekend/agent.py --list-devices`.
- Generate a workflow with `uv run --project w01-hello-world --env-file .env python weekend/agent.py PROTOCOL --level N --owner KEY_OWNER --model MODEL`. Review the generated plan and rehearse before deployment.

## Notes for the judges

The root contains the team's agent and the canonical Level 1 through Level 5 workflow packages from integration commit 9bde9cba32cfb38f0f1cc019f283cf5811d2ba60. The Level 1 platform log, raw result, transcript and usage record are archived together. For Levels 2 through 7, the team recorded the IDs listed above in its integration branch. Separate platform exports for those runs were unavailable in this checkout. Level 6 and Level 7 package sources and slugs were unavailable, so their slug fields are empty. Level 8 has no recorded platform run in this snapshot. [Local verification by level](local-verification/README.md) includes additional test cases and the Level 6 and 7 schedule calculations.

Workcell Studio, including the English pitch, is preserved at commit e50fa36845919a023e08c2faa65a4e4574e4fa2c in the self-contained [workcell-studio](workcell-studio/) directory. Launch it with `python workcell-studio/webapp/server.py 8743 --open`. Its local Level 4 simulations and benchmarks are documented separately from the canonical platform workflow. [Pitch PDF](workcell-studio/docs/pitch/Workcell-Studio-Pitch.pdf) and [PowerPoint with speaker notes](workcell-studio/docs/pitch/Workcell-Studio-Pitch.pptx).

The scientist console starts with `uv run --env-file .env --project w01-hello-world python weekend/ui.py --level 1 --model gpt-4.1-mini`. For a timed run use `python3 weekend/fresh.py /absolute/path/to/new-clone`. Run the agent, review the plan, then run `uv run --env-file .env weekend/run.py N start` in that clone. A pause is resumed using the operator's actual form response.
