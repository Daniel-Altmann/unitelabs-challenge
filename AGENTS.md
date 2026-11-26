# AGENTS.md — Workflow Authoring Rules

This document defines the rules that AI coding agents **and human developers** MUST follow
when creating or modifying workflows in this repository. It codifies the UniteLabs
three-layer workflow taxonomy.

---

## The Three-Layer Taxonomy

Every piece of workflow code belongs to exactly one layer:

```
┌─────────────────────────────────────────────────────────────┐
│  @workflow(retries=0)     Workflow                          │
│  Complete lab protocol — entry point + phase orchestration  │
└──────────────────────┬──────────────────────────────────────┘
                       │ calls
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  @phase(retries=1, retry_delay=60)        Phase             │
│  Distinct stage — ends in stable, checkpointed condition    │
└──────────────────────┬──────────────────────────────────────┘
                       │ calls
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  @step(retries=3, retry_delay_seconds=5)   Step             │
│  Scientifically atomic action on one device                 │
└──────────────────────┬──────────────────────────────────────┘
                       │ calls
                       ↓
┌ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┐
│  plain async def           Helper                           │
│  Raw hardware command — NOT tracked by the workflow engine  │
└ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┘
```

> **Note on SDK vs Prefect decorators:** The diagram shows the SDK target state.
> Due to platform constraints (deploy-server validation, missing `log_prints` on `@step`),
> existing code may use Prefect's `@flow` / `@task` instead. Both are functionally
> correct — see the "Decorator Strategy" section for when to use which.

---

## Repository Shape

Each workflow is an independent application package at the repo root. A
sibling `shared/` library carries cross-workflow code.

```
workflow-template/
├── shared/                            # library (path dep for every workflow)
│   └── src/shared/
│       ├── config/                    # per-instrument constants
│       ├── library/                   # custom labware, liquid classes
│       ├── steps/                     # reusable @step functions, by component
│       └── utils/                     # cross-cutting helpers
├── w01-hello-world/                   # workflow application
│   ├── pyproject.toml
│   └── src/w01_hello_world/
│       ├── __init__.py                # docstring stub (package marker)
│       ├── __main__.py                # `main()` for `uv run workflow`
│       └── workflow.py                # the @workflow lives here
├── w02-liquid-handling/                  # workflow application
│   ├── pyproject.toml
│   └── src/w02_liquid_handling/
│       ├── __init__.py  __main__.py  workflow.py
│       ├── phase_01_setup.py
│       └── phase_02_transfer.py
└── w03-plateloc-sealer/
    └── src/w03_plateloc_sealer/
        ├── __init__.py  __main__.py  workflow.py
        ├── phase_01_prepare.py
        └── phase_02_seal.py
```

There is no uv workspace. Each workflow has its own `pyproject.toml`,
`uv.lock`, and `.venv/`. `shared` is consumed via path dep.

---

## Layer Rules

### Workflow (`@workflow` or `@flow`)

- **Decorator:** `@workflow(name="Human Readable Name", retries=0)`
- **Import:** `from unitelabs.sdk import workflow`
- **Platform fallback:** `from prefect import flow` with `@flow(name=..., retries=0)` — required
  while the deploy server does not recognize `@workflow` (see Decorator Strategy)
- **File:** `<wf>/src/<pkg>/workflow.py`
- **Function name:** `{descriptive_name}_flow`
- **Responsibilities:**
  - Import and call phases in order
  - Own high-level control flow (conditionals, loops over phases)
  - Log start/end messages
- **Must NOT:**
  - Contain step logic or make SDK calls directly
  - Call `@step` / `@task` functions directly (only phases should do that)
  - Pause for an operator (`operator_confirm()` / `pause_flow_run()`) — use a phase for operator pauses

### Phase (`@phase` subflow)

- **Decorator:** `@phase(name="Phase {NN}: {Name}", retries=1, retry_delay=60)`
- **Import:** `from unitelabs.sdk import phase`
- **File:** `<wf>/src/<pkg>/phase_{NN}_{name}.py`
- **Function name:** `phase_{descriptive_name}`
- **Responsibilities:**
  - Call steps in sequence
  - Handle phase-level error conditions
  - Call `operator_confirm()` when operator action is required (checkpoint); use raw `pause_flow_run(wait_for_input=...)` when collecting structured input
  - Return results consumed by the workflow (dict, single object, or None)
- **Must NOT:**
  - Make raw SDK calls (use steps for that)
  - Import from another workflow's `phase_*.py` files (share via `shared/steps/` instead)
