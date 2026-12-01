"use strict";
const $ = id => document.getElementById(id);
const initialPlates = {P1:"IN_1", CW:"IN_2"};
const stations = [
  {name:"Plattenstand", slots:["IN_1","IN_2","OUT_1","OUT_2"], anchor:[-5,0.65,0.45]},
  {name:"BioShake", slots:["BIOSHAKE"], anchor:[-1.1,1.05,0.15]},
  {name:"Infinite 200 Pro", slots:["READER"], anchor:[1.5,2.1,-1.05]},
  {name:"VSpin / Access2", slots:["VSPIN_LOADER","VSPIN_BUCKET_1","VSPIN_BUCKET_2"], anchor:[5.5,2.3,-1.1]},
  {name:"PF400", slots:[], anchor:[0,2.5,2.8]},
  {name:"Liconic STX110", slots:["STX_TRANSFER"], anchor:[-9.5,3.8,-1.1]},
  {name:"Hettich SBS 300", slots:["HETTICH"], anchor:[9.5,2.5,-1.0]}
];
// X on screen follows the longitudinal Y positions in DEVICES.md, in units of 100 mm.
// The housings, elevations and motion paths are illustrative geometry.
const nests = {
  IN_1:[-7,.42,.48], IN_2:[-5.65,.42,.48], OUT_1:[-4.3,.42,.48], OUT_2:[-2.95,.42,.48],
  BIOSHAKE:[-1.1,.90,.30], READER:[1.5,.75,.66], VSPIN_LOADER:[5.5,.69,.65],
  VSPIN_BUCKET_1:[4.87,1.54,-1.06], VSPIN_BUCKET_2:[6.13,1.54,-1.06]
};
const mix = (a,b,t) => a+(b-a)*t;
const between = (a,b,t) => a.map((v,i)=>mix(v,b[i],t));
const clamp = (v,lo,hi) => Math.max(lo,Math.min(hi,v));
const smooth = t => t*t*(3-2*t);
const TAU = Math.PI*2;
const palette = {
  shell:"#e5eced", panel:"#c6d2d6", metal:"#a3b8c2", dark:"#334957", black:"#233540",
  silver:"#ccdbe1", teal:"#11bc99", orange:"#efaf48", joint:"#668294", foot:"#586f7d"
};

