import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import HERO from './hero.glb';

/* The three levels of a villain battle: cut the wires, drop the bridge, open the drawbridge. The words come from the app,
   already checked (app/core/villains.py). One set of words per life, so a retry is never the same questions.
   start(holderElement, {content, level, lives, art, art3d, onMiss, onLevel(n), onEnd(won)}) returns {stop}. */
const HTML = `<div class="vg-top"><div class="vg-lv"><i>Level 1</i><i>Level 2</i><i>Level 3</i><i>Caught</i></div><span class="vg-lives"></span></div>
<div class="vg-stage"><div class="vg-clock" hidden></div><div class="vg-badge"></div><div class="vg-hint"></div>
<button class="vg-go"></button><div class="vg-lock" hidden><div class="vg-paper"><small>A student wrote</small><q></q><small>0 marks. Fix it:</small><label><span class="vg-pre"></span><input class="vg-fix" autocomplete="off" autocapitalize="off" spellcheck="false"><span class="vg-post"></span></label></div><button class="vg-unlock">Unlock</button></div>
<div class="vg-over"><h2></h2><p></p><button>Start</button></div></div>`;
const CSS = `.vg{flex:1;display:flex;flex-direction:column;min-height:0;color:#2b2118}
.vg-top{display:flex;align-items:center;gap:14px;padding:10px 20px 0}
.vg-lives{color:#e4405f;font-size:20px;letter-spacing:3px;white-space:nowrap}
.vg-lv{display:flex;gap:6px;flex:1}
.vg-lv i{flex:1;text-align:center;font-style:normal;font-size:12px;padding:6px;border-radius:99px;border:1px solid #e5e0d8;color:#a39a8c}
.vg-lv i.done{border-color:#16a34a;color:#16a34a}
.vg-lv i.now{border-color:#c01822;color:#c01822;font-weight:600}
.vg-stage{position:relative;flex:1;min-height:320px;overflow:hidden}
.vg-stage canvas{display:block;position:absolute;inset:0}
.vg-clock{position:absolute;top:10px;right:20px;font:700 26px ui-monospace,Consolas,monospace;color:#c01822;pointer-events:none;z-index:2}
.vg-clock[hidden],.vg-over[hidden],.vg-lock[hidden],.vg-go[hidden]{display:none!important}
.vg-hint{position:absolute;left:0;right:0;bottom:14px;text-align:center;color:#7a6f60;font-size:14px;pointer-events:none;z-index:2}
.vg-badge{position:absolute;top:12px;left:20px;right:110px;font-size:15px;font-weight:600;line-height:1.4;pointer-events:none;white-space:pre-wrap;z-index:2}
.vg-over{position:absolute;inset:0;z-index:5;display:grid;place-content:center;justify-items:center;text-align:center;background:#ffffffe0;padding:20px}
.vg-over h2{font:700 38px Georgia,serif;margin:0 0 8px}.vg-over p{margin:0 0 20px;font-size:18px;max-width:460px;line-height:1.45}
#vl-battle .vg-over button,#vl-battle .vg-unlock,#vl-battle .vg-go{font:600 15px system-ui;color:#fff;background:#c01822;border:0;border-radius:12px;padding:11px 34px;cursor:pointer}
#vl-battle .vg button:disabled{opacity:.3;cursor:default}
#vl-battle .vg-go{position:absolute;left:50%;transform:translateX(-50%);bottom:40px;z-index:2}
.vg-lock{position:absolute;left:0;right:0;bottom:16px;padding:0 12px;display:grid;gap:10px;justify-items:center;z-index:2}
.vg-paper{background:#fffdf5;border:1px solid #e6dcc4;border-radius:14px;padding:12px 18px;display:grid;gap:7px;width:min(560px,100%);box-sizing:border-box;box-shadow:0 3px 10px #0000000d}
.vg-paper small{color:#9a8d78;font-size:12px}.vg-paper q{font:italic 19px Georgia,serif;quotes:none}
.vg-paper label{display:flex;align-items:center;gap:8px;font-size:17px;flex-wrap:wrap}
.vg-fix{width:190px;font:600 18px system-ui;padding:8px 10px;border:2px solid #d9a520;border-radius:10px;background:#fff;color:#2b2118;outline:none;text-align:center}`;

