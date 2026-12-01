# Workcell Review

Start the app from this checkout with `./app/start`, then open `http://127.0.0.1:8793`. The command installs locked dependencies on first use and builds the browser assets locally. It needs Node.js 22.12 or newer, npm, uv, and Python 3.12 or newer. After installation, demo playback uses local assets and does not need a connection to UniteLabs.

React and Vite keep the browser build small and load three.js on demand. FastAPI serves the browser and the run API from one localhost origin.

## Demo

- Choose **Wash check**, select **Prepare plan**, scrub the preview, then select **Approve and run**. Approval starts a replay of the completed Level 1 run from the team’s platform simulator.
- Open **Operator app** when the workflow asks for input. Complete the three native forms and use **Retry** on the explicitly injected reader fault. The replay uses the archived readings and timestamps. Form answers and fault recovery entered in the replay are marked as demo activity.
- Return to the scientist console to see the acceptance rule, well data, CSV export, and run record. **Go to read** seeks to the end of the recorded reading.
- For Levels 2–8, **Approve and run** plays the approved example timeline locally. Levels 6–7 use offline schedules and Level 8 uses the unseen rehearsal example. These simulations report timeline completion without platform measurements. To inspect multiple plates or an unfamiliar action, select **Preview timed plan** and upload [the five-plate fixture](timeline/fixtures/five-plates.json) or any JSON event list that follows [the timeline schema](timeline/schema.json). Imported timelines are available for inspection only.
- Choose **Trust & readiness** for device verification status, operator escalation and overnight checks. A successful simulator run leaves physical safe states unverified.

[Two-minute recording](demo/workcell-review.webm) · [Caption transcript and Q&A](demo/transcript.md)

## Team platform

In the original team checkout, use `UX_PLATFORM=1 UX_MODEL=<event-model> ./app/start` with the team’s existing server-side credentials and device-set configuration. The app binds to loopback. `WORKCELL_PORT` can select an alternate port. Selecting the operator surface from a second browser tab discovers the current app run without starting a workflow.

Approval calls the existing team start guard and reserves the app’s workcell before starting. The server uses the installed UniteLabs SDK for status, timeline, logs, and the scoped operator response. Operator forms enter through the platform's phase-keyed schema. Pause entry holds editing on the tablet while the workflow’s timer continues. Platform fault recovery follows the workflow forms or the escalation path. Automatic overnight readiness stays unverified without device evidence.

The app surfaces the capability of the existing planner and compiler. Offline examples cover all eight levels. The actual held-back challenge text and executable multi-plate workflows depend on the protocol workstream. The generic twin can inspect their timeline output as soon as it exists.

## Checks

`npm --prefix app test` checks deterministic scrubbing, five-plate custody, exclusivity conflicts, operator waits, and the live cursor. The browser build checks with `npm --prefix app run build`.

## Experiment threads

The **Experiments** view reads the same SQLite ledger as the experiment harness in weekend/. It refreshes thread status, approved proposals, results, and operator requests as the runner records them. Set **UX_EXPERIMENT_DB** to an absolute database path when the harness uses a custom database. The default matches Daniel’s experiment API at .weekend-runs/experiments.sqlite3 in the same checkout.
