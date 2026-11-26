# Workflow Template

Template repo for workflows using the UniteLabs SDK. Follows the three-layer
taxonomy: **Workflow → Phase → Step**.

Each workflow is an **independent application package** with its own
`pyproject.toml` and `uv.lock`. A sibling `shared/` library holds the
cross-workflow pieces (per-instrument config, custom labware, reusable
`@task` steps, helpers). There is no uv workspace — per-workflow SDK pins
need to be allowed to diverge across tenants and instrument generations.

## Project Structure

```
workflow-template/
├── AGENTS.md                                 # workflow authoring rules
├── MIGRATION.md                              # rationale for the per-workflow layout
├── ruff.toml  pytest.ini  .coveragerc  .editorconfig   # shared tooling
├── .vscode/workflow-template.code-workspace  # multi-root workspace
├── .gitlab-ci.yml
├── scripts/deploy.py                         # bundle + deploy CLI (PEP 723, no root pyproject)
├── shared/                                   # library (path dep)
│   ├── pyproject.toml
│   ├── uv.lock
│   └── src/shared/
│       ├── __init__.py  py.typed
│       ├── config/                           # per-instrument constants
│       ├── library/                          # custom labware, liquid classes
│       ├── steps/                            # reusable @task functions
│       └── utils/                            # cross-cutting helpers
├── w01-hello-world/                          # workflow application
│   ├── pyproject.toml
│   ├── uv.lock
│   └── src/w01_hello_world/
│       ├── __init__.py  __main__.py  workflow.py
├── w02-liquid-handling/
│   ├── pyproject.toml
│   ├── uv.lock
│   └── src/w02_liquid-handling/
│       ├── __init__.py  __main__.py  workflow.py
│       ├── phase_01_setup.py  phase_02_transfer.py
├── w03-plateloc-sealer/
│   ├── pyproject.toml
│   ├── uv.lock
│   └── src/w03_plateloc-sealer/
│       ├── __init__.py  __main__.py  workflow.py
│       ├── phase_01_setup.py  phase_02_seal.py
└── w04-tecan-fluent-control/
    ├── pyproject.toml
    ├── uv.lock
    └── src/w04_tecan_fluent_control/
        ├── __init__.py  __main__.py  workflow.py
        ├── phase_01_connect.py  phase_02_run_method.py
```

Each workflow directory is a standalone Python package: own pyproject, own
lockfile, own virtual env, own console-script entrypoint. `shared` is consumed
via `shared = { path = "../shared", editable = true }` in each workflow's
`[tool.uv.sources]`.

## Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (latest)
- GitLab SSH access — the `unitelabs-*` SDK libraries are fetched from internal
  GitLab repos at install time.

## Setup

1. **Configure environment variables.** Copy `.env.example` to `.env` and fill in:
   - `BASE_URL` — UniteLabs API URL
   - `AUTH_URL` — UniteLabs authentication URL
   - `CLIENT_ID` — OAuth2 client ID
   - `CLIENT_SECRET` — OAuth2 client secret

2. **Install a workflow's dependencies.** Each workflow syncs independently:

   ```bash
   uv sync --directory shared
   uv sync --directory w01-hello-world
   uv sync --directory w02-liquid-handling
   uv sync --directory w03-plateloc-sealer
   uv sync --directory w04-tecan-fluent-control
   ```

   Each command creates the workflow's `.venv/` with its declared deps + the
   `shared` library installed editable. Edits to `shared/` are picked up
   without re-sync because `shared = { ..., editable = true }`.

3. **VS Code (optional).** Open `.vscode/workflow-template.code-workspace`
   instead of the bare repo folder — it loads each workflow + `shared/` as
   side-by-side roots so the per-folder `.venv` is recognized natively.

## Automated testing

To install the `dev` and `test` dependencies needed for automated testing,
add `--all-extras` to the `uv sync` command:

```bash
uv sync --directory w01-hello-world --all-extras
```

