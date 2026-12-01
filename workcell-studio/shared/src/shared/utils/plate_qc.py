"""Numerical checks common to blank-plate workflows."""
import math
from statistics import fmean

WELLS = tuple(f"{row}{col}" for row in "ABCDEFGH" for col in range(1, 13))


def read_wells(reply: dict, expected: tuple[str, ...] = WELLS) -> dict[str, float]:
    if reply.get("Wavelength") != 492:
        raise ValueError("Reader returned the wrong wavelength.")
    ids, values = reply.get("WellIds"), reply.get("Absorbances")
    if not isinstance(ids, (list, tuple)) or not isinstance(values, (list, tuple)):
        raise ValueError("Reader response lacks WellIds or Absorbances.")
    if len(ids) != len(expected) or len(values) != len(ids) or set(ids) != set(expected):
        raise ValueError("Reader response has missing, duplicated or unexpected wells.")
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in values):
        raise ValueError("Reader returned a non-numeric or non-finite optical density.")
    return dict(zip(ids, values, strict=True))


def summarize(barcode: str, readings: dict[str, float], threshold: float) -> dict:
    if not barcode.strip():
        raise ValueError("Missing operator barcode.")
    flagged = [well for well in WELLS if readings[well] > threshold]
    return {"protocol": "L1", "plate": barcode, "wavelength_nm": 492,
            "readings": readings, "mean": fmean(readings.values()),
            "above_threshold": flagged, "passed": not flagged}