- **Key rule:** operator pauses (`operator_confirm()` / `pause_flow_run()`) MUST be called inside a phase, **never** inside a `@step` / `@task`.

### Step (`@step` / `@task`)

- **Decorator:** `@step(name="Step: Human Readable Name", retries=3, retry_delay_seconds=5)`
- **Import:** `from unitelabs.sdk import step`
- **Prefect fallback:** `@task(name="...", log_prints=True, retries=3, retry_delay_seconds=5)`
  with `from prefect import task` — required while `@step` does not accept `log_prints`
  (AUT-249, see Decorator Strategy)
- **File:** `shared/src/shared/steps/{component}/_steps.py`
- **Imported via:** `shared/src/shared/steps/{component}/__init__.py`
- **Function name:** `{verb}_{noun}` or `{verb}_{noun}_step`
- **Responsibilities:**
  - Perform a single scientifically atomic action on one device
  - Log the key action at start/end
  - Call SDK helpers via functions in `_helpers.py`
  - Use `try/finally` for hardware cleanup (e.g., always discard tips even on pipetting errors)
- **Must NOT:**
  - Call other step-decorated functions (steps must not call steps)
  - Contain business logic or multi-step orchestration
  - Pause for an operator (`operator_confirm()` / `pause_flow_run()`)
- **Retry exceptions:**
  - Mechanical steps (connect, stage movement): `retries=3`
  - Setup steps (initialize instrument): `retries=2`
  - Liquid transfer steps (aspirate/dispense): `retries=0` — not idempotent
- **`cache_policy`:** Use `cache_policy=NONE` (from `prefect.cache_policies`) on any step
  with physical side effects (stage movement, liquid handling). The SDK's `@step` uses a
  `MISSING` sentinel as default, which may differ from Prefect's default caching behavior.
- **Lifecycle hooks:** `@step` supports `on_failure` and `on_completion` callbacks for
  automated cleanup or alerting. Consider `on_failure` for steps that acquire hardware
  resources.
- **Data lineage:** `@step` supports `asset_deps` for tracking data dependencies across
  steps (e.g., which plates were consumed/produced). See SDK docs for details.

### Helper (SDK wrapper)

- **File:** `shared/src/shared/steps/{component}/_helpers.py`
- **Plain `async def`** — no `@step`, `@task`, or `@flow` decorator
- Wraps SDK method calls, provides connection helpers
- NOT tracked by the workflow engine

> **Naming note:** The AGENTS.md uses "Helper" for these plain functions. Do not confuse
> this with `unitelabs.sdk.Operation`, which is an enum (`ASPIRATE`, `DISPENSE`,
> `PICK_UP_TIP`, etc.) used internally by the SDK for data-lineage tracking.

---

## Shared Library Categories

Every cross-workflow module under `shared/src/shared/` falls into one of these
categories. The deploy script ships `shared/src/shared/` (flattened to `shared/`)
into each bundle — there's no per-workflow subset list.

| Category   | What lives here                                                                | Example                                               |
| ---------- | ------------------------------------------------------------------------------ | ----------------------------------------------------- |
| `config/`  | Per-instrument constants — service names, timeouts, deck dimensions.           | `config/microlab_star.py` exporting `INSTRUMENT_NAME` |
| `library/` | Custom labware, liquid classes, hardware definitions the SDK doesn't ship.     | `library/labware/custom_demo_plate.py`                |
| `steps/`   | `@step`-decorated reusable units of work, grouped by component.                | `steps/plateloc/_steps.py`                            |
| `utils/`   | Cross-cutting utilities: operator-input wrappers, logging helpers, validators. | `utils/operator_input.py`                             |

---

## File Structure Rules

### Adding a New Step Component

When a new hardware/service component is needed:

```
shared/src/shared/steps/{component}/
├── __init__.py    # Re-exports public step functions + defines __all__
├── _helpers.py    # Private SDK wrappers (plain async def, no decorator)
└── _steps.py      # Public @step (or @task) functions
```

1. Create the directory and all three files.
2. `__init__.py` must define `__all__` with the public step names.

### Adding a New Workflow

1. Create `w{NN}-{kebab-name}/` at the repo root.
2. Inside, create `pyproject.toml` mirroring an existing workflow:
   - Set `[project].name` (kebab-case slug), version, description,
     `dependencies` (the `unitelabs-*` libs the workflow imports, plus
     `shared`). Prefect comes transitively via `unitelabs-sdk[automate]`.
   - Set `[project.scripts] workflow = "<pkg>.__main__:main"` (snake-case package name).
   - Set `[tool.unitelabs.workflow]` with `display_name`, `entrypoint`
     (`workflow.py:<flow_function>`), and `tags`.
   - Set `[[tool.uv.index]]` for the UniteLabs GitLab packages registry,
     and `[tool.uv.sources]` mapping `shared = { path = "../shared", editable = true }`
     plus each `unitelabs-* = { index = "unitelabs" }`.
