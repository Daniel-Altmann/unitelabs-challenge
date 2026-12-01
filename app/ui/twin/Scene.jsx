import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import {
  STATIONS, armElbow, armPose, eventStation, nestPosition, plateColor, platePose,
  scale, stationFor,
} from './geometry.js';

import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { technician } from './technician.js';
import { enclosure, fascia, laboratory, instrumentTrim } from './laboratory.js';

const materials = {
  metal: '#537682',
  dark: '#172d38',
  shell: '#e2ebec',
  trim: '#90aeb7',
  arm: '#e8ede7',
  rail: '#81a4ac',
  orange: '#1bb5d6',
  bench: '#29373c',
};

function box(size, color, position, options = {}) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(...size), new THREE.MeshStandardMaterial({ color, roughness: 0.66, ...options }));
  mesh.position.set(...position);
  return mesh;
}

function disc(radius, height, color, position) {
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, height, 24), new THREE.MeshStandardMaterial({ color }));
  mesh.position.set(...position);
  return mesh;
}

function lamp(position, radius) {
  const mesh = new THREE.Mesh(
    new THREE.RingGeometry(radius * 0.83, radius, 32),
    new THREE.MeshBasicMaterial({ color: '#b0d7db', side: THREE.DoubleSide, transparent: true, opacity: 0.28 }),
  );
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.set(...position);
  return mesh;
}