export function supported() {
  try { return !!document.createElement('canvas').getContext('webgl2'); } catch { return false; }
}
export function start(mount, opts) {
const root = document.createElement('div'); root.className = 'vg';
root.innerHTML = '<style>' + CSS + '</style>' + HTML; mount.appendChild(root);
let dead = false, raf = 0;
const C = opts.content;
const $ = (s) => root.querySelector(s), holder = $('.vg-stage'), V3 = THREE.Vector3;
const ren = new THREE.WebGLRenderer({ antialias: true });
ren.setPixelRatio(Math.min(2, devicePixelRatio)); ren.shadowMap.enabled = true; ren.shadowMap.type = THREE.PCFSoftShadowMap;
ren.toneMapping = THREE.NeutralToneMapping; holder.prepend(ren.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(0xffffff);
scene.environment = new THREE.PMREMGenerator(ren).fromScene(new RoomEnvironment(), .04).texture;
scene.environmentIntensity = .55;
const cam = new THREE.PerspectiveCamera(30, 1, .1, 50);
const sun = new THREE.DirectionalLight(0xffffff, 2); sun.position.set(3, 7, 5); sun.castShadow = true;
Object.assign(sun.shadow.camera, { left: -5, right: 5, top: 5, bottom: -5 }); sun.shadow.mapSize.set(1024, 1024); sun.shadow.radius = 5; scene.add(sun);
const FLOOR = -1.55;
const floor = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.ShadowMaterial({ opacity: .12 }));
floor.rotation.x = -Math.PI / 2; floor.position.y = FLOOR; floor.receiveShadow = true; scene.add(floor);
const M = (color, o = {}) => new THREE.MeshStandardMaterial({ color, roughness: .45, ...o });
function add(parent, geo, mat, x, y, z, shadow = true) { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = shadow; parent.add(m); return m; }
const stone = M(0xb9bec6, { roughness: .9 }), wood = M(0x9a6a37, { roughness: .8 }), rock = M(0x8d8478, { roughness: 1 }), iron = M(0x2a2d33, { metalness: .8, roughness: .35 }), black = M(0x16171a, { roughness: .35, metalness: .7 }), rope = M(0x6e5433, { roughness: 1 });
const clamp01 = (x) => Math.min(1, Math.max(0, x)), ease = (x) => { x = clamp01(x); return x * x * (3 - 2 * x); };
const shuffle = (a) => { a = [...a]; for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };

// ---- him, and her
const vil = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ transparent: true, alphaTest: .03, toneMapped: false, side: THREE.DoubleSide }));
scene.add(vil);
const faces = {};
function loadImg(src) { return new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; }); }
for (const k of ['taunting', 'hurt', 'defeated']) {
  const src = opts.art[k] || opts.art.taunting; if (!src) continue;
  const cut = opts.art[k] ? (opts.art3d || {})[k] : (opts.art3d || {}).taunting;
  Promise.all([loadImg(src), cut && cut.mask ? loadImg(cut.mask).catch(() => null) : null]).then(([im, mask]) => {
    if (dead) return;
    const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const x = c.getContext('2d');
    if (mask) {
      x.drawImage(mask, 0, 0, c.width, c.height);
      const m = x.getImageData(0, 0, c.width, c.height);
      x.drawImage(im, 0, 0);
      const d = x.getImageData(0, 0, c.width, c.height);
      for (let i = 0; i < d.data.length; i += 4) d.data[i + 3] = m.data[i];
      x.putImageData(d, 0, 0);
    } else {      // no cut-out yet: his picture, with soft edges
      x.drawImage(im, 0, 0);
      x.globalCompositeOperation = 'destination-in';
      x.translate(c.width / 2, c.height / 2); x.scale(c.width / 2, c.height / 2);
      const gr = x.createRadialGradient(0, 0, .55, 0, 0, 1); gr.addColorStop(0, '#000'); gr.addColorStop(1, '#0000');
      x.fillStyle = gr; x.fillRect(-1, -1, 2, 2);
    }
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    faces[k] = { t, ar: im.width / im.height };
  }).catch(() => {});
}
function showVillain(st, x, y, z, h, rot = 0) {
  const f = faces[st] || faces.taunting; vil.visible = !!f; if (!f) return;
  if (vil.material.map !== f.t) { vil.material.map = f.t; vil.material.needsUpdate = true; }
  const w = Math.min(h * f.ar, h * 1.15);
  vil.scale.set(w, w / f.ar, 1); vil.position.set(x, y + w / f.ar / 2, z); vil.rotation.z = rot;
}
const hero = { root: new THREE.Group(), mx: null, acts: {}, cur: null, name: '' };
scene.add(hero.root);
hero.act = (n, once) => {
  if (hero.name === n || !hero.acts[n]) return; hero.name = n;
  const a = hero.acts[n]; a.reset(); a.setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat); a.clampWhenFinished = !!once; a.play();
  if (hero.cur && hero.cur !== a) hero.cur.crossFadeTo(a, .2, false); hero.cur = a;
};
new GLTFLoader().parseAsync(Uint8Array.from(atob(HERO), (c) => c.charCodeAt(0)).buffer, '').then((gl) => {
  if (dead) return;
  const m = gl.scene; m.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.frustumCulled = false; } });
  const bb = new THREE.Box3().setFromObject(m); m.scale.setScalar(.95 / (bb.max.y - bb.min.y));
  hero.root.add(m); hero.mx = new THREE.AnimationMixer(m);
  gl.animations.forEach((a) => { hero.acts[a.name] = hero.mx.clipAction(a); });
  hero.name = ''; hero.act('Idle');
});
function tube(parent, pts, color, r = .03) { return add(parent, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts.map((p) => new V3(...p))), 40, r, 8), M(color), 0, 0, 0); }