3. Inside, create `src/<pkg>/`:
   - `__init__.py` — docstring stub (package marker).
   - `__main__.py` — `main()` that does `asyncio.run(<flow>())`.
   - `workflow.py` — the `@workflow(retries=0)` function.
   - `phase_{NN}_{name}.py` — one per phase.
4. Add new shared modules to `shared/src/shared/{config,library,steps,utils}/`
   as needed.
5. `uv sync --directory w{NN}-{kebab-name}` to create the venv and lockfile.
6. Add the new path to `.vscode/workflow-template.code-workspace`.

No central registry — `scripts/deploy.py` discovers workflows by reading
every top-level `*/pyproject.toml` and keeping those that declare
`[tool.unitelabs.workflow]`.

### Releasing a Workflow

Workflows ship independently via git tags of the form `<slug>/v<X.Y.Z>`. Bump
`[project].version`, commit, then `git tag <slug>/v<X.Y.Z> && git push --tags`.
`scripts/deploy.py --git-tag` refuses to deploy if the pyproject version
doesn't match the tag — pyproject is the source of truth.

See README "Releasing a Workflow" for the full flow.

---

## Import Conventions

Two rules. Absolute imports for cross-package code, relative imports for
intra-package code:

```python
# Cross-package: absolute imports.
# Same import path resolves locally AND in the deployed bundle, because the
# deploy script ships `shared/` as a sibling of the workflow source.
from shared.config.plateloc import INSTRUMENT_NAME
from shared.library.labware import CustomDemoPlate
from shared.steps.plateloc import open_plateloc_stage, close_plateloc_stage
from shared.utils.operator_input import operator_confirm

# Intra-workflow: relative imports for siblings of workflow.py.
from .phase_01_prepare import phase_prepare
from .phase_02_seal import phase_seal
from .constants import TUBES_PER_CARRIER

# Intra-step: relative imports for the step's own helpers.
from ._helpers import create_liquid_handler

# Never import from another workflow's phase_*.py files directly.
# Share logic via shared/steps/ (or shared/library/ / shared/utils/).
```

Either style — absolute self-reference (`from w02_liquid_handling.X import ...`)
or relative (`from .X import ...`) — works locally, because each workflow is
its own installable package. The bundle preserves the dev tree exactly: the
workflow source lives at `<wf-dir>/src/<pkg>/` and `shared/` is a top-level
sibling. The same import paths that resolve locally resolve on the platform,
without any rewriting.

---

## Naming Conventions

| Item                   | Pattern                                 | Example                                         |
| ---------------------- | --------------------------------------- | ----------------------------------------------- |
| Workflow directory     | `w{NN}-{kebab-case}`                    | `w03-plateloc-sealer`                           |
| Workflow package       | `w{NN}_{snake_case}`                    | `w03_plateloc_sealer`                           |
| Workflow flow function | `{name}_flow`                           | `plateloc_sealer_flow`                          |
| Phase file             | `phase_{NN}_{name}.py`                  | `phase_01_prepare.py`                           |
| Phase function         | `phase_{name}`                          | `phase_prepare`                                 |
| Step function          | `{verb}_{noun}` or `{verb}_{noun}_step` | `open_plateloc_stage`, `transfer_column_step`   |
| Helper function        | `{verb}_{noun}` (no `_step` suffix)     | `get_plateloc_service`, `create_liquid_handler` |

---

## Decorator Quick Reference

All three layer decorators live in `unitelabs.sdk`. For logging, prefer the SDK's
`get_logger` over Prefect's `get_run_logger` — it delegates to Prefect internally
but keeps your code engine-agnostic.

```python
from unitelabs.sdk import workflow, phase, step, get_logger
from prefect.cache_policies import NONE

# Workflow
@workflow(name="PlateLoc Sealer", retries=0)
async def plateloc_sealer_flow(device_name: str = "...") -> None:

# Phase — note: retry_delay (NOT retry_delay_seconds, unlike @step)
@phase(name="Phase 01: Prepare", retries=1, retry_delay=60)
async def phase_prepare(device_name: str) -> Any:

# Step — standard mechanical operation (connect, move, initialize)
@step(name="Step: Connect to PlateLoc", retries=3, retry_delay_seconds=5)
async def connect_to_plateloc(device_name: str):

# Step — has side effects, should not be cached
@step(name="Step: Open PlateLoc Stage", cache_policy=NONE, retries=3, retry_delay_seconds=5)
async def open_plateloc_stage(plateloc) -> None:

# Step — liquid transfer (NOT idempotent, no retry)
@step(name="Step: Transfer Column", cache_policy=NONE)
async def transfer_column_step(lh, tip_rack, source_plate, dest_plate, column: int) -> None:
```

