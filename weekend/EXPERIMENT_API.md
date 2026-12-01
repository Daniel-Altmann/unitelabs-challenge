# Experiment API

Run `uv run --python 3.12 weekend/experiment_api.py` from the repository root. The API listens on
`http://127.0.0.1:8792`. The database defaults to `.weekend-runs/experiments.sqlite3`. Use `--db PATH` to
use a separate SQLite file for a demo or rehearsal and `--port PORT` to change the local port.

Every `POST` takes a JSON object with `Content-Type: application/json`. The API returns `400` for invalid
input, `404` for missing records and `409` for state conflicts. Errors use `{"error":"message"}`.

## Overview and thread

| Request | Input or result |
| --- | --- |
| `GET /api/experiments` | Returns `{ "experiments": [...] }` ordered by recent activity, with run count, latest run status and pending proposal count. |
| `POST /api/experiments` | Creates a thread with `title`, `goal`, `success_criterion` and `protocol` as text. |
| `GET /api/experiments/{experiment_id}` | Returns the thread, its proposals and runs in chronological order, and the operator requests nested under each run. |
| `POST /api/experiments/{experiment_id}/close` | Closes the thread. Send `{}`. An active run must finish first. |

```powershell
$api = 'http://127.0.0.1:8792/api/experiments'
$experiment = Invoke-RestMethod $api -Method Post -ContentType 'application/json' -Body (@{
    title = 'Wash check'
    goal = 'Check for a clean wash'
    success_criterion = 'No well above 0.005 OD'
    protocol = Get-Content challenges/level-1-wash-check.md -Raw
} | ConvertTo-Json)
Invoke-RestMethod $api
Invoke-RestMethod "$api/$($experiment.id)"
```

## Iterate through a run

The routes below are relative to `/api/experiments/{experiment_id}`.

| Request | JSON fields and behavior |
| --- | --- |
| `POST /proposals` | `summary`, `rationale`, `plan` (object), `source` (`agent` or `human`). A follow-up can include `based_on_run_id` for a completed run in the same thread. |
| `POST /proposals/{proposal_id}/decision` | `decision` (`approved` or `rejected`), `actor` and optional `note`. To revise a proposal, submit a fresh one. |
| `POST /runs` | `proposal_id` and `workflow_ref` (a version or artifact reference), plus optional `platform_run_id`. Reserves one scheduled run against an approved proposal. |
| `POST /runs/{run_id}/status` | `status` (`scheduled`, `running`, `completed`, `failed` or `cancelled`). Attach `platform_run_id` here when it becomes known. A completed run needs `result` (the workflow's `RESULT` object) and may include `goal_met` (boolean). A failed run needs `error` (text). |
| `POST /runs/{run_id}/operator-requests` | `prompt`, `input_schema` (JSON Schema object with `properties`), optional `platform_node_id`. Moves the run to `awaiting_input`. |
| `POST /runs/{run_id}/operator-requests/{request_id}/answer` | `answer` (object), `actor`, `source` (`human` or `demo`). Stores the answer. The runner marks the run `running` after resuming it on the platform. |

For example, a barcode request uses `{"type":"object","properties":{"barcode":{"type":"string"}},"required":["barcode"]}`
as its `input_schema`. The operator answers with `{"answer":{"barcode":"DEMO-001"},"actor":"demo-operator","source":"demo"}`.
For this local prototype, `actor` records the submitted label. Add authentication before exposing the API beyond localhost.

The API currently stores and validates the experiment lifecycle. The agent and runner still use their existing entry
points. An integration can POST the agent's output as a proposal, reserve a run after approval, call the existing
UniteLabs deploy and run scripts, then report statuses and forms through these routes. Save the platform's node ID with
the form so the runner can forward its stored answer. After completion, the agent can use the result and success criterion
to submit a follow-up proposal. The future UI can poll the detail endpoint and render each proposal, run and operator
request using their timestamps.
