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
  const room = new THREE.Group();
  for (const {geometry,finish,transforms} of batches.values()) {
    const mesh = new THREE.InstancedMesh(geometry,new THREE.MeshStandardMaterial({color:finish,roughness:.52,side:THREE.DoubleSide}),transforms.length);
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
  for(let i=0;i<9;i++) ctx.fillRect(25+i*29,87,18,4);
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