function makeDevice(station) {
  const group = new THREE.Group();
  const [x, , z] = nestPosition(station);
  group.position.set(x, 0, z);
  group.userData.station = station.id;
  const marker = lamp([0, 0.015, 0], station.device === 'plate_stand' ? 0.19 : 0.32);
  group.add(marker);
  const parts = { group, marker };

  switch (station.device) {
    case 'plate_stand':
      group.add(box([0.30, 0.14, 0.30], materials.metal, [0, 0.07, 0]));
      group.add(box([0.24, 0.02, 0.24], materials.dark, [0, 0.15, 0]));
      for (const x of [-.126,.126]) {
        group.add(box([.012,.025,.19],'#949d9f',[x,.16,0]));
      }
      fascia(group,.22,.077,.152,station.label);
      break;
    case 'shaker':
      group.add(enclosure([0.40, 0.14, 0.46], [0, 0.07, 0], '#2e3439'));
      parts.moving = new THREE.Group();
      for (const x of [-.145,.145]) for (const z of [-.12,.12]) {
        parts.moving.add(disc(.014,.047,'#acb8bb',[x,.173,z]));
      }
      parts.moving.add(box([0.29, 0.04, 0.28], materials.trim, [0, 0.15, 0]));
      parts.clamp = box([0.29, 0.025, 0.028], materials.orange, [0, 0.195, -0.13]);
      parts.moving.add(parts.clamp);
      group.add(parts.moving);
      break;
    case 'reader':
      group.add(enclosure([0.46, 0.43, 0.44], [0, 0.22, -0.35], materials.shell));
      group.add(box([0.33, 0.12, 0.02], materials.dark, [0, 0.17, -0.12]));
      group.add(enclosure([.461,.10,.441],[0,.385,-.35],'#43525a'));
      group.add(box([.305,.063,.017],'#0e171c',[0,.163,-.104]));
      parts.moving = box([0.29, 0.035, 0.37], materials.trim, [0, 0.151, 0]);
      group.add(parts.moving);
      break;
    case 'incubator':
      group.add(enclosure([0.57, 0.70, 0.43], [0, 0.35, -0.31], materials.shell));
      group.add(box([0.28, 0.15, 0.28], materials.metal, [0, 0.075, 0]));
      parts.door = new THREE.Group();
      parts.door.position.set(-0.25, 0.36, -0.078);
      parts.door.add(enclosure([.028,.19,.04],[.452,-.046,.043],'#38464d'));
      for (const y of [-.18,.18]) parts.door.add(disc(.018,.075,'#677882',[.03,y,.021]));
      parts.door.add(box([0.50, 0.58, 0.04], materials.trim, [0.25, 0, 0]));
      group.add(parts.door);
      parts.slots = Array.from({ length: 5 }, (_, index) =>
        box([0.41, 0.026, 0.025], materials.dark, [0, 0.18 + index * 0.087, -0.086])
      );
      group.add(...parts.slots);
      break;
    default:
      group.add(enclosure([0.55, 0.22, 0.50], [0, 0.11, -0.17], materials.shell));
      parts.rotor = new THREE.Group();
      parts.rotor.position.set(0, 0.235, -0.17);
      parts.rotor.add(disc(0.21, 0.025, materials.dark, [0, 0, 0]));
      parts.rotor.add(box([0.39, 0.024, 0.085], materials.trim, [0, 0.019, 0]));
      group.add(parts.rotor);
      parts.door = new THREE.Group();
      parts.door.position.set(0, 0.28, -0.41);
      parts.door.add(box([0.54, 0.035, 0.49], materials.metal, [0, 0, 0.245], { transparent: true, opacity: 0.86 }));
      group.add(parts.door);
      if (station.device === 'vspin') {
        group.add(enclosure([.39,.38,.26],[0,.26,-.33],'#d2d6d3'));
        group.add(box([.29,.19,.016],'#303d43',[0,.289,-.191]));
        group.add(box([0.29, 0.14, 0.24], materials.trim, [0, 0.07, 0.08]));
      }
  }
  if (station.device === 'incubator') {
    fascia(parts.door, .40, .15, .023, 'LiCONiC STX110');
    parts.door.children.at(-1).position.x = .25;
  } else if (station.device === 'reader') {
    fascia(group, .39, .33, -.128, 'Infinite 200 PRO');
  } else if (station.device === 'shaker') {
    fascia(group, .34, .075, .231, 'BioShake 3000-T');
  } else if (parts.rotor) {
    const loader = station.device === 'vspin';
    if (loader) {
      group.add(enclosure([.32,.32,.4],[.29,.16,-.04],materials.shell));
      fascia(group,.27,.23,.162,'Access2');
      group.children.at(-1).position.x = .29;
    }
    if (!loader) {
      parts.door.add(enclosure([.46,.045,.36],[0,.027,.245],'#427b82'));
      parts.door.add(disc(.093,.011,'#293c40',[0,.054,.245]));
    }
    fascia(group,.39,.115,.082,loader ? 'Agilent VSpin' : 'Hettich SBS 300');
    for (const x of [-.12,.12]) parts.rotor.add(box([.13,.045,.11],materials.metal,[x,.036,0]));
  }
  instrumentTrim(group,station.device);
  return parts;
}

function makeArm(scene) {
  const carriage = box([0.28, 0.12, 0.26], materials.orange, [0, 0.12, 0.48]);
  const column = disc(0.085, 0.46, materials.arm, [0, 0.38, 0.48]);
  const shoulder = disc(0.11, 0.10, materials.arm, [0, 0.64, 0.48]);
  const elbow = disc(0.10, 0.11, materials.arm, [0, 0.65, 0.48]);
  const upper = box([1, 0.105, 0.135], materials.arm, [0, 0, 0]);
  const lower = box([1, 0.095, 0.105], materials.arm, [0, 0, 0]);
  const wrist = box([0.064, 1, 0.064], materials.trim, [0, 0, 0]);
  for (const joint of [elbow,shoulder]) {
    joint.add(disc(.078,.017,'#526169',[0,.057,0]));
    joint.add(disc(.053,.020,'#b3bfc1',[0,.065,0]));
  }
  upper.add(box([.73,.014,.044],'#6c777c',[0,.054,0]));
  lower.add(box([.67,.012,.031],'#68767c',[0,.049,0]));
  const tool = new THREE.Group();
  tool.add(box([0.28, 0.04, 0.044], materials.dark, [0, 0.014, 0]));
  const fingers = [-0.12, 0.12].map(x => box([0.023, 0.065, 0.065], materials.orange, [x, -0.013, 0]));
  tool.add(...fingers);
  for (const part of [carriage, column, shoulder, elbow, upper, lower, wrist, tool]) {
    part.userData.device = 'arm';
    scene.add(part);
  }
  return { carriage, column, shoulder, elbow, upper, lower, wrist, tool, fingers };
}

