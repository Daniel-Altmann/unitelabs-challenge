import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

// Batch fixed architectural parts by finish to keep orbiting smooth.
export function laboratory() {
  const batches = new Map();
  const cube = new THREE.BoxGeometry();
  const tube = new THREE.CylinderGeometry(1, 1, 1, 20);
  const funnel = new THREE.ConeGeometry(1, 1, 32, 1, true);
  const up = new THREE.Vector3(0, 1, 0);
  function part(geometry, finish, position, size, rotation = new THREE.Quaternion()) {
    const key = geometry.uuid + finish;
    if (!batches.has(key)) batches.set(key, { geometry, finish, transforms: [] });
    batches.get(key).transforms.push(new THREE.Matrix4().compose(
      new THREE.Vector3(...position), rotation, new THREE.Vector3(...size)));
  }
  const panel = (size, pos, color) => part(cube, color, pos, size);
  function pipe(start, end, radius, color) {
    const a = new THREE.Vector3(...start), b = new THREE.Vector3(...end);
    const axis = b.clone().sub(a);
    part(tube, color, a.lerp(b, 0.5).toArray(), [radius, axis.length(), radius],
      new THREE.Quaternion().setFromUnitVectors(up, axis.normalize()));
  }
  const white = '#e1e9e9', shadow = '#293c43', cyan = '#19a7cd';
  panel([9.6, .13, 5], [0, -1.32, -.7], '#bcc9cd');
  panel([9.6, 3.65, .12], [0, .48, -3.2], '#adc0c4');
  panel([9.6, .12, .05], [0, -1.18, -3.11], shadow);
  for (const x of [-3.6,-2.4,-1.2,0,1.2,2.4,3.6]) {
    panel([.014, 3.6, .02], [x,.48,-3.12], '#869da3');
  }
  for (let i=0; i<10; i++) {
    const x = (i-4.5)*.711;
    panel([.70,1.05,2.14],[x,-.66,-.49],white);
    panel([.68,.22,.025],[x,-.29,.594],'#cddbdd');
    panel([.43,.017,.024],[x,-.225,.613],cyan);
    panel([.70,.06,2.04],[x,-1.21,-.5],shadow);
  }
  pipe([-4.4,2,-2.68],[4.4,2,-2.68],.085,white);
  for (const x of [-3.55,-.75,2.7]) {
    pipe([x,2.23,-2.68],[x,1.48,-2.68],.055,white);
    pipe([x,1.48,-2.68],[x+.26,1.73,-2.12],.052,white);
    pipe([x+.26,1.73,-2.12],[x+.42,1.27,-1.98],.049,white);
    part(funnel,white,[x+.42,1.17,-1.98],[.21,.23,.21]);
    for (const [px,py,pz] of [[x,1.48,-2.68],[x+.26,1.73,-2.12]]) {
      pipe([px-.068,py,pz],[px+.068,py,pz],.073,cyan);
    }
  }
  for (const x of [-2.4,.15,2.65]) {
    panel([1.62,.24,.42],[x,.90,-2.88],white);
    panel([1.52,.04,.45],[x,.76,-2.85],shadow);
    for(const side of [-.77,.77]) panel([.055,.79,.42],[x+side,.34,-2.88],white);
    panel([1.66,.08,.56],[x,-.08,-2.83],shadow);
    panel([1.48,.022,.03],[x,.79,-2.65],cyan);
  }
  // Service chase, sanitary fittings, cabinet hardware and anti-slip floor joints.
  const steel = '#9babb0', rubber = '#39474b';
  for(let i=0;i<10;i++) {
    const x=(i-4.5)*.711;
    pipe([x-.135,-.43,.636],[x+.135,-.43,.636],.012,steel);
    for(const dx of [-.135,.135]) pipe([x+dx,-.43,.59],[x+dx,-.43,.636],.011,steel);
    panel([.51,.006,.008],[x,-.405,.59],rubber);
    for(let j=0;j<4;j++) panel([.34,.009,.009],[x,-.98+j*.026,.589],rubber);
  }
  for(let i=-4;i<=4;i++) panel([.009,.003,4.98],[i,-1.253,-.7],'#9daeb2');
  for(let i=-3;i<=1;i++) panel([9.6,.003,.009],[0,-1.252,i],'#9daeb2');
  for(const z of [-2.84,-2.61]) {
    pipe([-4.48,1.30,z],[4.48,1.30,z],.024,steel);
    for(let x=-4;x<=4;x++) pipe([x-.024,1.30,z],[x+.024,1.30,z],.034,rubber);
  }
  for(const x of [-2.4,.15,2.65]) {
    // Luminous work lights and perforated steel backs of the wall stations.
    panel([1.37,.019,.15],[x,.761,-2.86],'#f4fffe');
    for(let i=0;i<18;i++) for(let j=0;j<6;j++)
      panel([.033,.009,.009],[x-.58+i*.068,.12+j*.053,-3.123],rubber);
    panel([.21,.33,.041],[x+.65,.54,-2.645],shadow);
    panel([.165,.17,.012],[x+.65,.588,-2.616],'#61a9b9');
    for(let i=0;i<3;i++) panel([.116,.009,.008],[x+.65,.55+i*.032,-2.606],'#b2edf3');
    // Reagent bottles: shoulders, threaded caps, wraparound labels.
    for(let i=0;i<4;i++){
      const bx=x-.52+i*.18, z=-2.83+(i%2)*.048;
      const h=.18+.035*(i%3);
      part(tube,'#87552e',[bx,-.033+h/2,z],[.048,h,.048]);
      part(tube,'#f1e7ce',[bx,.045,z],[.049,.072,.049]);
      part(tube,'#87552e',[bx,h-.027,z],[.031,.04,.031]);
      part(tube,i%2?'#466b7b':'#d1dce0',[bx,h+.01,z],[.035,.037,.035]);
      panel([.047,.008,.003],[bx,.05,z+.05],rubber);
    }
    // Air manifold and isolation valve beside each hood.
    pipe([x-.7,.97,-3.04],[x-.7,1.30,-3.04],.019,steel);
    pipe([x-.7,1.07,-3.04],[x-.7,1.07,-2.94],.013,steel);
    panel([.13,.018,.024],[x-.7,1.07,-2.93],'#326d82');
  }
  // Instrument trolley at the end of the bench.
  for(const y of [-.99,-.48,-.17]) panel([.72,.035,.56],[-4.12,y,-.55],steel);
  for(const x of [-4.43,-3.81]) for(const z of [-.78,-.32]){
    pipe([x,-1.13,z],[x,-.13,z],.024,steel);
    pipe([x-.023,-1.175,z],[x+.023,-1.175,z],.073,rubber);
  }
  panel([.4,.07,.27],[-4.12,-.115,-.55],'#517482');
  for(let i=0;i<6;i++) for(let j=0;j<3;j++){
    const x=-4.27+i*.061,z=-.62+j*.07;
    part(tube,'#cadfdf',[x,-.012,z],[.019,.15,.019]);
    part(tube,j%2?'#4b91b0':'#8d7caa',[x,.073,z],[.022,.025,.022]);
  }
  // Return wall and observation glazing close the sightline behind the loading station.
  panel([.10,3.65,5],[-4.8,.48,-.7],'#c2cac9');
  panel([.035,1.35,2.25],[-4.73,.79,-.67],shadow);
  panel([.036,1.27,2.17],[-4.705,.79,-.67],'#dbeaf2');
  for(const z of [-1.4,-.67,.06]) panel([.054,1.3,.03],[-4.68,.79,z],steel);
  panel([.12,.05,2.32],[-4.69,.105,-.67],white);
  // Clerestory glazing and recessed luminaires shape the reflected highlights on the bench.
  for (const x of [-3.45, -1.15, 1.15, 3.45]) {
    panel([2.17,.82,.055],[x,1.79,-3.11],shadow);
    panel([2.10,.75,.055],[x,1.79,-3.075],'#dbeaf2');
    panel([.027,.76,.018],[x,1.79,-3.036],steel);
    panel([2.22,.034,.14],[x,1.39,-3.06],white);
    for (let j=0;j<5;j++) panel([2.11,.013,.043],[x,1.52+j*.136,-3.025],'#b4c5ca');
  }
  const room = new THREE.Group();
  for (const {geometry,finish,transforms} of batches.values()) {
    const mesh = new THREE.InstancedMesh(geometry,new THREE.MeshStandardMaterial({color:finish,emissive:finish==='#dbeaf2' || finish==='#f4fffe' ? finish : '#000000',emissiveIntensity:.55,roughness:finish===steel?.29:.56,metalness:finish===steel?.78:.04,side:THREE.DoubleSide}),transforms.length);
    transforms.forEach((matrix,index)=>mesh.setMatrixAt(index,matrix));
    room.add(mesh);
  }
  return room;
}