### Current workaround (`@task` with `log_prints`)

Until `@step` supports `log_prints`, existing code uses Prefect's `@task` directly.
When reading or modifying existing steps, you will see this pattern:

```python
from prefect import task                   # <-- workaround import
from prefect.cache_policies import NONE

@task(name="Step: Open PlateLoc Stage", log_prints=True, cache_policy=NONE, retries=3, retry_delay_seconds=5)
async def open_plateloc_stage(plateloc) -> None:
```

Once `@step` gains `log_prints` support, replace `from prefect import task` with
`from unitelabs.sdk import step` and swap the decorator.

### Parameter name differences between layers

Be aware that the retry-delay parameter name differs between layers:

| Decorator | Parameter | Example |
|-----------|-----------|---------|
| `@workflow` | `retry_delay` | `@workflow(retries=0)` (no retry, so moot) |
| `@phase` | `retry_delay` | `@phase(retries=1, retry_delay=60)` |
| `@step` / `@task` | `retry_delay_seconds` | `@step(retries=3, retry_delay_seconds=5)` |

Using the wrong name (e.g., `@phase(retry_delay_seconds=60)`) silently fails.

---

## Decision Flowchart: Where Does This Code Belong?

```
Is it a complete lab protocol?
├─ YES → Workflow @workflow(retries=0)
│        in <wf>/src/<pkg>/workflow.py
└─ NO ↓

Is it a distinct stage that ends in a stable checkpoint?
├─ YES → Phase @phase(retries=1, retry_delay=60)
│        in <wf>/src/<pkg>/phase_{NN}_{name}.py
└─ NO ↓

Is it a scientifically atomic action on a single device?
├─ YES → Step @step(retries=3, retry_delay_seconds=5)
│        in shared/src/shared/steps/{component}/_steps.py
└─ NO ↓

Is it a raw SDK call or private helper?
├─ YES → Helper  plain async def
│        in shared/src/shared/steps/{component}/_helpers.py
└─ NO → Consider splitting into smaller, more atomic pieces
```

---

## Retry Policy Summary

| Layer             | retries     | retry_delay         | Rationale                                 |
| ----------------- | ----------- | ------------------- | ----------------------------------------- |
| Workflow          | 0           | —                   | Human decision required on failure        |
| Phase             | 1           | 60 s                | Scientific stage — retry once after pause |
| Step (mechanical) | 3           | 5 s                 | Connection/movement issues are transient  |
| Step (liquid)     | 0           | —                   | Aspirate/dispense are not idempotent      |
| Helper            | —           | —                   | Plain async def, not tracked              |

---

## Common Mistakes to Avoid

1. **DO NOT** pause for an operator (`operator_confirm()` / `pause_flow_run()`) inside a `@step` / `@task` — it must live in a `@phase`.
2. **DO NOT** call a step-decorated function from inside another step — only call steps from phases.
3. **DO NOT** put orchestration logic (loops, conditionals between steps) in a step — that belongs in a phase.
4. **DO NOT** use `retries=3` for aspirate/dispense steps — liquid transfers are not idempotent.
5. **DO NOT** forget `cache_policy=NONE` on steps that have physical side effects (stage movement, liquid handling).
6. **DO NOT** import from another workflow's `phase_*.py` files — cross-workflow reuse lives in `shared/steps/`.
7. **DO NOT** embed a module-level timestamp in `workflow_run_name` / `step_run_name` — the engine generates unique names; a module-level timestamp is evaluated at import time, not run time.
8. **DO NOT** make raw SDK calls inside a workflow's `workflow.py` — the workflow orchestrates phases, phases orchestrate steps, steps call the SDK.
9. **DO NOT** mix up `retry_delay` (on `@workflow` / `@phase`) with `retry_delay_seconds` (on `@step` / `@task`) — using the wrong name silently does nothing.
10. **DO NOT** use `from prefect import flow` for new workflows or phases unless blocked by a platform constraint (see "Decorator Strategy" section). Prefer `from unitelabs.sdk import workflow, phase` — the SDK decorators wrap Prefect with the correct defaults and naming for our taxonomy.
11. **DO NOT** mix `@flow` (workflow) with `@phase` (phase) — it crashes at runtime. `@phase` calls `Context.get_or_load()` at startup, which requires `context.json` written by `@workflow`. Switch the workflow/phase pair together: either both use SDK decorators, or both use `@flow`.