let L = 1, lives = 3, g = {}, endAt = -1;
const grp = { 1: new THREE.Group(), 2: new THREE.Group(), 3: new THREE.Group() };
Object.values(grp).forEach((x) => scene.add(x));

const set = () => Math.min(2, Math.max(0, 3 - lives));      // one set of words per life
function label(text, w, h, on) {
  const c = document.createElement('canvas'); c.width = Math.round(w * 400); c.height = Math.round(h * 400);
  const x = c.getContext('2d');
  x.beginPath(); x.roundRect(7, 7, c.width - 14, c.height - 14, 32); x.fillStyle = on ? '#ffe3e3' : '#fff8e6'; x.fill(); x.lineWidth = on ? 14 : 7; x.strokeStyle = on ? '#c01822' : '#2b2118'; x.stroke();
  x.fillStyle = '#2b2118'; x.textAlign = 'center'; x.textBaseline = 'middle';
  let size = 60, lines;
  do {
    size -= 2; x.font = `600 ${size}px system-ui,sans-serif`; lines = [''];
    for (const word of text.split(' ')) { const t = (lines[lines.length - 1] + ' ' + word).trim(); if (x.measureText(t).width > c.width - 56 && lines[lines.length - 1]) lines.push(word); else lines[lines.length - 1] = t; }
  } while (size > 30 && lines.length * size * 1.14 > c.height - 34);
  lines.forEach((t, k) => x.fillText(t, c.width / 2, c.height / 2 + (k - (lines.length - 1) / 2) * size * 1.14, c.width - 36));
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  return new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: t, transparent: true, toneMapped: false }));
}
function plate(q, text, w, h, on) {
  q.children.forEach((m) => { m.material.map.dispose(); m.material.dispose(); m.geometry.dispose(); });
  q.clear(); q.add(label(text, w, h, on));
}
const COL = [0x1d4ed8, 0xeab308, 0x16a34a, 0xdb2777, 0xf97316, 0x7c3aed];
const POS = [[-2.85, 1.3], [-2.85, .3], [-2.85, -.7], [2.85, 1.3], [2.85, .3], [2.85, -.7]];
const slots1 = POS.map(([x, y]) => { const q = new THREE.Group(); q.position.set(x, y, .2); grp[1].add(q); return q; });
const bomb = new THREE.Group(); grp[1].add(bomb);
for (const [x, z] of [[-.4, -.05], [0, -.25], [.4, -.05], [-.2, .3], [.2, .3]]) {
  add(bomb, new THREE.CylinderGeometry(.2, .2, 1.05, 32), M(0xc01822, { roughness: .6 }), x, FLOOR + .525, z);
  add(bomb, new THREE.CylinderGeometry(.205, .205, .07, 32), M(0xd9c7a0), x, FLOOR + 1.08, z);
}
for (const y of [.22, .88]) { const b = add(bomb, new THREE.CylinderGeometry(.67, .67, .12, 48, 1, true), new THREE.MeshStandardMaterial({ color: 0x16171a, metalness: .6, roughness: .4, side: THREE.DoubleSide }), 0, FLOOR + y, .04); b.scale.z = .84; }
add(bomb, new THREE.BoxGeometry(.98, .46, .14), black, 0, FLOOR + .55, .64);
const cv = document.createElement('canvas'); cv.width = 512; cv.height = 224;
const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace;
add(bomb, new THREE.PlaneGeometry(.9, .39), new THREE.MeshBasicMaterial({ map: tex, toneMapped: false }), 0, FLOOR + .55, .715, false);
let shown = '';
function display(txt, color) {
  if (shown === txt + color) return; shown = txt + color;
  const c = cv.getContext('2d'); c.fillStyle = '#070303'; c.fillRect(0, 0, 512, 224);
  c.fillStyle = color; c.shadowColor = color; c.shadowBlur = 28; c.font = `700 ${txt.length > 4 ? 130 : 168}px ui-monospace,Menlo,Consolas,monospace`;
  c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(txt, 256, 120); tex.needsUpdate = true;
}
const wires = POS.map(([x, y], i) => {
  const d = Math.sign(x), sx = x - d * 1.3, ex = d * .5, ey = FLOOR + 1.08 - (i % 3) * .2, mx = (sx + ex) / 2, my = (y + ey) / 2;
  const whole = new THREE.Group(), cut = new THREE.Group(); grp[1].add(whole, cut);
  tube(whole, [[sx, y, .2], [sx - d * .2, y, .35], [mx, my, .5], [ex, ey, .35]], COL[i], .04);
  tube(cut, [[sx, y, .2], [sx - d * .2, y, .35], [mx + d * .15, my + .22, .5]], COL[i], .04);
  tube(cut, [[mx - d * .15, my - .22, .5], [ex, ey, .35]], COL[i], .04);
  cut.visible = false; return { whole, cut };
});
const L1 = {
  time: 120,
  start() {
    const d = C.level1[set()];
    Object.assign(g, { ask: d.ask, sel: [], list: shuffle([...d.right.map((t) => ({ t, ok: true })), ...d.wrong.map((w) => ({ t: w.text, why: w.why }))]) });
    wires.forEach((w) => { w.whole.visible = true; w.cut.visible = false; });
    this.paint();
  },
  paint() { slots1.forEach((q, i) => plate(q, g.list[i].t, 2.6, .86, g.sel.includes(i))); },
  pick(i) {
    const k = g.sel.indexOf(i);
    if (k >= 0) g.sel.splice(k, 1); else if (g.sel.length < 2) g.sel.push(i); else return;
    this.paint();
  },
  go() {
    if (g.sel.length !== 2) return;
    g.sel.forEach((i) => { wires[i].whole.visible = false; wires[i].cut.visible = true; });
    const bad = g.sel.map((i) => g.list[i]).find((x) => !x.ok);
    if (!bad) win(); else lose('“' + bad.t + '” ' + bad.why);
  },
  button: () => g.sel.length === 2 ? ['Cut both wires', true] : ['Pick 2 wires', false],
  step() {},
  draw() {
    slots1.forEach((q) => { q.visible = g.state !== 'ready'; });
    display(g.state === 'won' ? 'SAFE' : fmt(), g.state === 'won' ? '#22e06b' : '#ff2a2a');
    bomb.visible = !(g.state === 'lost');
    const laugh = g.state === 'lost' ? Math.abs(Math.sin(g.clock * 9)) * .14 : 0;
    showVillain(g.state === 'won' ? 'hurt' : 'taunting', 0, -.38 + laugh, -.5, 1.75);
    hero.root.position.set(-.9, FLOOR, 1.35); hero.root.rotation.y = Math.PI / 2 * .8;
    hero.act(g.state === 'lost' ? 'Hit_A' : g.state === 'won' ? 'Cheer' : 'Idle', g.state === 'lost');
  },
  badge: () => g.ask + '\nSix students answered. Only two are right. Cut their wires.',
  tap(ray) {
    const p = new V3(); ray.ray.intersectPlane(new THREE.Plane(new V3(0, 0, 1), -.2), p);
    const i = POS.findIndex(([x, y]) => Math.abs(p.x - x) < 1.38 && Math.abs(p.y - y) < .48);
    if (i >= 0) this.pick(i);
  },
};