export function fascia(group, width, height, z, title) {
  const canvas = document.createElement('canvas');
  canvas.width=512; canvas.height=128;
  const ctx=canvas.getContext('2d');
  ctx.fillStyle='#192e36'; ctx.fillRect(0,0,512,128);
  ctx.fillStyle='#29bad5'; ctx.fillRect(0,0,10,128);
  ctx.font='bold 34px sans-serif'; ctx.fillStyle='#effaff';
  ctx.fillText(title,24,55,470);
  ctx.fillStyle='#9cb3b7'; ctx.font='15px monospace';
  ctx.fillText('LAB AUTOMATION',25,97);
  ctx.fillStyle='#86e5b3'; ctx.beginPath(); ctx.arc(465,92,7,0,Math.PI*2); ctx.fill();
  for(let i=0;i<21;i++) ctx.fillRect(258+i*4,81,i%3===0?2:1,21);
  const map=new THREE.CanvasTexture(canvas);
  map.colorSpace=THREE.SRGBColorSpace;
  const label=new THREE.Mesh(new THREE.PlaneGeometry(width,width/4),new THREE.MeshBasicMaterial({map}));
  label.position.set(0,height,z);
  group.add(label);
}

export function enclosure(size,position,color) {
  const mesh=new THREE.Mesh(new RoundedBoxGeometry(...size,3,.025),new THREE.MeshStandardMaterial({color,roughness:.34,metalness:.12}));
  mesh.position.set(...position);
  return mesh;
}