---

## Hardware Safety Pattern

Steps that acquire hardware resources (e.g., pick up tips) MUST release them on
failure. Use `try/finally` to guarantee cleanup:

```python
@step(name="Step: Transfer Column", cache_policy=NONE)
async def transfer_column_step(lh, tip_rack, source_plate, dest_plate, column: int) -> None:
    tip_spots = tip_rack.next_tips(count=8)
    await lh.pipettes.pick_up_tips(channels=CHANNELS, spots=tip_spots)

    try:
        await lh.pipettes.aspirate(source=source_wells, parameters=aspirate_params)
        await lh.pipettes.dispense(target=dest_wells, parameters=dispense_params)
    except Exception:
        logger.error("Pipetting error — discarding tips before re-raising")
        raise
    finally:
        await lh.pipettes.discard_tips(channels=CHANNELS)  # ALWAYS runs
```

This "always-cleanup" pattern prevents tips from being left on channels after
errors, which would block subsequent operations or damage the instrument.

---

## Simulation Pattern

Workflows that control hardware should accept a `simulate: bool = True` parameter.
Read it from `context.workflow_parameters` wherever it's needed — do **not** thread it
through every phase's own signature as a call argument. `simulate` is a workflow-level
input, and `@workflow` publishes it to context automatically:

```python
# workflow.py
@workflow(name="Liquid Handling Demo", retries=0)
async def liquid_handling_flow(simulate: bool = True, device_name: str = INSTRUMENT_NAME) -> None:
    result = await phase_setup(device_name=device_name)

# phase_01_setup.py
from unitelabs.sdk import get_context

@phase(name="Phase 01: Setup", retries=1, retry_delay=60)
async def phase_setup(device_name: str) -> dict:
    simulate = get_context().workflow_parameters["simulate"]
    lh = await create_liquid_handler_step(simulate=simulate, device_name=device_name)
    if not simulate:
        await operator_confirm("Confirm deck layout, then resume.")

# _helpers.py (plain async def)
async def create_liquid_handler(simulate: bool, device_name: str) -> MicrolabSTAR:
    return MicrolabSTARMock() if simulate else MicrolabSTAR(name=device_name)
```

Key points:
- Default to `simulate=True` so the workflow runs without hardware out of the box.
- `phase_setup` never declares `simulate` in its own signature — it reads it from
  `get_context().workflow_parameters` instead. If a new phase two levels deeper also
  needs it, no signature between the workflow and that phase has to change to pass it
  through. See `SDK Context System → workflow_parameters` below.
- `create_liquid_handler_step` still takes `simulate` as an ordinary argument — steps
  are the one layer where explicit arguments stay the default, since they're usually
  called with values the caller already has in hand. Reach for context when a value
  needs to cross phase boundaries it doesn't otherwise touch, not inside a single call.
- Skip operator pauses in simulation (`if not simulate: await operator_confirm(...)`).
- The mock/real decision lives in a helper, not in the step itself.

---

## Decorator Strategy: Why You May See `@flow` / `@task` Instead of SDK Decorators

### The target state

All three layer decorators come from `unitelabs.sdk`:

```python
from unitelabs.sdk import workflow, phase, step, get_logger
```

The SDK decorators wrap Prefect's `@flow` and `@task` with taxonomy-specific
defaults, parameter names (`workflow_run_name`, `phase_run_name`, `step_run_name`),
and — in the future — automatic context and lineage integration via
`RuntimeContext` / `get_context()` (see AUT-71, lineage architecture).

### Platform constraints that block full adoption

1. **Deploy-server entrypoint validation (AUT-62, In Testing as of 2026-05-20).**
   The platform's deploy server imports the entrypoint file and scans for a function
   decorated with Prefect's `@flow`. The SDK's `@workflow` wraps `@flow` internally,
   but the server's introspection does not recognize it — uploads fail with HTTP 500
   (create) or 400 (update). Until AUT-62 ships, workflows that deploy to the
   platform must use `@flow` for the entrypoint function.
   **Cascade:** because the entrypoint must use `@flow`, phases in the same workflow
   must also use `@flow` — see the all-or-nothing rule below.

2. **`@step` does not accept `log_prints` (AUT-249).**
   The SDK's `@step` decorator does not yet forward all Prefect `@task` kwargs.
   `log_prints=True` is rejected with a `TypeError`. Until AUT-249 ships, steps
   that need `log_prints` must use `from prefect import task` with `@task(...)`.

