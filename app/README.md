# Workcell Review

See the [root README](../README.md#start-the-demo) for Windows, macOS, and Linux startup commands.
Open [Workcell Review](http://127.0.0.1:8793). After installation, demo playback uses local assets.

React and Vite keep the browser build small and load three.js on demand. FastAPI serves the browser and the run API from one localhost origin.

## Demo

- Choose **Wash check**, select **Prepare plan**, scrub the preview, then select **Approve and run**. Approval starts a replay of the completed Level 1 run from the team’s platform simulator.
- Open **Operator** when the workflow asks for input. Complete the three native forms and use **Retry** on the explicitly injected reader fault. The replay uses the archived readings and timestamps. Form answers and fault recovery entered in the replay are marked as demo activity.
- Return to the scientist console to see the acceptance rule, well data, CSV export, and run record. **Go to read** seeks to the end of the recorded reading.
- For Levels 2–8, **Approve and run** plays the approved example timeline locally. Levels 6–7 use offline schedules and Level 8 uses the unseen rehearsal example. These simulations report timeline completion without platform measurements. To inspect multiple plates or an unfamiliar action, select **Preview timed plan** and upload [the five-plate fixture](timeline/fixtures/five-plates.json) or any JSON event list that follows [the timeline schema](timeline/schema.json). Imported timelines are available for inspection only.
- Choose **Trust & readiness** for device verification status, operator escalation and overnight checks. A successful simulator run leaves physical safe states unverified.

[Two-minute recording](demo/workcell-review.webm) · [Caption transcript and Q&A](demo/transcript.md)

## Team platform

Set up the repository-root `.env` as described in the [root README](../README.md#connect-to-unitelabs).
Run one of these commands from the repository root with a model available to your OpenAI key.
Stop the demo server first if it already occupies port 8793.

**Windows PowerShell**, after installing dependencies and building the browser assets

```powershell
$env:UX_PLATFORM = '1'
$env:UX_MODEL = 'gpt-4.1-mini'
$env:PYTHONUTF8 = '1'
uv run --locked --project app python -m uvicorn app.entrypoint:app --host 127.0.0.1 --port 8793
```

**macOS or Linux**

```bash
UX_PLATFORM=1 UX_MODEL=gpt-4.1-mini ./app/start
```

The app binds to loopback. To use a different port, change `--port` in the direct command or set
`WORKCELL_PORT` for `./app/start`. Open **Operator** in a second browser tab to follow the active
run and answer its prompts.

Approval calls the existing team start guard and reserves the app’s workcell before starting. The server uses the installed UniteLabs SDK for status, timeline, logs, and the scoped operator response. Operator forms enter through the platform's phase-keyed schema. Pause entry holds editing on the tablet while the workflow’s timer continues. Platform fault recovery follows the workflow forms or the escalation path. Automatic overnight readiness stays unverified without device evidence.

The demo includes eight examples. The Level 8 example is an offline rehearsal. The scored Level 8
workflow uses the separate request supplied by the event organizers.

## Checks

`npm --prefix app test` checks deterministic scrubbing, five-plate custody, exclusivity conflicts, operator waits, and the live cursor. The browser build checks with `npm --prefix app run build`.

## Experiment threads

The **History** tab reads the same SQLite ledger as the experiment harness in `weekend/`. It refreshes
thread status, approved proposals, results, and operator requests as the runner records them. Set
`UX_EXPERIMENT_DB` to an absolute path to use a different database. The default in the same checkout
is `.weekend-runs/experiments.sqlite3`. Use [Experiment Studio](../docs/guide.md#workcell-review-and-experiment-studio)
to create or edit experiment threads.
