"""Recalculate the archived team preview and an independent offline L6 instrument model.

python rehearse_level6.py --repo PATH_TO_TEAM_GIT --output offline-level6.json
Reads already-checked-out files with pinned hashes or local git objects. Uses an inert optical fixture,
synthetic sensor observations and a virtual clock. Standard-library Python only.
"""
import argparse
import ast
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess

REVISION = "9bde9cba32cfb38f0f1cc019f283cf5811d2ba60"
EXPECTED = {
    "challenges/level-6-kinetic-read.md": "2d21960cdfd10172875db6663440249cdf3b05e59f6ee0c8fe85099d19aba900",
    "DEVICES.md": "17d8c4bcfb8948946ab8a57be9d776f5e4b7daaaaecc9160e9e37cc255079a86",
    "app/timeline/compiler.py": "2aeb3b3353c724ecab946b67fd01132ea01a9ad276a9926566acd93fa2f1ce9d",
    "app/server/demo.py": "dc3169b4d478566ae06462c69ba5a8491cc5873091aafdb916a663038c958aaa",
}
WELLS = tuple(f"{row}{col}" for row in "ABCDEFGH" for col in range(1,13))
START = datetime(2000,1,1,tzinfo=timezone.utc)  # Arbitrary virtual epoch.
MEDIA_SLOT, STAGE, LOADER = "STX_C1_L1", "STX_TRANSFER", "VSPIN_LOADER"
H1,H2,V1,V2 = "HETTICH_POSITION_1","HETTICH_POSITION_2","VSPIN_BUCKET_1","VSPIN_BUCKET_2"
WARM_SECS, SPIN_SECS, MIX_SECS, QUICK_SECS = 95,150,60,30
JITTER = (0,-8,6,-14,9)
SETTINGS = dict(rcf=300, mode="RCF",target_speed=1600,runtime_s=60,time_at_speed=True,ramp=9,brake=9,brake_cutoff_speed=50)
def iso(t):
    return (START+timedelta(seconds=t)).isoformat().replace("+00:00","Z")
def need(condition,message):
    if not condition:
        raise ValueError(message)

def original_preview(repo):
    hashes={}
    def source(path):
        candidate=repo/path
        blob=candidate.read_bytes().replace(b"\r\n",b"\n") if candidate.is_file() else b""
        if hashlib.sha256(blob).hexdigest()!=EXPECTED[path]:
            blob=subprocess.check_output(["git","-C",str(repo),"show",f"{REVISION}:{path}"])
        hashes[path]=hashlib.sha256(blob).hexdigest()
        need(hashes[path]==EXPECTED[path],f"Unrecognized source bytes: {path}")
        return blob.decode("utf-8")
    source("challenges/level-6-kinetic-read.md")
    source("DEVICES.md")
    compiler="app/timeline/compiler.py"
    env={}
    exec(compile(source(compiler),compiler,"exec"),env)
    demo="app/server/demo.py"
    fn=next(node for node in ast.parse(source(demo)).body if isinstance(node,ast.FunctionDef) and node.name=="schedule_example")
    ns={"normalize_events":env["normalize"]}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),demo,"exec"),ns)
    events=ns["schedule_example"](6)
    reads=[e["t_start"] for e in events if e["action"]=="read"]
    need(len(reads)==5 and [t-reads[0] for t in reads]==[0,300,600,900,1200],"Team preview read intervals differ")
    return {"source_revision":REVISION,"also_verified_byte_identical_at_main":"feaa05cca6d1aa3169479ce3137393db561b1b6b",
            "sha256":hashes,"scope":"Unmodified team's schedule_example(6) function and timeline normalizer. Timeline only.",
            "events":events,"read_starts_s":reads,"duration_s":max(e["t_end"] for e in events)}

