import * as T from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

// Local +Z faces the tablet. Limbs rotate at shoulder, elbow and hip pivots.
export function technician() {
  const root = new T.Group();
  const cloth = '#d8e5e9', seam = '#9bafb9', skin = '#ad7659';
  const hair = '#352a28', scrub = '#294958', glove = '#69b6c4';
  const sphere = new T.SphereGeometry(1, 24, 18);
  const materials = new Map();
  function mesh(parent, geometry, color, x, y, z) {
    if (!materials.has(color)) materials.set(color, new T.MeshStandardMaterial({ color, roughness: .66 }));
    const item = new T.Mesh(geometry, materials.get(color));
    item.position.set(x,y,z);
    item.castShadow = true;
    parent.add(item);
    return item;
  }
  function oval(parent, color, pos, size) {
    const m = mesh(parent,sphere,color,...pos);
    m.scale.set(...size);
    return m;
  }
  function pivot(parent,x,y,z) {
    const g = new T.Group();
    g.position.set(x,y,z);
    parent.add(g);
    return g;
  }
  function block(parent, color,pos,size,radius=.01) {
    return mesh(parent,new RoundedBoxGeometry(...size,2,radius),color,...pos);
  }
  function profile(parent,color,pos,rings,depth) {
    const g = new T.LatheGeometry(rings.map(([r,y])=>new T.Vector2(r,y)),36);
    const m = mesh(parent,g,color,...pos);
    m.scale.z=depth;
    return m;
  }

  const legs = [-1,1].map(side=>{
    const leg=pivot(root,side*.115,.94,0);
    oval(leg,scrub,[0,-.20,0],[.103,.28,.112]);
    oval(leg,scrub,[0,-.59,0],[.078,.27,.09]);
    block(leg,'#dbe1e3',[0,-.85,.042],[.16,.116,.267],.046);
    block(leg,'#52616a',[0,-.904,.042],[.164,.029,.27]);
    return leg;
  });
  const body=pivot(root,0,.91,0);
  profile(body,cloth,[0,0,0],[[0,-.20],[.224,-.20],[.21,.06],[.158,.23],[.215,.48],[.19,.55],[.081,.59],[0,.59]],.70);
  block(body,'#658392',[0,.36,.125],[.008,.36,.008]);
  for(const s of [-1,1]) {
    const lapel=block(body,'#f3f6f7',[s*.061,.48,.121],[.065,.205,.018]);
    lapel.rotation.z=-s*.40;
    block(body,cloth,[s*.132,.018,.116],[.11,.105,.017]);
  }
  for(const y of [.04,.15,.26,.37]) oval(body,'#78929d',[.018,y,.13],[.009,.009,.006]);
  block(body,'#71919d',[-.118,.36,.13],[.086,.084,.013]);
  block(body,'#fcfcf6',[-.118,.366,.141],[.074,.048,.009]);
  block(body,'#157e92',[-.118,.389,.15],[.071,.012,.008]);
  oval(body,skin,[0,.615,0],[.073,.089,.073]);
  const head=pivot(body,0,.775,0);
  oval(head,skin,[0,0,0],[.123,.162,.116]);
  oval(head,hair,[0,.085,-.023],[.13,.098,.118]);
  oval(head,hair,[0,.07,-.13],[.084,.08,.076]);
  for (const s of [-1,1]) {
    oval(head,skin,[s*.117,-.008,-.007],[.023,.039,.023]);
    oval(head,'#302b29',[s*.047,.02,.104],[.011,.008,.006]);
    const lens=block(head,'#b5dfdf',[s*.052,.024,.115],[.093,.052,.014]);
    lens.material=new T.MeshPhysicalMaterial({color:'#d2f3f1',transparent:true,opacity:.37,roughness:.08});
    block(head,'#465866',[s*.052,.053,.111],[.099,.009,.012]);
    block(head,'#465866',[s*.104,.038,.049],[.009,.013,.124]);
  }
  block(head,'#384b55',[0,.033,.12],[.024,.009,.015]);
  oval(head,'#acced0',[0,-.05,.082],[.103,.068,.066]);
  for(const y of [-.038,-.06]) block(head,'#92b9be',[0,y,.145],[.112,.004,.004]);
  const arms = [-1,1].map(side=>{
    const shoulder=pivot(body,side*.203,.487,0);
    oval(shoulder,cloth,[side*.012,-.129,0],[.079,.176,.085]);
    const elbow=pivot(shoulder,side*.018,-.277,0);
    oval(elbow,cloth,[0,-.108,0],[.06,.146,.069]);
    oval(elbow,glove,[0,-.241,.012],[.051,.075,.039]);
    return {shoulder,elbow};
  });
  const pad=pivot(arms[0].elbow,0,-.279,.075);
  block(pad,'#364c58',[0,0,0],[.192,.023,.255]);
  block(pad,'#92cbd2',[0,.015,0],[.162,.007,.217]);
  for(let i=0;i<4;i++)block(pad,'#3f7c89',[-.006,.02,-.066+i*.032],[.112,.003,.008]);
  root.rotation.y=-2.56;
  root.position.set(-2.70,-1.25,1.05);
  root.userData.device='operator';
  let targetX=root.position.x, action='', last=0;
  let animating=false;
  const reduced=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function pose(clock) {
    const dt=Math.min(.06,(clock-last)/1000);
    last=clock;
    const dx=targetX-root.position.x;
    const walking=!reduced && Math.abs(dx)>.012;
    root.position.x += walking ? Math.sign(dx)*Math.min(Math.abs(dx),dt*1.5) : dx;
    const phase=reduced?0:clock*.006;
    const gait=walking ? Math.sin(phase*1.8) : 0;
    legs[0].rotation.x=.32*gait; legs[1].rotation.x=-.32*gait;
    body.position.y=.91+.012*Math.abs(gait);
    head.rotation.x=action ? .24 : .04;
    const input=action==='input';
    arms.forEach(({shoulder,elbow},i)=>{
      const sign=i===0?-1:1;
      shoulder.rotation.x=action ? -.47 : -.12+sign*gait*.15;
      shoulder.rotation.z=sign*(input ? -.24 : .04);
      elbow.rotation.x=action ? -1.02+(reduced?0:.09*Math.sin(phase+i)) : -.33;
    });
    pad.visible=input;
    animating=walking || (!!action && !reduced);
    return animating;
  }
  return {root,pose,setTask(x,kind){targetX=x;action=kind;}};
}