function orientLink(link, ax, az, bx, bz, height) {
  link.scale.x = Math.hypot(bx - ax, bz - az);
  link.position.set((ax + bx) / 2, height, (az + bz) / 2);
  link.rotation.y = -Math.atan2(bz - az, bx - ax);
}

function updateArm(parts, { rail, tool: [x, y, z] }, carrying) {
  const [ex, ez] = armElbow(rail, [x, y, z]);
  const height = Math.max(0.62, y + 0.13);
  parts.carriage.position.x = parts.column.position.x = parts.shoulder.position.x = rail;
  parts.shoulder.position.y = height;
  parts.column.scale.y = (height - 0.15) / 0.46;
  parts.column.position.y = (height + 0.15) / 2;
  parts.elbow.position.set(ex, height - 0.018, ez);
  orientLink(parts.upper, rail, 0.48, ex, ez, height);
  orientLink(parts.lower, ex, ez, x, z, height - 0.018);
  parts.wrist.position.set(x, (y + height) / 2, z);
  parts.wrist.scale.y = Math.max(0.05, height - y);
  parts.tool.position.set(x, y + 0.015, z);
  parts.fingers[0].position.x = carrying ? -0.105 : -0.135;
  parts.fingers[1].position.x = carrying ? 0.105 : 0.135;
}

const stateColors = { idle: '#b0d7db', busy: '#7de2db', waiting: '#ffd08a', error: '#ff9399' };
const empty = {};
const plateMatrix = new THREE.Object3D();

function makePlate(id) {
  const group = new THREE.Group();
  group.userData.plateId = id;
  group.add(box([0.22, 0.026, 0.17], plateColor(id), [0, 0.014, 0]));
  const holes = new THREE.InstancedMesh(
    new THREE.CircleGeometry(0.0065, 6),
    new THREE.MeshBasicMaterial({ color: '#ffffff', side: THREE.DoubleSide }),
    96,
  );
  plateMatrix.rotation.x = -Math.PI / 2;
  for (let i = 0; i < 96; i++) {
    plateMatrix.position.set(-0.097 + (i % 12) * 0.0177, 0.028, -0.061 + Math.floor(i / 12) * 0.0175);
    plateMatrix.updateMatrix();
    holes.setMatrixAt(i, plateMatrix.matrix);
    holes.setColorAt(i, new THREE.Color('#244955'));
  }
  group.add(holes);
  return { group, holes, readings: null, map: null };
}

function updateWells(item, readings, map) {
  if (item.readings === readings && item.map === map) return;
  item.readings = readings;
  item.map = map;
  const values = Object.values(readings ?? {}).filter(Number.isFinite);
  const min = Math.min(...values);
  const range = Math.max(...values) - min || 1;
  for (let i = 0; i < 96; i++) {
    const name = `${String.fromCharCode(65 + Math.floor(i / 12))}${i % 12 + 1}`;
    const value = readings?.[name];
    const role = map?.[name];
    const color = Number.isFinite(value)
      ? new THREE.Color().setHSL(0.60 - 0.55 * (value - min) / range, 0.73, 0.57)
      : new THREE.Color(role === 'standard' ? '#f6bc72' : role === 'sample' ? '#9fe5e3' : '#244955');
    item.holes.setColorAt(i, color);
  }
  item.holes.instanceColor.needsUpdate = true;
}