// Replaceable panels, cooling louvers and captive screws on the instrument housings.
export function instrumentTrim(group, device) {
  const layouts = {
    reader: [.46,.43,-.35,.44], incubator: [.57,.70,-.31,.43],
    vspin: [.55,.22,-.17,.50], hettich: [.55,.22,-.17,.50],
    shaker: [.40,.14,0,.46], plate_stand: [.30,.14,0,.30],
  };
  const [width,height,z,depth]=layouts[device];
  const steel=new THREE.MeshStandardMaterial({color:'#adb6b9',metalness:.8,roughness:.29});
  const black=new THREE.MeshStandardMaterial({color:'#303c42',roughness:.75});
  const panel=new THREE.MeshStandardMaterial({color:'#a9bac0',roughness:.43,metalness:.28});
  const unit=new THREE.BoxGeometry(), screw=new THREE.CylinderGeometry(.008,.008,.005,10);
  const matrices=new Map();
  const transform=new THREE.Object3D();
  function add(geometry,material,x,y,z,w,h,d,angle=0) {
    transform.position.set(x,y,z); transform.scale.set(w,h,d); transform.rotation.z=angle;
    transform.updateMatrix();
    if (!matrices.has(material)) matrices.set(material,{geometry,instances:[]});
    matrices.get(material).instances.push(transform.matrix.clone());
  }
  function block(x,y,pz,w,h,d,material){
    add(unit,material,x,y,pz,w,h,d);
  }
  for(const side of [-1,1]){
    const x=side*width*.5;
    block(x,height*.53,z,.008,height*.69,depth*.79,panel);
    for(let i=0;i<8;i++) block(x+side*.007,height*.52,z+(i-3.5)*depth*.071,.003,height*.27,.009,black);
    for(const end of [-1,1]) for(const row of [.25,.8]){
      add(screw,steel,x+side*.008,height*row,z+end*depth*.34,1,1,1,Math.PI/2);
    }
    for(const end of [-1,1]) block(side*width*.39,.013,z+end*depth*.38,.055,.025,.056,black);
  }
  for (const [material,{geometry,instances}] of matrices) {
    const mesh=new THREE.InstancedMesh(geometry,material,instances.length);
    instances.forEach((matrix,index)=>mesh.setMatrixAt(index,matrix));
    group.add(mesh);
  }
}
