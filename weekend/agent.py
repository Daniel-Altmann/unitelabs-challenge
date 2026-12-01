"""Plan an assay using the event API key. Model output is data."""
import argparse
import asyncio
import json
import os
import sys
import urllib.request
from pathlib import Path

from compiler import ROOT, generate, validate, workflow_slug
from inventory import required_device_names
from schema import PLAN

sys.path.insert(0, str(ROOT / "scripts"))
from usage_log import UsageLog


async def available_devices() -> tuple[str, list[str]]:
    """Return connected devices in the team's set from the platform."""
    from shared.devices import current_device_set, in_set
    from unitelabs.sdk import AsyncApiClient
    from unitelabs.sdk.core.error import ClientError

    device_set = current_device_set()
    client = AsyncApiClient()
    try:
        devices = await client.list_devices(auto=True, isConnected="true")
    except ClientError as error:
        raise RuntimeError("Could not list devices on UniteLabs. Check the platform connection and .env.") from error
    finally:
        await client.close()
    return device_set, sorted({
        device.name for device in devices
        if device.name and device.server_uuids and in_set(device.name, device_set)
    })


def propose(protocol, level, owner, model, audit, *, review=None):
    if not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Configure the event API key in .env")
    if not protocol.strip():
        raise ValueError("Enter a protocol")
    device_set, devices = asyncio.run(available_devices())
    if not devices:
        raise ValueError(f"No connected devices found for {device_set}")
    cards = (ROOT / "weekend/CARDS.md").read_text(encoding="utf-8")
    messages = [
        {"role": "system", "content": cards},
    ]
    context = {"available_devices": devices, "protocol": protocol}
    schema = PLAN
    if review is not None:
        from schema import record

        context["experiment"] = review
        messages.append({"role": "system", "content": (
            "Return a German summary and rationale alongside a compilable plan. For a follow-up, explain "
            "what the previous measurement shows, what to change or hold constant, and what the operator "
            "should prepare if needed. Treat feedback as proposed changes for human review. Keep the original "
            "success criterion and OD threshold fixed. Do not infer a cause from one run, invent measurements, "
            "or silently include steps the workflow cannot execute. Only plan for washed or inert plates."
        )})
        schema = record({"summary": {"type": "string"}, "rationale": {"type": "string"}, "plan": PLAN})
    messages.append({"role": "user", "content": json.dumps(context, ensure_ascii=False)})
    secrets = [os.environ[k] for k in ("OPENAI_API_KEY", "CLIENT_SECRET") if os.environ.get(k)]
    if any(secret in json.dumps(messages, ensure_ascii=False) or secret in protocol for secret in secrets):
        raise ValueError("Input contains a configured credential")
    audit.mkdir(parents=True, exist_ok=True)
    log = UsageLog(audit / "usage.json", level, model, owner)
    payload = {"model": model, "messages": messages, "response_format": {"type": "json_schema", "json_schema": {"name": "photometry", "strict": True, "schema": schema}}}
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
    output = json.loads(content)
    plan = output["plan"] if review is not None else output
    for key in ("spin", "calibration", "guided", "robot"):
        if plan.get(key) is None:
            plan.pop(key, None)
    validate(plan)
    if review is not None and "previous_plan" in review:
        if plan["threshold"] != review["previous_plan"].get("threshold"):
            raise ValueError("Der Folgeversuch muss denselben OD-Grenzwert verwenden.")
    missing = set(required_device_names(plan, device_set)).difference(devices)
    if missing:
        raise ValueError(f"Required devices unavailable: {', '.join(sorted(missing))}")
    (audit / "plan.json").write_text(json.dumps(plan, indent=2))
    if review is not None:
        (audit / "proposal.json").write_text(json.dumps(output), encoding="utf-8")
    return plan


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("protocol", type=Path, nargs="?", help="Protocol file (UTF-8 Markdown or text)")
    cli.add_argument("--level", type=int, choices=range(1, 9))
    cli.add_argument("--owner", default=json.loads((ROOT / "weekend/event.json").read_text())["openai_key_owner"])
    cli.add_argument("--model")
    cli.add_argument("--slug", help="Use a different workflow directory, e.g. w09-wash-check")
    cli.add_argument("--list-devices", action="store_true", help="List the team's connected devices and exit")
    args = cli.parse_args()
    try:
        if args.list_devices:
            device_set, devices = asyncio.run(available_devices())
            print(f"{device_set}: {len(devices)} connected device(s)")
            for name in devices:
                print(name)
        else:
            if args.protocol is None or args.level is None or args.model is None:
                cli.error("provide PROTOCOL, --level and --model to generate a workflow")
            slug = workflow_slug(args.level, args.slug)
            if (ROOT / slug).exists():
                cli.error(f"workflow {slug} already exists; choose an unused --slug")
            audit_name = slug if args.slug else f"level-{args.level}"
            audit = ROOT / ".weekend-runs" / audit_name
            plan = propose(args.protocol.read_text(encoding="utf-8-sig"), args.level, args.owner, args.model, audit)
            print(generate(plan, args.level, slug=args.slug))
    except (OSError, RuntimeError, ValueError) as error:
        cli.exit(1, f"{error}\n")
