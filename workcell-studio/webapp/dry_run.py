"""Run the actual workflow in an isolated Python process with in-memory connectors."""
import json
import os
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "shared/src"), str(ROOT / "w02-wash-check/src")]
from shared.utils.plate_qc import WELLS


class Twin:
    def __init__(self):
        self.plate, self.secured, self.extended = "bench", False, False
        self.trace, self.result = [], None

    def event(self, device, action, detail):
        self.trace.append([self.plate, device, action, detail])

    async def confirm(self, message):
        if "BioShake" in message and self.plate == "bench":
            self.plate = "shaker"
            self.event("Operator", "Platte auf BioShake legen", "Einlegen bestätigt")
        elif "Remove the plate" in message and self.extended and self.plate == "reader":
            self.plate = "bench"
            self.event("Operator", "Platte entnehmen", "Entnahme bestätigt")
        else:
            raise ValueError("Unerwartete Operatoraktion")

    async def barcode(self, message, form, **kwargs):
        if self.plate != "shaker" or self.secured or not self.extended:
            raise ValueError("Transfer blockiert")
        self.plate = "reader"
        self.event("Operator", "Platte transferieren und Barcode scannen", "Demo-Barcode PREVIEW")
        return SimpleNamespace(barcode="PREVIEW")

    async def secure(self):
        if self.plate != "shaker" or self.secured:
            raise ValueError("Klemme blockiert")
        self.secured = True
        self.event("BioShake", "Klemme schließen", "Platte fixiert")

    async def release(self):
        if not self.secured:
            raise ValueError("Klemme bereits offen")
        self.secured = False
        self.event("BioShake", "Klemme öffnen", "Schüttler steht")

    async def shake(self, speed, duration, acceleration):
        if not self.secured:
            raise ValueError("Platte ungesichert")
        self.event("BioShake", f"{duration} s bei {speed} rpm mischen", f"Beschleunigungszeit {acceleration} s")

    async def extend(self):
        if self.extended:
            raise ValueError("Träger bereits offen")
        self.extended = True
        self.event("Reader", "Träger ausfahren", "Reader offen")

    async def retract(self):
        if not self.extended:
            raise ValueError("Träger bereits geschlossen")
        self.extended = False
        self.event("Reader", "Träger einfahren", "Reader geschlossen")

    async def read(self, **args):
        if self.extended or self.plate != "reader" or args["wavelength"] != 492 or tuple(args["wells"]) != WELLS:
            raise ValueError("Messung blockiert")
        self.event("Reader", "96 Wells bei 492 nm lesen", "Synthetische Messwerte")
        return {"Wavelength": 492, "WellIds": list(WELLS),
                "Absorbances": [round((i % 12) * 0.00072, 6) for i in range(96)]}

    def log(self, msg):
        if msg.startswith("RESULT "):
            self.result = json.loads(msg[7:])
            self.event("Auswertung", "Mittelwert und auffällige Wells bestimmen", "Testdaten ausgewertet")


def simulate(params):
    twin = Twin()
    from shared import devices
    os.environ["DEVICE_SET"] = "sim-7"
    devices._cache["devices"] = [(name + " - Sim 7", [key]) for name, key in
                                 [("BioShake 3000-T elm", "shaker"), ("Infinite 200 Pro", "reader")]]
    async def service(key):
        if key == "reader":
            return SimpleNamespace(carrier_controller=twin, measurement_controller=SimpleNamespace(read_absorbance=twin.read))
        if key == "shaker":
            return SimpleNamespace(clamp_controller=twin, shaker_controller=SimpleNamespace(start_for_time=twin.shake))
        raise ValueError("Unbekanntes Gerät")
    async def close():
        pass
    def module(name, **attrs):
        mod = ModuleType(name)
        mod.__dict__.update(attrs)
        sys.modules[name] = mod
    decorator = lambda **kwargs: lambda f: f
    module("unitelabs")
    module("unitelabs.sdk", Client=lambda: SimpleNamespace(get_service=service, close=close),
           step=decorator, workflow=decorator, phase=decorator,
           get_logger=lambda: SimpleNamespace(info=twin.log, warning=twin.log))
    module("prefect")
    module("prefect.cache_policies", NONE=None)
    module("prefect.input", RunInput=object)
    module("pydantic", Field=lambda **kwargs: None)
    module("shared.utils.operator_input", operator_confirm=twin.confirm, ask_operator=twin.barcode)
    from w02_wash_check.workflow import wash_check_flow
    # Every virtual device completes immediately on the preview clock.
    # A suspension here would indicate accidental real I/O in the digital twin.
    flow = wash_check_flow(**params)
    try:
        flow.send(None)
    except StopIteration:
        pass
    else:
        raise RuntimeError("Die virtuelle Workcell wartet auf einen externen Vorgang.")
    finally:
        flow.close()
    if twin.result is None or twin.plate != "bench" or twin.extended or twin.secured:
        raise ValueError("Vorschau ohne sicheren Endzustand")
    return {"steps": twin.trace, "result": twin.result}


if __name__ == "__main__":
    print(json.dumps(simulate(json.load(sys.stdin))))
