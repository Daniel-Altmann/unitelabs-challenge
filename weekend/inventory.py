"""Read-only pre-deploy check for the connector names used by an approved plan."""
import json
import sys
from pathlib import Path


def required_device_names(plan, device_set: str) -> list[str]:
    operations = {item["type"] for item in plan["operations"]} if "operations" in plan else None
    required = ["Infinite 200 Pro"] if operations is None or "read" in operations else []
    if (operations is None and plan["mix"]) or (operations is not None and "mix" in operations):
        required.append("BioShake 3000-T elm")
    if "spin" in plan:
        required.append("SBS 300 Robotic")
    if "robot" in plan:
        required.extend(["PF400 750 mm, extended reach, on rail", "Microplate Centrifuge"])
    number = device_set.split("-")[1]
    return [f"{model} - Sim {number}" for model in required]


def verify_inventory(plan):
    from shared.devices import check_device, current_device_set

    required = required_device_names(plan, current_device_set())
    for device in required:
        check_device(device)
    print(f"Assigned set verified for {len(required)} required instruments.")


if __name__ == "__main__":
    verify_inventory(json.loads((Path(sys.argv[1]) / "plan.json").read_text()))
