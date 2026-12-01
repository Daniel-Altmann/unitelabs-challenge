import math


def validate(rpm: int, seconds: int, threshold: float) -> None:
    if type(rpm) is not int or not 100 <= rpm <= 2500:
        raise ValueError("Für den BioShake sind 100 bis 2500 rpm zulässig.")
    if type(seconds) is not int or not 1 <= seconds <= 999999:
        raise ValueError("Mischzeit als ganze Sekunden zwischen 1 und 999999 angeben.")
    if type(threshold) not in (int, float) or not math.isfinite(threshold) or threshold < 0:
        raise ValueError("Einen endlichen, nichtnegativen OD-Grenzwert angeben.")