// Build solid meshes with directional face lighting; shared meshes stay in GPU memory.
class Mesh {
  constructor(){this.data=[];this.faces=[];}
  face(points,color) {
    const [a,b,c]=points, u=b.map((n,i)=>n-a[i]), v=c.map((n,i)=>n-a[i]);
    const n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
    const light=clamp(.79+(-.34*n[0]+.73*n[1]+.45*n[2])*.27/(Math.hypot(...n)||1),.59,1.06);
    const raw=parseInt(color.slice(1),16);
    const rgb=[raw>>16,(raw>>8)&255,raw&255].map(k=>Math.min(255,k*light)/255);
    this.faces.push({points,fill:"rgb("+rgb.map(k=>Math.round(k*255)).join(",")+")"});
    for(let i=1;i<points.length-1;i++)for(const p of [a,points[i],points[i+1]])this.data.push(...p,...rgb);
  }
  prism(ring,y,height,color) {
    const low=ring.map(([x,z])=>[x,y,z]), high=ring.map(([x,z])=>[x,y+height,z]);
    this.face(high.slice().reverse(),color);
    this.face(low,color);
    for(let i=0;i<ring.length;i++){const j=(i+1)%ring.length;this.face([low[i],high[i],high[j],low[j]],color);}
  }
  box(x,y,z,w,h,d,color,bevel=0,angle=0) {
    const a=w/2,b=d/2,k=Math.min(bevel,a*.8,b*.8);
    const ring=k?[[-a+k,-b],[a-k,-b],[a,-b+k],[a,b-k],[a-k,b],[-a+k,b],[-a,b-k],[-a,-b+k]]:[[-a,-b],[a,-b],[a,b],[-a,b]];
    const cs=Math.cos(angle),sn=Math.sin(angle);
    this.prism(ring.map(([u,v])=>[x+u*cs-v*sn,z+u*sn+v*cs]),y,h,color);
  }
  cylinder(x,y,z,r,h,color,sides=20) {
    this.prism(Array.from({length:sides},(_,i)=>[x+r*Math.cos(i*TAU/sides),z+r*Math.sin(i*TAU/sides)]),y,h,color);
  }
  link(a,b,y,w,h,color) {
    const dx=b[0]-a[0], dz=b[1]-a[1];
    this.box((a[0]+b[0])/2,y,(a[1]+b[1])/2,Math.hypot(dx,dz)+w*.55,h,w,color,w*.32,Math.atan2(dz,dx));
  }
}
function buildLab(){
  const m=new Mesh(),p=palette;
  // Floor tiles, bench casts and extruded aluminium frame.
  m.box(0,-2.62,0,32,.03,16,"#dbe5e8",.32);
  for(let x=-16;x<=16;x+=2)m.box(x,-2.586,0,.013,.004,15,"#becfd6");
  for(let z=-6;z<=6;z+=2)m.box(0,-2.586,z,32,.004,.013,"#becfd6");
  m.box(.12,-2.576,.16,23.3,.01,6.45,"#c0cfd4",.7);
  for(const x of [-11,0,11]) for(const z of [-2.32,2.95]){
    m.cylinder(x,-2.56,z,.25,.13,p.foot); m.box(x,-2.43,z,.28,2.1,.30,p.silver,.045);
    m.box(x,-2.36,z+.153,.05,1.96,.012,p.joint);
  }
  for(const z of [-2.32,2.95]){m.box(0,-1.95,z,22,.22,.21,p.metal);m.box(0,-.52,z,22.4,.28,.25,p.silver);}
  for(const x of [-11,0,11])m.box(x,-1.95,.32,.2,.22,5.5,p.metal);
  m.box(0,-.32,.30,23.4,.29,6.35,p.silver,.10);m.box(0,-.035,.30,23.45,.05,6.39,"#536b78",.10);
  // Linear slide, end stops and two guide rods.
  m.box(0,.025,2.65,12.25,.17,.89,p.black,.10);
  for(const z of [2.35,2.95])m.box(0,.195,z,11.98,.09,.13,p.silver,.045);
  for(const x of [-5.98,5.98])m.box(x,.19,2.65,.20,.25,.86,p.joint,.04);
  for(const loc of stations[0].slots){
    const [x,,z]=nests[loc];
    m.box(x,.02,z,1.28,.13,1.08,p.black,.12);m.box(x,.15,z,1.21,.23,1.00,p.silver,.06);
    m.box(x,.38,z,1.14,.04,.90,p.dark,.03);
    for(const dx of [-.54,.54])for(const dz of [-.41,.41])m.cylinder(x+dx,.40,z+dz,.052,.11,p.metal,8);
  }
  // Orbital shaker: machined base, dark drive housing and clamping jaws.
  m.box(-1.1,.025,.17,1.74,.17,1.72,p.black,.12);m.box(-1.1,.19,.17,1.65,.48,1.64,p.shell,.13);
  m.box(-1.1,.67,.23,1.49,.18,1.37,p.joint,.10);m.box(-1.1,.85,.30,1.21,.05,.97,p.black,.04);
  for(const dx of [-.67,.67])m.box(-1.1+dx,.84,.30,.15,.22,.81,p.silver,.04);
  m.box(-1.1,.38,1.0,.45,.12,.028,p.dark);m.box(-.98,.41,1.02,.08,.04,.02,p.teal);
  // Enclosed reader, front aperture and recessed user interface.
  m.box(1.5,.025,-1.0,2.83,.18,2.50,p.black,.12);
  m.box(1.5,.20,-1.0,2.78,1.63,2.45,p.shell,.19);
  m.box(1.5,1.82,-1.0,2.70,.15,2.39,p.panel,.18);
  m.box(1.5,.56,.236,2.35,.61,.09,p.dark,.04);
  m.box(1.5,.70,.286,1.41,.27,.055,p.black);
  m.box(2.42,1.35,.234,.48,.20,.055,p.joint,.035);m.box(2.42,1.41,.27,.30,.058,.018,p.teal);
  for(let i=0;i<8;i++)m.box(2.895,.58+i*.105,-1.37,.018,.036,.84,p.joint);
  // VSpin cutaway: cabinet side walls enclose a visible rotor and loader.
  m.box(5.5,.025,-1.05,3.54,.18,2.79,p.black,.16);
  m.box(5.5,.20,-1.05,3.47,1.04,2.72,p.shell,.18);
  m.box(5.5,1.24,-1.05,3.32,.095,2.58,p.joint,.15);
  for(const dx of [-1.57,1.57])m.box(5.5+dx,1.33,-1.05,.19,.73,2.48,p.panel,.08);
  m.box(5.5,1.33,-2.23,3.22,.75,.16,p.shell,.06);
  m.box(5.5,.035,.71,1.75,.39,1.13,p.panel,.09);m.box(5.5,.43,.65,1.55,.18,.99,p.dark,.06);
  m.box(5.5,.61,.65,1.30,.08,.92,p.metal,.04);
  for(let i=0;i<6;i++)m.box(6.52,.40+i*.102,.320,.47,.03,.021,p.joint);
  m.cylinder(5.5,1.33,-1.06,1.19,.13,p.dark,48);
  // Other documented workcell stations, idle during the Level 4 protocol.
  m.box(-9.5,.025,-.91,2.74,.23,2.79,p.dark,.10);
  m.box(-9.5,.255,-1.04,2.70,3.30,2.49,p.shell,.13);
  m.box(-9.5,3.55,-1.04,2.73,.14,2.50,p.panel,.09);
  m.box(-9.5,.68,.215,2.13,2.41,.10,p.joint,.09);
  m.box(-9.5,.92,.28,1.58,1.88,.04,p.dark,.07);
  for(let i=0;i<7;i++)m.box(-9.5,1.12+i*.22,.31,1.40,.035,.02,p.joint);
  m.box(-8.56,1.22,.30,.10,.72,.10,p.silver,.02);
  m.box(-9.5,.36,.57,1.41,.22,.93,p.metal,.06);
  m.box(9.5,.025,-.97,2.98,.20,2.69,p.dark,.12);
  m.box(9.5,.22,-.97,2.90,1.63,2.62,p.shell,.20);
  m.box(9.5,1.85,-.97,2.88,.18,2.58,p.joint,.18);
  m.cylinder(9.5,2.03,-1.04,.99,.14,p.panel,36);
  m.box(9.5,.75,.36,1.41,.66,.08,p.black,.04);
  m.box(9.5,.63,.54,1.42,.12,.58,p.metal,.035);
  m.box(10.49,1.36,.36,.39,.17,.04,p.joint);
  return m;
}
function drawPlate(m,name,xyz,angle=0){
  const [x,y,z]=xyz,col=name==="P1"?palette.teal:palette.orange;
  m.box(x,y,z,1.09,.12,.74,col,.047,angle);
  const c=Math.cos(angle),s=Math.sin(angle);
  // Individual wells are stamped into the top surface of P1.
  if(name==="P1")for(let i=0;i<12;i++)for(let j=0;j<8;j++){
    const u=(i-5.5)*.084,v=(j-3.5)*.084;
    const cx=x+u*c-v*s, cz=z+u*s+v*c;
    m.face([[cx-.025,y+.122,cz],[cx,y+.122,cz+.025],[cx+.025,y+.122,cz],[cx,y+.122,cz-.025]],"#13625b");
  }
  else m.box(x,y+.12,z,.54,.016,.14,"#fff1c7",.03,angle);
}
function drawArm(m,tip,rail){
  const p=palette,[x,y,z]=tip, base=[rail,2.65],end=[x,z+.55];
  const dx=end[0]-base[0],dz=end[1]-base[1],length=Math.max(.001,Math.hypot(dx,dz));
  const bow=Math.sqrt(Math.max(0,1.65**2-length**2/4));
  const elbow=[(base[0]+end[0])/2-dz/length*bow,(base[1]+end[1])/2+dx/length*bow];
  m.box(rail,.28,2.65,1.0,.23,.90,p.joint,.09);m.box(rail,.5,2.65,.78,.26,.77,p.dark,.08);
  m.box(rail,.76,2.65,.50,2.08,.54,p.silver,.08);m.box(rail,.84,2.94,.13,1.92,.025,p.joint);
  m.box(rail,2.80,2.65,.53,.12,.57,p.black,.06);
  const h=y+.57;
  m.cylinder(rail,h+.06,2.65,.36,.25,p.dark);m.link(base,elbow,h+.11,.47,.19,p.shell);
  m.cylinder(elbow[0],h+.05,elbow[1],.30,.25,p.joint);m.cylinder(elbow[0],h+.28,elbow[1],.21,.08,p.shell);
  m.link(elbow,end,h-.05,.36,.16,p.panel);m.cylinder(end[0],h-.11,end[1],.20,.20,p.dark);
  m.box(x,y+.10,z+.51,.22,.49,.21,p.silver,.035);m.box(x,y+.10,z+.49,1.22,.12,.19,p.black,.04);
  for(const side of [-.58,.58])m.box(x+side,y+.042,z+.13,.075,.11,.73,p.metal,.025);
  return [rail,2.97,2.65];
}
const park = [0,1.35,1.38];
function tipAt(frame,t,previous,ready){
  if(frame?.device!=="PF400")return previous;
  const a=ready(frame.source),b=ready(frame.target);
  const liftAt=p=>[p[0],1.90,1.25];
  const path=[[0,previous],[.12,liftAt(a)],[.25,a],[.4,liftAt(a)],[.73,liftAt(b)],[.88,b],[1,liftAt(b)]];
  for(let i=1;i<path.length;i++){
    const [until,end]=path[i],[start,from]=path[i-1];
    if(t<=until)return between(from,end,smooth((t-start)/(until-start)));
  }
  return path.at(-1)[1];
}
function buildMotion(frames,index,t){
  const m=new Mesh(),f=frames[index-1],prev=frames[index-2], before=prev?.plates||initialPlates;
  const openness=mix(Number(prev?.reader_open||false),Number(f?.reader_open||false),smooth(t));
  const nest=slot=>slot==="READER"?[1.5,.75,mix(-.51,.66,openness)]:nests[slot];
  const previousMove=frames.slice(0,Math.max(index-1,0)).filter(s=>s.device==="PF400").at(-1);
  const previous=previousMove?[nests[previousMove.target][0],1.9,1.25]:park;
  const tip=tipAt(f,t,previous,nest);
  m.box(1.5,.63,mix(-.51,.66,openness),1.33,.12,1.02,palette.metal,.05);
  const rotorAngle=f?.kind==="spin"?smooth(t)*TAU*2:0;
  m.box(5.5,1.46,-1.06,2.46,.08,.96,palette.metal,.10,rotorAngle);m.cylinder(5.5,1.54,-1.06,.17,.16,palette.joint);
  const armAnchor=drawArm(m,tip,movingRail(f,t,previousMove));
  for(const name of ["P1","CW"]){
    let xyz=nest(before[name]),angle=0;
    if(f?.kind==="move" && f.plate===name){
      if(f.device==="PF400")xyz=t<.25?nest(f.source):t>.88?nest(f.target):tip;
      else xyz=between(nest(f.source),nest(f.target),smooth(t));
    }
    if(f?.kind==="spin"){angle=rotorAngle;const offset=xyz[0]-5.5;xyz=[5.5+offset*Math.cos(angle),xyz[1],-1.06+offset*Math.sin(angle)];}
    if(f?.kind==="mix" && name==="P1")xyz=[xyz[0]+.06*Math.sin(t*TAU*6),xyz[1],xyz[2]+.03*Math.sin(t*TAU*12)];
    drawPlate(m,name,xyz,angle);
  }
  return {mesh:m,armAnchor};
}