// ================= level 2: bring the bridge down while he's on it
const PX2 = [-1.9, -1.14, -.38, .38, 1.14, 1.9], BED = FLOOR - .15, DECK = .62, TOP = .5;
const river = grp[2];
add(river, new THREE.BoxGeometry(2, DECK - BED, 1.5), rock, -3.3, (DECK + BED) / 2, 0);
add(river, new THREE.BoxGeometry(2, DECK - BED, 1.5), rock, 3.3, (DECK + BED) / 2, 0);
add(river, new THREE.BoxGeometry(4.6, .12, 1.5), rock, 0, BED - .06, 0);
add(river, new THREE.BoxGeometry(4.6, TOP - BED, .1), new THREE.MeshBasicMaterial({ color: 0x8fd3f0, transparent: true, opacity: .3, depthWrite: false }), 0, (TOP + BED) / 2, -.4, false);
const pillars = PX2.map((x, i) => {
  const p = new THREE.Group(); p.position.set(x, BED, 0); river.add(p);
  add(p, new THREE.BoxGeometry(.3, DECK - BED - .1, .5), stone, 0, (DECK - BED - .1) / 2, 0);
  const sign = new THREE.Group(); sign.position.set(0, i % 2 ? .62 : 1.45, .8); p.add(sign);
  return { g: p, sign };
});
const slabs = [...Array(10)].map((_, k) => add(river, new THREE.BoxGeometry(.455, .13, 1), wood, -2.075 + k * .46, DECK, 0));
for (let k = 0; k <= 4; k++) slabs.length && add(river, new THREE.CylinderGeometry(.001, .001, .01, 4), rope, 0, -9, 0, false);
const ball = add(river, new THREE.DodecahedronGeometry(.19, 0), iron, 0, 0, 1); ball.visible = false;
const L2 = {
  time: 120,
  start() {
    const all = shuffle(C.level2[set()].claims.map((c) => ({ t: c.text, ok: c.true, why: c.why })));
    Object.assign(g, { ans: all, weak: all.flatMap((a, i) => a.ok ? [] : [i]), sel: [], volley: -1, lt: 0, fall: -1, fx: 2.35 });
    this.paint();
  },
  paint() { pillars.forEach((p, i) => plate(p.sign, g.ans[i].t, 1.46, .78, g.sel.includes(i))); },
  pick(i) {
    if (g.volley >= 0 || g.fall >= 0) return;
    const k = g.sel.indexOf(i);
    if (k >= 0) g.sel.splice(k, 1); else g.sel.push(i);
    this.paint();
  },
  go() { if (g.sel.length && g.volley < 0) g.volley = 0; },
  button: () => g.sel.length ? ['Fire at ' + g.sel.length, g.volley < 0] : ['Pick your targets', false],
  step(dt) {
    g.lt += dt; g.fx = 2.35 - clamp01(g.lt / this.time) * 4.2;
    if (g.volley >= 0) { g.volley += dt; if (g.volley >= .7) {
      g.volley = -1;
      const spared = g.weak.find((i) => !g.sel.includes(i)), good = g.sel.find((i) => g.ans[i].ok);
      if (spared === undefined && good === undefined) { g.fall = 0; win(); }
      else if (good !== undefined) lose('You hit “' + g.ans[good].t + '” That one’s true. ' + g.ans[good].why);
      else lose('You missed a lie: “' + g.ans[spared].t + '” ' + g.ans[spared].why);
    } }
  },
  draw(dt) {
    if (g.fall >= 0) g.fall += dt;
    const f = Math.max(0, g.fall);
    pillars.forEach((p, i) => { const down = g.fall >= 0 && g.weak.includes(i); p.sign.visible = g.state !== 'ready' && g.fall < 0; p.g.rotation.z += ((down ? .5 + Math.min(.6, f) : 0) - p.g.rotation.z) * Math.min(1, dt * 8); });
    slabs.forEach((s, k) => { const d = Math.max(0, f - .25 - Math.abs(k - 4.5) * .06); s.position.y = Math.max(BED + .2, DECK - 2.6 * d * d); s.rotation.z = Math.min(1, d * 2) * (k % 2 ? .7 : -.6); });
    ball.visible = g.volley >= 0;
    if (g.volley >= 0) { const k = g.volley / .7, x1 = PX2[g.sel[0]]; ball.position.set(-3 + (x1 + 3) * k, DECK + 1 + (-.3 - DECK - 1) * k + Math.sin(k * Math.PI) * 1.2, 1); }
    if (g.fall >= 0) { const d = Math.max(0, f - .5); showVillain(f < 1.3 ? 'hurt' : 'defeated', g.fx, Math.max(TOP - .35, DECK + .07 - 2.2 * d * d), .72, f < 1.3 ? 1.55 : 1.15, Math.min(1.2, d * 1.6)); }
    else { const laugh = g.state === 'lost' ? Math.abs(Math.sin(g.clock * 9)) * .12 : Math.abs(Math.sin(g.clock * 3)) * .05; showVillain('taunting', g.state === 'ready' ? 2.35 : g.fx, DECK + .07 + laugh, 0, 1.55); }
    hero.root.position.set(-2.85, DECK, .5); hero.root.rotation.y = Math.PI / 2;
    const throwing = g.volley >= 0;
    hero.act(g.state === 'won' ? 'Cheer' : throwing ? 'Throw' : g.state === 'lost' ? 'Hit_A' : 'Idle', g.state !== 'won' && (throwing || g.state === 'lost'));
  },
  badge: () => 'Some of these are lies. Hit every one that’s false, and none that are true. One shot.',
  tap(ray) {
    const p = new V3(); ray.ray.intersectPlane(new THREE.Plane(new V3(0, 0, 1), -.8), p);
    if (p.y > DECK - .02) return;
    let best = -1, bd = 1e9; PX2.forEach((x, i) => { const d = Math.hypot((p.x - x) * .6, p.y - (BED + (i % 2 ? .62 : 1.45))); if (d < bd) { bd = d; best = i; } });
    if (best >= 0 && bd < .6) this.pick(best);
  },
};