function create(runtimeHost, onFailure, onHit) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#26333b');
  scene.add(laboratory());
  const camera = new THREE.PerspectiveCamera(39, 1, 0.1, 100);
  camera.position.set(2.7, 3.15, 7.2);
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.65));
  const generator = new THREE.PMREMGenerator(renderer);
  const studio = new RoomEnvironment();
  const environment = generator.fromScene(studio, .035);
  scene.environment = environment.texture;
  scene.environmentIntensity = .64;
  studio.dispose();
  generator.dispose();
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.02;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.domElement.setAttribute('aria-label', 'Interactive schematic workcell');
  renderer.domElement.setAttribute('role', 'img');
  runtimeHost.append(renderer.domElement);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 0.05, -0.34);
  controls.enablePan = true;
  controls.minDistance = 1.35;
  controls.maxDistance = 16;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.update();

  scene.add(new THREE.HemisphereLight('#fff8e6', '#75848d', .88));
  const light = new THREE.DirectionalLight('#fff2df', 2.45);
  light.position.set(-3.9, 4.5, -2.0);
  light.castShadow = true;
  light.shadow.mapSize.set(1024,1024);
  Object.assign(light.shadow.camera,{left:-5.9,right:5.9,top:4.7,bottom:-4.7,near:.1,far:16});
  light.shadow.camera.updateProjectionMatrix();
  light.shadow.normalBias=.012;
  scene.add(light);
  const rim = new THREE.DirectionalLight('#ddeafa',1.05);
  rim.position.set(1,3,4);scene.add(rim);
  const worktop = box([7.24, .13, 2.35], '#333b3d', [0,-.07,-.50]);
  // Fine-grained phenolic work surface. One deterministic tile serves the entire bench.
  const grain=new Uint8Array(64*64*4);
  let seed=127;
  for(let i=0;i<grain.length;i+=4) {
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    grain[i]=grain[i+1]=grain[i+2]=185+(seed>>>26);
    grain[i+3]=255;
  }
  const grainMap=new THREE.DataTexture(grain,64,64);
  grainMap.wrapS=grainMap.wrapT=THREE.RepeatWrapping;
  grainMap.repeat.set(28,10);
  grainMap.magFilter=THREE.LinearFilter;
  grainMap.minFilter=THREE.LinearMipmapLinearFilter;
  grainMap.generateMipmaps=true;
  grainMap.needsUpdate=true;
  worktop.material.map=grainMap;
  worktop.material.roughness=.45;
  scene.add(worktop);
  scene.add(box([1000 * scale, 0.078, 0.15], materials.rail, [0, 0.03, 0.48]));
  scene.add(box([1000 * scale, 0.025, 0.048], materials.dark, [0, 0.074, 0.48]));
  for (const x of [-500, -250, 0, 250, 500]) {
    scene.add(box([0.019, 0.009, 0.048], materials.trim, [x * scale, 0.093, 0.48]));
  }

  const instruments = STATIONS.map(makeDevice);
  scene.add(...instruments.map(item => item.group));
  // A single instanced contact pass grounds all instruments under diffuse daylight.
  const canvas = document.createElement('canvas');
  canvas.width=canvas.height=64;
  const ctx=canvas.getContext('2d');
  const shade=ctx.createRadialGradient(32,32,5,32,32,32);
  shade.addColorStop(0,'rgba(22,29,33,.52)');
  shade.addColorStop(.57,'rgba(22,29,33,.28)');
  shade.addColorStop(1,'rgba(22,29,33,0)');
  ctx.fillStyle=shade; ctx.fillRect(0,0,64,64);
  const contacts=new THREE.InstancedMesh(new THREE.PlaneGeometry(),new THREE.MeshBasicMaterial({
    map:new THREE.CanvasTexture(canvas),transparent:true,depthWrite:false,
  }),STATIONS.length);
  const footprint=new THREE.Object3D();
  footprint.rotation.x=-Math.PI/2;
  STATIONS.forEach((station,index)=>{
    const [x,,z]=nestPosition(station);
    const small=station.device==='plate_stand';
    footprint.position.set(x,.002,z-(small?0:.14));
    footprint.scale.set(small?.52:.85,small?.49:.91,1);
    footprint.updateMatrix(); contacts.setMatrixAt(index,footprint.matrix);
  });
  scene.add(contacts);
  const arm = makeArm(scene);
  const plates = new Map();
  const stationMarker = new THREE.Group();
  stationMarker.add(disc(0.045, 0.20, materials.orange, [0, 0.13, 0]));
  stationMarker.add(new THREE.Mesh(
    new THREE.SphereGeometry(0.065, 12, 8),
    new THREE.MeshStandardMaterial({color: materials.orange}),
  ));
  stationMarker.children[1].position.y = 0.28;
  stationMarker.visible = false;
  scene.add(stationMarker);

  const operator = technician();
  scene.add(operator.root);
  scene.traverse(obj=>{
    if(obj.isMesh && !obj.material?.transparent) {
      obj.castShadow=true; obj.receiveShadow=true;
    }
  });
  // Timeline, avatar and orbit input can invalidate the same frame.
  let pendingDraw=0;
  function draw() {
    if (!pendingDraw) pendingDraw=requestAnimationFrame(()=>{
      pendingDraw=0;
      renderer.render(scene,camera);
    });
  }
  let frame=0;
  let previousFrame=0;
  function animate(stamp) {
    if(stamp-previousFrame<32){ frame=requestAnimationFrame(animate); return; }
    previousFrame=stamp;
    const moving=operator.pose(stamp);
    draw();
    frame=moving ? requestAnimationFrame(animate) : 0;
  }
  function operatorTask(x,kind) {
    operator.setTask(x,kind);
    if(!frame) frame=requestAnimationFrame(animate);
  }
  const resize = new ResizeObserver(() => {
    const { clientWidth: width, clientHeight: height } = runtimeHost;
    if (!width || !height) return;
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height);
    draw();
  });
  resize.observe(runtimeHost);
  controls.addEventListener('change', draw);

  const ray = new THREE.Raycaster();
  const mouse = new THREE.Vector2();
  let pointerDown;
  const onDown = event => { pointerDown = [event.clientX, event.clientY]; };
  const onUp = event => {
    if (!pointerDown || Math.hypot(event.clientX - pointerDown[0], event.clientY - pointerDown[1]) > 7) return;
    const rect = renderer.domElement.getBoundingClientRect();
    mouse.set(2 * (event.clientX - rect.left) / rect.width - 1, 1 - 2 * (event.clientY - rect.top) / rect.height);
    ray.setFromCamera(mouse, camera);
    for (const hit of ray.intersectObjects(scene.children, true)) {
      let object = hit.object;
      while (object) {
        const { plateId, station, device } = object.userData;
        if (plateId || station || device) {
          onHit({ plateId, station, device });
          return;
        }
        object = object.parent;
      }
    }
  };
  const onLost = event => { event.preventDefault(); onFailure(); };
  renderer.domElement.addEventListener('pointerdown', onDown);
  renderer.domElement.addEventListener('pointerup', onUp);
  renderer.domElement.addEventListener('webglcontextlost', onLost);

  function dispose() {
    cancelAnimationFrame(frame);
    cancelAnimationFrame(pendingDraw);
    environment.dispose();
    light.shadow.dispose();
    resize.disconnect();
    controls.dispose();
    renderer.domElement.removeEventListener('pointerdown', onDown);
    renderer.domElement.removeEventListener('pointerup', onUp);
    renderer.domElement.removeEventListener('webglcontextlost', onLost);
    scene.traverse(object => {
      object.geometry?.dispose();
      object.material?.map?.dispose();
      object.material?.dispose();
    });
    renderer.dispose();
    renderer.domElement.remove();
  }
  return { scene, camera, controls, instruments, arm, plates, stationMarker, operatorTask, draw, dispose };
}

