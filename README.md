# The Next Experiment Hackathon: UniteLabs Challenge

Build an AI agent that turns a lab protocol into a workflow and runs it on lab devices through the UniteLabs
platform.

- The challenge, the story, and the 4 levels: [CHALLENGE.md](CHALLENGE.md)
- The protocols: [challenges/](challenges/)
- How you are judged, and what you hand over: [JUDGING.md](JUDGING.md)
- The rules for workflow code and the event rules: [AGENTS.md](AGENTS.md)
- The UniteLabs docs: [docs.unitelabs.io](https://docs.unitelabs.io). Agents can read them through the docs MCP
  server, `https://docs.unitelabs.io/mcp`.

## Prerequisites

- Python 3.12 or later
- [uv](https://docs.astral.sh/uv/)
- Your team's `.env` file and OpenAI key, which you get at the challenge reveal

## Set up

1. Copy your team's `.env` file into the repository root. Check that it has `TEAM_NAME` and `DEVICE_SET`.
   Do not commit it.
2. Install the example workflow and run it locally:

   ```bash
   uv sync --directory w01-hello-world
   uv run --directory w01-hello-world workflow
   ```

3. Deploy it and run it on the platform:

   ```bash
   uv run scripts/deploy.py w01-hello-world
   uv run scripts/run.py start w01-hello-world --follow
   ```

   The run waits about 1 to 2 minutes for a worker, then completes in a few seconds. The platform shows it as
   `[<your team>] Hello World`.

4. Look up your devices: `shared/src/shared/devices.py` lists the devices of each device set by service ID and
   display name.

## Repository

```
├── CHALLENGE.md  JUDGING.md  AGENTS.md
├── challenges/                  # the 4 level protocols
├── scripts/
│   ├── deploy.py                # deploy a workflow (adds your team tag)
│   └── run.py                   # start, follow, and resume runs; act as the operator
├── shared/src/shared/           # code for all workflows
│   ├── devices.py               # device sets and check_device()
│   ├── steps/                   # your reusable steps, one folder per device type
│   └── utils/
└── w01-hello-world/             # an example workflow: copy its layout for each level
```

Each workflow is a separate package with its own `pyproject.toml` and `uv.lock`. AGENTS.md tells you, and
your agent, how to add a workflow, a phase, and a step.

## Commands

| Task | Command |
|---|---|
| Install a workflow | `uv sync --directory <workflow>` |
| Run a workflow locally | `uv run --env-file "$PWD/.env" --directory <workflow> workflow` |
| Deploy a workflow | `uv run scripts/deploy.py <slug>` |
| Start a run on the platform and follow it | `uv run scripts/run.py start <slug> --follow` |
| Resume a run that waits for an operator | `uv run scripts/run.py resume <run-id> [--data '{"field": value}']` |
| Read the log of a run | `uv run scripts/run.py logs <run-id>` |
| Run the tests of a workflow | `uv run --directory <workflow> --extra test pytest -c ../pytest.ini tests` |

`<slug>` is `[project].name` in the workflow's `pyproject.toml`.