class Bench:
    def __init__(self):
        self.t=0
        self.location={"P1":"IN_1","CW":"IN_2"}
        self.history=[]
        self.events=[]
        self.carrier=False
    def event(self,label,device,seconds,**args):
        start=self.t
        self.t+=seconds
        self.events.append(dict(label=label,device=device,start_s=start,end_s=self.t,**args))
        return start,self.t
    def carrier_to(self,open_):
        need(self.carrier!=open_,"Carrier already in requested state")
        self.event("Extend carrier" if open_ else "Retract carrier","Reader",2)
        self.carrier=open_
    def move(self,plate,src,dst,device):
        need(self.location[plate]==src and dst not in self.location.values(),"Impossible handoff")
        need("READER" not in (src,dst) or self.carrier,"Reader carrier closed at transfer")
        if device=="Access2":
            need(LOADER in (src,dst) and (V1 in (src,dst) or V2 in (src,dst)),"Invalid loader move")
            duration=6
        elif device=="STX":
            need({src,dst}=={STAGE,MEDIA_SLOT},"Invalid slot transfer")
            duration=0.5
        else:
            need(device=="PF400" and not {src,dst}&{V1,V2,MEDIA_SLOT},"Unreachable robot position")
            duration=10
        self.event("Transfer",device,duration,plate=plate,source=src,target=dst)
        self.location[plate]=dst
        self.history.append({"plate":plate,"from":src,"to":dst,"at":iso(self.t)})
    def wait(self,until):
        need(until>=self.t,"Insufficient incubation time to meet requested read")
        need(self.location["P1"]==MEDIA_SLOT,"Plate must wait inside incubator")
        self.event("Wait for preparation window","STX holding plate",until-self.t)
    def quick_to_reader(self):
        self.move("P1",MEDIA_SLOT,STAGE,"STX")
        self.move("P1",STAGE,LOADER,"PF400")
        self.move("P1",LOADER,V1,"Access2")
        need(self.location=={"P1":V1,"CW":V2},"Unbalanced quick spin")
        a,b=self.event("Quick spin","VSpin",QUICK_SECS,speed_rpm=1000,duration_s=20)
        self.move("P1",V1,LOADER,"Access2")
        self.carrier_to(True)
        self.move("P1",LOADER,"READER","PF400")
        self.carrier_to(False)
        return dict(started_at=iso(a),ended_at=iso(b),speed_rpm=1000,duration_s=20)
    def store(self):
        self.carrier_to(True)
        self.move("P1","READER",STAGE,"PF400")
        self.carrier_to(False)
        self.move("P1",STAGE,MEDIA_SLOT,"STX")

def slope(xs, ys):
    ys=[y-ys[0] for y in ys]
    xm,ym=statistics.fmean(xs),statistics.fmean(ys)
    return sum((x-xm)*(y-ym) for x,y in zip(xs,ys,strict=True))/sum((x-xm)**2 for x in xs)

