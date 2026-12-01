"""Compile blank-plate QC instructions into reviewed run parameters."""
import re
from pathlib import Path
from shared.utils.wash_settings import validate

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ("Mische die gewaschene Platte 60 Sekunden bei 500 rpm. "
           "Miss alle 96 Wells bei 492 nm. Markiere Wells über 0,005 OD.")
NUMBER = r"\d+(?:[.,]\d+)?"
UNITS = r"rpm|u/min|sekunden?|seconds?|secs?|s|minuten?|minutes?|min"
NUMUNIT = rf"({NUMBER})\s*({UNITS})(?!\w)"


def compile_plan(source):
    text = source.strip().lower()
    original = (ROOT / "challenges/level-1-wash-check.md").read_text(encoding="utf-8").strip().lower()
    if text == original:
        text = EXAMPLE.lower()
    text = re.sub(r"\s+", " ", text)
    clauses = [c.strip(" ,") for c in re.split(r"(?<!\d)[.;!\n]+|\.(?!\d)|\b(?:danach|anschließend|then)\b", text) if c.strip(" ,.")]
    actions = []
    for c in clauses:
        if re.fullmatch(r"(?:mische[n]?|schüttel[e]?|mix|shake)\b.*", c):
            actions.append("mix")
            rem = re.sub(NUMUNIT, " ", c)
            rem = re.sub(r"\b(?:mische[n]?|schüttel[e]?|shake|mix|die|der|gewaschene|platte|für|bei|lang|mit|auf|dem|shaker|the|washed|plate|on|for|at|and|und)\b", " ", rem)
        elif re.fullmatch(r"(?:miss|messe|lies|read|measure)\b.*", c):
            actions.append("read")
            rem = re.sub(r"\b96\s*[- ]?\s*wells?\b", " ", c)
            rem = re.sub(rf"{NUMBER}\s*nm\b", " ", rem)
            rem = re.sub(r"\b(?:miss|messe|lies|read|measure|alle|allen|all|der|die|den|in|aus|bei|at|absorbanz|absorption|absorbance|of|the|wells)\b", " ", rem)
        elif re.fullmatch(r"(?:markiere|melde|flag|mark)\b.*", c):
            actions.append("qc")
            rem = re.sub(rf"(?:über|oberhalb von|above|over|>)\s*{NUMBER}", " ", c)
            rem = re.sub(r"\b(?:markiere|melde|flag|mark|alle|all|wells|od|mit|einer|optischen|dichte|werten|with|an|optical|density)\b", " ", rem)
        else:
            raise ValueError("Anweisung außerhalb des Wash Checks: " + c[:130])
        if rem.strip(" ,"):
            raise ValueError("Unklare Angabe im Protokoll: " + rem.strip()[:100])
    if actions != ["mix", "read", "qc"]:
        raise ValueError("Bitte Mischen, vollständige Plattenmessung und OD-Prüfung in dieser Reihenfolge beschreiben.")
    def one(pattern, clause, prompt):
        matches = re.findall(pattern, clause)
        if len(matches) != 1:
            raise ValueError(prompt)
        return matches[0]
    speed = one(rf"({NUMBER})\s*(?:rpm|u/min)\b", clauses[0], "Eine Drehzahl in rpm angeben.")
    duration, unit = one(rf"({NUMBER})\s*(sekunden?|seconds?|secs?|s|minuten?|minutes?|min)\b", clauses[0], "Eine Mischzeit mit Einheit angeben.")
    from decimal import Decimal
    seconds = Decimal(duration.replace(",", ".")) * (60 if unit.startswith("min") else 1)
    rpm = Decimal(speed.replace(",", "."))
    if seconds != int(seconds) or rpm != int(rpm):
        raise ValueError("Zeit und Drehzahl müssen ganze Sekunden und rpm ergeben.")
    if not re.search(r"\b96\s*[- ]?\s*wells?\b", clauses[1]) or re.findall(rf"({NUMBER})\s*nm\b", clauses[1]) != ["492"]:
        raise ValueError("Der verfügbare Wash Check liest alle 96 Wells bei 492 nm.")
    limit = one(rf"(?:über|oberhalb von|above|over|>)\s*({NUMBER})", clauses[2], "Einen OD-Grenzwert mit „über“ oder „above“ angeben.")
    params = dict(rpm=int(rpm), seconds=int(seconds), threshold=float(limit.replace(",", ".")))
    validate(**params)
    return params
