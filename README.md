# The Next Experiment Hackathon: UniteLabs Challenge

Build an AI agent that turns a lab protocol into a workflow and runs it on lab devices through the UniteLabs
platform.

- The challenge, the story, and the 4 levels: [CHALLENGE.md](CHALLENGE.md)
- The protocols: [challenges/](challenges/)
- How you are judged, and what you hand over: [JUDGING.md](JUDGING.md)
- The devices: [DEVICES.md](DEVICES.md)
- The rules for workflow code and the event rules: [AGENTS.md](AGENTS.md)
- The UniteLabs docs: [docs.unitelabs.io](https://docs.unitelabs.io). Agents can read them through the docs MCP
  server, `https://docs.unitelabs.io/mcp`.

## Prerequisites

- git, and an account on a git host (GitHub or GitLab) for your team's repository
- [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 or later if you do not have it. The UniteLabs
  packages come from a public package index: you need no token.
- Your coding tools and your agent
- After team matching: your team's `.env` file, and an OpenAI key for each participant

## Set up

1. One person of the team gets the repository and pushes it to a new repository of the team. Keep the tag
   `event-v1`: `scripts/check.py` compares the protected files with it.

   ```bash
   git clone <repository URL from the reveal> lab4-<team>
   cd lab4-<team>
   git remote rename origin event
   git remote add origin <URL of your team's new repository>
   git push -u origin HEAD --tags
   ```

   The others clone the team's repository. To get a later fix from the organizers: `git pull event main`.

2. Copy your team's `.env` file into the repository root. Check that it has `TEAM_NAME` and `DEVICE_SET`.
   Do not commit it (`.gitignore` excludes it).
3. Install the example workflow and run it locally:

   ```bash
   uv sync --directory w01-hello-world
   uv run --directory w01-hello-world workflow
   ```

4. Deploy it and run it on the platform:

   ```bash
   uv run scripts/deploy.py w01-hello-world
   uv run scripts/run.py start w01-hello-world --follow
   ```

   The run waits about 1 to 2 minutes for a worker, then completes in a few seconds. The platform shows it as
   `[<your team>] Hello World`.

5. Look up your devices: `shared/src/shared/devices.py` lists the devices of your set (`DEVICE_SET`) by
   service ID and display name. [DEVICES.md](DEVICES.md) tells you what each device type can do.
6. Open the platform in your browser to see your runs and devices. The address and the login come with your
   `.env`.

## Repository

```
├── CHALLENGE.md  JUDGING.md  AGENTS.md  DEVICES.md
├── SUBMISSION.template.md       # copy to SUBMISSION.md for the handover
├── challenges/                  # the 4 level protocols
├── scripts/
│   ├── deploy.py                # deploy a workflow (adds your team tag)
│   ├── run.py                   # start, follow, and resume runs; act as the operator
│   ├── check.py                 # check your repository before you submit
│   └── usage_log.py             # write usage.json for a timed run
├── shared/src/shared/           # code for all workflows
│   ├── devices.py               # device sets and check_device()
│   ├── steps/                   # your reusable steps, one folder per device type
│   └── utils/                   # operator_confirm() and ask_operator()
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
| Check your repository before you submit | `uv run scripts/check.py` |

`<slug>` is `[project].name` in the workflow's `pyproject.toml`.

## Submit

Before 16:15: fill in `SUBMISSION.md` (copy [SUBMISSION.template.md](SUBMISSION.template.md)), run
`uv run scripts/check.py`, tag the commit `submission`, push it, and send the submission form. JUDGING.md,
"Handovers", gives the details.

## Terms

| Term | Meaning |
|---|---|
| Platform | The UniteLabs platform. It runs your deployed workflows and connects the devices. All teams share one tenant (one installation). |
| Device | A lab instrument on the platform. At the event, every device is a simulation that behaves like the real one. |
| Connector | The software that connects one device to the platform. The SDK calls it a service. |
| Service ID | The ID of a connector. `check_device()` returns it, and `Client().get_service(service_id)` connects to it. |
| Device set | The devices of your team: `DEVICE_SET` in `.env`. Each team has its own set, with its own robot arm. |
| Workflow | Your Python program for one protocol: workflow, phases, steps, helpers (AGENTS.md). |
| Slug | `[project].name` in a workflow's `pyproject.toml`. The scripts take it as the workflow's name. |
| Bundle | The zip of your workflow and `shared/` that `scripts/deploy.py` uploads. The platform runs the bundle, not your local files. |
| Worker | The platform process that runs your bundle. It does not get your `.env`. |
| Run | One execution of a deployed workflow on the platform. It has a run ID. |
| Teach point | A stored position of the robot arm. |