function programFor(gl){
  const shaders=[
    [gl.VERTEX_SHADER,`attribute vec3 position, color;
      uniform vec3 horizontal, vertical, depth;
      uniform vec2 scale;
      varying vec3 tint;
      void main(){
        gl_Position=vec4(dot(position,horizontal)*scale.x,(dot(position,vertical)-0.25)*scale.y,-dot(position,depth)/42.0,1.0);
        tint=color;
      }`],
    [gl.FRAGMENT_SHADER,`precision mediump float; varying vec3 tint;
      void main(){gl_FragColor=vec4(tint,1.0);}`]
  ];
  const program=gl.createProgram();
  for(const [kind,source] of shaders){
    const shader=gl.createShader(kind);gl.shaderSource(shader,source);gl.compileShader(shader);
    if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program,shader);
  }
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);return program;
}
const canvas=$("lab"), lab=buildLab();
let gl=canvas.getContext("webgl",{alpha:true,antialias:true}),ctx,program,attrib={},uniform={},fixedBuffer,movingBuffer;
function initGraphics(){
  if(!gl){ctx=canvas.getContext("2d");return;}
  program=programFor(gl);
  for(const name of ["position","color"]){attrib[name]=gl.getAttribLocation(program,name);gl.enableVertexAttribArray(attrib[name]);}
  for(const name of ["horizontal","vertical","depth","scale"])uniform[name]=gl.getUniformLocation(program,name);
  fixedBuffer=gl.createBuffer();movingBuffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,fixedBuffer);
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(lab.data),gl.STATIC_DRAW);gl.enable(gl.DEPTH_TEST);
}
initGraphics();
let frames=[],pos=0,phase=1,playing=false,planId="",barcode="",version=0,selected=4;
let reviewCount=0, startBlocked="", pendingStart=false, activeRun="", lastStarted="", lastError="";
const offline=document.getElementById("offline-plan");
const fragment=new URLSearchParams(location.hash.slice(1));
const seriesPreview=!offline&&fragment.has("series");
let yaw=-.32,pitch=.56,zoom=1,raf=0,lastTime=0,motion=null,motionKey="",armAnchor=stations[4].anchor;
const bubble=document.createElement("span");bubble.className="model-label";bubble.setAttribute("aria-hidden","true");canvas.after(bubble);
function camera(){
  const c=Math.cos(yaw),s=Math.sin(yaw),v=Math.sin(pitch),u=Math.cos(pitch);
  const width=canvas.clientWidth,height=canvas.clientHeight;
  const unit=Math.min(width/25.5,height/8.65)*zoom;
  const horizontal=[-c,0,-s],vertical=[s*v,u,-c*v],depth=[-s*u,v,c*u];
  const dot=(p,q)=>p[0]*q[0]+p[1]*q[1]+p[2]*q[2];
  return {width,height,unit,horizontal,vertical,depth,project(p){return [width/2+unit*dot(p,horizontal),height/2-unit*(dot(p,vertical)-.25),dot(p,depth)];}};
}
function draw(){
  const cam=camera();if(!cam.width||!cam.height)return;
  const density=Math.min(window.devicePixelRatio||1,2),w=Math.round(cam.width*density),h=Math.round(cam.height*density);
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
  const key=[version,pos,phase].join("/");
  const changed=key!==motionKey;
  if(changed){motion=buildMotion(frames,pos,phase);armAnchor=motion.armAnchor;motionKey=key;}
  if(gl){
    gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    for(const name of ["horizontal","vertical","depth"])gl.uniform3fv(uniform[name],cam[name]);
    gl.uniform2f(uniform.scale,2*cam.unit/cam.width,2*cam.unit/cam.height);
    for(const [mesh,buffer] of [[lab,fixedBuffer],[motion.mesh,movingBuffer]]){
      gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
      if(buffer===movingBuffer && changed)gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(mesh.data),gl.DYNAMIC_DRAW);
      gl.vertexAttribPointer(attrib.position,3,gl.FLOAT,false,24,0);gl.vertexAttribPointer(attrib.color,3,gl.FLOAT,false,24,12);
      gl.drawArrays(gl.TRIANGLES,0,mesh.data.length/6);
    }
  }else if(ctx){
    ctx.setTransform(density,0,0,density,0,0);ctx.clearRect(0,0,cam.width,cam.height);
    const faces=[...lab.faces,...motion.mesh.faces].map(face=>{
      const points=face.points.map(p=>cam.project(p));
      return {points,fill:face.fill,depth:points.reduce((a,p)=>a+p[2],0)/points.length};
    }).sort((a,b)=>a.depth-b.depth);
    for(const f of faces){
      ctx.beginPath();f.points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.closePath();ctx.fillStyle=f.fill;ctx.fill();
    }
  }
  const [x,y]=cam.project(selected===4?armAnchor:stations[selected].anchor);
  bubble.textContent=stations[selected].name;bubble.style.left=clamp(x,65,cam.width-65)+"px";bubble.style.top=clamp(y-5,35,cam.height-18)+"px";
}
canvas.addEventListener("webglcontextlost",event=>{event.preventDefault();pause();});
canvas.addEventListener("webglcontextrestored",()=>{initGraphics();motionKey="";requestDraw();});
function requestDraw(){if(!raf)raf=requestAnimationFrame(tick);}
function tick(time){
  raf=0;
  if(playing){
    const duration=frames[pos-1]?.kind==="move"?1800:1250;
    if(lastTime)phase=Math.min(1,phase+Math.min(120,time-lastTime)*Number($("speed").value)/duration);
    lastTime=time;
    if(phase===1){
      recordReviewedStep();
      if(pos===frames.length)pause();
      else{pos++;phase=0;}
      describe();
    }
  }
  draw();if(playing)requestDraw();
}
function pause(){playing=false;lastTime=0;$("play").textContent="Abspielen";}
function choose(i){
  selected=i;[...$("stations").children].forEach((b,j)=>b.setAttribute("aria-pressed",String(i===j)));describe();
}
stations.forEach((s,i)=>{const b=document.createElement("button");b.textContent=s.name;b.onclick=()=>choose(i);$("stations").append(b);});
function describe(){
  const f=frames[pos-1],settled=phase>=1?f:frames[pos-2],plates=settled?.plates||initialPlates;
  $("count").textContent=pos?"Schritt "+pos+" / "+frames.length:"Ausgangslage";
  $("action").textContent=f?.description||"Platten am Eingang";
  $("state").textContent=(phase<1&&f?.kind==="move")?f.device+" transportiert "+f.plate+" von "+f.source+" nach "+f.target:"P1 · "+plates.P1+"     /     CW · "+plates.CW;
  const s=stations[selected];
  $("inspector").textContent=selected===4?"PF400 · Plattentransport auf der Linearachse":s.name+" · "+s.slots.map(slot=>slot+" · "+(Object.keys(plates).find(k=>plates[k]===slot)||"frei")).join("   /   ")+(selected===2?(settled?.reader_open?" · Träger offen":" · Träger geschlossen"):"");
  if(layout){
    const axes=s.slots.map(slot=>[slot,layout.points["NEST_"+nestNames[slot]]]).filter(([,j])=>Number.isFinite(j?.rail));
    if(axes.length)$("inspector").textContent+=" · Schiene (mm): "+axes.map(([slot,j])=>slot+" "+j.rail).join(", ");
  }
  $("report").textContent=(barcode?barcode+" · ":"")+(settled?.measured?"Messschritt simuliert":settled?.spun?"Zentrifugation abgeschlossen":settled?.mixed?"Mischung abgeschlossen":"Probe und Gegengewicht bereit");
  $("history").replaceChildren();
  frames.slice(0,Math.max(0,phase<1?pos-1:pos)).filter(x=>x.kind==="move").forEach(x=>{const li=document.createElement("li");li.textContent=x.description;$("history").append(li);});
  $("scrub").value=pos;
  $("next").disabled=!frames.length||(pos===frames.length&&phase===1);
  $("planProgress").textContent=frames.length?reviewCount+" / "+frames.length+" geprüft":"";
  for(const [index,row] of Array.from($("stepList").children).entries()){
    const b=row.firstElementChild;
    if(index+1===pos)b.setAttribute("aria-current","step");
    else b.removeAttribute("aria-current");
  }
  updateStart();
  requestDraw();
}
function cameraChanged(){
  $("iso").setAttribute("aria-pressed",String(Math.abs(yaw+.32)<.001&&Math.abs(pitch-.56)<.001));
  $("top").setAttribute("aria-pressed",String(pitch>1.55));requestDraw();
}
function preset(top){yaw=top?0:-.32;pitch=top?Math.PI/2:.56;zoom=1;cameraChanged();}
$("iso").onclick=()=>preset(false);$("top").onclick=()=>preset(true);$("resetCam").onclick=()=>preset(false);
function magnify(factor){zoom=clamp(zoom*factor,.65,2.4);cameraChanged();}
$("plus").onclick=()=>magnify(1.17);$("minus").onclick=()=>magnify(1/1.17);
let drag=null;
canvas.onpointerdown=e=>{if(e.button!==0||drag)return;drag={id:e.pointerId,x:e.clientX,y:e.clientY,a:yaw,b:pitch};canvas.setPointerCapture(e.pointerId);};
canvas.onpointermove=e=>{if(!drag||drag.id!==e.pointerId)return;yaw=drag.a-(e.clientX-drag.x)*.009;pitch=clamp(drag.b+(e.clientY-drag.y)*.009,.12,Math.PI/2);cameraChanged();};
canvas.onpointerup=e=>{
  if(!drag||e.pointerId!==drag.id)return;
  if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<6){
    const r=canvas.getBoundingClientRect(),cam=camera(),candidates=stations.map((s,i)=>{
      const [x,y]=cam.project(i===4?armAnchor:s.anchor);return [i,Math.hypot(x-(e.clientX-r.left),y+cam.unit*.5-(e.clientY-r.top))];
    }).sort((a,b)=>a[1]-b[1]);if(candidates[0][1]<cam.unit*1.65)choose(candidates[0][0]);
  }
  drag=null;
};
canvas.onlostpointercapture=canvas.onpointercancel=()=>{drag=null;};
canvas.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.0015));};
canvas.onkeydown=e=>{
  switch(e.key){case "ArrowLeft":yaw-=.12;break;case "ArrowRight":yaw+=.12;break;case "ArrowUp":pitch=clamp(pitch+.1,.12,Math.PI/2);break;case "ArrowDown":pitch=clamp(pitch-.1,.12,Math.PI/2);break;case "+":case "=":magnify(1.17);break;case "-":magnify(1/1.17);break;case "Home":preset(false);break;default:return;}
  e.preventDefault();cameraChanged();
};
new ResizeObserver(requestDraw).observe(canvas);
function recordReviewedStep(){
  if(pos===reviewCount+1)reviewCount=pos;
}

