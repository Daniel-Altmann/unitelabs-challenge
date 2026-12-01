"use strict";
const el = id => document.getElementById(id);
let config, plan, index = 0, timer, version = 0, submitted = false, reviewedThrough = -1;
function updateStart() {
  el("start").disabled=!plan || submitted || !config || Boolean(config.block) ||
    !el("practiceForm").hidden || reviewedThrough!==plan.steps.length-1;
}
async function api(url, data) {
  const res = await fetch(url, data === undefined ? {} : {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)});
  const json = await res.json();
  if (!res.ok) {
    const error=new Error(json.error || "Anfrage fehlgeschlagen.");
    error.status=res.status;
    throw error;
  }
  return json;
}
function stop() { clearInterval(timer); timer = null; el("play").textContent = "Abspielen"; }
function wells(result) {
  const map = el("map"); map.replaceChildren();
  for (const row of "ABCDEFGH") for (let col=1;col<=12;col++) {
    const well=row+col, cell=document.createElement("i");
    if (result) {
      cell.className = result.above_threshold.includes(well) ? "high" : "good";
      cell.title = well+" · "+result.readings[well]+" OD";
    }
    map.append(cell);
  }
}
function draw() {
  const total=plan.steps.length, current=plan.steps[index];
  if(index===reviewedThrough+1)reviewedThrough=index;
  updateStart();
  el("plate").style.left=({bench:"16%",shaker:"50%",reader:"84%"})[current[0]];
  el("mode").textContent="Schritt "+(index+1)+" / "+total;
  el("scrub").value=index;
  el("now").textContent=current[1]+" · "+current[2]+" · "+current[3];
  [...el("steps").children].forEach((li,i)=>li.classList.toggle("active",i===index));
  const result=index===total-1 ? plan.result : null;
  wells(result);
  el("summary").textContent=result ? result.above_threshold.length+" / 96 Wells über Grenzwert · Mittelwert "+result.mean.toFixed(5)+" OD" : "";
}
function play() {
  if (timer) { stop(); return; }
  if (index===plan.steps.length-1) index=0;
  draw(); el("play").textContent="Pause";
  timer=setInterval(()=>{index++;draw();if (index>=plan.steps.length-1) stop();},Number(el("speed").value));
}
function invalidate() {
  endPractice();el("practiceFeedback").textContent="";el("practice").disabled=true;
  version++; stop();plan=null; index=0; reviewedThrough=-1;
  for (const id of ["start","play","scrub"]) el(id).disabled=true;
  el("settings").textContent="";el("error").textContent="";el("summary").textContent="";
  el("now").textContent="Protokoll vorbereiten, um die Vorschau zu laden.";el("steps").replaceChildren();
  el("plate").style.left="16%";el("mode").textContent="Bereit";el("scrub").value=0;wells(null);
}
el("source").oninput=invalidate; el("ai").onchange=invalidate;
el("prepare").onclick=async()=>{
  invalidate();const ticket=version;el("prepare").disabled=true;
  try {
    const p=await api("/plan",{source:el("source").value,ai:el("ai").checked});
    if (ticket!==version) return;
    plan=p;el("settings").textContent=p.params.seconds+" s · "+p.params.rpm+" rpm · Grenzwert "+p.params.threshold+" OD";
    el("practice").disabled=false;
    for (const step of p.steps){const li=document.createElement("li");li.textContent=step[2];el("steps").append(li);}
    el("scrub").max=p.steps.length-1;
    el("scrub").disabled=el("play").disabled=false;
    updateStart();
    play();
  } catch(e) {if(ticket===version) el("error").textContent=e.message;} finally{el("prepare").disabled=false;}
};
el("play").onclick=play; el("speed").onchange=()=>{if(timer){stop();play();}};
el("scrub").oninput=()=>{stop();index=Number(el("scrub").value);draw();};
const probeButton=el("probe");
probeButton.onclick=async()=>{
  probeButton.disabled=true;
  try{
    config=await api("/config");el("ai").disabled=!config.ai;
    updateStart();
    if(config.block)throw Error(config.block);
    const reply=await api("/probe",{});
    el("liveinfo").textContent="Registrierte Team-Connectoren · "+reply.devices.join(" · ");
  }catch(e){el("liveinfo").textContent=e.message;}finally{probeButton.disabled=false;}
};
let practiceSteps=[],turn=0,practiceCode="";
function endPractice(){
  practiceSteps=[];el("practiceForm").hidden=true;
  el("play").disabled=el("scrub").disabled=!plan;
  updateStart();
}
function practiceStep(){
  index=practiceSteps[turn];draw();
  const scanning=plan.steps[index][2].toLowerCase().includes("barcode");
  el("practicePrompt").textContent=plan.steps[index][2];
  el("practiceBarcode").hidden=el("practiceLabel").hidden=!scanning;
  el("practiceNext").textContent=scanning?"Übungsbarcode übernehmen":"Lokal bestätigen";
  if(scanning)el("practiceBarcode").focus();
}
el("practice").onclick=()=>{
  if(!plan)return;
  stop();turn=0;practiceCode="";el("practiceBarcode").value="";
  practiceSteps=plan.steps.map((s,i)=>s[1]==="Operator"?i:-1).filter(i=>i>=0);
  el("practiceFeedback").textContent="Lokale Übung · keine Verbindung zur Workcell";
  el("practiceForm").hidden=false;el("play").disabled=el("scrub").disabled=true;
  el("start").disabled=true;
  practiceStep();
};
el("practiceNext").onclick=()=>{
  if(!el("practiceBarcode").hidden){
    practiceCode=el("practiceBarcode").value.trim();
    if(!practiceCode){el("practiceBarcode").focus();return;}
  }
  if(++turn<practiceSteps.length){practiceStep();return;}
  endPractice();index=plan.steps.length-1;draw();
  el("practiceFeedback").textContent="Übung abgeschlossen · Barcode "+practiceCode+" · Platte entnommen";
};
el("practiceEnd").onclick=()=>{endPractice();el("practiceFeedback").textContent="Übung beendet.";};

