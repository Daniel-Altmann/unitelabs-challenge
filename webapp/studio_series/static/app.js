"use strict";

const $ = id => document.getElementById(id);
const icons = {
  robot: "M3 20h8M5 20v-4h5v4M7.5 16v-3l4-5M9 5l3 3 5-2M5 3l4 2-1 4M16 4l3 1 1 3-2 2",
  stand: "M3 18h18M5 17v-2m14 2v-2M4 13l8-5 8 5-8 4zM4 9l8-5 8 5",
  shaker: "M4 12h16v6H4zM6 9h12M6 5l2 1 2-1 2 1 2-1 2 1 2-1M7 15h1m8 0h1",
  reader: "M3 8l3-4h12l3 4v11H3zM3 9h18M7 13h8v3H7zM18 12v1",
  spin: "M4 8l3-4h10l3 4v11H4zM5 9h14m-7 3v2l2 1m-4 0 2-1",
  scan: "M3 8V5h3m12 0h3v3M3 16v3h3m12 0h3v-3M7 8v8m3-8v8m2-8v8m3-8v8m2-8v8",
  generic: "M4 6h16v12H4zM7 10h10M7 14h2", next:"m9 5 7 7-7 7", back:"m15 5-7 7 7 7", close:"m6 6 12 12M18 6 6 18"
};
const laneStyle = name => {
  if (/pf400|robot/i.test(name)) return ["robot","#eaf1fa","#cfdeef","#324e72"];
  if (/stand|lager/i.test(name)) return ["stand","#edf4ee","#d5e5d8","#3c5a45"];
  if (/bioshake/i.test(name)) return ["shaker","#f2ecf9","#e1d3eb","#645176"];
  if (/infinite|read/i.test(name)) return ["reader","#eaf4f5","#cce0e3","#3c6268"];
  if (/vspin|access/i.test(name)) return ["spin","#f9f1e7","#e8ddce","#665644"];
  if (/barcode|scan/i.test(name)) return ["scan","#f0f2f7","#d7deeb","#495974"];
  return ["generic","#edf1f6","#d5dce7","#4c5664"];
};
const stateNames = {ready:"Vorbereitet",running:"Läuft",completed:"Abgeschlossen",failed:"Fehlgeschlagen",attention:"Klärung nötig",queued:"Wartet",pending:"Geplant",unreported:"Ohne Rückmeldung",example:"Beispiel",draft:"Entwurf"};
const example = "Mische P1 für 60 s bei 500 rpm. Zentrifugiere P1 mit CW für 60 s bei 1500 rpm. Lies alle 96 Wells bei 492 nm. Lege P1 auf OUT_1 und CW auf OUT_2.";
const defaultDraft = () => ({mode:"local",source:example,iterations:[
  {label:"Referenz",barcode:"SIM-001",mix_s:60,source:""},
  {label:"Vergleich",barcode:"SIM-002",mix_s:90,source:""}
]});
const el = (tag, cls, content) => {
  const node=document.createElement(tag);
  if(cls) node.className=cls;
  if(content !== undefined) node.textContent=content;
  return node;
};
const svgNS="http://www.w3.org/2000/svg";
function svg(name){
  const node=document.createElementNS(svgNS,"svg"), path=document.createElementNS(svgNS,"path");
  node.setAttribute("viewBox","0 0 24 24"); node.setAttribute("aria-hidden","true"); path.setAttribute("d",icons[name]); node.append(path); return node;
}
function iconButton(name, label, action) {
  const button=el("button","icon-button");
  button.type="button"; button.setAttribute("aria-label",label); button.title=label; button.append(svg(name)); button.onclick=action; return button;
}
function localRead(key){try{return localStorage.getItem("workcell.series."+key);}catch{return null;}}
function localWrite(key,value){try{if(value==null)localStorage.removeItem("workcell.series."+key);else localStorage.setItem("workcell.series."+key,value);}catch{}}
function restoredDraft(){
  try{
    const d=JSON.parse(localRead("draft"));
    if(d&&["sim-7","local"].includes(d.mode)&&typeof d.source==="string"&&Array.isArray(d.iterations)&&d.iterations.length>=1&&d.iterations.length<=24&&d.iterations.every(r=>typeof r.label==="string"&&typeof r.barcode==="string"&&typeof r.source==="string"))return d;
  }catch{}
  return null;
}
let draft=restoredDraft()||defaultDraft(), snapshot=null, config={}, configLoaded=false;
let selected=0, stepIndex=0, follow=true, busy=false, loadingSaved=false, pollHandle=null, pollEpoch=0;
let message="", messageType="", lastSignature="", fingerprint=localRead("fingerprint")||"";
let rowVariants={}, uncertain=false, watchHandle=null, fit=false;
const modeName = mode => mode==="sim-7"?"Workcell sim-7":"Lokale Simulation";
const persistDraft = () => localWrite("draft",JSON.stringify(draft));
const isLocked = () => (uncertain||["running","attention"].includes(snapshot?.state));
const fingerprintNow = () => JSON.stringify(draft);
const changed = () => !!snapshot&&fingerprint!==fingerprintNow();