function setView(runtime, view, station = null) {
  const { controls, camera } = runtime;
  if (view === 'guided') {
    controls.target.set(-1.9,.12,-.2);
    camera.position.set(-.30,1.18,2.1);
  } else if (view === 'overview') {
    controls.target.set(0, 0.05, -0.34);
    camera.position.set(2.7, 3.15, 7.2);
  } else if (view === 'top') {
    controls.target.set(0, 0.05, -0.4);
    camera.position.set(0, 8.65, -0.36);
  } else if (view === 'operator' && station) {
    const [x] = nestPosition(station);
    controls.target.set(x,.04,.30);
    camera.position.set(x+2.6,1.32,2.95);
  } else if (station) {
    const [x, y, z] = nestPosition(station);
    controls.target.set(x, y, z);
    camera.position.set(x + 0.82, y + 1.24, z + 1.63);
  }
  controls.update();
}

function instrumentState(item, station, state, selected, focused) {
  const device = state.devices[station.device] ?? empty;
  const status = device.status ?? 'idle';
  const highlighted = selected?.id === station.id || focused?.id === station.id;
  item.marker.material.color.set(highlighted ? materials.orange : stateColors[status] ?? stateColors.idle);
  item.marker.material.opacity = highlighted || status !== 'idle' ? 1 : 0.25;
  const active = status === 'busy';
  const action = device.action?.toLowerCase() ?? '';
  switch (station.device) {
    case 'shaker':
      item.moving.position.x = active && /mix|shak/.test(action) ? 0.025 * Math.sin(state.t * 37) : 0;
      item.clamp.visible = device.clampSecured ?? active;
      break;
    case 'reader': {
      let extent = device.carrierExtended ? 1 : 0;
      if (active && /extend|open/.test(action)) extent = device.progress ?? 0;
      else if (active && /retract|clos/.test(action)) extent = 1 - (device.progress ?? 0);
      item.moving.position.z = -0.27 * (1 - extent);
      break;
    }
    case 'incubator': {
      const doorOpen = device.doorOpen ?? (active && /unload|load|open/.test(action));
      item.door.rotation.y = doorOpen ? -0.88 : 0;
      const slot = Number(/C(\d+)/.exec(String(device.slot))?.[1] ?? device.slot);
      item.slots.forEach((bar, index) => {
        bar.material.color.set(index === slot - 1 ? materials.orange : materials.dark);
      });
      break;
    }
    case 'hettich':
    case 'vspin':
      item.door.rotation.x = device.doorOpen ? 1.02 : 0;
      item.rotor.rotation.y = active && /spin|start/.test(action) ? state.t * 25 : 0;
      break;
    default:
  }
}

