/* 0.54.0: the 3D world behind the villain games. It only draws: the games in villains.js decide what is right and wrong,
   and tell this file what happened (good, bad, win, lose). Built into app/web/villains3d.js by build.sh. */
import * as THREE from 'three';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {EffectComposer} from 'three/examples/jsm/postprocessing/EffectComposer.js';
import {RenderPass} from 'three/examples/jsm/postprocessing/RenderPass.js';
import {UnrealBloomPass} from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import {OutputPass} from 'three/examples/jsm/postprocessing/OutputPass.js';
import HERO from './hero.glb';

let W = null;   // the running world, or null
const sm = x => x * x * (3 - 2 * x), cl = x => Math.min(1, Math.max(0, x)), lerp = THREE.MathUtils.lerp;

function supported() {
  try { const c = document.createElement('canvas'), g = c.getContext('webgl2'); if (!g) return false; g.getExtension('WEBGL_lose_context')?.loseContext(); return true; } catch (e) { return false; }
}
const image = url => new Promise((ok, no) => { const im = new Image(); im.onload = () => ok(im); im.onerror = no; im.src = url; });

/* The villain's picture as a standing relief. With a mask and depth map (made by app/core/villain3d.py) he is cut out and
   sculpted; without them he is the whole picture with soft edges and a gentle bulge, so he is never missing. */
async function pose(art, extra) {
  const im = await image(art), w = im.width, h = im.height;
  const mk = () => { const c = document.createElement('canvas'); c.width = w; c.height = h; return [c, c.getContext('2d', {willReadFrequently: true})]; };
  const [c, x] = mk(), [dc, dx] = mk();
  x.drawImage(im, 0, 0);
  const px = x.getImageData(0, 0, w, h);
  let cut = false, box = [0, 0, w, h];
  if (extra && extra.mask && extra.depth) {
    try {
      const [m, d] = await Promise.all([image(extra.mask), image(extra.depth)]);
      dx.drawImage(m, 0, 0, w, h);
      const a = dx.getImageData(0, 0, w, h).data;
      let x0 = w, y0 = h, x1 = 0, y1 = 0;
      for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
        let v = a[(j * w + i) * 4]; v = v < 70 ? 0 : v > 190 ? 255 : (v - 70) * 2.125;
        px.data[(j * w + i) * 4 + 3] = v * Math.min(1, (h - j) / (h * .08));
        if (v > 40) { if (i < x0) x0 = i; if (i > x1) x1 = i; if (j < y0) y0 = j; if (j > y1) y1 = j; }
      }
      if (x1 > x0 + 20 && y1 > y0 + 20) { box = [x0, y0, x1 - x0, y1 - y0]; cut = true; }
      dx.clearRect(0, 0, w, h); dx.drawImage(d, 0, 0, w, h);
    } catch (e) { cut = false; }
  }
  if (!cut) {
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
      const u = (i / w - .5) * 2, v = (j / h - .5) * 2, r = Math.pow(Math.abs(u) ** 2.6 + Math.abs(v) ** 2.6, 1 / 2.6);
      px.data[(j * w + i) * 4 + 3] = 255 * sm(cl((1 - r) / .28));
    }
    const g = dx.createRadialGradient(w / 2, h * .45, 0, w / 2, h * .45, w * .55);
    g.addColorStop(0, '#777'); g.addColorStop(1, '#000'); dx.fillStyle = g; dx.fillRect(0, 0, w, h);
  }
  x.putImageData(px, 0, 0);
  const crop = src => { const o = document.createElement('canvas'); o.width = box[2]; o.height = box[3]; o.getContext('2d').drawImage(src, ...box, 0, 0, box[2], box[3]); return o; };
  const t = new THREE.CanvasTexture(crop(c)); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  return {t, d: new THREE.CanvasTexture(crop(dc)), ratio: box[2] / box[3]};
}