function showNotice(text="",type="") {
  message=text; messageType=type;
  $("notice").textContent=text; $("notice").hidden=!text;
}
async function request(url, data) {
  let res;
  try {
    res=await fetch(url,data===undefined?{cache:"no-store"}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data),cache:"no-store"});
  }catch{throw new Error("Der Serienserver ist nicht erreichbar. Bitte die Verbindung prüfen.");}
  let body;
  try{body=await res.json();}catch{throw new Error("Der Serienserver hat keine lesbare Antwort gesendet.");}
  if(!res.ok){const err=new Error(body.error||"Die Anfrage ist fehlgeschlagen.");err.status=res.status;throw err;}
  return body;
}
function restoreFrom(rowDoc) {
  return {mode:rowDoc.mode,source:rowDoc.source,iterations:rowDoc.iterations.map(r=>({
    label:r.label,barcode:r.barcode,mix_s:r.mix_s??null,source:(r.input_source||r.source)===rowDoc.source?"":(r.input_source||r.source||"")
  }))};
}
function exampleRows(){
  if(!config.example_steps||draft.source.trim()!==(config.example_local||example).trim())return null;
  return draft.iterations.map(r=>({...r,state:"queued",steps:(!r.source.trim()||r.source.trim()===draft.source.trim())?(r.mix_s===60?config.example_steps:r.mix_s===90?config.example_steps_double:[])||[]:[]}));
}
function rowsForView(){return snapshot?.iterations||exampleRows()||[];}
function activeRow(){return rowsForView()[selected];}
function syncControls(){
  const dirty=changed(), locked=isLocked(), prepared=snapshot?.state==="ready"&&!dirty;
  const targetOk=draft.mode==="local"||config.sim7_available===true;
  $("editor-fields").disabled=busy||locked||loadingSaved;
  $("prepare").disabled=!configLoaded||busy||locked||loadingSaved||prepared||!targetOk;
  $("start").disabled=!prepared||busy||uncertain||!targetOk||loadingSaved;
  $("start").querySelector("span").textContent=(snapshot?.mode||draft.mode)==="sim-7"?"Auf sim-7 starten":"Simulation starten";
  $("prepare").textContent=busy?"Bitte warten …":snapshot?.state==="completed"||snapshot?.state==="failed"?"Neue Serie vorbereiten":"Serie vorbereiten";
  $("add").disabled=draft.iterations.length>=24;
  const isLive=draft.mode==="sim-7", mode=$("header-mode");
  mode.textContent=isLive?"Ziel · sim-7":"Lokaler Simulator";
  $("series-summary").textContent="Ein Protokoll für "+draft.iterations.length+" "+(draft.iterations.length===1?"Iteration.":"Iterationen.");
  $("draft-state").textContent=locked?"Für diesen Lauf festgelegt":dirty?"Änderungen ausstehend":prepared?"Vorbereitet":"Entwurf";
  $("variant-count").textContent=draft.iterations.length;
  $("view-mode").textContent=modeName(snapshot?.mode||draft.mode);
  $("execution-hint").textContent=executionHint(prepared,dirty);
  document.querySelectorAll("[data-mode]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.mode===draft.mode)));
  $("mode-detail").textContent=isLive?(config.sim7_detail||"Die lokale Konfiguration wird gelesen."):"Führt die Arbeitsschritte im digitalen Modell aus.";
}
function executionHint(prepared,dirty){
  if(uncertain)return "Startstatus offen. Der Laufstatus wird erneut abgefragt.";
  if(dirty)return "Der Ablauf zeigt die zuletzt vorbereitete Serie. Änderungen bitte erneut vorbereiten.";
  if(!snapshot)return "Bereite die Arbeitsanweisung vor, um die Varianten zu simulieren.";
  const live=snapshot.mode==="sim-7";
  if(prepared)return live?"Der Start gibt die Serie für sim-7 frei. Jede Iteration benötigt eine Beladungsbestätigung.":"Die vorbereiteten Varianten laufen nacheinander im Simulator.";
  if(snapshot.state==="running"&&live&&snapshot.iterations.some(row=>row.needs_loading))return "Die Workcell wartet auf die Bestätigung der Beladung.";
  if(snapshot.state==="running"||snapshot.state==="completed"){
    const finished=snapshot.iterations.filter(row=>row.state==="completed").length;
    return finished+" von "+snapshot.iterations.length+" Iterationen "+(live?"auf sim-7 abgeschlossen.":"lokal simuliert.");
  }
  return snapshot.state==="attention"?"Laufstatus im Ereignisprotokoll prüfen.":"Details zum Lauf stehen im Ereignisprotokoll.";
}
function onEdit(){
  persistDraft();syncControls();
  if(messageType==="action")showNotice();
  if(!snapshot)renderView();
  else updatePlanNote();
}
function renderEditor(){
  $("source").value=draft.source;
  const root=$("rows");root.replaceChildren();
  draft.iterations.forEach((row,i)=>{
    const part=el("div","variant-row"), grid=el("div","variant-grid");
    function field(key,title,kind="text"){
      const label=el("label","",title),input=el("input");
      input.type=kind;input.required=true; input.setAttribute("aria-label",title+" für Iteration "+(i+1));input.value=row[key];input.autocomplete="off";
      if(kind==="number"){input.min="1";input.max="999999";input.step="1";input.required=false;input.placeholder="Protokoll";}
      else {input.maxLength=key==="label"?80:128;if(key==="barcode")input.placeholder="Plattenbarcode";}
      input.addEventListener("input",()=>{row[key]=kind==="number"?(input.value===""?null:input.valueAsNumber):input.value;onEdit();});
      label.append(input);grid.append(label);
    }
    field("label","Name");field("barcode","Barcode");field("mix_s","Mischzeit (s)","number");
    const remove=iconButton("close","Iteration "+(i+1)+" entfernen",()=>{draft.iterations.splice(i,1);selected=Math.min(selected,draft.iterations.length-1);renderEditor();onEdit();});
    remove.disabled=draft.iterations.length<=1;grid.append(remove);part.append(grid);
    const details=el("details"), summary=el("summary","","Protokoll für diese Iteration anpassen"),input=el("textarea");
    details.open=Boolean(row.source);input.maxLength=5000;input.rows=2;input.value=row.source;
    input.placeholder="Leer lassen, um die gemeinsame Arbeitsanweisung zu verwenden.";input.setAttribute("aria-label","Abweichende Arbeitsanweisung für Iteration "+(i+1));
    input.oninput=()=>{row.source=input.value;onEdit();};
    details.append(summary,input);part.append(details);root.append(part);
  });
  syncControls();
}
function renderWires(container, steps, lanes){
  if(steps.length<2)return;
  const axis=container.querySelector(".axis"),firstLane=container.querySelector(".lane");
  if(!axis||!firstLane)return;
  const cell=axis.children[1].getBoundingClientRect().width, left=axis.firstChild.getBoundingClientRect().width;
  const h=firstLane.getBoundingClientRect().height, top=axis.getBoundingClientRect().height;
  const graphic=document.createElementNS(svgNS,"svg");graphic.classList.add("wires");graphic.setAttribute("aria-hidden","true");
  graphic.setAttribute("width",left+steps.length*cell);graphic.setAttribute("height",top+lanes.length*h);
  for(let i=1;i<steps.length;i++){
    const x=left+i*cell, y1=top+(lanes.indexOf(steps[i-1].lane)+.5)*h, y2=top+(lanes.indexOf(steps[i].lane)+.5)*h;
    const path=document.createElementNS(svgNS,"path");
    path.setAttribute("d",`M${x-cell*.52} ${y1} H${x-4} Q${x} ${y1} ${x} ${y1+Math.sign(y2-y1)*4} V${y2-Math.sign(y2-y1)*4} Q${x} ${y2} ${x+4} ${y2} H${x+cell*.52}`);
    graphic.append(path);
  }
  container.append(graphic);
}
function visitStep(index,scroll=true) {
  follow=false;stepIndex=index;renderDiagram();
  if(scroll)revealStep();
}
function revealStep(){
  const target=$("track").querySelector('[aria-pressed="true"]');
  if(!target)return;
  const scroller=$("track-scroll"),label=$("track").querySelector(".lane-label");
  const rect=target.getBoundingClientRect(), view=scroller.getBoundingClientRect();
  const left=view.left+(label?.getBoundingClientRect().width||0)+7, right=view.right-8;
  if(rect.left<left)scroller.scrollLeft+=rect.left-left;else if(rect.right>right)scroller.scrollLeft+=rect.right-right;
}
function renderDiagram(){
  const row=activeRow(),steps=row?.steps||[],container=$("track"), detail=$("step-detail");
  const scroll=$("track-scroll").scrollLeft;
  const focused=document.activeElement?.dataset?.step;
  const focusedArrow=detail.contains(document.activeElement)?document.activeElement?.getAttribute("aria-label"):null;
  container.replaceChildren();detail.replaceChildren();stepIndex=Math.min(stepIndex,Math.max(0,steps.length-1));
  if(!steps.length){
    $("fit").hidden=true;
    const text=snapshot?(snapshot.mode==="sim-7"?"Das Studio hat für diese Iteration keine Arbeitsschritte gemeldet.":"Für diese Iteration liegen keine Arbeitsschritte vor."):"Protokoll vorbereiten, um die Arbeitsschritte je Gerät anzuzeigen.";
    container.append(el("p","empty-track",text));detail.hidden=true;return;
  }
  detail.hidden=false;
  const lanes=[...new Set(steps.map(s=>s.lane))];
  container.style.setProperty("--columns",steps.length);
  const fitting=fit&&$("track-scroll").clientWidth>=480;
  container.classList.toggle("fits",fitting);
  if(fitting){
    const laneWidth=parseFloat(getComputedStyle(container).getPropertyValue("--lane-width"));
    const minimum=32;
    container.style.setProperty("--step-width",Math.max(minimum,($("track-scroll").clientWidth-laneWidth-2)/steps.length)+"px");
  }else container.style.removeProperty("--step-width");
  $("fit").setAttribute("aria-pressed",String(fitting));
  $("fit").hidden=$("track-scroll").clientWidth<480||steps.length<2;
  const shortName=s=>({init:"Init",move:s.plate||"Transfer",mix:"Mix",spin:"Spin",extend:"Aus",retract:"Ein",read:"Lesen"})[s.kind]||s.action;
  const readableName=s=>({init:"Referenzieren",move:s.plate+" versetzen",mix:"Mischen",spin:"Zentrifugieren",extend:"Träger ausfahren",retract:"Träger einfahren",read:"Absorbanz messen"})[s.kind]||s.action;
  const axis=el("div","axis");axis.setAttribute("aria-hidden","true");axis.append(el("span","","Gerät"));
  steps.forEach((s,i)=>axis.append(el("span","",(fitting?"":"Schritt ")+String(i+1).padStart(2,"0"))));container.append(axis);
  lanes.forEach(lane=>{
    const rowNode=el("div","lane"),label=el("div","lane-label"),style=laneStyle(lane);
    label.append(svg(style[0]),el("span","",lane));rowNode.append(label);
    const hits=steps.map((s,i)=>s.lane===lane?i:-1).filter(i=>i>=0);
    rowNode.style.paddingRight="0";let start=1;
    hits.forEach(i=>{
      if(i+1>start){const gap=el("div","lane-gap");gap.style.gridColumn="span "+(i+1-start);rowNode.append(gap);}
      const s=steps[i],cell=el("div","lane-cell"),button=el("button","step");
      button.type="button";button.dataset.state=s.state;button.dataset.step=i;button.setAttribute("aria-pressed",String(i===stepIndex));
      button.setAttribute("aria-label",`Schritt ${i+1}, ${lane}, ${s.action}, ${stateNames[s.state]||s.state}`);
      button.style.setProperty("--lane-bg",style[1]);button.style.setProperty("--lane-edge",style[2]);button.style.setProperty("--lane-ink",style[3]);
      const name=fitting?shortName(s):readableName(s);button.title=s.action+" · "+stateNames[s.state];
      button.append(el("span","step-name",name));
      if(!fitting&&s.destination&&s.destination!==s.source)button.append(el("span","step-end",s.destination));
      button.onclick=()=>visitStep(i,false);cell.append(button);rowNode.append(cell);start=i+2;
    });
    if(start<=steps.length){const gap=el("div","lane-gap");gap.style.gridColumn="span "+(steps.length-start+1);rowNode.append(gap);}
    container.append(rowNode);
  });
  renderWires(container,steps,lanes);
  const s=steps[stepIndex],txt=el("div","details"), title=el("strong","",s.action),counter=el("span","step-counter","Schritt "+(stepIndex+1)+" von "+steps.length);
  const path=s.source&&s.destination&&s.source!==s.destination?s.source+" → "+s.destination:(s.destination||s.source||s.lane);
  txt.append(title,el("div","readout",path));
  const tag=el("span","step-state",stateNames[s.state]||s.state);tag.dataset.state=s.state;
  const arrows=el("div","toolbar-arrows"),back=iconButton("back","Vorheriger Schritt",()=>visitStep(stepIndex-1)),next=iconButton("next","Nächster Schritt",()=>visitStep(stepIndex+1));
  back.disabled=stepIndex===0;next.disabled=stepIndex===steps.length-1;arrows.append(back,next);
  detail.append(counter,txt,tag,arrows);$("track-scroll").scrollLeft=scroll;
  if(focusedArrow)Array.from(detail.querySelectorAll("button")).find(b=>!b.disabled&&b.getAttribute("aria-label")===focusedArrow)?.focus({preventScroll:true});
  if(focused!==undefined)container.querySelector('[data-step="'+focused+'"]')?.focus({preventScroll:true});
}
function updatePlanNote(){
  const note=$("plan-note"),row=activeRow();
  if(!row){note.hidden=true;return;}
  const parts=[];
  if(changed())parts.push("Zuletzt vorbereiteter Stand");
  parts.push((row.steps||[]).length+" Schritte");
  const p=row.parameters;
  if(p){
    parts.push("Mischen "+p.mix_s+" s bei "+p.mix_rpm+" rpm");
    parts.push("Zentrifugieren "+p.spin_s+" s bei "+p.spin_rpm+" rpm");
  }else if(row.mix_s)parts.push("Mischen "+row.mix_s+" s");
  if(row.barcode)parts.push(row.barcode);
  note.textContent=parts.join(" · ");note.hidden=false;
}
function renderView(){
  const rows=rowsForView(),list=$("iterations");
  const tabFocus=list.contains(document.activeElement)?Array.from(list.children).indexOf(document.activeElement):-1;
  selected=Math.min(selected,Math.max(0,rows.length-1));list.replaceChildren();
  rows.forEach((r,i)=>{
    const b=el("button","iter-btn");b.type="button";b.setAttribute("aria-pressed",String(selected===i));
    b.setAttribute("aria-label",`Iteration ${i+1}, ${r.label}, ${stateNames[r.state]||r.state}`);
    b.append(el("span","iter-number",String(i+1).padStart(2,"0")),document.createTextNode(r.label||"Iteration"));
    if(snapshot&&["running","failed","attention","completed"].includes(r.state)){
      const state=el("span","iter-status",stateNames[r.state]);state.dataset.state=r.state;b.append(state);
    }
    b.onclick=()=>{follow=false;selected=i;stepIndex=Math.max(0,r.steps.findIndex(s=>s.state==="running"||s.state==="failed"));renderView();list.children[i]?.focus({preventScroll:true});revealStep();};
    list.append(b);
  });
  if(tabFocus>=0)list.children[tabFocus]?.focus({preventScroll:true});
  const stat=snapshot?.state||(rows.length?"example":"draft"),badge=$("series-state");
  badge.textContent=stateNames[stat]||stat;badge.dataset.state=stat;
  const row=rows[selected];
  const preview=$("iteration-3d");
  preview.hidden=!snapshot||!row?.steps?.length;
  if(!preview.hidden){
    preview.href="/#"+new URLSearchParams({series:snapshot.id,iteration:String(selected)});
    preview.setAttribute("aria-label","Iteration "+(selected+1)+" in 3D ansehen, neuer Tab");
  }else preview.removeAttribute("href");
  const alert=$("iteration-alert");alert.replaceChildren();alert.hidden=true;alert.dataset.state=(row?.error||snapshot?.error)?"failed":row?.state||"";
  const messages=[];
  if(snapshot?.error)messages.push(snapshot.error);
  if(row?.error&&!messages.includes(row.error))messages.push(row.error);
  if(row?.message&&!row.needs_loading&&!messages.includes(row.message))messages.push(row.message);
  if(snapshot?.mode==="sim-7"&&row?.state!=="queued"&&row?.steps?.length&&row.steps.every(s=>s.state==="unreported"))messages.push("Die Geräteansicht zeigt die Planung. Das Studio meldet aktuell nur den Status der Iteration.");
  if(row&&(row.error||snapshot?.error)){
    const handoff=[...row.steps].reverse().find(s=>s.state==="completed"&&s.source&&s.destination&&s.source!==s.destination);
    if(handoff)messages.push("Zuletzt bestätigte Übergabe: "+handoff.source+" → "+handoff.destination+".");
  }
  if(row?.state==="completed"&&row.result){
    const r=row.result;
    if(snapshot.mode==="local"&&r.plates)messages.push("Simulierter Endzustand: P1 auf "+r.plates.P1+", CW auf "+r.plates.CW+(r.reader_open===false?", Reader geschlossen.":"."));
    if(snapshot.mode==="sim-7"&&Number.isFinite(r.mean))messages.push("Gemeldeter Mittelwert: "+r.mean.toLocaleString("de-DE",{maximumSignificantDigits:6})+".");
  }
  if(messages.length){alert.append(el("span","",messages.join(" ")));alert.hidden=false;}
  if(snapshot?.mode==="sim-7"&&/^[a-f0-9]{32}$/i.test(row?.upstream_id||"")&&row.state!=="queued"){
    const link=el("a","","Lauf im Studio öffnen");link.href="/studio/run/"+encodeURIComponent(row.upstream_id);link.target="_blank";link.rel="noopener";alert.append(link);alert.hidden=false;
  }
  if(snapshot?.mode==="sim-7"&&snapshot.state==="attention"){
    const b=el("button","text-button","Laufstatus erneut prüfen");b.type="button";b.disabled=busy;b.onclick=()=>action("reconcile");alert.append(b);alert.hidden=false;
  }
  updatePlanNote();renderDiagram();renderEvents();renderLoading();syncControls();
}
let currentLoadingKey="";
function renderLoading(){
  const panel=$("load-panel"), index=snapshot?.iterations.findIndex(r=>r.needs_loading);
  if(snapshot?.mode!=="sim-7"||snapshot.state!=="running"||!(index>=0)){currentLoadingKey="";panel.hidden=true;return;}
  const row=snapshot.iterations[index],key=snapshot.id+"-"+index;
  if(currentLoadingKey!==key){
    currentLoadingKey=key;$("load-barcode").value="";
    $("load-title").textContent="Iteration "+(index+1)+" beladen · "+row.label;
    $("load-plate").textContent="P1 ("+row.barcode+") auf IN_1 und das Gegengewicht CW auf IN_2 legen. OUT_1 und OUT_2 müssen frei sein.";
  }
  $("load-button").disabled=busy||uncertain;panel.hidden=false;
}
$("load-form").onsubmit=async ev=>{
  ev.preventDefault();if(busy||uncertain||!snapshot)return;
  const index=snapshot.iterations.findIndex(r=>r.needs_loading);if(index<0)return;
  const code=$("load-barcode").value.trim();if(!code)return;
  busy=true;syncControls();renderLoading();clearTimeout(pollHandle);pollEpoch++;
  try{
    const doc=await request("/api/series/"+encodeURIComponent(snapshot.id)+"/load",{index,barcode:code});
    showNotice();applySnapshot(doc);
  }catch(error){
    showNotice(error.message,"action");
    if(error.status==null){verifyLater(snapshot.id);}
  }finally{busy=false;renderView();poll();}
};
function renderEvents(){
  const root=$("events"),events=snapshot?.events||[];root.replaceChildren();$("event-count").textContent=events.length;
  if(!events.length){root.append(el("p","empty-text","Sobald du die Serie vorbereitest, erscheinen hier ihre Ereignisse."));return;}
  const list=el("ol","event-list");
  for(const entry of [...events].reverse()){
    const item=el("li"),when=el("time");when.dateTime=entry.time;const t=new Date(entry.time);
    when.textContent=Number.isNaN(t.getTime())?"–":t.toLocaleTimeString("de-DE",{hour:"2-digit",minute:"2-digit",second:"2-digit"});
    item.append(when,el("span","",entry.message));list.append(item);
  }
  root.append(list);
}
function applySnapshot(doc){
  const signature=JSON.stringify(doc);
  if(signature===lastSignature){syncControls();return;}
  lastSignature=signature;snapshot=doc;
  if(follow){
    const current=doc.iterations.findIndex(r=>["failed","attention","running"].includes(r.state));
    selected=current>=0?current:doc.state==="completed"?doc.iterations.length-1:selected;
    const steps=doc.iterations[selected]?.steps||[],active=steps.findIndex(s=>s.state==="failed"||s.state==="running");
    stepIndex=active>=0?active:doc.state==="completed"?Math.max(0,steps.length-1):0;
  }
  renderView();if(follow&&doc.state==="running")revealStep();
}
function verifyLater(id){
  clearTimeout(watchHandle);uncertain=true;syncControls();
  watchHandle=setTimeout(async()=>{
    if(snapshot?.id!==id){uncertain=false;syncControls();return;}
    try{
      const data=await request("/api/series/"+encodeURIComponent(id));
      uncertain=false;showNotice();applySnapshot(data);syncControls();poll();
    }catch{verifyLater(id);}
  },2200);
}
function poll(delay=700){
  clearTimeout(pollHandle);const epoch=++pollEpoch;
  if(uncertain||!snapshot||snapshot.state!=="running")return;
  const id=snapshot.id;
  pollHandle=setTimeout(async()=>{
    try{
      const data=await request("/api/series/"+encodeURIComponent(id));
      if(epoch!==pollEpoch||snapshot?.id!==id)return;
      if(messageType==="network")showNotice();
      applySnapshot(data);poll();
    }catch(error){if(epoch!==pollEpoch||snapshot?.id!==id)return;showNotice(error.message+" Der Status wird erneut abgefragt.","network");poll(2300);}
  },delay);
}
async function action(kind){
  if(busy||loadingSaved)return;
  if(kind==="prepare"&&($("prepare").disabled||!$("protocol-form").reportValidity()))return;
  if(kind==="start"&&$("start").disabled)return;
  if(kind==="reconcile"&&(!snapshot||snapshot.state!=="attention"))return;
  busy=true;syncControls();showNotice();clearTimeout(pollHandle);pollEpoch++;
  try{
    const doc=await request(kind==="prepare"?"/api/series":"/api/series/"+encodeURIComponent(snapshot.id)+"/"+kind,kind==="prepare"?draft:{});
    if(kind==="prepare"){
      fingerprint=fingerprintNow();localWrite("fingerprint",fingerprint);localWrite("id",doc.id);selected=0;stepIndex=0;follow=true;
    }
    if(kind==="start")follow=true;
    applySnapshot(doc);
    if(kind==="prepare"){
      $("timeline-title").focus({preventScroll:true});
      $("ablauf").scrollIntoView({block:"start"});
    }
  }catch(error){
    let text=error.message;
    if(kind!=="prepare"&&snapshot){
      try{applySnapshot(await request("/api/series/"+encodeURIComponent(snapshot.id)));}
      catch{ text+=" Der Laufstatus wird erneut abgefragt."; verifyLater(snapshot.id);}
    }
    showNotice(text,"action");
  }finally{busy=false;renderView();poll();}
}
$("start").onclick=()=>action("start");
$("protocol-form").onsubmit=e=>{e.preventDefault();action("prepare");};
$("protocol-form").addEventListener("invalid",e=>{
  if($("variant-disclosure").contains(e.target))$("variant-disclosure").open=true;
},true);
$("source").oninput=e=>{draft.source=e.target.value;onEdit();};
$("add").onclick=()=>{
  if(draft.iterations.length>=24)return;
  const n=draft.iterations.length+1;
  draft.iterations.push({label:"Iteration "+n,barcode:draft.mode==="sim-7"?"":"SIM-"+String(n).padStart(3,"0"),mix_s:60,source:""});
  renderEditor();onEdit();$("rows").lastElementChild.querySelector("input").focus();
};
document.querySelectorAll("[data-mode]").forEach(b=>b.onclick=()=>{
  const mode=b.dataset.mode;if(mode===draft.mode||isLocked())return;
  rowVariants[draft.mode]=structuredClone(draft.iterations);
  if(rowVariants[mode])draft.iterations=structuredClone(rowVariants[mode]);
  else for(const row of draft.iterations){if(mode==="sim-7")row.barcode="";}
  if(mode==="sim-7"&&draft.source===(config.example_local||example))draft.source=config.example_studio||config.example_local||example;
  else if(mode==="local"&&(!draft.source||draft.source===config.example_studio))draft.source=config.example_local||example;
  draft.mode=mode;renderEditor();onEdit();
});
async function init(){
  const saved=localRead("id");loadingSaved=true;renderEditor();renderView();
  try{
    const [configResult, docResult]=await Promise.allSettled([request("/api/config"),saved?request("/api/series/"+encodeURIComponent(saved)):Promise.resolve(null)]);
    if(configResult.status==="fulfilled"){
      config=configResult.value;configLoaded=true;
      if(!restoredDraft()&&config.example_local){draft.source=config.example_local;$("source").value=draft.source;}
    }
    let doc=docResult.status==="fulfilled"?docResult.value:null;
    const activeId=config.active_id;
    if(activeId&&activeId!==doc?.id&&(!doc||!["running","attention"].includes(doc.state)||doc.mode!=="sim-7")){
      try{doc=await request("/api/series/"+encodeURIComponent(activeId));}
      catch(error){showNotice(error.message,"network");return;}
    }
    if(doc){
      if(doc.id!==saved||!restoredDraft()||["running","attention"].includes(doc.state)){
        draft=restoreFrom(doc);persistDraft();fingerprint=fingerprintNow();localWrite("fingerprint",fingerprint);renderEditor();
      }
      localWrite("id",doc.id);applySnapshot(doc);
    }else if(docResult.status==="rejected"){
      if(docResult.reason.status===404){localWrite("id",null);localWrite("fingerprint",null);}
      showNotice(docResult.reason.message,"network");
      if(docResult.reason.status!==404){return;}
    }
    if(configResult.status==="rejected")showNotice(configResult.reason.message,"network");
    if(config.studio_url){const link=$("lab-link");link.href=config.studio_url;link.hidden=false;}
    loadingSaved=false;
  }finally{renderView();poll();}
}
$("fit").onclick=()=>{fit=!fit;renderDiagram();revealStep();};
let resizeTimer;
window.addEventListener("resize",()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(renderDiagram,120);});
init().catch(error=>showNotice(error.message,"network"));

