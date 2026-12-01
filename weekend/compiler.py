"""Generate SDK phases only from validated plan values."""
import json
import math
import re
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def validate_sequence(plan):
    operations = plan["operations"]
    if set(plan) != {"operations", "threshold"} or not isinstance(operations, list) or not 1 <= len(operations) <= 30:
        raise ValueError("Use one to thirty protocol operations")
    ranges = {"mix": {"rpm": (100, 2500), "seconds": (1, 999999)},
              "wait": {"seconds": (1, 3600)}, "read": {"columns": (6, 12)}}
    for item in operations:
        if not isinstance(item, dict) or not isinstance(item.get("type"), str) or item["type"] not in ranges:
            raise ValueError("Unknown protocol operation")
        limits = ranges[item["type"]]
        fields = {"type", *limits}
        if item["type"] != "wait":
            fields.add("plate")
            label = item.get("plate")
            if not isinstance(label, str) or not label.strip() or len(label) > 100 or not label.isprintable():
                raise ValueError("Mix and read operations need a printable plate label")
        if set(item) != fields:
            raise ValueError(f"Invalid parameters for {item['type']}")
        for key, (low, high) in limits.items():
            if type(item[key]) is not int or not low <= item[key] <= high:
                raise ValueError(f"Invalid {key} for {item['type']}")
        if item["type"] == "read" and item["columns"] not in (6, 12):
            raise ValueError("The reader supports the first six columns or the full plate")
    threshold = plan["threshold"]
    if threshold is not None and (type(threshold) not in (int, float) or not math.isfinite(threshold)
                                  or not any(item["type"] == "read" for item in operations)):
        raise ValueError("An OD threshold requires at least one read and a finite value")


def validate(plan):
    if isinstance(plan, dict) and "operations" in plan:
        validate_sequence(plan)
        return
    fields = {"questions", "mix", "nm", "threshold", "wells", "transport"}
    if not isinstance(plan, dict) or set(plan) not in (fields, fields | {"spin"}, fields | {"calibration"}, fields | {"guided"}, fields | {"robot"}):
        raise ValueError("Invalid plan fields")
    if plan["questions"] != []:
        raise ValueError(f"Scientist clarification required: {plan['questions']}")
    expected_wells = "operator choice" if "guided" in plan else "full"
    if "guided" in plan:
        guided = plan["guided"]
        if not isinstance(guided, dict) or set(guided) != {"attempts"} or type(guided["attempts"]) is not int or not 1 <= guided["attempts"] <= 3:
            raise ValueError("Guided read requires one to three attempts")
        if plan["mix"] is not None or plan["threshold"] is not None:
            raise ValueError("Guided read supports only the reader and mean OD analysis")
    expected_transport = "arm" if "robot" in plan else "operator"
    if "robot" in plan:
        cfg = plan["robot"]
        if not isinstance(cfg, dict) or set(cfg) != {"sample_in","counter_in","sample_out","counter_out","rpm","seconds"}:
            raise ValueError("Incomplete balanced robot route")
        if {cfg["sample_in"],cfg["counter_in"]} != {"IN_1","IN_2"} or {cfg["sample_out"],cfg["counter_out"]} != {"OUT_1","OUT_2"}:
            raise ValueError("Use distinct supported input and output nests")
        if type(cfg["rpm"]) != int or not 1 <= cfg["rpm"] <= 1875 or type(cfg["seconds"]) != int or not 1 <= cfg["seconds"] <= 3600:
            raise ValueError("Invalid VSpin settings")
        if plan["threshold"] is not None:
            raise ValueError("Threshold unsupported on robot route")
    if (plan["nm"], plan["wells"], plan["transport"]) != (492, expected_wells, expected_transport):
        raise ValueError("Only manual full-plate 492 nm reads are supported")
    mix = plan["mix"]
    if mix is not None:
        if not isinstance(mix, dict) or set(mix) != {"rpm", "seconds"}:
            raise ValueError("Mix needs rpm and seconds")
        for key, low, high in (("rpm", 100, 2500), ("seconds", 1, 999999)):
            if type(mix[key]) != int or not low <= mix[key] <= high:
                raise ValueError(f"Invalid mix {key}")
    if "calibration" in plan:
        cfg = plan["calibration"]
        if not isinstance(cfg, dict) or set(cfg) != {"delay_s","agreement_pct","standard_increment","cv_limit","layout"}:
            raise ValueError("Incomplete calibration settings")
        if cfg["layout"] != "paired_8_standards_30_samples" or plan["threshold"] is not None:
            raise ValueError("Unsupported calibration layout or threshold")
        for key in ("agreement_pct", "standard_increment", "cv_limit"):
            if type(cfg[key]) not in (float, int) or not math.isfinite(cfg[key]) or cfg[key] <= 0:
                raise ValueError(f"Invalid calibration {key}")
        if type(cfg["delay_s"]) != int or not 0 <= cfg["delay_s"] <= 3600:
            raise ValueError("Invalid delay between reads")
    if "spin" in plan:
        spin = plan["spin"]
        limits = dict(rcf=(1, 4615), rpm=(50, 6300), seconds=(1, 59999), ramp=(9, 9),
                      brake=(9, 9), cutoff=(50, 50), attempts=(1, 3))
        if not isinstance(spin, dict) or set(spin) != set(limits) | {"time_at_speed", "tolerance_g"}:
            raise ValueError("Incomplete spin settings")
        if spin["time_at_speed"] is not True:
            raise ValueError("Runtime must be counted at speed")
        for key, (low, high) in limits.items():
            if type(spin[key]) is not int or not low <= spin[key] <= high:
                raise ValueError(f"Invalid spin {key}")
        tolerance = spin["tolerance_g"]
        if type(tolerance) not in (int, float) or not 0 < tolerance <= 2:
            raise ValueError("Invalid balance tolerance")
        if abs(1.118e-6 * 104 * spin["rpm"] ** 2 / spin["rcf"] - 1) > 0.02:
            raise ValueError("Rotor speed and force disagree")
    limit = plan["threshold"]
    if limit is not None and (type(limit) not in (int, float) or not math.isfinite(limit)):
        raise ValueError("Invalid OD threshold")