function build(host, opts) {
  const R = new THREE.WebGLRenderer({antialias: true, powerPreference: 'high-performance'});
  R.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  R.shadowMap.enabled = true; R.shadowMap.type = THREE.PCFShadowMap;
  R.toneMapping = THREE.ACESFilmicToneMapping; R.toneMappingExposure = 1.15;
  R.domElement.className = 'vl-3d';
  host.prepend(R.domElement);
  const S = new THREE.Scene(); S.fog = new THREE.FogExp2(0x1b1638, .017);
  const C = new THREE.PerspectiveCamera(48, 16 / 10, .1, 400);
  const comp = new EffectComposer(R);
  comp.addPass(new RenderPass(S, C));
  comp.addPass(new UnrealBloomPass(new THREE.Vector2(512, 320), .55, .5, .88));
  comp.addPass(new OutputPass());
  const size = () => {
    const w = host.clientWidth || 800, h = host.clientHeight || 600;
    R.setSize(w, h, false); comp.setSize(w, h); C.aspect = w / h;
    const side = w >= 900 ? Math.min(460, w * .42) : 0;      // the questions sit on the right, or along the bottom
    if (side) { C.fov = 50; C.setViewOffset(w, h, side / 2, 0, w, h); } else { C.fov = 66; C.setViewOffset(w, h, 0, h * .22, w, h); }
    C.updateProjectionMatrix();
  };
  const ro = new ResizeObserver(size); ro.observe(host); size();

  let seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  const M = (c, o = {}) => new THREE.MeshStandardMaterial({color: c, roughness: .85, flatShading: true, ...o});
  const glow = (r, g, b) => new THREE.MeshBasicMaterial({color: new THREE.Color(r, g, b)});
  const mesh = (geo, mat, x = 0, y = 0, z = 0, par = S) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; par.add(m); return m; };
  const G = n => { const g = new THREE.Group(); (n || S).add(g); return g; };

  S.add(new THREE.Mesh(new THREE.SphereGeometry(300, 32, 16), new THREE.ShaderMaterial({side: THREE.BackSide, fog: false,
    vertexShader: 'varying vec3 p;void main(){p=normalize(position);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: `varying vec3 p;void main(){float h=p.y;vec3 c=mix(vec3(.42,.14,.36),vec3(.02,.025,.10),smoothstep(-.02,.45,h));
      float m=max(dot(p,normalize(vec3(.22,.28,-1.))),0.);c+=vec3(1.,.75,.6)*pow(m,24.)*.55;gl_FragColor=vec4(c,1.);}`})));
  const moon = mesh(new THREE.SphereGeometry(15, 32, 24), new THREE.MeshBasicMaterial({color: new THREE.Color(2.1, 1.8, 1.5), fog: false}), 95, 88, -235); moon.castShadow = false;
  S.add(new THREE.HemisphereLight(0x8d86e8, 0x3b2040, 1.5));
  const L = new THREE.DirectionalLight(0xffd9c0, 3.1); L.position.set(14, 24, -20); L.castShadow = true;
  L.shadow.mapSize.set(1024, 1024); Object.assign(L.shadow.camera, {left: -22, right: 22, top: 22, bottom: -22, near: 1, far: 80}); L.shadow.bias = -.0004; S.add(L);
  const rim = new THREE.DirectionalLight(0x6aa8ff, 1.6); rim.position.set(-12, 9, 18); S.add(rim);

  const WU = {t: {value: 0}};
  const water = new THREE.Mesh(new THREE.PlaneGeometry(220, 15, 160, 24).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({uniforms: WU,
    vertexShader: `uniform float t;varying vec3 w;void main(){vec3 q=position;q.y+=sin(q.x*.9+t*2.)*.09+sin(q.x*.37+q.z*1.3+t*1.3)*.13;
      vec4 m=modelMatrix*vec4(q,1.);w=m.xyz;gl_Position=projectionMatrix*viewMatrix*m;}`,
    fragmentShader: `uniform float t;varying vec3 w;
      vec3 nrm(vec2 p){vec2 g=vec2(0.);vec2 d[5];d[0]=vec2(1.,.3);d[1]=vec2(.6,-.8);d[2]=vec2(.2,1.);d[3]=vec2(-.7,.6);d[4]=vec2(.9,.9);
      float f=1.1,a=.10;for(int i=0;i<5;i++){g+=d[i]*a*cos(dot(d[i],p)*f+t*(1.6+float(i)*.5));f*=1.63;a*=.72;}return normalize(vec3(-g.x,1.,-g.y));}
      void main(){vec3 n=nrm(w.xz),v=normalize(cameraPosition-w);float fr=pow(1.-max(dot(n,v),0.),3.);
      vec3 c=mix(vec3(.012,.07,.13),vec3(.30,.17,.42),fr);
      vec3 h=normalize(v+normalize(vec3(.22,.28,-1.)));c+=vec3(1.,.78,.6)*pow(max(dot(n,h),0.),260.)*1.6;
      float e=smoothstep(5.6,7.3,abs(w.z));c=mix(c,vec3(.55,.75,.9),e*(.45+.35*sin(w.x*2.+t*3.)));
      float fog=1.-exp(-pow(length(cameraPosition-w)*.017,2.));gl_FragColor=vec4(mix(c,vec3(.105,.085,.22),fog),1.);}`}));
  water.position.y = -.75; S.add(water);

  for (const s of [1, -1]) {
    mesh(new THREE.BoxGeometry(220, 5, 90), M(0x2c3b2c, {roughness: 1}), 0, -2.5, s * 52);
    for (let i = 0; i < 60; i++) { const x = (rnd() - .5) * 90, r = .35 + rnd() * .9; if (Math.abs(x) < 2.6) continue; const k = mesh(new THREE.IcosahedronGeometry(r, 0), M(0x4b4658), x, -.25, s * (7 + rnd() * .9)); k.rotation.set(rnd() * 3, rnd() * 3, rnd() * 3); k.scale.y = .65; }
    mesh(new THREE.BoxGeometry(4.2, .06, 60), M(0x6d5a4d, {roughness: 1}), 0, .03, s * 37);
    const trunk = new THREE.InstancedMesh(new THREE.CylinderGeometry(.04, .06, .3, 6).translate(0, .15, 0), M(0x3a2620), 110);
    const leaves = [0, 1, 2].map(j => new THREE.InstancedMesh(new THREE.ConeGeometry(.34 - j * .075, .46, 7).translate(0, .42 + j * .23, 0), M(j ? 0x1f4a3b : 0x183c32), 110));
    const m4 = new THREE.Matrix4();
    for (let i = 0; i < 110; i++) {
      let x = (rnd() - .5) * 150, z = s * (10 + rnd() * 75); if (Math.abs(x) < 6.5) x += Math.sign(x || 1) * 7;
      if (s > 0 && z < 34 && Math.abs(x) < 19) x = (x < 0 ? -1 : 1) * (19 + rnd() * 40);
      const h = 2.6 + rnd() * 3.6; m4.makeScale(h, h, h).setPosition(x, 0, z);
      trunk.setMatrixAt(i, m4); leaves.forEach(l => l.setMatrixAt(i, m4));
    }
    S.add(trunk, ...leaves);
    for (const x of (s > 0 ? [-7, 7] : [-2.7, 2.7])) {
      mesh(new THREE.CylinderGeometry(.09, .12, 2.4, 6), M(0x241a1a), x, 1.2, s * 8.6);
      mesh(new THREE.OctahedronGeometry(.28), glow(4, 1.9, .5), x, 2.55, s * 8.6);
      const p = new THREE.PointLight(0xff9a3c, 26, 12, 2); p.position.set(x, 2.6, s * 8.6); S.add(p);
    }
  }
  for (let i = 0; i < 26; i++) { const h = 25 + rnd() * 55, m = mesh(new THREE.ConeGeometry(h * (.7 + rnd() * .5), h, 5), M(0x2a2148), (rnd() - .5) * 460, h / 2 - 6, -150 - rnd() * 90); m.castShadow = false; m.rotation.y = rnd() * 3; }

  const dotTex = (() => { const c = document.createElement('canvas'); c.width = c.height = 64; const x = c.getContext('2d'), g = x.createRadialGradient(32, 32, 0, 32, 32, 32); g.addColorStop(0, '#fff'); g.addColorStop(.3, 'rgba(255,255,255,.5)'); g.addColorStop(1, 'rgba(255,255,255,0)'); x.fillStyle = g; x.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); })();
  const FN = 110, fp = new Float32Array(FN * 3), fs = [];
  for (let i = 0; i < FN; i++) fs.push([(rnd() - .5) * 44, .4 + rnd() * 5, (rnd() - .5) * 46, rnd() * 6]);
  const fg = new THREE.BufferGeometry(); fg.setAttribute('position', new THREE.BufferAttribute(fp, 3));
  S.add(new THREE.Points(fg, new THREE.PointsMaterial({color: new THREE.Color(3, 2.4, .7), size: .22, map: dotTex, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending})));

  const PN = 500, pp = new Float32Array(PN * 3).fill(-999), pc = new Float32Array(PN * 3), pv = [];
  for (let i = 0; i < PN; i++) pv.push({life: 0});
  const pg = new THREE.BufferGeometry(); pg.setAttribute('position', new THREE.BufferAttribute(pp, 3)); pg.setAttribute('color', new THREE.BufferAttribute(pc, 3));
  const parts = new THREE.Points(pg, new THREE.PointsMaterial({vertexColors: true, size: .34, map: dotTex, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending}));
  parts.frustumCulled = false; S.add(parts);
  let pi = 0;
  const burst = (x, y, z, col, n = 120, power = 6) => {
    const c = new THREE.Color(col);
    for (let i = 0; i < n; i++) { const k = pi++ % PN, a = Math.random() * 6.28, b = Math.random() * 3.14, v = power * (.3 + Math.random() * .7);
      pv[k] = {life: .6 + Math.random() * .9, x, y, z, a: Math.cos(a) * Math.sin(b) * v, b: Math.abs(Math.cos(b)) * v + 1, c: Math.sin(a) * Math.sin(b) * v}; pc.set([c.r, c.g, c.b], k * 3); }
    pg.attributes.color.needsUpdate = true;
  };

  let ac = null;
  const tone = (f, d, type = 'sine', to = f, v = .05) => { try { ac = ac || new AudioContext(); const o = ac.createOscillator(), g = ac.createGain(); o.type = type; o.frequency.setValueAtTime(f, ac.currentTime); o.frequency.exponentialRampToValueAtTime(to, ac.currentTime + d); g.gain.setValueAtTime(v, ac.currentTime); g.gain.exponentialRampToValueAtTime(.001, ac.currentTime + d); o.connect(g); g.connect(ac.destination); o.start(); o.stop(ac.currentTime + d); } catch (e) { /* no sound */ } };

  // tweens: play(seconds, k => ..., then)
  const tw = [];
  const play = (dur, f, then) => tw.push({t: 0, dur, f, then});
  let shake = 0;
  const boom = (x, y, z) => { burst(x, y, z, 0xff7a18, 220, 9); burst(x, y, z, 0xffe08a, 120, 6); shake = .8; tone(140, 1, 'sawtooth', 30, .09); };

  // the villain
  const vil = {root: G(), poses: {}, mode: 'idle', t: 0};
  const vmat = new THREE.MeshStandardMaterial({transparent: true, alphaTest: .2, side: THREE.DoubleSide, color: 0xcfc8dc, emissive: 0xffffff, emissiveIntensity: .5, roughness: .75, displacementScale: 1.25, fog: false});
  const vpl = new THREE.Mesh(new THREE.PlaneGeometry(1, 1, 140, 140).translate(0, .5, 0), vmat); vpl.visible = false; vil.root.add(vpl);
  const aura = new THREE.Mesh(new THREE.CircleGeometry(2, 48).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({color: 0x7dff5a, map: dotTex, transparent: true, opacity: .5, depthWrite: false, blending: THREE.AdditiveBlending}));
  aura.position.y = .06; vil.root.add(aura);
  const HGT = {taunting: 5.9, hurt: 5.2, defeated: 3.7};
  const show = k => { const p = vil.poses[k] || vil.poses.taunting; if (!p) return; vil.k = k; vil.p = p; vmat.map = vmat.emissiveMap = p.t; vmat.displacementMap = p.d; vmat.needsUpdate = true; vpl.visible = true; };
  vil.act = m => { vil.mode = m; vil.t = 0; show(m == 'down' ? 'defeated' : m == 'hurt' ? 'hurt' : 'taunting'); };

  const hero = {root: G(), mx: null, acts: {}, cur: null};
  hero.act = (n, once) => { const a = hero.acts[n]; if (!a || hero.cur === a) return; a.reset(); a.setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat); a.clampWhenFinished = !!once; a.play(); if (hero.cur) hero.cur.crossFadeTo(a, .2, false); hero.cur = a; };
  const run = (to, dur, then) => { const p = hero.root.position, from = p.clone(); hero.act('Running_A'); play(dur, k => { p.x = lerp(from.x, to[0], k); p.z = lerp(from.z, to[2], k); p.y = to[1]; }, () => { hero.act('Idle'); then && then(); }); };
  hero.root.position.set(0, 0, 9); hero.root.rotation.y = Math.PI;
  vil.home = [3.6, 0, -10.2]; vil.root.position.set(...vil.home);

  const kit = {THREE, S, M, G, mesh, glow, burst, boom, tone, play, run, hero, vil, sm, cl, lerp, jolt: v => { shake = v; }};
  const scene = (SCENES[opts.game] || SCENES.boss)(kit);

  let cam = scene.cam || [[-1, 5.2, 19], [.5, 1, -2]];
  const cp = new THREE.Vector3(...cam[0]), ct = new THREE.Vector3(...cam[1]);
  let T = 0, last = performance.now(), raf = 0, ended = false;
  function update(d) {
    T += d; WU.t.value = T;
    for (let i = tw.length - 1; i >= 0; i--) { const q = tw[i]; q.t += d; const k = cl(q.t / q.dur); q.f && q.f(sm(k), k); if (k >= 1) { tw.splice(i, 1); q.then && q.then(); } }
    scene.tick && scene.tick(T, d);
    if (hero.mx) hero.mx.update(d);
    vil.t += d;
    if (vil.p) {
      let y = 0, r = 0;
      if (vil.mode == 'cheer') { y = Math.abs(Math.sin(vil.t * 5.5)) * .55; r = Math.sin(vil.t * 5.5) * .05; if (vil.t > 2.2) vil.act('idle'); }
      if (vil.mode == 'hurt') { r = Math.sin(vil.t * 38) * .07 * Math.exp(-vil.t * 2.2); if (vil.t > 2.6 && !ended) vil.act('idle'); }
      vpl.position.y = y; vpl.rotation.z = r;
      const h = HGT[vil.k] || 4.3, sq = vil.mode == 'idle' ? Math.sin(vil.t * 2.2) * .012 : 0;
      vpl.scale.set(h * vil.p.ratio * (1 - sq), h * (1 + sq), 1);
      vil.root.rotation.y = Math.atan2(C.position.x - vil.root.position.x, C.position.z - vil.root.position.z) + Math.sin(T * .9) * .22;
    }
    const k = 1 - Math.exp(-d * 3.5);
    cp.lerp(new THREE.Vector3(cam[0][0] + Math.sin(T * .25) * .5, cam[0][1] + Math.sin(T * .4) * .15, cam[0][2]), k);
    ct.lerp(new THREE.Vector3(...cam[1]), k);
    C.position.copy(cp);
    if (shake > 0) { C.position.x += (Math.random() - .5) * shake; C.position.y += (Math.random() - .5) * shake; shake -= d * 1.6; }
    C.lookAt(ct);
    for (let j = 0; j < FN; j++) { const f = fs[j]; fp[j * 3] = f[0] + Math.sin(T * .5 + f[3]) * 1.2; fp[j * 3 + 1] = f[1] + Math.sin(T * .9 + f[3] * 2) * .5; fp[j * 3 + 2] = f[2] + Math.cos(T * .4 + f[3]) * 1.2; }
    fg.attributes.position.needsUpdate = true;
    for (let j = 0; j < PN; j++) { const q = pv[j]; if (q.life > 0) { q.life -= d; q.b -= 12 * d; q.x += q.a * d; q.y += q.b * d; q.z += q.c * d; pp[j * 3] = q.x; pp[j * 3 + 1] = q.y; pp[j * 3 + 2] = q.z; } else pp[j * 3 + 1] = -999; }
    pg.attributes.position.needsUpdate = true;
  }
  const loop = now => { raf = requestAnimationFrame(loop); if (window.__vl3dManual) return; update(Math.min(.05, (now - last) / 1000)); last = now; comp.render(); };
  raf = requestAnimationFrame(loop);

  new GLTFLoader().parseAsync(Uint8Array.from(atob(HERO), c => c.charCodeAt(0)).buffer, '').then(g => {
    const m = g.scene; m.scale.setScalar(1.05);
    m.traverse(o => { if (/Knife|Crossbow|Throwable/.test(o.name)) o.visible = false; if (o.isMesh) { o.castShadow = true; o.frustumCulled = false; } });
    hero.root.add(m); hero.mx = new THREE.AnimationMixer(m); g.animations.forEach(a => { hero.acts[a.name] = hero.mx.clipAction(a); }); hero.act('Idle');
  }).catch(e => console.error('hero', e));
  const art = opts.art || {}, more = opts.art3d || {};
  Object.keys(HGT).forEach(k => { if (art[k]) pose(art[k], more[k]).then(p => { vil.poses[k] = p; const want = vil.mode == 'down' ? 'defeated' : vil.mode == 'hurt' ? 'hurt' : 'taunting'; if (k == want || !vil.p) show(vil.poses[want] ? want : k); }).catch(() => {}); });

  return {
    event(name, data) {
      if (ended) return;
      if (name == 'win') { ended = true; scene.win(); }
      else if (name == 'lose') { ended = true; vil.act('cheer'); hero.act('Hit_A', true); }
      else if (scene[name]) scene[name](data || {});
    },
    camera(c) { cam = c; },
    lost: f => R.domElement.addEventListener('webglcontextlost', f),
    step(s) { for (let x = 0; x < s; x += .05) update(.05); comp.render(); },
    look(a, b) { C.position.set(...a); C.lookAt(...b); comp.render(); },
    stop() { cancelAnimationFrame(raf); ro.disconnect(); try { ac && ac.close(); } catch (e) { /* closed */ }
      S.traverse(o => { o.geometry && o.geometry.dispose(); [].concat(o.material || []).forEach(m => m.dispose()); });
      comp.dispose(); R.dispose(); R.forceContextLoss(); R.domElement.remove(); },
  };
}

/* One scene per game. Each gets the kit and returns what to do on good(), bad() and win(). */
const SCENES = {
  imposters(k) {   // Defuse: a bomb in front of her, fuse burning
    const {THREE, M, G, mesh, glow, hero, vil} = k;
    hero.root.position.set(-2.2, 0, 10);
    const b = G(); b.position.set(.2, 0, 10.2);
    mesh(new THREE.CylinderGeometry(1, 1.15, .7, 8), M(0x3a3a48), 0, .35, 0, b);
    for (let i = 0; i < 5; i++) mesh(new THREE.CylinderGeometry(.24, .24, 1.9, 16), M(0xb8262e), (i - 2) * .47, 1.65, -Math.abs(i - 2) * .12, b);
    mesh(new THREE.BoxGeometry(2.55, .22, 1), M(0x17131c), 0, 1.15, -.1, b); mesh(new THREE.BoxGeometry(2.55, .22, 1), M(0x17131c), 0, 2.2, -.1, b);
    mesh(new THREE.BoxGeometry(1.3, .72, .35), M(0x0d0b12), 0, 1.68, .42, b);
    const led = glow(5, .25, .2); mesh(new THREE.BoxGeometry(1.08, .5, .05), led, 0, 1.68, .62, b);
    const spark = mesh(new THREE.SphereGeometry(.16, 12, 8), glow(6, 3.5, .6), 0, 3.1, 0, b);
    mesh(new THREE.CylinderGeometry(.04, .04, .9, 6), M(0x8a7a5a), 0, 2.75, 0, b);
    let dead = 0;
    return {
      cam: [[-2.5, 4.6, 19], [.5, 1.6, 2]],
      tick(T) { spark.visible = T > dead && Math.random() > .2; spark.scale.setScalar(.8 + Math.random() * .7); led.color.setRGB(T > dead ? 3.5 + Math.sin(T * 6) * 2 : .2, T > dead ? .25 : 4.5, .2); this.T = T; },
      good() { dead = this.T + 1.2; k.burst(.2, 3, 10.2, 0x3dff8a, 90, 4); k.tone(520, .5, 'triangle', 1100); vil.act('hurt'); },
      bad() { k.boom(.2, 2.2, 10.2); hero.act('Hit_A', true); vil.act('cheer'); k.play(.55, q => { b.scale.setScalar(.01 + q); }, () => hero.act('Idle')); },
      win() { dead = 1e9; const p = b.position, f = p.clone(); hero.act('Throw', true);
        k.play(1.25, (e, q) => { p.set(k.lerp(f.x, 3.4, q), Math.sin(q * Math.PI) * 6, k.lerp(f.z, -9.6, q)); b.rotation.x = q * 9; },
          () => { b.visible = false; k.boom(3.6, 1.5, -10); vil.act('down'); hero.act('Cheer'); }); },
    };
  },
  duel(k) {        // Collapse: she lays the bridge, two planks a round
    const {THREE, M, G, mesh, hero, vil} = k;
    hero.root.position.set(0, 0, 8.4);
    const N = 6, L = 14.6 / N, planks = [];
    for (const x of [-1.75, 1.75]) for (const z of [7.3, -7.3]) mesh(new THREE.CylinderGeometry(.18, .22, 2.6, 8), M(0x4f3019), x, 1.2, z);
    for (const x of [-1.75, 1.75]) mesh(new THREE.CylinderGeometry(.05, .05, 14.6, 6).rotateX(Math.PI / 2), M(0xc9a66b), x, 1.5, 0);
    for (let i = 0; i < N; i++) {
      const z = 7.3 - L * (i + .5);
      mesh(new THREE.BoxGeometry(3.2, .12, L * .86), new THREE.MeshBasicMaterial({color: 0x9d7bff, transparent: true, opacity: .16, depthWrite: false}), 0, 0, z).castShadow = false;
      const p = mesh(new THREE.BoxGeometry(3.3, .26, L * .9), M(0x9a6638), 0, -9, z); p.visible = false; planks.push(p);
    }
    let laid = 0, rounds = 0;
    const lay = (i, fail) => { const p = planks[i]; p.visible = true; p.rotation.set(0, 0, 0); p.position.x = 0;
      k.play(.7, e => { p.position.y = k.lerp(6, .1, e); p.rotation.y = (1 - e) * 2.5; }, () => {
        k.tone(220, .25, 'square', 110, .04);
        if (fail) k.play(.9, (e, q) => { p.position.y = .1 - q * q * 5; p.rotation.z = q * 1.6; }, () => { p.visible = false; k.burst(0, -.3, p.position.z, 0x9fdcff, 120, 6); }); }); };
    return {
      cam: [[-5.5, 5.6, 19], [.3, .8, -1]],
      good() { rounds++; const to = Math.min(N, rounds * 2);
        for (let i = laid; i < to; i++) k.play(.35 * (i - laid) + .01, null, () => lay(i));
        laid = to; vil.act('hurt'); k.play(1.05, null, () => k.run([0, .25, laid == N ? -8.6 : 7.3 - L * (laid - .5)], 1.1)); },
      bad() { if (laid < N) lay(laid, true); vil.act('cheer'); k.jolt(.35); },
      win() { k.play(1.2, null, () => k.run([0, 0, -8.8], .8, () => { hero.act('Cheer'); vil.act('down'); k.burst(...[vil.home[0], 2, vil.home[2]], 0xffe08a, 180, 7); })); },
    };
  },
  escape(k) {      // the gate between her and the villain
    const {THREE, M, G, mesh, glow, hero, vil} = k;
    hero.root.position.set(0, 0, -7.9);
    vil.home = [2.6, 0, -15.5]; vil.root.position.set(...vil.home);
    const gate = G(); gate.position.set(0, 0, -10.6);
    for (const x of [-2.6, 2.6]) mesh(new THREE.BoxGeometry(.9, 6.2, .9), M(0x4b4658), x, 3.1, -10.6);
    mesh(new THREE.BoxGeometry(6.1, .9, .9), M(0x4b4658), 0, 6.3, -10.6);
    for (let i = 0; i < 7; i++) mesh(new THREE.CylinderGeometry(.09, .09, 5.7, 8), M(0x9aa0ab, {metalness: .8, roughness: .35}), -1.95 + i * .65, 2.85, 0, gate);
    for (const y of [1.6, 3.9]) mesh(new THREE.BoxGeometry(4.4, .16, .16), M(0x9aa0ab, {metalness: .8, roughness: .35}), 0, y, 0, gate);
    const lamp = glow(5, .3, .2); mesh(new THREE.SphereGeometry(.34, 24, 16), lamp, 0, 7.1, -10.6);
    return {
      cam: [[-4.6, 4.3, 3.5], [.7, 2.2, -12]],
      good() {},
      bad() { k.burst(0, 3, -10.3, 0x8fd8ff, 200, 7); k.tone(900, .5, 'sawtooth', 90, .06); k.jolt(.55); hero.act('Hit_A', true); vil.act('cheer'); k.play(.9, null, () => hero.act('Idle')); },
      win() { lamp.color.setRGB(.3, 4.5, 1); k.tone(120, 1.4, 'sawtooth', 320, .06);
        k.play(1.4, e => { gate.position.y = e * 5.4; }, () => k.run([.6, 0, -13.6], 1.3, () => { hero.act('Cheer'); vil.act('down'); })); },
    };
  },
  interrogation(k) {   // three lanterns over the water: break the lie, then fire the proof
    const {THREE, M, G, mesh, glow, hero, vil} = k;
    hero.root.position.set(-1, 0, 8.6);
    const lamps = [-3.6, 0, 3.6].map((x, i) => {
      const g = G(); g.position.set(x, 6.2, -1);
      mesh(new THREE.CylinderGeometry(.03, .03, 6, 6), M(0x8a8f9a), 0, 4, 0, g);
      const core = mesh(new THREE.OctahedronGeometry(.7, 1), new THREE.MeshBasicMaterial({color: new THREE.Color(.95, .5, 1.5), transparent: true, opacity: .6}), 0, 0, 0, g);
      mesh(new THREE.TorusGeometry(.92, .05, 8, 48).rotateX(Math.PI / 2), M(0x2a2233), 0, 0, 0, g);
      return {g, core, i};
    });
    const bolt = mesh(new THREE.SphereGeometry(.4, 20, 14), glow(2, 5, 6)); bolt.visible = false;
    let broken = null;
    const mend = () => { if (broken) { broken.core.visible = true; broken = null; } };
    return {
      cam: [[-3.5, 4.6, 19.5], [.4, 2.3, -3]],
      tick(T) { lamps.forEach(l => { l.g.position.y = 6.2 + Math.sin(T * 1.5 + l.i * 2) * .22; l.core.rotation.y = T * .7 + l.i; }); },
      liar() { mend(); broken = lamps[Math.random() * 3 | 0]; broken.core.visible = false; k.burst(broken.g.position.x, 6.2, -1, 0xd59bff, 200, 7); k.tone(1300, .5, 'triangle', 300); k.jolt(.3); },
      good() { bolt.visible = true; hero.act('Throw', true); const f = [-1, 1.8, 8], to = [vil.home[0], 2.4, vil.home[2]];
        k.play(.95, (e, q) => { bolt.position.set(k.lerp(f[0], to[0], q), k.lerp(f[1], to[1], q) + Math.sin(q * Math.PI) * 3.4, k.lerp(f[2], to[2], q)); },
          () => { bolt.visible = false; k.burst(...to, 0x8ff3ff, 220, 8); k.jolt(.5); k.tone(260, .7, 'sawtooth', 60, .07); vil.act('hurt'); hero.act('Idle'); mend(); }); },
      bad() { mend(); lamps.forEach(l => k.burst(l.g.position.x, 6.2, -1, 0xff4a4a, 60, 4)); k.jolt(.5); k.tone(180, .8, 'sawtooth', 50, .07); vil.act('cheer'); },
      win() { k.play(1, null, () => { vil.act('down'); hero.act('Cheer'); k.burst(vil.home[0], 2, vil.home[2], 0xffe08a, 220, 8); }); },
    };
  },
  river(k) {       // he has pulled the bridge up: each good throw lets it down a bit more
    const {THREE, M, G, mesh, glow, hero, vil} = k;
    hero.root.position.set(0, 0, 8.3);
    vil.home = [4.6, 0, -10]; vil.root.position.set(...vil.home);
    const UP = -1.36, NEED = 5;
    const leaf = G(); leaf.position.set(0, .1, -7.4); leaf.rotation.x = UP;
    mesh(new THREE.BoxGeometry(3.2, .28, 14.9), M(0x8a5a32), 0, 0, 7.45, leaf);
    for (let z = .6; z < 15; z += 1.2) mesh(new THREE.BoxGeometry(3.3, .36, .16), M(0x4f3019), 0, 0, z, leaf);
    for (const x of [-2.15, 2.15]) { mesh(new THREE.BoxGeometry(.55, 5.2, .55), M(0x4b4658), x, 2.6, -7.7); mesh(new THREE.OctahedronGeometry(.34), glow(3.5, .6, .5), x, 5.55, -7.7); }
    const KX = 5.6, KZ = 0;
    const gold = new THREE.MeshStandardMaterial({color: 0xffcf3a, metalness: .85, roughness: .25, emissive: 0xff9d00, emissiveIntensity: 1.5});
    const steel = M(0x8b98a8, {metalness: .9, roughness: .3}), wood = M(0x6b4326);
    const key = g => { const q = G(g); mesh(new THREE.TorusGeometry(.42, .14, 16, 40), gold, 0, .72, 0, q); mesh(new THREE.CylinderGeometry(.13, .13, 1.5, 16), gold, 0, -.4, 0, q); mesh(new THREE.BoxGeometry(.5, .2, .22), gold, .3, -.95, 0, q); mesh(new THREE.BoxGeometry(.38, .2, .22), gold, .25, -.6, 0, q); return q; };
    const T_ = {};     // what waits out on the water, one for each kind of question
    { const g = G(); mesh(new THREE.CylinderGeometry(1.05, 1.2, .3, 20), wood, 0, 0, 0, g); const q = key(g); q.position.y = 1.35; T_.float = {g, part: q}; }
    { const g = G(); mesh(new THREE.BoxGeometry(2.3, 1.5, 1.3), M(0x39414f, {metalness: .7}), 0, .75, 0, g);
      for (const x of [-.65, .65]) mesh(new THREE.CylinderGeometry(.14, .14, 1, 12), M(0xc87533, {metalness: .9, roughness: .3}), x, 2, 0, g);
      const lamp = glow(4, .3, .2), q = mesh(new THREE.SphereGeometry(.3, 20, 14), lamp, 0, 1.85, .2, g); T_.conduct = {g, part: q, lamp}; }
    { const g = G(); mesh(new THREE.CylinderGeometry(1.25, 1.35, .3, 20), wood, 0, 0, 0, g);
      for (let n = 0; n < 9; n++) { const a = n / 9 * 6.283; mesh(new THREE.CylinderGeometry(.06, .06, 2.6, 6), steel, Math.cos(a) * 1.1, 1.4, Math.sin(a) * 1.1, g); }
      mesh(new THREE.TorusGeometry(1.1, .09, 8, 40).rotateX(Math.PI / 2), steel, 0, 2.7, 0, g); const q = key(g); q.position.y = 1.45; q.scale.setScalar(.8); T_.magnet = {g, part: q}; }
    { const g = G(); mesh(new THREE.CylinderGeometry(1.05, 1.2, .3, 20), wood, 0, 0, 0, g); const q = G(g);
      mesh(new THREE.BoxGeometry(1.7, 1.45, .7), M(0x9a4f1f), 0, 1.05, 0, q); mesh(new THREE.TorusGeometry(.6, .17, 12, 32, Math.PI), M(0x6f3a18, {metalness: .5}), 0, 1.78, 0, q);
      T_.react = {g, part: q}; }
    for (const n in T_) { T_[n].g.position.set(KX, -.45, KZ); T_[n].g.visible = n == 'float'; T_[n].home = T_[n].part.position.clone(); }
    let kind = 'float', things = [], icons = [], got = 0, busy = false;
    const sprite = text => { const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d');
      x.font = '96px "Segoe UI Emoji","Apple Color Emoji","Noto Color Emoji",sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(text, 64, 72);
      const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return new THREE.Sprite(new THREE.SpriteMaterial({map: t})); };
    const spot = i => [-3.55 + i * 1.3, .95, 9.1];
    function set(x) {
      things.forEach(o => k.S.remove(o.g)); things = []; kind = x.kind; icons = x.icons; busy = false;
      for (const n in T_) { const t = T_[n]; t.g.visible = n == kind; t.g.position.set(KX, -.45, KZ); t.g.rotation.set(0, 0, 0); t.part.position.copy(t.home); t.part.visible = true; t.part.rotation.set(0, 0, 0); }
      T_.conduct.lamp.color.setRGB(4, .3, .2);
      icons.forEach((ic, i) => { const g = G(); g.position.set(...spot(i));
        const b = mesh(new THREE.SphereGeometry(.68, 28, 20), new THREE.MeshBasicMaterial({color: new THREE.Color(.55, .3, 1.1), transparent: true, opacity: .35, depthWrite: false}), 0, 0, 0, g); b.castShadow = false;
        const s = sprite(ic); s.scale.setScalar(1.15); g.add(s); things.push({g, i}); });
      hero.act('Idle');
    }
    const drop = () => { const f = leaf.rotation.x, to = UP * (1 - got / NEED); k.play(.9, e => { leaf.rotation.x = k.lerp(f, to, e); }); k.tone(110, .8, 'sawtooth', 50, .06); k.jolt(.3); };
    function result(o, right) {
      const t = T_[kind], p = t.part, g = o.g;
      if (kind == 'float') {
        if (right) k.play(.95, e => { g.position.set(k.lerp(2.2, KX - 1.3, e), -.25, k.lerp(3.6, KZ + .9, e)); }, () => { k.burst(KX, 1, KZ, 0x3dff8a, 140, 5); p.visible = false; k.tone(880, .5, 'square', 1600, .04); });
        else k.play(.95, (e, q) => { g.position.y = -.6 - q * 3; t.g.position.y = -.45 - q * q * 3.6; t.g.rotation.z = q * .9; }, () => { t.g.visible = false; k.burst(KX, -.3, KZ, 0x9fdcff, 200, 7); });
        return;
      }
      if (right) {
        k.burst(KX, 2, KZ, kind == 'react' ? 0x9dff3d : 0x3dff8a, 200, 6); k.tone(880, .5, 'square', 1600, .04);
        if (kind == 'conduct') T_.conduct.lamp.color.setRGB(.3, 4.5, 1);
        if (kind == 'magnet') { const f = p.position.clone(); k.play(.8, e => { p.position.set(f.x - e * 1.9, f.y + e * .9, f.z + e * 1.6); p.rotation.z = e * 3; }); }
        if (kind == 'react') k.play(.8, (e, q) => { p.position.y = t.home.y - q * q * 2.4; p.rotation.z = q * 1.4; });
        g.visible = false;
      } else {
        k.burst(KX, 1.8, KZ, kind == 'conduct' ? 0xff5030 : 0x9a9aa8, kind == 'conduct' ? 160 : 90, 4); k.tone(200, .6, 'sawtooth', 60, .06);
        const f = g.position.clone();
        k.play(.9, (e, q) => { g.position.set(f.x - q * 1.6, f.y + Math.sin(q * 2.2) * 1.6 - q * q * 4, f.z + q * 2.2); }, () => { g.visible = false; k.burst(f.x - 1.6, -.4, f.z + 2.2, 0x9fdcff, 110, 5); });
      }
    }
    return {
      cam: [[-1.2, 5.6, 20], [.6, .6, 0]],
      tick(T) {
        if (busy) return;
        things.forEach(o => { o.g.position.y = .95 + Math.sin(T * 1.8 + o.i * 2) * .09; });
        const t = T_[kind]; if (kind == 'float' && t.part.visible) { t.part.rotation.y = T * 1.2; t.g.position.y = -.45 + Math.sin(T * 1.6) * .07; }
      },
      start(x) { got = x.got || 0; leaf.rotation.x = UP * (1 - got / NEED); },
      round(x) { set(x); },
      throw(x) {
        const o = things[x.i]; if (!o) return; busy = true;
        things.forEach(q => { if (q !== o) q.g.visible = false; });
        hero.act('Throw', true);
        const f = o.g.position.clone(), to = kind == 'float' ? [2.2, -.5, 3.6] : [KX - .6, 1.9, KZ + .8];
        k.tone(380, .5, 'triangle', 800, .04);
        k.play(1.2, (e, q) => { o.g.position.set(k.lerp(f.x, to[0], q), k.lerp(f.y, to[1], q) + Math.sin(q * Math.PI) * 4, k.lerp(f.z, to[2], q)); }, () => {
          hero.act('Idle');
          if (kind == 'float') { k.burst(2.2, -.4, 3.6, 0x9fdcff, 180, 6); k.tone(150, .8, 'sawtooth', 40, .07);
            k.play(.3, (e, q) => { o.g.position.y = -.5 - q * 1.6; }, () => k.play(.55, null, () => { if (x.right) { o.g.position.y = -.25; k.burst(2.2, -.3, 3.6, 0xbfe6ff, 90, 4); } result(o, x.right); })); }
          else result(o, x.right);
        });
      },
      good() { got++; drop(); vil.act('hurt'); },
      bad() { vil.act('cheer'); },
      win() { k.play(.9, null, () => k.run([0, .25, -8.9], 2, () => { hero.act('Cheer'); vil.act('down'); k.burst(vil.home[0], 2, vil.home[2], 0xffe08a, 200, 7); })); },
    };
  },
  trap(k) {        // a cage comes down on him, one step at a time
    const {THREE, M, G, mesh, glow, hero, vil} = k;
    hero.root.position.set(-2.4, 0, 8.6);
    vil.home = [2.4, 0, -10.2]; vil.root.position.set(...vil.home);
    const cage = G(), iron = M(0xb08a2e, {metalness: .85, roughness: .3, emissive: 0x3a2900});
    for (let i = 0; i < 14; i++) { const a = i / 14 * 6.283; mesh(new THREE.CylinderGeometry(.07, .07, 5.6, 8), iron, Math.cos(a) * 2.7, 2.8, Math.sin(a) * 2.7, cage); }
    for (const y of [.15, 5.6]) mesh(new THREE.TorusGeometry(2.7, .13, 10, 48).rotateX(Math.PI / 2), iron, 0, y, 0, cage);
    mesh(new THREE.ConeGeometry(2.8, 1.4, 14, 1, true), iron, 0, 6.3, 0, cage);
    mesh(new THREE.CylinderGeometry(.04, .04, 30, 6), M(0x8a8f9a), 0, 22, 0, cage);
    const TOP = 6.4, LOW = 3.6; cage.position.set(vil.home[0], TOP, vil.home[2]);
    const to = (y, d = .7) => { const f = cage.position.y; k.play(d, e => { cage.position.y = k.lerp(f, y, e); }); };
    return {
      cam: [[-3.6, 5, 18.5], [1, 3, -6]],
      step(x) { to(k.lerp(TOP, LOW, x.at / x.of)); k.tone(300 + x.at * 140, .3, 'square', 500, .035); },
      good(x) { to(LOW, .5); k.play(.6, null, () => { k.boom(vil.home[0], .6, vil.home[2] + 2.6); to(0, .3); vil.act('hurt'); }); if (!x.last) k.play(2.3, null, () => to(TOP, .8)); },
      bad() { to(TOP, .5); k.jolt(.4); k.tone(200, .7, 'sawtooth', 60, .06); vil.act('cheer'); hero.act('Hit_A', true); k.play(.9, null, () => hero.act('Idle')); },
      win() { k.play(.7, null, () => { to(0, .3); vil.act('down'); hero.act('Cheer'); }); },
    };
  },
  boss(k) {        // a cannon and his shield
    const {THREE, M, G, mesh, glow, hero, vil} = k;
    hero.root.position.set(-2.3, 0, 9.4);
    const gun = G(); gun.position.set(0, 0, 9);
    for (const x of [-.85, .85]) mesh(new THREE.CylinderGeometry(.75, .75, .28, 18).rotateZ(Math.PI / 2), M(0x5a3a1e), x, .75, 0, gun);
    const tube = G(gun); tube.position.y = 1.2; tube.rotation.y = -.19;
    mesh(new THREE.CylinderGeometry(.5, .66, 3, 24).rotateX(Math.PI / 2), M(0x39414f, {metalness: .9, roughness: .3}), 0, 0, -.6, tube); tube.rotation.x = .34;
    const dome = mesh(new THREE.IcosahedronGeometry(3.5, 2), new THREE.MeshBasicMaterial({color: new THREE.Color(.5, 1.6, 2.6), transparent: true, opacity: .2, depthWrite: false, blending: THREE.AdditiveBlending}), vil.home[0], 2, vil.home[2]);
    const wire = mesh(new THREE.IcosahedronGeometry(3.55, 2), new THREE.MeshBasicMaterial({color: new THREE.Color(.8, 2.4, 3.4), wireframe: true, transparent: true, opacity: .35, depthWrite: false}), vil.home[0], 2, vil.home[2]);
    dome.castShadow = wire.castShadow = false;
    const ball = mesh(new THREE.SphereGeometry(.42, 20, 14), glow(6, 2.4, .5)); ball.visible = false;
    let hits = 0;
    const fire = then => { ball.visible = true; k.boom(.3, 2.2, 7.4); k.jolt(.45); hero.act('Throw', true);
      k.play(1, (e, q) => { ball.position.set(k.lerp(.3, vil.home[0], q), k.lerp(2.2, 2.4, q) + Math.sin(q * Math.PI) * 4.5, k.lerp(7.4, vil.home[2] + 3, q)); },
        () => { ball.visible = false; k.boom(vil.home[0], 2.4, vil.home[2] + 3); hero.act('Idle'); then(); }); };
    return {
      cam: [[-4.4, 5, 19.5], [.8, 1.8, -3]],
      tick(T) { dome.rotation.y = wire.rotation.y = T * .25; },
      good(x) { if (x.drawn) { k.burst(0, 2.5, 9, 0x8ff3ff, 120, 4); k.tone(520, .5, 'triangle', 1100); return; }
        fire(() => { hits++; vil.act('hurt'); dome.material.opacity = .2 * (1 - hits / (x.of || 3)); wire.material.opacity = .35 * (1 - hits / (x.of || 3)); if (hits >= (x.of || 3)) dome.visible = wire.visible = false; }); },
      bad() { k.boom(0, 2, 8.6); vil.act('cheer'); hero.act('Hit_A', true); k.play(.9, null, () => hero.act('Idle')); },
      win() { k.play(1.3, null, () => { dome.visible = wire.visible = false; vil.act('down'); hero.act('Cheer'); }); },
    };
  },
};

window.Villains3D = {
  supported,
  start(host, opts) { this.stop(); W = build(host, opts); return W; },
  event(n, d) { if (W) W.event(n, d); },
  stop() { if (W) { W.stop(); W = null; } },
  get world() { return W; },
};