function updateStart(){
  const complete=frames.length>0&&reviewCount===frames.length;
  const submitted=Boolean(planId&&lastStarted===planId);
  $("liveStart").disabled=Boolean(offline||!planId||!complete||startBlocked||activeRun||pendingStart||submitted);
  let reason="Bereite den Plan vor und prüfe den Ablauf in der Simulation.";
  if(seriesPreview)reason="Diese Iteration kannst du in der Versuchsreihe starten.";
  else if(offline)reason="Für die Ausführung auf sim-7 die lokale Server-App öffnen.";
  else if(pendingStart)reason="Startauftrag wird übergeben …";
  else if(lastError)reason=lastError;
  else if(activeRun)reason="Für sim-7 liegt ein Lauf vor. Der Laufstatus zeigt den nächsten Bedienerschritt.";
  else if(submitted)reason="Der Startauftrag für diesen Plan wurde übergeben.";
  else if(startBlocked)reason=startBlocked;
  else if(complete)reason="Alle Schritte sind geprüft. Start übergibt diesen Plan an sim-7.";
  else if(frames.length)reason="Prüfe alle Schritte der Reihe nach mit Abspielen oder Weiter.";
  $("liveInfo").textContent=reason;
}

function setRunLink(id){
  const valid=/^[a-f0-9]{32}$/.test(id||"");
  $("openRun").hidden=Boolean(offline||!valid);
  if(valid)$("openRun").href="/wash#run/"+id;
}

