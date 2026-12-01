"""Run canonical workflow bodies and offline doubles. No network, server or deployment."""
import asyncio
import contextlib
import importlib
import io
import json
import subprocess
import sys
import types
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from pydantic import BaseModel

root = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
sys.path[:0] = [str(root/"weekend"), str(root/"shared"/"src")]

def module(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m

def decorate(**opts):
    def wrap(fn):
        fn.fn = fn
        return fn
    return wrap

def unpatched(*args, **kwargs):
    raise AssertionError("Unexpected call outside offline doubles")

module("prefect", pause_flow_run=unpatched)
module("prefect.input", RunInput=BaseModel)
module("prefect.cache_policies", NONE=None)
module("unitelabs")
module("unitelabs.sdk", Client=unpatched, step=decorate, phase=decorate, workflow=decorate,
       get_logger=unpatched, operator_confirm=unpatched)
module("unitelabs.sdk.automate")
module("unitelabs.sdk.automate.hitl", OperatorConfirmation=BaseModel)
import verify

def git(*args):
    # An exported folder may itself sit in an unrelated repository.
    if not (root / ".git").exists():
        return None
    try:
        return subprocess.check_output(["git", "-C", str(root), *args], text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None

slugs={2:"w03-photometry",3:"w04-photometry",5:"w06-photometry"}
results=[]
paths_status = git("status", "--short", "--", *slugs.values(), "weekend", "shared")
report={"schema":1,"kind":"offline_workflow_verification","source_commit":git("rev-parse","HEAD"),
        "source_trees":{p:git("rev-parse","HEAD:"+p) for p in [*slugs.values(),"weekend","shared"]},
        "canonical_paths_clean": None if paths_status is None else not bool(paths_status),
        "fixture":"weekend/verify.py synthetic sim-10 inventory, scripted operators, simulated waits, reader/instruments",
        "runtime":"Python "+sys.version.split()[0]+", Pydantic forms; SDK decorators and Prefect RunInput shimmed; real workflow/phase/step functions executed.",
        "cases":results}
assert report["canonical_paths_clean"] is not False, "Canonical workflow files have local changes."
OriginalBench=verify.Bench
def record(level,name,options,checks):
    root_path=root/slugs[level]
    captured=[]
    class Observed(OriginalBench):
        def __init__(self):
            super().__init__()
            captured.append(self)
    with patch.object(verify,"Bench",Observed), contextlib.redirect_stdout(io.StringIO()) as log:
        asyncio.run(verify.verify(root_path,**options))
    b=captured[0]
    assert len(b.results)==1
    r=b.results[0]
    item={"level":level,"case":name,"passed":True,"validator":log.getvalue().strip(),"verified":checks,
          "observed":{"protocol":r["protocol"],"barcode":r["plate"],"read_commands":b.read_count,
                      "reader_retracted":not b.extended,"shaker_unclamped":not b.clamped}}
    obs=item["observed"]
    if level==2:
        obs.update(weighings=b.weighings,spin=r["spin"],reader_wells=len(r["readings"]),mean=r["mean"],
                   rotor_empty=not bool(b.rotor),rotor_door_closed=not b.door)
    elif level==3:
        obs.update(wells_per_read=[len(v) for v in r["raw"].values()],used=r["used"],
                   read_difference_pct=r["read_difference_pct"],fit=r["fit"],sample_pairs=len(r["samples"]))
    elif level==5:
        obs.update(reader_wells=len(r["readings"]),mode=r["read_mode"],spill=r["spill"],
                   stop=r.get("stopped"),operator_steps=[s["step"] for s in r["operator_steps"]],
                   carrier=[v["action"] for v in r["carrier"]])
    results.append(item)

record(2,"balance on retry; simulated cycle lock acknowledged",{},
       ["Balanced pair loaded in separate rotor positions; cycle-limit acknowledged; rotor empty with door closed after spin.","Full plate 96 wells at 492 nm; result mean 0.0475; clamped 800-rpm mix for 120 simulated seconds."])
record(2,"three unbalanced weighings",{"never_balanced":True},
       ["Three weighings exhausted; no spin settings, no rotor loading, no readings, closed door."])
record(3,"matching standard reads",{},["Two 96-well reads with simulated configured delay; mean selected; 0% disagreement; positive fit slope and 30 sample estimates."])
record(3,"40% standard disagreement selects B",{"drift":True},["Operator selected B; disagreement 40%; both raw 96-well reads retained; 30 sample estimates."])
record(5,"half plate, corrected lid and spill cleaned",{},["48 readings; spill/clean operator actions followed; carrier followed extend/retract twice and ended retracted."])
record(5,"lid still on after three checks",{"never_balanced":True},["Three negative lid answers; RESULT stopped=lid with zero reads and zero carrier movements."])

def save():
    report["verified_utc"]=datetime.now(timezone.utc).isoformat()
    report["passed"]=sum(int(case["passed"]) for case in results)
    temp=out.with_suffix(".tmp")
    temp.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    temp.replace(out)
save()
print(f"{len(results)} offline cases passed; {out}")


# The canonical validator's postconditions assume its built-in inputs. For extra
# cases, stop after the actual workflow returns and assert the new postconditions.
class FlowReturned(Exception):
    pass

def extra_case(level, name, **mode):
    path=root/slugs[level]
    sys.path.insert(0,str(path/"src"))
    flow=importlib.import_module(slugs[level].replace("-","_")+".workflow").photometry_flow
    original=flow.fn
    async def watch():
        await original()
        raise FlowReturned()

    capture=[]
    class ScenarioBench(OriginalBench):
        def __init__(self):
            super().__init__()
            capture.append(self)
            self.unload_count=self.clean_count=self.spins=self.selections=0
        async def form(self,message,form,**kwargs):
            fields=form.model_fields
            if level==2 and "counterweight_g" in fields:
                self.weighings+=1
                return form(sample_plate_g=98,counterweight_g=96,**({"barcode":"offline-plate"} if "barcode" in fields else {}))
            if level==3 and "read" in fields:
                self.selections+=1
                return form(read=mode.get("choice","A"))
            if level==5 and "read_mode" in fields:
                return form(barcode="offline-plate",initials="MK",read_mode="full plate",lid_removed=True)
            if level==5 and "plate_removed" in fields:
                assert self.extended and self.location=="reader"
                self.unload_count+=1
                removed=self.unload_count>=mode.get("remove_on",1)
                if removed:
                    self.location="operator"
                return form(plate_removed=removed,spill=bool(mode.get("spill_first") and self.unload_count==1))
            if level==5 and "cleaned" in fields:
                assert self.extended and self.location=="operator"
                self.clean_count+=1
                return form(cleaned=self.clean_count>=mode.get("clean_on",1))
            return await super().form(message,form,**kwargs)
        async def get_config(self):
            return {"Radius":mode.get("radius",104)}
        async def start(self):
            if level!=2:
                return await super().start()
            assert self.rotor=={1:"sample",2:"counterweight"} and not self.door and self.settings
            self.spins+=1
            if mode.get("unknown_error"):
                raise RuntimeError("offline unrelated motor error")
            if mode.get("persistent_alarm"):
                raise RuntimeError("MaxCyclesPassedError")
        async def read_absorbance(self,**kwargs):
            data=await super().read_absorbance(**kwargs)
            if level!=3:
                return data
            values=data["Absorbances"]
            dataset=mode.get("dataset")
            for i,well in enumerate(data["WellIds"]):
                row,col=well[0],int(well[1:])
                if dataset=="flat":
                    values[i]=1.0
                elif dataset=="zero_standard" and well=="A2":
                    values[i]=0.0
                elif dataset=="analytical":
                    # Exact calibration and deliberately distinct low/high/variable samples.
                    if col==1:
                        values[i]=0.125
                    elif row in "AB":
                        values[i]=0.125+(col-1)*0.125
                    elif row=="C" and col in (2,3):
                        values[i]=0.125
                    elif row=="D" and col in (2,3):
                        values[i]=1.375
                    elif row=="E" and col in (2,3):
                        values[i]=0.25 if col==2 else 1.0
                    else:
                        values[i]=0.625
            return data
    with patch.object(verify,"Bench",ScenarioBench),patch.object(flow,"fn",watch):
        status=message=None
        try:
            asyncio.run(verify.verify(path,drift=bool(mode.get("drift"))))
        except FlowReturned:
            status="completed"
        except (RuntimeError,ValueError) as exc:
            status="stopped_with_error"
            message=str(exc)
    b,=capture
    expected=mode.get("error")
    verify_notes=[]
    if expected:
        assert status=="stopped_with_error" and expected in message and not b.results
        verify_notes.append("Expected error and no RESULT after failure.")
    else:
        assert status=="completed" and len(b.results)==1
    r=b.results[0] if b.results else {}
    obs={"outcome":status,"error":message,"result_count":len(b.results),"reads":b.read_count,
         "reader_retracted":not b.extended,"shaker_unclamped":not b.clamped}
    if level==2:
        assert b.weighings==1 and not b.door and b.spins==mode.get("starts",1)
        assert b.acknowledged==bool(mode.get("persistent_alarm"))
        obs.update(weighings=b.weighings,spin_start_calls=b.spins,cycle_acknowledged=b.acknowledged,
                   rotor_door_closed=not b.door,rotor_occupancy=b.rotor,reader_wells=len(r.get("readings",{})))
        if expected:
            assert b.read_count==0 and set(b.rotor)=={1,2}
            verify_notes.append("No reader action after error; rotor closed with both plates.")
        else:
            assert len(r["readings"])==96 and r["mean"]==0.0475 and not b.rotor
            verify_notes.append("2 g equality accepted on first weighing; completed full plate without cycle acknowledgement.")
    elif level==3:
        assert b.read_count==2 and not b.extended
        obs.update(operator_selections=b.selections,used=r.get("used"),difference_pct=r.get("read_difference_pct"))
        if not expected:
            assert len(r["samples"])==30 and all(len(x)==96 for x in r["raw"].values())
            if mode.get("dataset")=="analytical":
                import math
                assert r["used"]=="mean" and b.selections==0 and r["read_difference_pct"]==0
                assert math.isclose(r["blank"],.125) and math.isclose(r["fit"]["slope"],.0125)
                assert math.isclose(r["fit"]["intercept"],0,abs_tol=1e-12) and math.isclose(r["fit"]["r2"],1)
                assert r["samples"]["S01"]==dict(conc_ng_ml=0.0,cv_pct=None,flags=["below"])
                assert r["samples"]["S02"]==dict(conc_ng_ml=100.0,cv_pct=0.0,flags=["above"])
                assert r["samples"]["S03"]["flags"]==["cv"]
                obs.update(blank=r["blank"],fit=r["fit"],three_known_samples={k:r["samples"][k] for k in ("S01","S02","S03")})
                verify_notes.append("Numerical oracle with known blank, slope, intercept and R²; below/above/CV flags and null CV at zero sample concentration.")
            else:
                assert b.selections==1 and r["used"]=="A"
                if mode.get("dataset")=="zero_standard":
                    assert r["read_difference_pct"] is None
                else:
                    assert abs(r["read_difference_pct"]-40)<1e-8
                verify_notes.append("Fresh operator choice A retained with two complete raw reads and 30 estimates.")
        else:
            assert b.selections==0
            verify_notes.append("Flat calibration is rejected after plate return, without reporting concentrations.")
    else:
        assert b.read_count==1 and b.unload_count==min(mode.get("remove_on",1),3)
        assert b.clean_count==(min(mode.get("clean_on",1),3) if mode.get("spill_first") and b.unload_count==mode.get("remove_on",1) else 0)
        obs.update(unload_prompts=b.unload_count,clean_prompts=b.clean_count,location=b.location)
        if expected:
            assert b.extended
            verify_notes.append("After third refusal carrier remains extended for intervention; no false successful result.")
        else:
            assert not b.extended and r["read_mode"]=="full plate" and len(r["readings"])==96
            assert r["spill"] is bool(mode.get("spill_first"))
            assert [v["action"] for v in r["carrier"]]==["extend","retract","extend","retract"]
            obs.update(reader_wells=len(r["readings"]),spill=r["spill"])
            verify_notes.append("96-well full-plate result and empty retracted carrier; input-dependent unload and cleanup prompt counts.")
    results.append({"level":level,"case":name,"passed":True,"validator":"canonical workflow and verify.py fixture with scenario-specific inputs and assertions","verified":verify_notes,"observed":obs})

extra_case(2,"2 g tolerance boundary and ordinary spin")
extra_case(2,"unrelated centrifuge error propagates once; no acknowledgement",unknown_error=True,error="offline unrelated motor error")
extra_case(2,"persistent cycle lock after single allowed acknowledgement",persistent_alarm=True,starts=2,error="MaxCyclesPassedError")
extra_case(2,"unexpected rotor radius blocks start",radius=103,starts=0,error="Unexpected rotor radius")
extra_case(3,"drift with operator selection A",drift=True)
extra_case(3,"zero standard denominator; null percentage and explicit selection",dataset="zero_standard")
extra_case(3,"flat standard curve stops before publication",dataset="flat",error="Flat standard curve")
extra_case(3,"analytical oracle; report flags and zero sample denominator",dataset="analytical")
extra_case(5,"full plate already uncovered, no spill or cleaning")
extra_case(5,"spill retained across negative unload and cleanup answers",spill_first=True,remove_on=3,clean_on=3)
extra_case(5,"unload refused three times",remove_on=4,error="Plate remains")
extra_case(5,"cleaning refused three times",spill_first=True,clean_on=4,error="Carrier remains extended")
save()
print(f"{len(results)} offline cases passed; {out}")

