from shared.devices import DEVICE_SETS, current_device_set


def display_name(model: str, device_set: str | None = None) -> str:
    """Build the expected instrument name. The connector must still call check_device."""
    target = current_device_set() if device_set is None else device_set
    if target not in DEVICE_SETS:
        raise ValueError(f"Unknown workcell {target!r}")
    return f"{model} - {DEVICE_SETS[target]}"