async function restoreRun(){
  if(offline)return;
  try{
    const reply=await fetch("/config");
    if(!reply.ok||pendingStart)return;
    const config=await reply.json();
    if(pendingStart)return;
    activeRun=config.active||"";
    let remembered="";
    try{remembered=localStorage.getItem("workcell-run")||"";}catch{}
    setRunLink(activeRun||lastStarted||remembered);
    updateStart();
  }catch{
    // A prepared plan stays visible when the local backend is temporarily unreachable.
  }
}

function resetPlan(){
  version++;
  pause();
  pos=0;phase=1;frames=[];planId="";barcode="";reviewCount=0;startBlocked="";lastError="";
  $("play").disabled=$("scrub").disabled=true;
  $("feedback").textContent="";
  $("params").replaceChildren();
  $("params").hidden=true;
  $("stepList").replaceChildren();
  $("emptyPlan").hidden=false;
  describe();
}

function seekStep(step){
  pause();pos=step;phase=1;describe();
}

function displayPlan(parameters){
  const list=$("stepList");
  for(const [index,frame] of frames.entries()){
    const row=document.createElement("li"),button=document.createElement("button");
    button.type="button";
    for(const [className,text] of [
      ["step-number",String(index+1).padStart(2,"0")],
      ["step-device",frame.device],
      ["step-description",frame.description]
    ]){
      const label=document.createElement("span");
      label.className=className;label.textContent=text;button.append(label);
    }
    button.onclick=()=>seekStep(index+1);
    row.append(button);list.append(row);
  }
  const metrics=$("params");
  if(parameters){
    for(const [title,value] of [
      ["BioShake",parameters.mix_s+" s · "+parameters.mix_rpm+" rpm"],
      ["VSpin",parameters.spin_s+" s · "+parameters.spin_rpm+" rpm"],
      ["Messung","96 Wells · 492 nm"]
    ]){
      const cell=document.createElement("div"),name=document.createElement("dt"),reading=document.createElement("dd");
      name.textContent=title;reading.textContent=value;
      cell.append(name,reading);metrics.append(cell);
    }
    metrics.hidden=false;
  }
  $("emptyPlan").hidden=true;
}

