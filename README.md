# Workcell Review

Workcell Review turns a lab protocol into a workflow for the UniteLabs workcell. Review the proposed
steps in a 3D timeline, follow the run, and handle operator requests from the console.

## Start the demo

Install Node.js 22.12 or newer with npm, and [uv](https://docs.astral.sh/uv/) with Python 3.12 or newer.
Run the commands from the repository root.

**Windows PowerShell**

```powershell
npm.cmd --prefix app ci
npm.cmd --prefix app run build
$env:PYTHONUTF8 = '1'
uv run --locked --project app python -m uvicorn app.entrypoint:app --host 127.0.0.1 --port 8793
```

**macOS or Linux**

```bash
./app/start
```

Open [Workcell Review](http://127.0.0.1:8793). Choose **Wash check**, select **Prepare plan**, and
inspect the 3D timeline. Select **Approve and run** to replay a recorded Level 1 run, then open
**Operator** when the run asks for input. The demo needs no API keys. The first installation
downloads dependencies.

## Connect to UniteLabs

Copy `.env.example` to `.env` and fill in `CLIENT_SECRET`, `OPENAI_API_KEY`, `TEAM_NAME`, and
`DEVICE_SET` using your team's event credentials. Keep `.env` out of Git.
[Event page](https://unitelabs.notion.site/Next-Experiment-Hackathon-UniteLabs-Challenge-42703b686b5f80939f7fed4f16bb6c06)

Set `UX_PLATFORM=1` and `UX_MODEL` to a model your OpenAI key can access before starting the app.
In this mode, approving a validated plan can deploy and start a workflow on your team's assigned
UniteLabs devices. The challenge's devices are platform simulators.

## Documentation

- [App guide](app/README.md) for demo playback, live commands, and the experiment overview
- [Challenge guide](docs/guide.md) for command-line workflows, operator inputs, and submission
- [Challenge protocols](challenges/) and [workflow rules](AGENTS.md)