// ================= level 3: unlock the drawbridge
const CX = 1.55, castle = grp[3];
add(castle, new THREE.BoxGeometry(.32, 2.55, 1.3), stone, CX + .16, FLOOR + 1.275, -.25);
add(castle, new THREE.BoxGeometry(.32, 2.55, 1.3), stone, CX + 1.44, FLOOR + 1.275, -.25);
add(castle, new THREE.BoxGeometry(1.6, 1.05, 1.3), stone, CX + .8, FLOOR + 2.025, -.25);
for (let i = 0; i < 4; i++) add(castle, new THREE.BoxGeometry(.26, .25, .22), stone, CX + .15 + i * .433, FLOOR + 2.67, .29);
add(castle, new THREE.PlaneGeometry(.97, 1.5), new THREE.MeshBasicMaterial({ color: 0x1b1430 }), CX + .8, FLOOR + .75, .2, false);
add(castle, new THREE.PlaneGeometry(1.35, 1.5), new THREE.MeshBasicMaterial({ color: 0x7cc7ea, transparent: true, opacity: .7 }), CX - .675, FLOOR + .012, .3, false).rotation.x = -Math.PI / 2;
const draw3 = new THREE.Group(); draw3.position.set(CX, FLOOR + .04, .3); castle.add(draw3);
for (let j = 0; j < 7; j++) add(draw3, new THREE.BoxGeometry(.19, .09, .95), wood, -.105 - j * .205, 0, 0);
const chains = [-.42, .42].map((z) => add(castle, new THREE.CylinderGeometry(.022, .022, 1, 8), iron, 0, 0, .3 + z));
const lockG = new THREE.Group(); lockG.position.set(-.55, FLOOR, .6); castle.add(lockG);
const gold = M(0xd9a520, { metalness: .9, roughness: .25 });
add(lockG, new THREE.BoxGeometry(.62, .56, .26), gold, 0, .72, 0);
const shackle = add(lockG, new THREE.TorusGeometry(.21, .055, 12, 32, Math.PI), M(0xaab2bb, { metalness: 1, roughness: .2 }), 0, 1, 0);
add(lockG, new THREE.BoxGeometry(.8, .44, .5), stone, 0, .22, 0);
const fix = $('.vg-fix');
fix.addEventListener('input', () => { g.typed = fix.value; });
fix.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); L3.go(); } });
let bridgeDown = 0;
const tidy = (t) => String(t).toLowerCase().replace(/[’']/g, '').replace(/[^\p{L}\p{N}.%/+\-]+/gu, ' ').trim().replace(/\.+$/, '');
const same = (a, b) => tidy(a) === tidy(b) || (/^-?[\d.]+$/.test(tidy(a)) && /^-?[\d.]+$/.test(tidy(b)) && Number(tidy(a)) === Number(tidy(b)));
const L3 = {
  time: 100,
  start() {
    const q = C.level3[set()];
    Object.assign(g, { q, typed: '' }); fix.value = '';
    $('.vg-paper q').textContent = '“' + q.wrote + '”';
    $('.vg-pre').textContent = q.before || ''; $('.vg-post').textContent = q.after || '';
  },
  step() {},
  go() {
    if (g.state !== 'play') return;
    const t = (g.typed || '').trim();
    if (!t) return;
    fix.blur();
    if (g.q.accept.some((a) => same(a, t.replace(/(\d),(\d)/g, '$1.$2')) || same(a, t))) win();
    else lose(g.q.why);
  },
  button: () => ['Unlock', !!(g.typed || '').trim()],
  draw(dt) {
    bridgeDown += ((g.state === 'won' ? 1 : 0) - bridgeDown) * Math.min(1, dt * 2.5);
    if (g.state === 'ready') bridgeDown = 0;
    draw3.rotation.z = -Math.PI / 2 * (1 - bridgeDown);
    $('.vg-lock').style.visibility = g.state === 'won' ? 'hidden' : '';
    shackle.position.y += ((g.state === 'won' ? 1.22 : 1) - shackle.position.y) * Math.min(1, dt * 6);
    const a = -draw3.rotation.z, tip = new V3(CX - 1.35 * Math.cos(a), FLOOR + .04 + 1.35 * Math.sin(a), 0), top = new V3(CX + .02, FLOOR + 1.95, 0);
    chains.forEach((c) => { const v = tip.clone().sub(top), z = c.position.z; c.scale.y = Math.max(.01, v.length()); c.position.copy(top).add(tip).multiplyScalar(.5).setZ(z); c.quaternion.setFromUnitVectors(new V3(0, 1, 0), v.normalize()); });
    const laugh = g.state === 'lost' ? Math.abs(Math.sin(g.clock * 9)) * .12 : 0;
    showVillain(g.state === 'won' ? 'defeated' : 'taunting', CX + .8, FLOOR + 2.55 + laugh, -.25, g.state === 'won' ? 1.15 : 1.4);
    const p = hero.root.position, to = g.state === 'won' && bridgeDown > .9 ? CX + .8 : -1.25;
    if (g.state === 'ready') p.x = -1.25;
    const dx = to - p.x; p.y = FLOOR + .08; p.z = .65;
    if (Math.abs(dx) > .03) { p.x += Math.sign(dx) * Math.min(Math.abs(dx), dt * 1.7); hero.root.rotation.y = Math.PI / 2; hero.act('Running_A'); }
    else { hero.root.rotation.y = Math.PI / 2 * .7; hero.act(g.state === 'won' ? 'Cheer' : g.state === 'lost' ? 'Hit_A' : 'Idle', g.state === 'lost'); }
  },
  badge: () => 'This one believed him. Fix it.',
  tap() {},
};

const LV = { 1: L1, 2: L2, 3: L3 };
const fmt = () => { const s = Math.ceil(Math.max(0, LV[L].time - (g.t || 0))); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
const INTRO = {
  1: ['Cut the wires', 'Six students had a go. Four of them fell for him. Find the two who didn’t.', 'Tap two answers, then cut.'],
  2: ['Drop him', 'He’s telling you six things on his way over. Some are lies. Find all the lies. You get one shot.', 'Tap the lies, then fire.'],
  3: ['Unlock it', 'No choices this time. A student fell for him. Work out what it should have been.', ''],
};
const DONE = { 1: ['Defused', C.lesson, 'Level 2', 1800], 2: ['He’s in the river', 'He’ll climb out at his castle. One more.', 'Level 3', 3800], 3: ['Caught!', C.lesson, 'Finish', 3400] };
let saving = Promise.resolve();
function hearts() { $('.vg-lives').textContent = '❤'.repeat(lives) + '♡'.repeat(3 - lives); }
function over(title, line, btn) { $('.vg-over h2').textContent = title; $('.vg-over p').textContent = line; $('.vg-over button').textContent = btn; $('.vg-over').hidden = false; }
function win() { g.state = 'won'; endAt = DONE[L][3] / 1000; if (L < 3) saving = Promise.resolve(opts.onLevel(L)); }
function lose(why) { g.state = 'lost'; g.why = why; lives = Math.max(0, lives - 1); hearts(); saving = Promise.resolve(opts.onMiss()); endAt = 1.6; if (L === 1) explode(); }
const bits = [];
for (let i = 0; i < 120; i++) { const m = add(scene, new THREE.IcosahedronGeometry(.05 + Math.random() * .09, 0), M(i % 3 ? 0x6b431b : i % 2 ? 0xff7a18 : 0xc01822), 0, 0, 0); m.visible = false; bits.push({ m, v: new V3() }); }
const flash = add(scene, new THREE.SphereGeometry(1, 32, 16), new THREE.MeshBasicMaterial({ color: 0xffa31a, transparent: true, depthWrite: false }), 0, -.9, .3, false); flash.visible = false;
let bang = -1;
function explode() {
  bang = 0; flash.visible = true;
  for (const b of bits) { b.m.visible = true; b.m.position.set(Math.random() - .5, -1.2 + Math.random() * .8, .3); b.v.set(Math.random() - .5, Math.random() * .9 + .1, Math.random() - .2).multiplyScalar(5 + Math.random() * 6); }
}
function reset() {
  g = { state: 'ready', t: 0, clock: 0 }; endAt = -1; bang = -1; flash.visible = false; bits.forEach((b) => (b.m.visible = false));
  LV[L].start(); $('.vg-over').hidden = true;
}
function level(n, withLives = 3) {
  L = n; lives = withLives; reset(); hearts();
  for (const k in grp) grp[k].visible = +k === n;
  $('.vg-lock').hidden = n !== 3; $('.vg-go').hidden = n === 3; $('.vg-hint').textContent = INTRO[n][2];
  root.querySelectorAll('.vg-lv i').forEach((x, k) => { x.className = k + 1 === n ? 'now' : k + 1 < n ? 'done' : ''; });
  size(); over(INTRO[n][0], INTRO[n][1], 'Start');
}
$('.vg-over button').onclick = async () => {
  const b = $('.vg-over button');
  if (b.disabled) return;
  if (g.state === 'won' || (g.state === 'lost' && lives <= 0)) {
    b.disabled = true;
    try { await saving; } finally { b.disabled = false; }
    if (dead) return;
    if (g.state === 'lost') { opts.onEnd(false); return; }
    if (L === 3) { opts.onEnd(true); return; }
    level(L + 1); return;
  }
  if (g.state === 'lost') reset();
  g.state = 'play'; $('.vg-over').hidden = true;
};
$('.vg-go').onclick = () => { $('.vg-go').blur(); if (g.state === 'play') LV[L].go(); };
$('.vg-unlock').onclick = () => { if (g.state === 'play') L3.go(); };
const el = ren.domElement, ray = new THREE.Raycaster();
el.addEventListener('pointerdown', (e) => {
  if (g.state !== 'play') return;
  const r = el.getBoundingClientRect();
  ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1), cam);
  LV[L].tap(ray);
});
function size() {
  const w = holder.clientWidth, h = holder.clientHeight; if (!w || !h) return; ren.setSize(w, h); cam.aspect = w / h;
  const half = L === 3 ? 3.75 : L === 2 ? 3.75 : 4.3, k = Math.tan(cam.fov * Math.PI / 360);
  const d = Math.max(L === 3 ? 13 : 9.6, half / (k * cam.aspect));
  const y = L === 3 ? -.95 : L === 2 ? .35 : .15;
  cam.position.set(L === 3 ? 0 : -.1, y + .4, d); cam.lookAt(L === 3 ? 0 : -.1, y, 0); cam.updateProjectionMatrix();
}
const watcher = new ResizeObserver(() => size()); watcher.observe(holder);
function tick(dt) {
  g.clock += dt;
  if (g.state === 'play') {
    g.t += dt; LV[L].step(dt);
    if (g.state === 'play' && g.t >= LV[L].time) lose(L === 2 ? 'He made it across.' : 'Out of time.');
  } else if (g.state === 'won' || g.state === 'lost') {
    if (L === 2 && g.shot) g.shot = null;
    if (endAt > 0) { endAt -= dt; if (endAt <= 0) {
      if (g.state === 'won') { if (L === 3) root.querySelectorAll('.vg-lv i')[3].className = 'done'; over(...DONE[L].slice(0, 3)); }
      else over(L === 1 ? 'Boom' : 'Not this time', g.why, lives ? 'Try again, new ones' : 'He got away');
    } }
  }
}
function draw(dt) {
  if (hero.mx) hero.mx.update(dt);
  LV[L].draw(dt);
  if (bang >= 0) {
    bang += dt; flash.scale.setScalar(.3 + bang * 7); flash.material.opacity = Math.max(0, .9 - bang * 1.6);
    for (const b of bits) { b.v.y -= 14 * dt; b.m.position.addScaledVector(b.v, dt); if (b.m.position.y < FLOOR + .05) { b.m.position.y = FLOOR + .05; b.v.set(0, 0, 0); } }
  }
  const [bt, on] = LV[L].button(), btn = L === 3 ? $('.vg-unlock') : $('.vg-go');
  if (btn.textContent !== bt) btn.textContent = bt;
  btn.disabled = !on || g.state !== 'play';
  if (L !== 3) btn.style.visibility = g.state === 'play' ? '' : 'hidden';
  $('.vg-clock').hidden = g.state === 'ready';
  $('.vg-clock').textContent = fmt();
  $('.vg-badge').textContent = g.state === 'ready' ? '' : LV[L].badge();
  ren.render(scene, cam);
}
level(Math.min(3, Math.max(1, opts.level || 1)), Math.min(3, Math.max(1, opts.lives || 3)));
let last = performance.now();
function loop(now) {
  if (dead) return;
  const dt = Math.min(.05, (now - last) / 1000); last = now;
  tick(dt); draw(dt);
  if (!window.__manual) raf = requestAnimationFrame(loop);
}
raf = requestAnimationFrame(loop);
const api = { get g() { return g; }, get lives() { return lives; }, get L() { return L; }, LV, level, hearts,
  run(secs) { for (let t = 0; t < secs; t += 1 / 30) tick(1 / 30); },
  see(n = 1, dt = .03) { for (let i = 0; i < n; i++) draw(dt); },
  stop() {
    dead = true; cancelAnimationFrame(raf); watcher.disconnect();
    scene.traverse((o) => { o.geometry?.dispose(); [].concat(o.material || []).forEach((m) => { m.map?.dispose(); m.dispose(); }); });
    ren.dispose(); ren.forceContextLoss(); root.remove();
  } };
return api;
}
window.VillainLevels = { start, supported };