function benchmarkTime(value) {
  if (!value) return null;
  const time = new Date(value);
  if (!Number.isFinite(time.getTime())) return null;
  const element = el("time", "bench-date", time.toLocaleString("de-DE", {dateStyle:"short", timeStyle:"short"}));
  element.dateTime = time.toISOString();
  return element;
}

function reportList(parent, title, values) {
  if (!values.length) return;
  const group = el("details", "bench-notes");
  group.append(el("summary", "", title));
  const list = el("ul");
  for (const value of values) list.append(el("li", "", value));
  group.append(list);
  parent.append(group);
}

function showPlatformReceipt(receipt) {
  const box = $("bench-receipt");
  box.replaceChildren();
  if (!receipt?.run_id) {
    box.append(el("p", "", "Keine Plattform-Run-ID erfasst."));
    return;
  }
  const id = el("p");
  id.append("Run-ID ", el("code", "", receipt.run_id));
  box.append(id);
  if (receipt.status) box.append(el("p", "", "Gespeicherter Status: " + receipt.status));
  const checks = (receipt.checks || []).map(check => {
    const state = check.passed === true ? "Erfüllt" : check.passed === false ? "Nicht erfüllt" : "Offen";
    return state + " · " + check.label;
  });
  reportList(box, "Prüfkriterien ansehen", checks);
}