3. **HITL / operator pauses with SDK decorators (DEV-807, filed 2026-05-22).**
   `operator_confirm()` (and the `pause_flow_run()` it wraps) inside an
   `@phase`-decorated function requires the platform frontend to support it. The
   main app does not yet handle pause/resume for SDK-decorated phases (Labforge
   does). Until DEV-807 is resolved, workflows that need operator pauses at
   deployment time may need `@flow` for the phase.

### All-or-nothing rule

`@workflow` and `@phase` are coupled through the context system. When `@phase` runs,
it calls `Context.get_or_load()` which reads `context.json`. That file is created
only by `@workflow`. If the workflow entrypoint uses `@flow` instead, `context.json`
is never written and `@phase` crashes at startup.

**The workflow/phase decorator pair must be uniform:**

| Stack | Workflow | Phase | Works? |
|-------|----------|-------|--------|
| Full SDK | `@workflow` | `@phase` | ✓ context created and consumed correctly |
| Full Prefect | `@flow` | `@flow` | ✓ no context involved |
| Mixed (invalid) | `@flow` | `@phase` | ✗ `@phase` crashes — no `context.json` |

Steps (`@task`) are **not** subject to this rule. They do not call `get_context()`
and work regardless of which stack the workflow/phase layer uses.

### What to use in practice

| Layer | If deploying to platform | If running locally only |
|-------|--------------------------|------------------------|
| Workflow | `@flow` from `prefect` (AUT-62 constraint) | `@workflow` from `unitelabs.sdk` |
| Phase | `@flow` from `prefect` (cascade of AUT-62 — must match workflow) | `@phase` from `unitelabs.sdk` |
| Step | `@task` from `prefect` with `log_prints=True` (AUT-249 constraint) | `@task` from `prefect` (same constraint) |
| Logger | `get_logger` from `unitelabs.sdk` (preferred) | `get_logger` from `unitelabs.sdk` |

When reading existing code you will see either the full SDK stack (`@workflow` +
`@phase`) or the full Prefect stack (`@flow` + `@flow`). Both are valid within
their own stack. Mixing — a `@flow` workflow with `@phase` phases — crashes at
runtime and is not a valid configuration.

**Do not refactor working decorators** unless specifically asked. When writing new
code, prefer SDK decorators where possible. When platform constraints require
switching to Prefect, switch the entire workflow/phase pair together — never one
without the other.

### Upcoming: RuntimeContext and data lineage

The SDK's `@workflow` decorator initializes a `RuntimeContext` (accessible via
`get_context()`) that will mediate all device and deck access. The lineage
architecture (targeting upstream `unitelabs-sdk`) uses traced
wrappers on devices and deck to emit lineage events automatically — step bodies
will not contain emit calls. This makes `@workflow` / `@phase` / `@step` load-bearing
for lineage: raw `@flow` / `@task` will not participate in automatic lineage tracking.

### Taxonomy evolution

The original ontology (Nov 2025) defined four layers: Workflow → Phase → **Block**
→ **Operation**, where Blocks were composite `@flow`-decorated subflows and
Operations were atomic `@task`-decorated connector calls. The current taxonomy
simplified this to three layers (Workflow → Phase → Step + Helper) because the
Block/Operation distinction added complexity without clear value for most workflows.
The "Step Library" (mentioned in SDK roadmap) may reintroduce some of that
structure as a curated, cross-project collection of reusable steps.

---

## SDK Context System

`@workflow` is the sole entry point that initializes the `RuntimeContext`. This
makes it load-bearing: removing or replacing it with a plain `@flow` breaks the
context lifecycle for any code that calls `get_context()`.

### Context hierarchy

```
ExecutionContext          # serializable state holder (minimal fields)
└── RuntimeContext        # subclass — available inside a running workflow
    └── Context           # static manager (provide / get_or_load / load / save)
        └── get_context() # accessor — raises LookupError outside active context
```

All four are exported from `unitelabs.sdk`:

```python
from unitelabs.sdk import Context, ExecutionContext, RuntimeContext, get_context
```

### Lifecycle

- `@workflow` creates a `RuntimeContext` at the start of each run, activates it via
  `Context.provide(ctx)`, and persists it to `context.json` on exit.
- `@phase` **consumes** the context: it calls `Context.get_or_load()` at startup,
  which reads `context.json`. If `@workflow` has not run first (e.g., the entrypoint
  uses `@flow`), `context.json` does not exist and `@phase` crashes. This is the
  mechanical reason the workflow/phase decorator choice is all-or-nothing.
