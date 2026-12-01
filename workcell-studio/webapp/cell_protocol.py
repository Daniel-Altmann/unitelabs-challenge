"""Translate supported Lights Out prose to parameters for the validated workflow."""
import re
import unicodedata
from decimal import Decimal
from pathlib import Path

from shared.utils.lights_out import PROCESS_TEXT, settings

EXAMPLE = ("Mische P1 für 60 s bei 500 rpm. Zentrifugiere P1 mit CW für 60 s bei 1500 rpm. "
           "Lies alle 96 Wells bei 492 nm. Lege P1 auf OUT_1 und CW auf OUT_2.")
OFFICIAL = Path(__file__).resolve().parents[1] / "challenges/level-4-lights-out.md"

MIX = r"(?:mische|misch|schüttel[e]?|schüttle|mix|shake)"
SPIN = r"(?:zentrifugiere|zentrifugier|spin|centrifuge)"
READ = r"(?:lies|lese|miss|messe|read|measure)"
PLACE = r"(?:lege|leg|stelle|stell|bringe|bring|put|place|return|move)"
SAMPLE = r"(?:(?:die |the )?(?:probe|platte|sample|plate) )?p1"
COUNTER = r"(?:(?:dem |das |the )?(?:gegengewicht|gegengewichtsplatte|ausgleichsplatte|counterweight) )?cw"
DURATION = re.compile(r"(?<![\w.,+-])(\d{1,6}(?:[.,]\d{1,3})?)\s*(sekunden?|seconds?|secs?|sek|minuten?|minutes?|mins?|s)\b")
SPEED = re.compile(r"(?<![\w.,+-])(\d{1,6})\s*(?:rpm|u/min|umdrehungen pro minute)\b")
TIME_WORD = r"(?:(?:für|for) )?@time(?: lang)?"
SPEED_WORD = r"(?:(?:bei|mit|at) )?@speed"
ORDER = r"(?:bitte|zuerst|erst|dann|danach|anschliessend|abschliessend|zuletzt|zum schluss|please|first|then|next|finally)"
VERBS = re.compile(rf"\b(?:{MIX}|{SPIN}|{READ}|{PLACE})\b")

WELLS = r"(?:alle[nr]? |all (?:of )?(?:the )?)?96[ -]wells"
MEASUREMENT = rf"{READ} (?:{SAMPLE} )?(?:(?:die absorbanz (?:von |in )?|the absorbance of )?{WELLS} (?:bei|at) 492\s*nm|(?:bei|at) 492\s*nm,? {WELLS})(?: aus)?"
PLACEMENT = rf"{PLACE} {SAMPLE} (?:auf|nach|an|in|to|on|at) out_1 (?:und|and) {COUNTER} (?:auf|nach|an|in|to|on|at) out_2(?: ab)?"
BALANCE = rf"(?:zusammen mit|mit|with) {COUNTER}(?: (?:als (?:das )?gegengewicht|as (?:the )?counterweight))?"
DEVICES = {
    "spin": r"(?:in (?:der |the )?vspin|in der zentrifuge)",
    "mix": r"(?:auf dem (?:bioshake|schüttler)|on (?:the )?shaker)",
}
MEASURES = rf"(?:{TIME_WORD} {SPEED_WORD}|{SPEED_WORD} {TIME_WORD})"

def browser_grammar():
    """Publish the same vocabulary and constraints with the portable planner."""
    return dict(verbs=VERBS.pattern, order=ORDER, mix=MIX, spin=SPIN, sample=SAMPLE,
                duration=DURATION.pattern, speed=SPEED.pattern, balance=BALANCE,
                devices=DEVICES, measures=MEASURES, measurement=MEASUREMENT, placement=PLACEMENT,
                descriptions=PROCESS_TEXT, official=OFFICIAL.read_text(encoding="utf-8").strip())



def clauses(source):
    text = unicodedata.normalize("NFKC", source).casefold().replace(chr(96), "")
    text = re.sub(r"(?m)^[ \t]*(?:[-*]|\d{1,2}[.)])[ \t]+", "", text)
    text = re.sub(r"\bout[\s-]+([12])\b", r"out_\1", text)
    text = " ".join(text.split())
    actions = list(VERBS.finditer(text))
    if len(actions) != 4 or not re.fullmatch(rf"(?:{ORDER}[\s,]+)*", text[:actions[0].start()]):
        raise ValueError("Vier Aktionen beschreiben: P1 mischen, mit CW zentrifugieren, alle Wells lesen und beide Platten ablegen.")
    result = []
    for index, verb in enumerate(actions):
        end = actions[index+1].start() if index+1 < len(actions) else len(text)
        clause = text[verb.start():end].rstrip(" .;,!")
        if index+1 < len(actions):
            clause = re.sub(rf"(?:[\s.,;!]+(?:{ORDER}|und|and))+$", "", clause).rstrip(" .;,!")
        result.append(clause)
    return result


def timed_action(clause, spin):
    label = "Zentrifugieren" if spin else "Mischen"
    durations = DURATION.findall(clause)
    speeds = SPEED.findall(clause)
    if len(durations) != 1 or len(speeds) != 1:
        raise ValueError(f"{label}: genau eine Zeit mit Einheit und eine Drehzahl angeben.")
    value, unit = durations[0]
    seconds = Decimal(value.replace(",", ".")) * (60 if unit.startswith("min") else 1)
    if seconds != int(seconds):
        raise ValueError(f"{label}: eine Zeit in ganzen Sekunden angeben.")
    words = SPEED.sub("@speed", DURATION.sub("@time", clause))
    verb = SPIN if spin else MIX
    action = re.match(rf"^{verb} {SAMPLE}\b", words)
    if not action:
        raise ValueError(f"{label}: P1 als Probe angeben.")
    rest = words[action.end():].strip()
    if spin:
        rest, count = re.subn(rf"(?<!\w){BALANCE}\b", "", rest)
        if count != 1:
            raise ValueError("Zentrifugieren: das Gegengewicht CW mit angeben.")
    device = DEVICES["spin" if spin else "mix"]
    rest = " ".join(re.sub(rf"(?<!\w){device}\b", "", rest).replace(",", " ").split())
    if not re.fullmatch(MEASURES, rest):
        raise ValueError(f"{label}: zusätzliche oder unklare Angaben. Bitte diesen Schritt präzisieren.")
    return int(seconds), int(speeds[0])


def parse(source):
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Bitte ein Protokoll für den automatischen Plattenlauf eingeben.")
    if source.strip() == OFFICIAL.read_text(encoding="utf-8").strip():
        return settings()
    mix, spin, measure, park = clauses(source)
    mix_s, mix_rpm = timed_action(mix, False)
    spin_s, spin_rpm = timed_action(spin, True)
    if not re.fullmatch(MEASUREMENT, measure):
        raise ValueError("Messung: alle 96 Wells bei 492 nm angeben.")
    if not re.fullmatch(PLACEMENT, park):
        raise ValueError("Ablage: P1 auf OUT_1 und CW auf OUT_2 angeben.")
    return settings(mix_s, mix_rpm, spin_s, spin_rpm)