Then run the tests:

```bash
# Run tests for a specific workflow
uv run --directory w01-hello-world pytest
```
## Local e2e Testing

Each workflow exposes a `workflow` console script via `[project.scripts]`:

```bash
# Run any workflow from its own venv
uv run --directory w01-hello-world workflow

# With env vars loaded from .env (path is relative to the workflow directory)
uv run --env-file ../.env --directory w02-liquid-handling workflow

# Or invoke as a module
uv run --directory w02-liquid-handling python -m w02_liquid_handling
```

W03 runs in simulation by default — no hardware or credentials required.
W02 requires a real PlateLoc + `.env` credentials.

## Deploying Workflows

Each workflow is deployed independently. The deploy script reads identity from
the workflow's `pyproject.toml`, builds a bundle (workflow directory shipped
verbatim; `shared/src/shared/` hoisted to `shared/` at bundle root so
`import shared.steps.X` resolves without sys.path tricks), stitches workflow +
shared `[project].dependencies` into the install-time requirements list, and
ships both to the platform.

`scripts/deploy.py` declares its own dependencies via PEP 723 inline script
metadata, so `uv run` resolves them into an ephemeral env. There is no root
project — each workflow has its own venv and the deploy script gets its own
on demand.

```bash
# Deploy every workflow in the repo
uv run scripts/deploy.py --all

# Deploy a single workflow by slug ([project].name in its pyproject.toml)
uv run scripts/deploy.py w02-liquid-handling

# Attach extra platform tags (stack with --git-tag's version label)
uv run scripts/deploy.py --all --tag prod
```

### Releasing a Workflow

Each workflow ships independently via a git tag of the form
`<slug>/v<X.Y.Z>` (slug = `[project].name`, kebab-case).

To release `w02-liquid-handling` v1.2.0:

```bash
# 1. Bump the workflow's version
$EDITOR w02-liquid-handling/pyproject.toml
# (set [project].version = "1.2.0")

# 2. Commit
git add w02-liquid-handling/pyproject.toml
git commit -m "release: w02-liquid-handling v1.2.0"

# 3. Tag and push
git tag w02-liquid-handling/v1.2.0
git push origin main --tags
```

GitLab CI matches the per-workflow tag pattern and runs
`python scripts/deploy.py --git-tag w02-liquid-handling/v1.2.0`. The script
parses the tag, verifies the pyproject version matches `1.2.0` (refuses
otherwise — pyproject is the source of truth), ships the bundle, and adds
`v1.2.0` to the platform tags.

## Adding a New Workflow

See [AGENTS.md](AGENTS.md) for the full authoring rules. Mechanical checklist:

1. Create `w{NN}-{kebab-name}/` directory at the repo root.
2. Inside it, create:
   - `pyproject.toml` mirroring an existing workflow (set `[project].name`,
     version, description, dependencies, `[tool.unitelabs.workflow]`).
   - `src/w{NN}_{snake_name}/__init__.py` (docstring stub).
   - `src/w{NN}_{snake_name}/__main__.py` (`main()` → `asyncio.run(...)`).
   - `src/w{NN}_{snake_name}/workflow.py` (the `@flow(retries=0)` function).
   - `src/w{NN}_{snake_name}/phase_{NN}_{name}.py` files for each phase.
3. Add new shared code to `shared/src/shared/{config,library,steps,utils}/`
   if needed.
4. `uv sync --directory w{NN}-{kebab-name}` to generate the workflow's lockfile.
5. Add the workflow's path to `.vscode/workflow-template.code-workspace`
   `folders` array.

No central registry to edit — `scripts/deploy.py` discovers workflows by
globbing `w*-*/pyproject.toml`.

## Running Workflows via API

```bash
uv run --directory w02-liquid-handling python ../scripts/get-all-workflows-from-api.py
uv run --directory w02-liquid-handling python ../scripts/triggering_a_workflow_with_api.py
```