def rehearse(fixture, jitter=JITTER):
    b=Bench()
    b.event("Confirm barcode","Operator",1,barcode="OFFLINE-L6-OPTICAL")
    b.event("Initialize; set CO2","STX",2,target_co2_percent=5.0,fixed_temperature_c=37.0)
    b.event("Initialize","VSpin",4)
    warm_start=b.t
    reports=[(0,4.0),(20,21.0),(45,32.0),(70,35.5),(94,36.4),(95,36.5)]
    threshold_time=warm_start+next(dt for dt,c in reports if c>=36.5)
    b.events.append(dict(label="Prewarm phase",device="Hettich",start_s=warm_start,end_s=threshold_time,target_c=37.0))
    b.move("P1","IN_1","BIOSHAKE","PF400")
    b.event("Secure clamp","BioShake",1)
    mix_start,mix_end=b.event("Mix phase","BioShake",MIX_SECS,speed_rpm=600)
    b.event("Release clamp","BioShake",1)
    overlap=min(mix_end,threshold_time)-max(mix_start,warm_start)
    need(overlap>0,"Mix and warm phases must overlap")
    b.t=max(b.t,threshold_time)
    b.event("Index position 1 and open rotor door","Hettich",14)
    b.move("P1","BIOSHAKE",H1,"PF400")
    b.event("Index position 2","Hettich",4)
    b.move("CW","IN_2",H2,"PF400")
    b.event("Close rotor door","Hettich",10)
    need(b.location=={"P1":H1,"CW":H2} and b.t>=threshold_time,"Cannot start settle spin")
    settle_start,settle_end=b.event("Settle spin","Hettich",SPIN_SECS,settings=SETTINGS)
    b.event("Index position 1 and open rotor door","Hettich",14)
    b.carrier_to(True)
    b.move("P1",H1,"READER","PF400")
    b.carrier_to(False)
    t0=b.t
    reads=[]; starts=[]
    for i,offset in enumerate(jitter):
        quick=None
        if i:
            lead=0.5+10+6+QUICK_SECS+6+2+10+2
            b.wait(t0+300*i+offset-lead)
            quick=b.quick_to_reader()
        observed=b.t
        need(b.location["P1"]=="READER" and not b.carrier,"Read at wrong station")
        need(abs(observed-(t0+300*i))<=30,"Read outside the 30-second tolerance")
        starts.append(observed)
        b.event("Read all wells","Reader",8,wavelength_nm=492,wells=96)
        baseline=lambda k:(k%12)*0.00072
        minutes=(observed-t0)/60
        readings={well:baseline(k)+(minutes*(k+1)/100000 if fixture=="linear" else 0) for k,well in enumerate(WELLS)}
        read=dict(read=i+1,at=iso(observed),readings=readings)
        if quick: read["quick_spin"]=quick
        reads.append(read)
        if i<4: b.store()
        if i==0:
            b.event("Index rotor position 2","Hettich",4)
            b.move("CW",H2,LOADER,"PF400")
            b.event("Close rotor door","Hettich",10)
            b.move("CW",LOADER,V2,"Access2")
    b.carrier_to(True)
    b.move("P1","READER","OUT_1","PF400")
    b.carrier_to(False)
    b.move("CW",V2,LOADER,"Access2")
    b.move("CW",LOADER,"OUT_2","PF400")
    need(b.location=={"P1":"OUT_1","CW":"OUT_2"} and not b.carrier,"Invalid end state")
    need(b.t<=40*60,"Virtual L6 duration above published limit")
    times=[datetime.fromisoformat(r["at"]) for r in reads]
    xs=[(t-times[0]).total_seconds()/60 for t in times]
    rates={w:slope(xs,[r["readings"][w] for r in reads]) for w in WELLS}
    for k,w in enumerate(WELLS):
        expected=(k+1)/100000 if fixture=="linear" else 0
        need(abs(rates[w]-expected)<1e-14,f"Incorrect actual-time slope for {w}")
    result=dict(protocol="L6",plate="OFFLINE-L6-OPTICAL",prewarm=dict(started_at=iso(warm_start),
          reached_at=iso(threshold_time),temperatures=[dict(at=iso(warm_start+dt),celsius=c) for dt,c in reports]),
          mix=dict(started_at=iso(mix_start),ended_at=iso(mix_end),speed_rpm=600),
          settle_spin=dict(started_at=iso(settle_start),ended_at=iso(settle_end),settings=SETTINGS),
          reads=reads,rates=rates,mean_rate=statistics.fmean(rates.values()),history=b.history)
    return {"fixture":fixture,"virtual_duration_s":b.t, "read_starts_s":starts,
            "read_offsets_from_T0_s":[t-t0 for t in starts],"target_errors_s":[t-t0-300*i for i,t in enumerate(starts)],
            "overlap_s":overlap,"quick_spins":sum("quick_spin" in r for r in reads),
            "readings_count":sum(len(r["readings"]) for r in reads),"transfers":len(b.history),
            "slot_visits":sum(h["to"]==MEDIA_SLOT for h in b.history),"end_positions":b.location,
            "device_events":sorted(b.events,key=lambda e:e["start_s"]),"synthetic_result":result}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    preview=original_preview(args.repo)
    flat=rehearse("constant")
    varied=rehearse("linear")
    need(flat["synthetic_result"]["mean_rate"]==0 and math.isclose(varied["synthetic_result"]["mean_rate"],0.000485,abs_tol=1e-15),"Rate oracle")
    invalid=(0,0,31,0,0)
    try: rehearse("linear",invalid)
    except ValueError as exc:
        need("30-second" in str(exc),"Wrong rejected condition")
    else: raise ValueError("Late read was accepted")
    report={"scope":"Offline virtual-clock planning and optical-calibration fixtures; no platform access, deployment or device measurement.",
       "team_preview":preview,
       "independent_model":{"assumptions":["Virtual epoch 2000-01-01. Sensor samples and OD readings are synthetic.",
          "Arm transfer 10 s; Access2 6 s; incubator slot transfer 0.5 s; reader carrier 2 s; read call 8 s.",
          "Hettich settle call 150 s including ramps; VSpin call 30 s including 20 s programmed duration; warm-up to threshold 95 s.",
          "Durations model an ideal resource sequence. No live telemetry, thermal exposure or deployed coroutine verified."],
          "constant_od":flat,"known_linear_optical_reference":varied,"late_read_negative_control":"31 seconds late rejected"},
       "historical_platform_run_used":False,"historical_platform_result_verified":False}
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n","utf-8")
    print(json.dumps({k:v for k,v in varied.items() if k not in ("device_events","synthetic_result")}))
    print("Flat mean rate:",flat["synthetic_result"]["mean_rate"],"linear mean rate:",varied["synthetic_result"]["mean_rate"])
if __name__=="__main__": main()
