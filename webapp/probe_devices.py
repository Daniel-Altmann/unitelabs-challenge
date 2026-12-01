"""Check the two team connector registrations without calling any instrument."""
import json
from shared.devices import DEVICE_SETS, check_device, current_device_set

if __name__ == "__main__":
    device_set = current_device_set()
    if device_set != "sim-7":
        raise ValueError("sim-7 erwartet")
    names = [name + " - " + DEVICE_SETS[device_set] for name in ("BioShake 3000-T elm","Infinite 200 Pro")]
    for name in names:
        check_device(name)
    print(json.dumps(names))
