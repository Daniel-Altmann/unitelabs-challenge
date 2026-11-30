# The UniteLabs Challenge: Lab 4 After Dark

Build an AI agent that reads a lab protocol and turns it into a workflow that runs on lab devices.

## The story

Lab 4 develops an ELISA for a new antibody candidate. The assay validation is due on Monday. The automation
engineer who built the lab's workflows is on leave, and the protocols are on paper.

You have the lab's devices, connected to the UniteLabs platform, and an AI agent. Your agent reads each
protocol, writes the workflow, deploys it, and runs it. The devices are simulations that behave like the real
ones: they keep their state, they take time, and they refuse a command that the real device would refuse.

The protocols are written for people who know a lab. They say what to do, not every step a device needs. A
reader with a lid needs someone to take the lid off. A centrifuge needs a counterweight. A robot arm needs to
know where things are. Your agent must find these steps, and add a human in the loop where the hardware
needs one.

After the event, UniteLabs runs the best workflows on the real devices.

## The 4 levels

The levels build on each other. Start at level 1. Each level is a protocol in [challenges/](challenges/).

| Level | Protocol | Devices | What it tests |
|---|---|---|---|
| 1 | [Wash check](challenges/level-1-wash-check.md) | BioShake, Absorbance 96 reader | The full path: protocol, workflow, deploy, run, result. Steps that the protocol leaves out. |
| 2 | [Spin down](challenges/level-2-spin-down.md) | BioShake, Hettich centrifuge, reader | Device rules and interlocks, operator input that changes the next step, recovery from a fault. |
| 3 | [Standard curve](challenges/level-3-standard-curve.md) | BioShake, 2 readers | A plate map, 2 reads, data processing into a result that a scientist accepts. |
| 4 | [Lights out](challenges/level-4-lights-out.md) | PF400 robot arm on a rail, BioShake, VSpin centrifuge with loader, reader | A workcell without an operator at each step: teach the arm, move plates, know where every plate is. |

## What every level needs

### Devices

Your team has its own device set: its own devices, its own workcell, and its own robot arm, on a platform
that all teams share. `DEVICE_SET` in `.env` names your set. `shared/src/shared/devices.py` lists the service
ID and the display name of each device in each set. Use only the devices of your set.

The protocols name devices by type ("the BioShake"). Your workflow uses the device of that type in your set.
Where a level has 2 devices of one type, the protocol names them by a word in the display name, for example
`Reader A`.

[DEVICES.md](DEVICES.md) lists, per device type, the commands, the rules the device enforces, and how the
simulation behaves. The UniteLabs docs give the SDK side.

### The workflow

Each level is one workflow package in this repository. Its display name (`[tool.unitelabs.workflow].display_name`
in its `pyproject.toml`) is `Level 1`, `Level 2`, `Level 3`, or `Level 4`. The scoring finds your workflow by
this name and your team tag. Follow [AGENTS.md](AGENTS.md).

The scored run starts your workflow with no parameters. Give every parameter a default, and make the
defaults run on the devices of your set: a `simulate` parameter, if you have one, defaults to `False`.

### Operator steps

An operator does what the workflow asks, and nothing else.

- Ask with `operator_confirm("...")`, in a phase. If you need data from the operator, use
  `ask_operator("...", Form)` with a `RunInput` form. Both are in `shared.utils.operator_input`, and both log
  the prompt with the prefix `OPERATOR ACTION REQUIRED:`.
- Use the field names that the protocol gives under "Operator inputs".
- Write the prompt for a person: which plate or object, from which device, to which device, and how it is
  oriented when that matters.

In the scored run, a scripted operator answers every pause. It does not read your text: the physical action
that a prompt asks for counts as done. It fills the fields that the protocol names, by name, and turns on
every other yes/no field, except `completed`. It leaves `completed` off: the SDK asks it after a device
command whose outcome is unknown, and the scripted operator never claims that a command completed. The judge
reads your prompts and scores them (see [JUDGING.md](JUDGING.md)).

When you test, you are the operator: `uv run scripts/run.py resume <run-id> [--data '{...}']`.

### The result

At the end, the workflow logs one line that starts with `RESULT ` followed by a JSON object on the same line.
Each protocol gives the fields. Compute every value from the data that the devices returned in this run.

- **Optical density** is the value that the reader returns for a read at the measurement wavelength with the
  reference wavelength. The reader subtracts the reference itself. Report it as the reader returns it, not
  rounded.
- **Wells** are named `A1` to `H12`. Readings are a JSON object from well name to optical density.
- **Times** are ISO 8601 in UTC, for example `2026-12-05T13:02:11Z`.

## Tools

| Task | Command |
|---|---|
| Deploy a workflow | `uv run scripts/deploy.py <slug>` |
| Start a run and follow it | `uv run scripts/run.py start <slug> --follow` |
| Act as the operator: resume a paused run | `uv run scripts/run.py resume <run-id> [--data '{"field": value}']` |
| Read the log of a run | `uv run scripts/run.py logs <run-id>` |
| See the state of a run | `uv run scripts/run.py status <run-id>` |

A run waits about 1 to 2 minutes for a worker before it starts. `run.py follow` stops when the run waits for
an operator and prints the prompt and the input fields.

## How you are judged

[JUDGING.md](JUDGING.md) gives the scoring, the timed run, and what you hand over at the end.