def workflow_slug(level: int | None, slug: str | None = None) -> str:
    if level is not None and (type(level) != int or not 1 <= level <= 8):
        raise ValueError("Invalid event level")
    if slug is None:
        if level is None:
            raise ValueError("A custom workflow needs a slug")
        return f"w{level + 1:02}-photometry"
    if not re.fullmatch(r"w[0-9]{2}-[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("Workflow slug must have the form wNN-kebab-name")
    return slug


def generate(plan, level, root=ROOT, *, slug=None, display_name=None):
    validate(plan)
    slug = workflow_slug(level, slug)
    pkg = slug.replace("-", "_")
    name = json.dumps(display_name or (f"Level {level}" if level is not None else slug), ensure_ascii=False)
    destination = root / slug
    if destination.exists():
        raise FileExistsError(f"Existing workflow at {destination}")
    with TemporaryDirectory(dir=root) as temp:
        stage = Path(temp) / slug
        src = stage / "src" / pkg
        src.mkdir(parents=True)
        project = (ROOT / "w01-hello-world/pyproject.toml").read_text()
        project = project.replace("w01-hello-world", slug).replace("w01_hello_world", pkg)
        project = project.replace('display_name = "Hello World"', f"display_name = {name}")
        project = project.replace("workflow.py:hello_world", "workflow.py:photometry_flow")
        (stage / "pyproject.toml").write_text(project, encoding="utf-8")
        (stage / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
        (src / "__init__.py").write_text('"""Generated photometry workflow."""\n')
        (src / "__main__.py").write_text("import asyncio\nfrom .workflow import photometry_flow\n\ndef main():\n    asyncio.run(photometry_flow())\n")
        if "operations" in plan:
            (src / "phase_01_protocol.py").write_text((ROOT / "weekend/protocol.py.in").read_text(encoding="utf-8"), encoding="utf-8")
            (src / "workflow.py").write_text(f'''from unitelabs.sdk import workflow

from .phase_01_protocol import phase_mix, phase_read, phase_report, phase_wait


@workflow(name={name})
async def photometry_flow() -> None:
    results = []
    for operation in {plan['operations']!r}:
        match operation["type"]:
            case "mix":
                await phase_mix(operation["plate"], operation["rpm"], operation["seconds"])
            case "wait":
                await phase_wait(operation["seconds"])
            case "read":
                results.append(await phase_read(operation["plate"], operation["columns"]))
    await phase_report(results, {plan['threshold']!r})
''', encoding="utf-8")
            stage.rename(destination)
            return destination
        phase = (ROOT / "weekend/phase.py.in").read_text()
        (src / "phase_01_measure.py").write_text(phase)
        mix = plan["mix"]
        mixing = f"    await phase_mix({mix['rpm']}, {mix['seconds']})\n" if mix else ""
        spin_import = ""
        stages = mixing
        if "spin" in plan:
            (src / "phase_02_spin.py").write_text((ROOT / "weekend/spin.py.in").read_text())
            spin_import = "from .phase_02_spin import phase_spin"
            stages += f'    balance = await phase_spin("L{level}", {plan["spin"]!r})\n'
            stages += "    if balance is None:\n        return\n"
            stages += f'    await phase_measure("L{level}", {plan["threshold"]!r}, False, balance)'
        elif "robot" in plan:
            (src / "phase_02_robot.py").write_text((ROOT / "weekend/robot.py.in").read_text())
            spin_import = "from .phase_02_robot import phase_robot"
            stages = f'    await phase_robot("L{level}", {plan["robot"]!r}, {mix!r})'
        elif "guided" in plan:
            (src / "phase_02_guided.py").write_text((ROOT / "weekend/manual.py.in").read_text())
            spin_import = "from .phase_02_guided import phase_guided"
            stages += f'    await phase_guided("L{level}", {plan["guided"]["attempts"]})'
        elif "calibration" in plan:
            (src / "phase_02_calibrate.py").write_text((ROOT / "weekend/calibration.py.in").read_text())
            spin_import = "from .phase_02_calibrate import phase_calibrate"
            stages += f'    await phase_calibrate("L{level}", {plan["calibration"]!r})'
        else:
            stages += f'    await phase_measure("L{level}", {plan["threshold"]!r}, {bool(mix)})'
        code = f'''from unitelabs.sdk import workflow
from .phase_01_measure import phase_mix, phase_measure

{spin_import}

@workflow(name={name})
async def photometry_flow() -> None:
{stages}
'''
        (src / "workflow.py").write_text(code, encoding="utf-8")
        if destination.exists():
            raise FileExistsError(f"Existing workflow at {destination}")
        stage.rename(destination)
    return destination