function showBenchmarkReport(report) {
  const box = $("bench-report");
  box.replaceChildren();
  showPlatformReceipt(report.sim7_receipt);
  if (report.kind === "not-run") {
    box.append(el("p", "bench-context", "Noch keine lokale Messung gespeichert."));
    return;
  }
  if (report.kind !== "local-backend" || !Array.isArray(report.variants)) {
    throw new Error("Unbekanntes Format des lokalen Messberichts.");
  }
  const overview = el("div", "bench-overview");
  overview.append(el("strong", "", report.total_passed + " von " + report.total_attempts + " bestanden"));
  const time = benchmarkTime(report.recorded_at);
  if (time) overview.append(time);
  box.append(overview);
  const number = new Intl.NumberFormat("de-DE", {maximumFractionDigits:2});
  const table = el("table", "bench-table");
  table.append(el("caption", "sr-only", "Lokale Laufzeit je Iteration und vorgegebene Gerätezeit je Variante"));
  const head = table.createTHead().insertRow();
  for (const title of ["Mischzeit", "Mix + Spin", "Bestanden", "Median", "P95"]) {
    const cell = el("th", "", title);
    cell.scope = "col";
    head.append(cell);
  }
  const body = table.createTBody(), errors = [];
  for (const v of report.variants) {
    const row = body.insertRow(), name = el("th", "", number.format(v.mix_s) + " s");
    name.scope = "row";
    row.append(name, el("td", "", number.format(v.programmed_s) + " s"), el("td", "", v.passed + "/" + v.attempts));
    for (const ms of [v.p50_ms, v.p95_ms]) {
      row.append(el("td", "", Number.isFinite(ms) ? number.format(ms) + " ms" : "–"));
    }
    for (const sample of v.samples || []) {
      if (sample.passed === false) errors.push(v.name + " · Wiederholung " + sample.replicate + " · " + (sample.error || "Endzustand nicht bestätigt."));
    }
  }
  const scroll = el("div", "bench-table-wrap");
  scroll.tabIndex = 0;
  scroll.setAttribute("role", "region");
  scroll.setAttribute("aria-label", "Messwerte nach Mischzeit");
  scroll.append(table);
  box.append(scroll, el("p", "bench-footnote", "Median und P95 messen die lokale Verarbeitung aller 18 Schritte. Mix + Spin summiert die im Protokoll vorgegebenen Gerätezeiten."));
  reportList(box, "Fehlgeschlagene Wiederholungen (" + errors.length + ")", errors);
}

