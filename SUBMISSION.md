# Submission: team-reagent

Work in progress. Completed platform runs are listed below when verified.
Times are ISO 8601 in UTC.

Device set: sim-7

## Levels

| Level | Workflow slug | ID of a completed run |
|---|---|---|
| 1 | w02-photometry | 38aa7143-e0e9-4c5c-93eb-ab8e739e48f2 |
| 2 | w03-photometry | |
| 3 | w04-photometry | |
| 4 | w05-photometry | |
| 5 | w06-photometry | |
| 6 | | |
| 7 | | |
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

Leave a row empty for a level that you do not attempt.

## Your agent

- Agent and device instructions live in `weekend/agent.py`, `weekend/compiler.py` and `weekend/CARDS.md`.
- OpenAI Chat Completions API. The caller selects the model with `--model`.
- From the repo root, list connected team devices with `uv run --project w01-hello-world --env-file .env python weekend/agent.py --list-devices`.
- Generate a workflow with `uv run --project w01-hello-world --env-file .env python weekend/agent.py PROTOCOL --level N --owner KEY_OWNER --model MODEL`. Review the generated plan and rehearse before deployment.

## Notes for the judges

The developer rehearsed generated Levels 1–5 using local device doubles. Level 1 completed on Sim 7. Its operator handoffs used a fresh simulated barcode. The local scheduler is a planning prototype. Timed runs count only after a completed platform run.

The scientist console starts with `uv run --env-file .env --project w01-hello-world python weekend/ui.py --level 1 --model gpt-4.1-mini`. For a timed run use `python3 weekend/fresh.py /absolute/path/to/new-clone`. Run the agent, review the plan, then run `uv run --env-file .env weekend/run.py N start` in that clone. A pause is resumed using the operator's actual form response.