function showPreview(steps,parameters,sample){
  if(!Array.isArray(steps)||!steps.length)throw Error("Der Plan enthält keine Simulationsschritte.");
  frames=steps;
  barcode=sample;
  $("scrub").max=frames.length;
  $("play").disabled=$("scrub").disabled=false;
  const transfers=frames.filter(frame=>frame.kind==="move").length;
  $("feedback").textContent=frames.length+" Schritte vorbereitet · "+transfers+" Plattenübergaben";
  displayPlan(parameters);
  describe();
}

async function loadSeriesPreview(){
  const id=fragment.get("series"), index=fragment.get("iteration");
  $("source").readOnly=$("barcode").readOnly=true;
  $("source").value=$("barcode").value="";
  $("prepare").hidden=true;
  $("mode").textContent="Serienvorschau";
  $("feedback").textContent="Iteration wird geladen …";
  try{
    if(!/^[a-f0-9]{32}$/.test(id)||!/^(0|[1-9]\d?)$/.test(index))
      throw Error("Der Link zur Iteration ist ungültig.");
    const response=await fetch("/api/series/"+id);
    if(!response.ok)throw Error(response.status===404?"Versuchsreihe nicht gefunden.":"Versuchsreihe konnte nicht geladen werden.");
    const doc=await response.json();
    const row=doc.id===id&&Array.isArray(doc.iterations)&&doc.iterations[Number(index)];
    if(!row||!row.source||!row.barcode||!row.parameters)throw Error("Iteration nicht gefunden.");
    $("source").value=row.source;
    $("barcode").value=row.barcode;
    $("mode").textContent="Serienvorschau · "+row.label;
    showPreview(row.steps,row.parameters,row.barcode);
  }catch(error){
    $("feedback").textContent=error instanceof TypeError?"Lokaler Server nicht erreichbar.":error.message;
  }
}