function showReadiness(data) {
  const box = $("bench-probe-out");
  box.replaceChildren();
  const labels = {
    unconfigured:"Event-Zugang fehlt", unavailable:"Abfrage nicht verfügbar",
    incomplete:"Registrierung unvollständig", registered:"Registrierung vollständig"
  };
  box.append(el("strong", "", labels[data.state] || "Status unbestimmt"));
  if (data.detail) box.append(el("p", "", data.detail));
  if (Number.isInteger(data.device_count) && Number.isInteger(data.point_count)) {
    box.append(el("p", "", data.device_count + "/" + data.required_device_count + " Geräte · " + data.point_count + "/" + data.required_point_count + " Teach-Points"));
  }
  if (Array.isArray(data.devices) && data.devices.length) reportList(box, "Registrierte Geräte anzeigen", data.devices);
  const time = benchmarkTime(data.checked_at);
  if (time) box.append(time);
  const issues = [
    ["Fehlende Geräte", data.missing_devices], ["Mehrdeutige Geräte", data.ambiguous_devices],
    ["Geräte ohne Verbindung", data.unconnected_devices], ["Fehlende Teach-Points", data.missing_points],
    ["Ungültige Teach-Points", data.invalid_points],
  ];
  for (const [label, items] of issues) {
    if (Array.isArray(items) && items.length) reportList(box, label + " (" + items.length + ")", items);
  }
}

async function loadBenchmarks(run = false) {
  const button = $("bench-run"), notice = $("bench-notice");
  if (button.disabled) return;
  button.disabled = true;
  notice.dataset.state = "loading";
  notice.textContent = run ? "Lokale Messreihe läuft …" : "Messbericht wird geladen.";
  try {
    const report = await request("/api/benchmarks", run ? {} : undefined);
    showBenchmarkReport(report);
    notice.textContent = "";
  } catch (error) {
    notice.dataset.state = "error";
    notice.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}
$("bench-run").onclick = () => loadBenchmarks(true);
$("bench-probe").onclick = async () => {
  const button = $("bench-probe"), box = $("bench-probe-out");
  if (button.disabled) return;
  button.disabled = true;
  box.textContent = "Registrierung wird abgefragt …";
  try {
    showReadiness(await request("/api/sim7/check", {}));
  } catch (error) {
    box.textContent = error.message;
  } finally {
    button.disabled = false;
  }
};
loadBenchmarks();
