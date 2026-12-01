"""Plan an assay using the event API key. Model output is data."""
import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

from compiler import ROOT, generate, validate
from schema import PLAN

sys.path.insert(0, str(ROOT / "scripts"))
from usage_log import UsageLog


def propose(protocol, level, owner, model, audit):
    cards = (ROOT / "weekend/CARDS.md").read_text()
    messages = [{"role": "system", "content": cards}, {"role": "user", "content": protocol}]
    if not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Configure the event API key in .env")
    secrets = [os.environ[k] for k in ("OPENAI_API_KEY", "CLIENT_SECRET") if os.environ.get(k)]
    if any(secret in json.dumps(messages, ensure_ascii=False) or secret in protocol for secret in secrets):
        raise ValueError("Input contains a configured credential")
    audit.mkdir(parents=True, exist_ok=True)
    log = UsageLog(audit / "usage.json", level, model, owner)
    payload = {"model": model, "messages": messages, "response_format": {"type": "json_schema", "json_schema": {"name": "photometry", "strict": True, "schema": PLAN}}}
    request = urllib.request.Request("https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode(), headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
        "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:
        answer = json.load(response)
    log.record(answer)
    content = answer["choices"][0]["message"]["content"]
    for secret in secrets:
        content = content.replace(secret, "[redacted]")
    with (audit / "transcript.jsonl").open("a") as out:
        for message in [*messages, {"role": "assistant", "content": content}]:
            out.write(json.dumps(message) + "\n")
    plan = json.loads(content)
    for key in ("spin", "calibration", "guided", "robot"):
        if plan.get(key) is None:
            plan.pop(key, None)
    (audit / "plan.json").write_text(json.dumps(plan, indent=2))
    validate(plan)
    return plan


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("protocol", type=Path)
    cli.add_argument("--level", required=True, type=int, choices=range(1, 9))
    cli.add_argument("--owner", default=json.loads((ROOT / "weekend/event.json").read_text())["openai_key_owner"])
    cli.add_argument("--model", required=True)
    args = cli.parse_args()
    audit = ROOT / f".weekend-runs/level-{args.level}"
    plan = propose(args.protocol.read_text(), args.level, args.owner, args.model, audit)
    print(generate(plan, args.level))
