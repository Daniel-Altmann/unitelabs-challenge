"""Reproduce the archived development rehearsal using only in-process device doubles (Python 3.12, Pydantic 2)."""
import argparse
import asyncio
import hashlib
import importlib
import json
import math
import statistics
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from pydantic import BaseModel, Field, ValidationError


class Input(BaseModel):
    @classmethod
    def with_initial_data(cls, **_):
        return cls


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checkout_commit(root):
    if not (root / ".git").exists():
        return None
    try:
        return subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
            text=True, stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.checkout.resolve()
    def offline(event, values):
        if event in ("socket.bind", "socket.connect") and values[1][0] not in ("127.0.0.1", "::1"):
            raise RuntimeError("External network is disabled")
    sys.addaudithook(offline)
    sys.path[:0] = [str(root/"workcell-studio/benchmarks/workflow_comparison"), str(root/"weekend"), str(root/"shared/src")]
    from fixture import Fixture, WELLS, module
    from compiler import generate
    plan_path = root/"weekend-demo/unseen-rehearsal/plan.json"
    plan = json.loads(plan_path.read_bytes())
    # This oracle applies to the archived full-plate operator-transfer rehearsal only.
    require(plan == {"questions":[], "mix":{"rpm":650,"seconds":35}, "nm":492, "threshold":0.012, "wells":"full","transport":"operator"}, "Archived plan changed: review the comparison before rerunning")
    limit = plan["threshold"]
    demo_barcode = "OFFLINE-WATER-QC"
    accepted = {"confirmed": True}
    declined = {"confirmed": False}
    barcode = {"barcode":demo_barcode}
    fixture = Fixture()
    fixture.install()
    module("pydantic", Field=Field)
    module("prefect.input", RunInput=Input)
    cases = []
    baseline = [0.006 for _ in WELLS]
    settings = [
        ("all_below", [accepted, barcode, accepted], baseline, "complete"),
        ("all_equal", [accepted, barcode, accepted], [limit for _ in WELLS], "complete"),
        ("two_above", [accepted, barcode, accepted], [0.013, *baseline[1:-1], 0.015], "complete"),
        ("all_above", [accepted, barcode, accepted], [0.013 for _ in WELLS], "complete"),
        ("load_declined", [declined], baseline, "declined"),
        ("load_unanswered", [None], baseline, "unanswered"),
        ("barcode_empty", [accepted, {"barcode":""}], baseline, "invalid"),
        ("barcode_whitespace", [accepted, {"barcode":"  "}], baseline, "invalid"),
        ("barcode_missing", [accepted, {}], baseline, "invalid"),
        ("barcode_unanswered", [accepted, None], baseline, "unanswered"),
        ("return_declined", [accepted, barcode, declined], baseline, "declined"),
        ("return_unanswered", [accepted, barcode, None], baseline, "unanswered"),
    ]
    with tempfile.TemporaryDirectory(prefix="unseen-rehearsal-") as tmp:
        generated = generate(plan, 8, Path(tmp), slug="w99-unseen-rehearsal", display_name="Offline rehearsal")
        sys.path.insert(0,str(generated/"src"))
        for case, answers, measures, expected in settings:
            fixture.reset()
            fixture.absorbances = list(measures)
            prompts = []
            async def answer(wait_for_input, **_):
                index = len(prompts)
                prompts.append("barcode" if "barcode" in wait_for_input.model_fields else "confirmation")
                data = answers[index]
                if data is None:
                    raise TimeoutError("Simulated form timeout")
                return wait_for_input(**data)
            # shared.utils.operator_input imports the Prefect callback when the generated module is loaded.
            module("prefect", pause_flow_run=answer)
            if "shared.utils.operator_input" in sys.modules:
                sys.modules["shared.utils.operator_input"].pause_flow_run = answer
            run = importlib.import_module("w99_unseen_rehearsal.workflow").photometry_flow
            status = "complete"
            try:
                asyncio.run(run())
            except TimeoutError:
                status = "unanswered"
            except ValidationError:
                status = "invalid"
            except RuntimeError as err:
                if "declined the handoff" not in str(err):
                    raise
                status = "declined"
            require(status == expected, f"{case}: unexpected disposition {status}")
            require(len(answers) == len(prompts), f"{case}: unexpected form count")
            commands = [(k,kw) for k,_,kw in fixture.events if not k.startswith("sdk.")]
            names = [k for k,_ in commands]
            expected_commands = ["shaker.clamp_controller.secure", "shaker.shaker_controller.start_for_time",
                                 "shaker.clamp_controller.release", "reader.carrier_controller.extend",
                                 "reader.carrier_controller.retract", "reader.measurement_controller.read_absorbance",
                                 "reader.carrier_controller.extend", "reader.carrier_controller.retract"]
            expected_count = 8 if status == "complete" else {1:0,2:4,3:7}[len(answers)]
            require(names == expected_commands[:expected_count], f"{case}: wrong command prefix {names}")
            if expected_count >= 2:
                require(commands[1][1]["duration"]==35 and commands[1][1]["speed"]==650, f"{case}: wrong mixer settings")
            if expected_count >= 6:
                require(commands[5][1]["wavelength"]==492 and commands[5][1]["wells"]==WELLS, f"{case}: wrong read command")
            results = [json.loads(v[7:]) for v in fixture.logs if v.startswith("RESULT ")]
            row = {"case":case,"outcome":status,"form_sequence":prompts,"device_commands":names,
                   "synthetic_result_emitted":bool(results),"verified":True}
            if status == "complete":
                require(len(results)==1, "One result expected")
                actual, = results
                flagged = [w for w,value in zip(WELLS,measures) if value > limit]
                require(actual["plate"]==demo_barcode and actual["readings"]==dict(zip(WELLS,measures))
                        and math.isclose(actual["mean"],statistics.fmean(measures))
                        and actual["above_threshold"]==flagged and actual["passed"]== (not flagged), f"{case}: result mismatch")
                row.update(wells=len(WELLS), above_threshold=len(flagged), passed=actual["passed"], mean=actual["mean"])
            else:
                require(not results, f"{case}: unexpected result")
            cases.append(row)
    manifests = []
    for path in root.glob("*/pyproject.toml"):
        meta = tomllib.loads(path.read_text(encoding="utf-8-sig")).get("tool",{}).get("unitelabs",{}).get("workflow",{})
        if meta.get("display_name") == "Level 8":
            manifests.append(path.relative_to(root).as_posix())
    report = {
        "scope":"Archived development rehearsal. Generated coroutine and checked-in device steps, deterministic optical inputs, in-process SDK, Prefect and form boundary. No platform calls, no human confirmations.",
        "journal":"No official run is generated. A missing test response is modeled by raising a timeout, without waiting in real time. Invalid form input is tested at the real Pydantic schema boundary.",
        "checkout":checkout_commit(root),
        "brief":"challenges/level-8-unseen.md","rehearsal_plan_sha256":hashlib.sha256(plan_path.read_bytes()).hexdigest(),
        "official_matching_manifests":manifests,"official_timed_run_directory_exists":(root/"timed-runs/level-8").is_dir(),
        "official_score_run_id":None, "source":"weekend-demo/unseen-rehearsal", "cases":cases,
    }
    args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(f"{len(cases)} rehearsal cases passed; official Level 8 not evaluated.")


if __name__ == "__main__":
    main()