async function preparePlan(){
  if(pendingStart||seriesPreview)return;
  resetPlan();
  const token=version,sample=$("barcode").value.trim();
  if(!sample){$("feedback").textContent="Bitte einen Probenbarcode eingeben.";$("barcode").focus();return;}
  if(sample.length>128){$("feedback").textContent="Der Probenbarcode darf höchstens 128 Zeichen enthalten.";return;}
  $("prepare").disabled=true;
  $("feedback").textContent="Geräteschritte werden vorbereitet …";
  try{
    let p;
    if(offline)p=compileOfflineCell($("source").value,JSON.parse(offline.textContent));
    else{
      const reply=await fetch("/cell-plan",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({barcode:sample,source:$("source").value})
      });
      p=await reply.json();if(!reply.ok)throw Error(p.error||"Plan konnte nicht vorbereitet werden.");
    }
    if(token!==version)return;
    planId=p.id||"";startBlocked=p.block||"";
    showPreview(p.frames,p.parameters,sample);
  }catch(error){
    if(token===version)$("feedback").textContent=error instanceof TypeError?"Lokaler Server nicht erreichbar. Workcell Studio neu starten.":error.message;
  }finally{
    if(token===version)$("prepare").disabled=false;
  }
}
function editProtocol(){
  if(pendingStart)return;
  $("prepare").disabled=false;
  resetPlan();
}
$("barcode").oninput=$("source").oninput=editProtocol;
$("prepare").onclick=preparePlan;
$("play").onclick=()=>{
  if(playing){pause();return;}
  if(!frames.length)return;
  if(phase===1){pos=pos>=frames.length?1:pos+1;phase=0;}
  playing=true;lastTime=0;$("play").textContent="Pause";describe();
};
$("scrub").oninput=()=>seekStep(Number($("scrub").value));
$("next").onclick=()=>{
  if(!frames.length)return;
  pause();
  if(phase===1)pos=Math.min(frames.length,pos+1);
  phase=1;recordReviewedStep();describe();
};
$("liveStart").onclick=async()=>{
  if($("liveStart").disabled||offline||!planId||pendingStart||reviewCount!==frames.length)return;
  const id=planId;
  pendingStart=true;lastError="";pause();
  $("prepare").disabled=$("source").disabled=$("barcode").disabled=true;
  updateStart();
  try{
    const reply=await fetch("/start",{
      method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({id,reviewed:true})
    });
    const data=await reply.json();
    if(!reply.ok){
      if(reply.status>=500)throw Error("Startstatus unklar.");
      lastError=data.error||"Start wurde abgelehnt.";
      return;
    }
    lastStarted=id;activeRun=id;setRunLink(id);
    try{localStorage.setItem("workcell-run",id);}catch{}
    location.assign("/wash#run/"+id);
  }catch{
    lastStarted=id;setRunLink(id);
    lastError="Startstatus unklar. Prüfe den Laufstatus, bevor du einen weiteren Auftrag sendest.";
  }finally{
    pendingStart=false;$("prepare").disabled=$("source").disabled=$("barcode").disabled=false;updateStart();
  }
};

