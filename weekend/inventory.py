"""Read-only pre-deploy check for the connector names used by an approved plan."""
import json
import sys
from pathlib import Path
from shared.devices import check_device, current_device_set


def verify_inventory(plan):
    required = ["Infinite 200 Pro"]
    if plan["mix"]:
        required.append("BioShake 3000-T elm")
    if "spin" in plan:
        required.append("SBS 300 Robotic")
    if "robot" in plan:
        required.extend(["PF400 750 mm, extended reach, on rail", "Microplate Centrifuge"])
    number = current_device_set().split("-")[1]
    for model in required:
        check_device(f"{model} - Sim {number}")
    print(f"Assigned set verified for {len(required)} required instruments.")


if __name__ == "__main__":
    verify_inventory(json.loads((Path(sys.argv[1]) / "plan.json").read_text()))
