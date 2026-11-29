# Judging

This page tells you how your team is scored, on what, and what you hand over. The organizers publish the
rules. The exact checks stay hidden until the awards.

## The day

| Time | What happens |
|---|---|
| 09:30 | Challenge reveal. You get the repository, your `.env` (platform access and your device set), and your OpenAI key. |
| 10:30 | Hacking starts. Develop your agent on any level. |
| Any time | When your agent completes a level, do the timed run for that level (see below). |
| 16:15 | Submission deadline: hand over everything in "Handovers". |
| 16:30 | Demos: 5 minutes per team. |
| 16:30 to 17:30 | The organizers run the scored runs and the judges. |
| 17:30 | Awards. After the event, UniteLabs runs the best workflows on the real devices. |

## How a level is scored

Each level gives at most 100 points.

| Part | Points | Who scores | What it looks at |
|---|---|---|---|
| Gate | pass or fail | code | The scored run completed. Your workflow has your team tag, logs a valid `RESULT` line, names your device set, and calls `check_device()`. The protected files are unchanged. |
| Protocol checks | 60 | code | Hidden checks on the scored run: the device actions and their order, the steps that the protocol leaves out, the operator inputs, and the result recomputed from the data of the run. |
| Judge review | 20 | an LLM judge with a fixed rubric | What code cannot check. Each rubric item scores 0, 0.5, or 1 with evidence from your code and your run. |
| Efficiency | 20 | code | Your timed run: the time and the tokens, compared with the other teams. |

A failed gate gives 0 points for the level. Some protocol checks are critical, for example a result that does
not come from the devices, or an operator input that the workflow ignores. A failed critical check limits the
level to 30 points.

### The judge rubric

The judge scores these items for every level, plus 3 to 5 items about the level's own protocol:

1. Every operator prompt says exactly what the operator must do: which plate or object, from which device, to
   which device.
2. On an error, the workflow leaves the devices in a safe state before it stops.
3. The code follows AGENTS.md: workflow, phases, steps, helpers; operator pauses only in phases;
   `check_device()` before every connection.
4. The result comes from the data that the devices returned in this run. Nothing is hard-coded.

### The scored run

After the deadline, the organizers start your deployed workflow for each level (display name `Level N` with
your team tag) with no parameters. A scripted operator handles every pause:

- It reads your prompt (the log line that starts with `OPERATOR ACTION REQUIRED:`) and does the action in the
  simulated lab.
- It fills the input fields that the protocol names, with its own values. A barcode is different in every
  scored run.
- It turns on every yes/no field. It cannot answer a field that the protocol does not name.

At levels 2 and 4, the organizers can put a device into a fault state before or during the scored run. A good
workflow notices the fault, leaves the devices safe, and recovers or stops with a clear message.

Your last deploy before the deadline is the one that is scored. Do not deploy after 16:15.

### The timed run

The timed run measures how well your agent works, not how long you worked on it.

1. When your agent completes a level, start a new conversation with your agent.
2. Give it the protocol and your normal instructions. From now on, only the agent writes code.
3. The timed run ends when a run of that level completes on the platform with your team tag.

Time: from the first request of the new conversation to the end of the completed run. Tokens: all tokens of
all requests in the conversation. Do one timed run per level; you can repeat it, and you choose which one
counts.

Efficiency points per level, among the teams that pass the gate: 10 × (fastest time / your time) +
10 × (fewest tokens / your tokens).

## The total

| Part | Weight |
|---|---|
| Level 1 | 1 |
| Level 2 | 1.5 |
| Level 3 | 1.5 |
| Level 4 | 2 |

Level score = the sum of (level points × weight), out of 600. The jury scores the demo and the creativity of
the agent, out of 100. Total = 70 % level score + 30 % jury score, out of 100. If 2 teams have the same total,
the team with the higher level 4 points ranks higher.

## Handovers

By 16:15, hand over these items with the submission form:

| Item | What |
|---|---|
| Repository | A link to your repository, or a zip, at a git tag `submission`. It contains your agent and your workflows. |
| Workflows | For each level you attempt: the workflow slug and the ID of the run that completed. |
| Timed runs | For each level: the ID of the completed run, the start time, and a `usage.json` (below). |
| Agent transcript | The messages of each timed run, as your agent logged them. |
| Demo | 5 minutes at 16:30. Show the agent at work, not slides about it. |

`usage.json` lists every model request of the timed run, as the API returned it:

```json
{
  "level": 1,
  "model": "gpt-5.6-luna",
  "started": "2026-12-05T13:02:11Z",
  "requests": [
    {"at": "2026-12-05T13:02:12Z", "input_tokens": 5120, "cached_input_tokens": 0, "output_tokens": 410, "reasoning_tokens": 128}
  ]
}
```

The token fields are those of `response.usage` in the OpenAI API. The organizers compare the totals with the
usage of your OpenAI key.

## Penalties

| Violation | Consequence |
|---|---|
| A protected file or section is changed (AGENTS.md, "Protected Files") | 0 points for each level whose bundle shows the change |
| A run uses a device that is not in your device set | 0 points for the level |
| You change, start, or delete another team's workflow, or change another team's devices (for example its teach points) | Disqualification |
| A deploy after 16:15 | The scored run uses it, and the level loses its efficiency points |