- `@step` / `@task` do **not** call `get_context()` and are unaffected by which
  decorator the workflow/phase layer uses.
- `Context.get_or_load()` loads from `context.json` when no context is active (useful
  in helpers or at resume after a Prefect flow-boundary restart).

### Accessing context in phases and steps

```python
from unitelabs.sdk import get_context

@step(name="Step: ...")
async def my_step(device_name: str):
    ctx = get_context()           # returns the active RuntimeContext
    # ctx.devices, ctx.deck, etc. will be available once the lineage
    # architecture ships (see Decorator Strategy → Upcoming)
```

If there is no active context (e.g., the workflow was started with a raw `@flow`
instead of `@workflow`), `get_context()` raises `LookupError`. `@phase` hits this
indirectly: it calls `Context.get_or_load()` at entry, which attempts to load
`context.json` and fails if the file does not exist. The correct response is to
switch the entire workflow/phase pair to `@flow` (see Decorator Strategy →
all-or-nothing rule), not to remove the `@phase` decorator in isolation.

### `workflow_parameters`: read workflow inputs without threading them through

`@workflow` binds the arguments it's called with and publishes them, read-only, to
`ctx.workflow_parameters`. Any phase or step, at any depth, can read them via
`get_context().workflow_parameters` instead of accepting them as its own parameter:

```python
@workflow(name="Liquid Handling Demo")
async def liquid_handling_flow(simulate: bool = True, device_name: str = INSTRUMENT_NAME) -> None:
    ...  # simulate and device_name are now in ctx.workflow_parameters

@phase(name="Phase 03: Cleanup")
async def phase_cleanup() -> None:
    simulate = get_context().workflow_parameters["simulate"]
    ...
```

Use this for run-wide settings — `simulate`, a run mode, a feature flag — that many
phases or steps need but don't otherwise transform: put it on the workflow's own
signature once, read it from context wherever it's needed. Adding a new workflow
parameter, or reading an existing one from a phase that didn't need it before, never
requires editing an intermediate phase's or step's signature (see `Simulation Pattern`
above for a worked example). Only the **top-level `@workflow` function's** own
arguments are published this way — a phase's or step's own parameters are ordinary
arguments and are not added to `workflow_parameters`, even if that phase happens to be
called directly from the workflow.

`workflow_parameters` is a read-only mapping (`types.MappingProxyType`); treat values
read from it as immutable, and don't rely on mutating it to pass new state onward —
return values and explicit arguments still own the data flow for the workflow's own
outputs.

### Audit and Operation (data lineage)

`Audit` and `Operation` are used inside steps to record lineage events:

```python
from unitelabs.sdk import Audit, Operation

# Record that an aspirate happened (called from within a step)
Audit.emit(Operation.ASPIRATE, source=source_ref, volume_ul=100)
```

`Operation` is an enum: `ASPIRATE`, `DISPENSE`, `PICK_UP_TIP`, `PUT_DOWN_TIP`,
`DISCARD_TIP`, `MOVE_LABWARE`, `LOAD_LABWARE`, `UNLOAD_LABWARE`. These match the
closed verb vocabulary in the lineage architecture. Step bodies call `Audit.emit()`;
they do not write to any database directly.

---

## Logger Rules

**Always use `get_logger` from `unitelabs.sdk`, never `get_run_logger` from `prefect`.**

```python
from unitelabs.sdk import get_logger

logger = get_logger()
logger.info("Starting Phase 01: Setup")
```

### Why

| Function | Source | Behaviour |
|----------|--------|-----------|
| `get_logger()` | `unitelabs.sdk` | Delegates to `prefect.logging.get_run_logger()` when inside a flow/task run; falls back to `stdlib logging` otherwise. Safe to call anywhere. |
| `get_run_logger()` | `prefect` | Only valid inside a Prefect flow or task context. Raises `RuntimeError` if called outside one (e.g., in tests, scripts, or helpers). |

`get_logger` is the engine-agnostic wrapper. `get_run_logger` is a Prefect primitive
that leaks the underlying engine into your code.

### Current code state

Existing files that still use `get_run_logger` (legacy / workaround):
- `w02-liquid-handling` workflow and phase files
- All `shared/src/shared/steps/*/\_steps.py` files
- `shared/src/shared/utils/operator_input.py`

Do not propagate this pattern. When touching any of these files for another reason,
migrate the logger import as a low-risk cleanup.

---

## Client Pattern

`Client` from `unitelabs.sdk` is the only way to discover hardware services by name.
It belongs exclusively in `_helpers.py` files — never in steps or phases directly.

