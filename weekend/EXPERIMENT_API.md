# Experiment API

Run `uv run --python 3.12 weekend/experiment_api.py` from the repository root. The API listens on
`http://127.0.0.1:8792`, where `/` serves Experiment Studio. The database defaults to
`.weekend-runs/experiments.sqlite3`. Use `--demo` for synthetic records in a separate database,
`--db PATH` for another workspace, or `--port PORT` to change the local port.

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
| `POST /agent-jobs` | Send `{}` for the first plan, or `based_on_run_id` and optional `feedback` for a follow-up. Feedback supersedes the pending agent proposal for that run. Returns `202` with the job. |
| `POST /proposals/{proposal_id}/decision` | `decision` (`approved` or `rejected`), `actor` and optional `note`. Approving a workflow proposal starts generation, rehearsal and deployment. Approving a `finish` recommendation closes the experiment. |
| `POST /proposals/{proposal_id}/comments` | `actor` and `comment`. Adds a comment to the recommendation independently of the decision. |
| `POST /proposals/{proposal_id}/start` | Send `{}` or a body with an optional Studio display `name` to start a managed run after the workflow is ready. Returns `202` with the run. |
| `POST /runs` | `proposal_id` and `workflow_ref` (a version or artifact reference), plus optional `name` and `platform_run_id`. Reserves one scheduled run against an approved proposal. |
| `POST /runs/{run_id}/name` | Set the Studio display `name` (up to 100 characters), or send `{"name":""}` to restore the numbered label. |
| `POST /runs/{run_id}/status` | `status` (`scheduled`, `running`, `completed`, `failed` or `cancelled`). Attach `platform_run_id` here when it becomes known. A completed run needs `result` (the workflow's `RESULT` object) and may include `goal_met` (boolean). A failed run needs `error` (text). |
| `POST /runs/{run_id}/operator-requests` | `prompt`, `input_schema` (JSON Schema object with `properties`), optional `platform_node_id`. Moves the run to `awaiting_input`. |
| `POST /runs/{run_id}/operator-requests/{request_id}/answer` | `answer` (object), `actor`, `source` (`human` or `demo`). Stores the answer. The runner marks the run `running` after resuming it on the platform. |

For example, a barcode request uses `{"type":"object","properties":{"barcode":{"type":"string"}},"required":["barcode"]}`
as its `input_schema`. The operator answers with `{"answer":{"barcode":"DEMO-001"},"actor":"demo-operator","source":"demo"}`.
For this local prototype, `actor` records the submitted label. Add authentication before exposing the API beyond localhost.

Live jobs use the existing constrained planner and workflow compiler. Each approved job deploys a separate `Studio`
workflow through `scripts/deploy.py`. The runner links its UniteLabs run ID, relays operator forms and answers, and
records the logged `RESULT`. A completed run with `passed: false` queues a follow-up for review. Starting that run
requires approval and an explicit start. Demo runs use synthetic readings and the same proposal and operator screens.