export default function Scene({ state, selectedEvent, focusStation, view, autoFollow, previousArmStation, operatorForm, onFailure, onHit }) {
  const host = useRef(null);
  const runtime = useRef(null);
  const interaction = useRef({ onFailure, onHit });
  const cameraStation = stationFor(focusStation) ?? (view === 'close' ? eventStation(selectedEvent) : undefined);
  interaction.current = { onFailure, onHit };

  useEffect(() => {
    try {
      runtime.current = create(host.current, () => interaction.current.onFailure(), hit => interaction.current.onHit(hit));
      return () => { runtime.current?.dispose(); runtime.current = null; };
    } catch {
      interaction.current.onFailure();
    }
  }, []);

  useEffect(() => {
    const cell = runtime.current;
    if (!cell) return;
    setView(cell, view, cameraStation);
    cell.draw();
  }, [view, cameraStation]);

  useEffect(() => {
    const cell = runtime.current;
    if (!cell) return;
    const selected = eventStation(selectedEvent);
    const focused = stationFor(focusStation);
    const pose = armPose(state.arm, previousArmStation);
    cell.instruments.forEach((item, index) => instrumentState(item, STATIONS[index], state, selected, focused));
    const carried = Object.values(state.plates).some(plate => plate.carried && state.arm);
    const movingEvent = state.active.find(event => event.id === state.arm?.eventId);
    const transfer = state.arm?.from && state.arm?.to && state.arm.from !== state.arm.to;
    const closed = Boolean(carried || state.arm?.carrying)
      && (!transfer || state.arm.progress >= 3 / 13 && state.arm.progress <= 10 / 13);
    updateArm(cell.arm, pose, closed);
    cell.arm.upper.material.color.set(movingEvent?.kind === 'added_by_agent' ? materials.orange : materials.arm);
    const positioned = new Map();
    for (const plate of Object.values(state.plates)) {
      let item = cell.plates.get(plate.id);
      if (!item) {
        item = makePlate(plate.id);
        cell.plates.set(plate.id, item);
        cell.scene.add(item.group);
      }
      const pos = platePose(plate, state.arm, pose);
      item.group.visible = Boolean(pos);
      if (pos) {
        if (!plate.carried && plate.station === 'READER') {
          const reader = cell.instruments[STATIONS.findIndex(station => station.device === 'reader')];
          pos[2] += reader.moving.position.z;
        }
        const key = pos.join(',');
        const offset = positioned.get(key) ?? 0;
        positioned.set(key, offset + 1);
        item.group.position.set(pos[0] + offset * 0.10, pos[1] + offset * 0.04, pos[2] + offset * 0.075);
        updateWells(item, plate.readings, plate.plateMap);
      }
    }
    for (const [id, item] of cell.plates) if (!state.plates[id]) item.group.visible = false;

    const operatorEvent = state.active.find(event => event.kind === 'operator');
    const operatorStation = stationFor(operatorForm?.station) ?? stationFor(operatorEvent?.params?.station)
      ?? eventStation(operatorEvent) ?? focused;
    const task = operatorForm?.task ?? operatorEvent?.label;
    const typing = operatorEvent?.params?.gesture ? operatorEvent.params.gesture === 'tablet' : operatorForm ? Object.values(operatorForm.schema?.properties ?? {}).some(field=>field.type !== 'boolean')
      : /barcode|scan|enter|record|input/i.test(task ?? '');
    cell.operatorTask(task && operatorStation ? nestPosition(operatorStation)[0] : -2.7,
      task ? (typing ? 'input' : 'handoff') : '');
    cell.stationMarker.visible = Boolean(task && operatorStation);
    if (cell.stationMarker.visible) {
      const [x, , z] = nestPosition(operatorStation);
      cell.stationMarker.position.set(x + 0.18, 0.12, z + 0.22);
    }

    if (view === 'guided' && !autoFollow) {
      const instrument = eventStation(state.active.at(-1));
      const [x,,z] = task && operatorStation ? nestPosition(operatorStation)
        : state.arm?.carrying || movingEvent ? pose.tool : instrument ? nestPosition(instrument) : pose.tool;
      const target = new THREE.Vector3(x,task ? .02 : .23,task ? .08 : z*.55);
      target.sub(cell.controls.target).multiplyScalar(.14);
      cell.controls.target.add(target);
      cell.camera.position.add(target);
      cell.controls.update();
    } else if (view === 'arm' || autoFollow) {
      const station = autoFollow && eventStation(state.active.at(-1));
      const [x, y, z] = station ? nestPosition(station) : pose.tool;
      const target = new THREE.Vector3(x, y, z);
      cell.camera.position.add(target.clone().sub(cell.controls.target));
      cell.controls.target.copy(target);
      cell.controls.update();
    }
    cell.draw();
  }, [state, selectedEvent, focusStation, view, autoFollow, previousArmStation, operatorForm]);

  return <div className="twin-webgl" ref={host} />;
}