const nestNames={
  BIOSHAKE:"BIOSHAKE 3000-T ELM - SIM 7", READER:"INFINITE 200 PRO - SIM 7 - CARRIER",
  VSPIN_LOADER:"MICROPLATE CENTRIFUGE - SIM 7 - ACCESS2 STAGE",
  HETTICH:"SBS 300 ROBOTIC - SIM 7 - ROTOR DOOR", STX_TRANSFER:"STX110-HCBT - SIM 7 - TRANSFER STATION"
};
for(const slot of stations[0].slots)nestNames[slot]="PLATE STAND - SIM 7 - "+slot;
let layout=null;
function stationRail(slot){
  const mm=layout?.points?.["NEST_"+nestNames[slot]]?.rail;
  return Number.isFinite(mm)?mm/100:clamp(nests[slot][0],-5,5);
}
function movingRail(f,t,lastMove){
  const prior=lastMove?stationRail(lastMove.target):0;
  if(f?.device!=="PF400")return prior;
  if(t<.12)return mix(prior,stationRail(f.source),smooth(t/.12));
  if(t<.4)return stationRail(f.source);
  return mix(stationRail(f.source),stationRail(f.target),smooth(clamp((t-.4)/.33,0,1)));
}
$("syncLayout").hidden=Boolean(offline||seriesPreview);
$("syncLayout").onclick=async()=>{
  $("syncLayout").disabled=true;
  try{
    const reply=await fetch("/layout",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});
    const data=await reply.json();if(!reply.ok)throw Error(data.error);
    layout=data;motionKey="";requestDraw();
    const matched=Object.values(nestNames).filter(n=>Number.isFinite(data.points["NEST_"+n]?.rail)).length;
    $("layoutSource").textContent=data.devices.join(" · ")+" | "+matched+" von 9 Schienenpositionen aus sim-7. Gehäuse nach Gerätehandbuch.";
    describe();
  }catch(e){$("layoutSource").textContent=e.message+" Darstellung nach Gerätehandbuch.";}
  finally{$("syncLayout").disabled=false;}
};
$("saveImage").onclick=()=>{
  draw();
  const output=document.createElement("canvas");
  output.width=canvas.width;output.height=canvas.height+70;
  const g=output.getContext("2d");g.fillStyle="#eaf0f3";g.fillRect(0,0,output.width,output.height);
  g.drawImage(canvas,0,0);g.fillStyle="#163543";g.font="bold 20px Segoe UI, sans-serif";
  g.fillText("Workcell Studio  /  sim-7",16,canvas.height+25);
  g.font="14px Segoe UI, sans-serif";g.fillText((layout?"Geräteliste aus sim-7":"Aufbau nach Gerätehandbuch")+" · Gehäuse schematisch · "+$("count").textContent,16,canvas.height+51,output.width-32);
  output.toBlob(blob=>{if(!blob)return;const url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="Workcell-sim-7.png";a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);},"image/png");
};

if(offline){
  const sample=JSON.parse(offline.textContent);
  $("mode").textContent="Offline-Vorschau";
  if(sample.source)$("source").value=sample.source;
  document.querySelector("nav").hidden=true;
}
resetPlan();choose(4);
if(offline)preparePlan();
else if(seriesPreview)loadSeriesPreview();
else window.addEventListener("pageshow",restoreRun);