```python
# shared/src/shared/steps/{component}/_helpers.py
from unitelabs.sdk import Client

async def get_plateloc_service(device_name: str):
    client = Client()
    service = await client.get_service_by_name(device_name)
    if service is None:
        raise ValueError(
            f"Service '{device_name}' not found. "
            "Check the device name and that it is connected to the platform."
        )
    return service, client
```

The step then calls the helper:

```python
# shared/src/shared/steps/{component}/_steps.py
from ._helpers import get_plateloc_service

@step(name="Step: Connect to PlateLoc", retries=3, retry_delay_seconds=5)
async def connect_to_plateloc(device_name: str):
    plateloc, client = await get_plateloc_service(device_name)
    return plateloc, client
```

### Rules

- `Client()` is instantiated fresh per helper call — it is stateless.
- Return both `service` and `client` from the helper so the caller can close the
  connection if needed.
- For liquid handlers, the SDK provides dedicated classes (`MicrolabSTAR`,
  `MicrolabSTARMock`) rather than service discovery — use those in `_helpers.py`
  instead of `Client()`.
- `AsyncApiClient` and `SyncApiClient` are lower-level primitives exported by the
  SDK; use `Client` unless you have a specific reason to bypass the higher-level API.

---

## Deploy Mechanism

### Why `@flow` is required for deployed workflows (not `@workflow`)

The UniteLabs platform deploy server validates a workflow bundle by importing the
entrypoint file and searching for a function decorated with Prefect's `@flow`. The
SDK's `@workflow` wraps `@flow` internally, but the server's introspection does not
unwrap it — the check fails and the upload is rejected (HTTP 500 on create, 400 on
update).

**Workaround:** The entrypoint function must use `from prefect import flow` /
`@flow(...)` directly so the deploy server recognizes it. This is the sole reason
w02 and w03 workflow files still use raw Prefect decorators. The fix is tracked on
the platform side (AUT-62, "In Testing" as of 2026-05-20); when it ships, the
entrypoint can use `@workflow` without any workaround.

The `[tool.unitelabs.workflow].entrypoint` in `pyproject.toml` must always point to
a function that the deploy server can find — currently that means a `@flow`-decorated
function.

### Deploy script mechanics

`scripts/deploy.py` is a self-contained PEP 723 single-file script. It requires no
install and no virtualenv of its own:

```bash
uv run scripts/deploy.py --all               # deploy every discovered workflow
uv run scripts/deploy.py w02-liquid-handling  # deploy one workflow by slug
uv run scripts/deploy.py --git-tag w02-liquid-handling/v1.2.0  # release mode
```

**Discovery:** the script reads every `*/pyproject.toml` at the repo root and keeps
those that declare `[tool.unitelabs.workflow]`. There is no central registry.

**Create vs update:** the script queries the platform API for an existing workflow
with the same slug. If found, it issues a `PATCH` (update); if not, a `POST`
(create).

**Release mode (`--git-tag`):** the script refuses to deploy if `[project].version`
in `pyproject.toml` does not match the version component of the tag. `pyproject.toml`
is the version source of truth.

**Bundle structure:** `shared/src/shared/` is flattened to `shared/` in the deploy
ZIP, placed as a sibling of the workflow source directory. This preserves the same
import paths that work locally (`from shared.config.plateloc import ...`).

**Tags:** pass `--tag <label>` to attach a label to the deployed version on the
platform.

---

## Local Testing

Each workflow exposes a `workflow` console script:

```bash
# W01: Hello World (no hardware, no credentials)
uv run --directory w01-hello-world workflow

# W02: Liquid Handling in simulation (no hardware needed)
uv run --directory w02-liquid-handling workflow

# W02: Real hardware (requires .env with UniteLabs credentials)
uv run --env-file .env --directory w02-liquid-handling workflow

# W03: PlateLoc (always requires hardware)
uv run --env-file .env --directory w03-plateloc-sealer workflow
```

---

## Project Commands

```bash
# Install one workflow's deps
uv sync --directory w02-liquid-handling

# Run any workflow from its own venv
uv run --directory w02-liquid-handling workflow

# Deploy every workflow to the UniteLabs platform
# scripts/deploy.py is a PEP 723 single-file script — runs from the repo root.
uv run scripts/deploy.py --all

# Deploy a single workflow by slug
uv run scripts/deploy.py w02-liquid-handling

# Release-mode deploy (CI uses this on tag push)
uv run scripts/deploy.py --git-tag w02-liquid-handling/v1.2.0
```
