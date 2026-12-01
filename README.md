# UniteLabs Challenge

Turn a lab protocol into a workflow and run it on simulated lab devices.

## Try the demo

Install [uv](https://docs.astral.sh/uv/) and run this from the repository root.

```sh
uv run --python 3.12 weekend/experiment_api.py --demo
```

Open [Experiment Studio](http://127.0.0.1:8792). Create an experiment, enter a protocol, and choose **Agent starten**.
Approve the proposal, then choose **Demo-Lauf starten**. Follow the run and answer any prompts in the thread.

## Run on the event simulator

Copy `.env.example` to `.env`. Add `CLIENT_SECRET` and `OPENAI_API_KEY`, plus your team's `TEAM_NAME` and `DEVICE_SET`.
Get the event credentials and team assignments from the [event page](https://unitelabs.notion.site/Next-Experiment-Hackathon-UniteLabs-Challenge-42703b686b5f80939f7fed4f16bb6c06). Keep `.env` out of Git.

Deploy Level 1 and run it with automatic operator answers.

```sh
uv run scripts/deploy.py w02-photometry
uv run scripts/demo_operator.py w02-photometry
```

For another level, use its workflow name. Level 8 also needs `--answers answers.json`.

## More details

- [Full guide](docs/guide.md) for setup, commands, demo answers, and submission
- [Challenge protocols](challenges/) and [workflow rules](AGENTS.md)