const labels={
  dispatch:"Start wird übermittelt", submitted:"Auf sim-7 übergeben", completed:"Lauf abgeschlossen",
  failed:"Lauf fehlgeschlagen", crashed:"Lauf abgebrochen", cancelled:"Lauf abgebrochen",
  unknown:"Startstatus ungeklärt", deploy_error:"Bereitstellung fehlgeschlagen", preview:"In Vorbereitung"
};
const validId=id=>typeof id==="string" && /^[a-f0-9]{32}$/.test(id);
let runId=null, session=0, pollTimer=null, operatorKey="";
function stored(key){
  try{return localStorage.getItem(key);}catch{return null;}
}
function remember(key,value){
  try{if(value)localStorage.setItem(key,value);else localStorage.removeItem(key);}catch{}
}
function runHref(id){return validId(id)?"/wash#run/"+id:"/wash#run";}
function updateRunLinks(){
  const recover=config?.active||stored("workcell-run")||stored("workcell-last-run");
  el("resume").hidden=!validId(recover);
  el("resume").href=el("runLink").href=runHref(recover);
}
function displayOperator(pid,form){
  const key=form?[pid,form.node,form.field].join("/"):"";
  if(key===operatorKey)return;
  operatorKey=key;
  const box=el("operator");box.replaceChildren();if(!form)return;
  const title=document.createElement("h3");title.textContent="Bedienereingabe";
  const prompt=document.createElement("label");
  const input=document.createElement("input"), submit=document.createElement("button"), feedback=document.createElement("p");
  const scan=form.field==="barcode";prompt.textContent=form.prompt;
  if(scan){input.id="operatorBarcode";input.maxLength=256;input.autocomplete="off";prompt.htmlFor=input.id;}
  submit.textContent=scan?"Barcode übergeben":"Aktion bestätigen";submit.className="primary";
  feedback.setAttribute("role","status");box.append(title,prompt);
  if(scan)box.append(input);box.append(submit,feedback);
  submit.onclick=async()=>{
    const value=scan?input.value.trim():true;
    if(!value){feedback.textContent="Bitte den Barcode der eingelegten Platte eingeben.";input.focus();return;}
    submit.disabled=true;
    try{
      await api("/answer",{id:pid,node:form.node,field:form.field,value});
      feedback.textContent="Eingabe übergeben. Warten auf die nächste Meldung.";
    }catch(error){
      const uncertain=!error.status||error.status>=500||/unklar|bereits übergeben/i.test(error.message);
      feedback.textContent=uncertain?"Antwortstatus unklar. Bitte die Laufhistorie auf der Plattform prüfen.":error.message;
      submit.disabled=uncertain;
    }
  };
}
function addCell(row,tag,value,scope){
  const cell=document.createElement(tag);cell.textContent=value;
  if(scope)cell.scope=scope;row.append(cell);return cell;
}
function makeTable(headers,caption){
  const table=document.createElement("table");
  const cap=table.createCaption();cap.textContent=caption;
  const header=table.createTHead().insertRow();
  for(const name of headers)addCell(header,"th",name,"col");
  return table;
}
function renderReceipt(result){
  el("receipt").hidden=!result;el("liveWells").replaceChildren();el("liveHistory").replaceChildren();el("transfers").hidden=true;
  if(!result)return;
  const summary=[];
  if(result.plate)summary.push("Platte "+result.plate);
  if(Number.isFinite(result.mean))summary.push("Mittelwert "+result.mean.toLocaleString("de-DE",{maximumFractionDigits:6})+" OD");
  const flags=Array.isArray(result.above_threshold)?result.above_threshold:[];
  if(Array.isArray(result.above_threshold))summary.push(flags.length+" Wells über dem Grenzwert");
  el("receiptSummary").textContent=summary.join(" · ");
  if(result.readings && Object.keys(result.readings).length){
    const table=makeTable(["Well",...Array.from({length:12},(_,i)=>String(i+1))],"Absorbanz der Workcell in OD");
    const body=table.createTBody();
    for(const letter of "ABCDEFGH"){
      const row=body.insertRow();addCell(row,"th",letter,"row");
      for(let i=1;i<=12;i++){
        const key=letter+i,value=result.readings[key],cell=addCell(row,"td",Number.isFinite(value)?String(value).replace(".",","):"–");
        if(flags.includes(key)){cell.className="high";cell.title=key+" über Grenzwert";}
      }
    }
    el("liveWells").append(table);
  }
  if(Array.isArray(result.history)&&result.history.length){
    const table=makeTable(["Platte","Von","Nach","Zeitpunkt"],"Von der Workcell gemeldete Übergaben");
    const body=table.createTBody();
    for(const item of result.history){
      const row=body.insertRow();for(const key of ["plate","from","to","at"])addCell(row,"td",item[key]??"–");
    }
    el("liveHistory").append(table);el("transfers").hidden=false;
  }
}
function stopPolling(){
  session++;clearTimeout(pollTimer);pollTimer=null;runId=null;
}
function watch(pid){
  stopPolling();runId=pid;const activeSession=session;
  let failures=0,receiptPolls=0;
  async function poll(){
    if(session!==activeSession)return;
    el("refresh").disabled=true;
    try{
      const data=await api("/status/"+pid);
      if(session!==activeSession)return;
      failures=0;
      const isCell=data.workflow==="w04-lights-out"||data.result?.protocol==="L4";
      el("runTitle").textContent=isCell?"Lights Out":(data.workflow==="w02-wash-check"?"Wash Check":"Workcell-Lauf");
      el("runState").textContent=labels[data.status]||"Laufstatus";
      el("status").textContent=data.detail||"";
      el("runId").textContent=data.run?"Run-ID · "+data.run:"";
      el("platform").hidden=!config?.platform;
      displayOperator(pid,data.form);renderReceipt(data.result);
      remember("workcell-last-run",pid);
      if(["dispatch","submitted"].includes(data.status)){pollTimer=setTimeout(poll,7000);return;}
      if(data.status==="completed"&&!data.result&&receiptPolls++<4){
        el("status").textContent="Die Workcell ist fertig. Der Messbericht wird abgerufen.";
        pollTimer=setTimeout(poll,3000);return;
      }
      if(data.status==="completed"&&!data.result)el("status").textContent="Lauf abgeschlossen. Der Messbericht ist noch nicht verfügbar.";
      if(data.status!=="unknown"){
        if(stored("workcell-run")===pid)remember("workcell-run",null);
        if(config?.active===pid)config.active=null;
        if(!config?.active)submitted=false;
        updateRunLinks();updateStart();
      }
    }catch(error){
      if(session!==activeSession)return;
      el("status").textContent="Statusabruf fehlgeschlagen. "+error.message;
      if(++failures<6)pollTimer=setTimeout(poll,7000);
    }finally{if(session===activeSession)el("refresh").disabled=false;}
  }
  poll();
}
function route(){
  const hash=location.hash,monitor=hash==="#run"||hash.startsWith("#run/");
  stopPolling();stop();displayOperator(null,null);renderReceipt(null);
  el("wash").hidden=monitor;el("monitor").hidden=!monitor;
  el("washLink").removeAttribute("aria-current");el("runLink").removeAttribute("aria-current");
  el(monitor?"runLink":"washLink").setAttribute("aria-current","page");
  document.title=(monitor?"Laufstatus":"Wash Check")+" · Workcell Studio";
  if(!monitor)return;
  const id=hash==="#run"?(config?.active||stored("workcell-run")||stored("workcell-last-run")):hash.slice(5);
  el("runTitle").textContent="Workcell-Lauf";el("runId").textContent="";el("platform").hidden=true;
  el("refresh").hidden=!validId(id);
  if(!validId(id)){
    el("runState").textContent=hash==="#run"?"Kein Lauf ausgewählt":"Ungültiger Lauf-Link";
    el("status").textContent=hash==="#run"?"Sobald ein Experiment auf sim-7 gestartet wurde, erscheint hier sein Status.":"Bitte den Lauf erneut aus dem Labor öffnen.";
    return;
  }
  if(hash==="#run")history.replaceState(null,"",runHref(id));
  el("runState").textContent="Status wird geladen";el("status").textContent="";watch(id);
}
el("refresh").onclick=()=>{if(runId)watch(runId);};
el("start").onclick=async()=>{
  if(el("start").disabled||!plan)return;
  const pid=plan.id;submitted=true;updateStart();stop();
  try{
    await api("/start",{id:pid});config.active=pid;
    remember("workcell-run",pid);remember("workcell-last-run",pid);updateRunLinks();
    location.hash="run/"+pid;
  }catch(error){
    el("startStatus").textContent=error.message;submitted=false;updateStart();
  }
};
async function init(){
  if(location.hash.startsWith("#run")){
    el("wash").hidden=true;el("monitor").hidden=false;
  }
  try{
    config=await api("/config");el("source").value=config.example;el("prepare").disabled=false;
    el("ai").disabled=!config.ai;
    el("aihint").textContent=config.ai?"Bei aktivierter Option wird das Protokoll an OpenAI gesendet.":"Die lokale Übersetzung unterstützt deutsche und englische Wash-Check-Protokolle.";
    el("liveinfo").textContent=config.block||"Nach der vollständigen Vorschau kann der vorbereitete Wash Check auf sim-7 starten.";
    el("platform").href=config.platform;submitted=Boolean(config.active);
    wells(null);updateRunLinks();updateStart();
  }catch(error){
    el("error").textContent=error.message;
  }
  route();
}
window.addEventListener("hashchange",route);
init();
