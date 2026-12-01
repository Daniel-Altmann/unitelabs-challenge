"""Discrete material flow of the Level 4 experiment. Durations exclude handling time."""
from dataclasses import dataclass, field

LOADER = "VSPIN_LOADER"
BUCKETS = ("VSPIN_BUCKET_1","VSPIN_BUCKET_2")
STAND = ("IN_1","IN_2","OUT_1","OUT_2")
ARM_STATIONS = (*STAND,"BIOSHAKE","READER",LOADER)
PARTS = {"P1":"IN_1","CW":"IN_2"}

PROCESS_TEXT = {
    "mix": "Platte fixieren, {seconds} s bei {rpm} rpm mischen und freigeben",
    "spin": "Ausbalanciertes Paar {seconds} s bei {rpm} rpm zentrifugieren",
}


@dataclass(frozen=True)
class Action:
    kind: str
    device: str
    description: str
    plate: str = ""
    source: str = ""
    target: str = ""


def settings(mix_s=60,mix_rpm=500,spin_s=60,spin_rpm=1500):
    values=dict(mix_s=mix_s,mix_rpm=mix_rpm,spin_s=spin_s,spin_rpm=spin_rpm)
    if any(type(n) is not int for n in values.values()) or not (1<=mix_s<=999999 and 100<=mix_rpm<=2500 and spin_s>0 and 1<=spin_rpm<=1875):
        raise ValueError("Zeiten in positiven ganzen Sekunden angeben. BioShake: 100–2500 rpm, VSpin: 1–1875 rpm.")
    return values


def experiment(**parameters):
    p=settings(**parameters)
    def move(plate, source, target):
        device = "Access2" if source in BUCKETS or target in BUCKETS else "PF400"
        return Action("move",device,f"{plate} · {source} → {target}",plate,source,target)

    return [
        Action("init","Workcell","Roboter referenzieren und VSpin initialisieren"),
        move("P1","IN_1","BIOSHAKE"),
        Action("mix","BioShake",PROCESS_TEXT["mix"].format(seconds=p["mix_s"], rpm=p["mix_rpm"])),
        move("P1","BIOSHAKE",LOADER),move("P1",LOADER,BUCKETS[0]),
        move("CW","IN_2",LOADER),move("CW",LOADER,BUCKETS[1]),
        Action("spin","VSpin",PROCESS_TEXT["spin"].format(seconds=p["spin_s"], rpm=p["spin_rpm"])),
        move("P1",BUCKETS[0],LOADER),
        Action("extend","Infinite 200 Pro","Reader-Träger ausfahren"),
        move("P1",LOADER,"READER"),
        Action("retract","Infinite 200 Pro","Reader-Träger einfahren"),
        Action("read","Infinite 200 Pro","Absorbanz aller 96 Wells messen"),
        move("CW",BUCKETS[1],LOADER),move("CW",LOADER,"OUT_2"),
        Action("extend","Infinite 200 Pro","Reader-Träger zur Entnahme ausfahren"),
        move("P1","READER","OUT_1"),
        Action("retract","Infinite 200 Pro","Leeren Träger einfahren")
    ]


@dataclass
class Workcell:
    plates: dict = field(default_factory=lambda: PARTS.copy())
    initialized: bool = False
    mixed: bool = False
    spun: bool = False
    extended: bool = False
    measured: bool = False

    def apply(self,a):
        if a.kind=="init":
            self.initialized=True
            return
        if not self.initialized:
            raise ValueError("Workcell muss initialisiert sein.")
        if a.kind=="move":
            if self.plates.get(a.plate)!=a.source or a.target in self.plates.values():
                raise ValueError("Quelle ohne erwartete Platte oder Ziel belegt.")
            if a.device=="PF400":
                if a.source not in ARM_STATIONS or a.target not in ARM_STATIONS:
                    raise ValueError("PF400 erreicht ausschließlich Übergabenester.")
            elif a.device!="Access2" or not ((a.source==LOADER and a.target in BUCKETS) or
                                               (a.target==LOADER and a.source in BUCKETS)):
                raise ValueError("Ungültige Loader-Übergabe.")
            if "READER" in (a.source,a.target) and not self.extended:
                raise ValueError("Reader-Träger muss ausgefahren sein.")
            self.plates[a.plate]=a.target
        elif a.kind=="mix" and self.plates["P1"]=="BIOSHAKE":
            self.mixed=True
        elif a.kind=="spin" and self.mixed and set(self.plates.values())==set(BUCKETS):
            self.spun=True
        elif a.kind in ("extend","retract") and self.extended!=(a.kind=="extend"):
            self.extended=a.kind=="extend"
        elif a.kind=="read" and self.spun and not self.extended and self.plates["P1"]=="READER":
            self.measured=True
        else:
            raise ValueError("Voraussetzung für diesen Geräteschritt fehlt: "+a.description)


def preview(**parameters):
    cell=Workcell()
    frames=[]
    for action in experiment(**parameters):
        cell.apply(action)
        frames.append({**vars(action),"plates":cell.plates.copy(),"reader_open":cell.extended,
                       "mixed":cell.mixed,"spun":cell.spun,"measured":cell.measured})
    if cell.plates!={"P1":"OUT_1","CW":"OUT_2"} or cell.extended or not cell.measured:
        raise ValueError("Endzustand unvollständig.")
    return frames
