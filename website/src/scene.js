// The scale model on the front page: one rental house that becomes a street, a tower going up and
// then a city, as the page is scrolled. Every window is a home. Lit = taken, coral = reserved,
// dark glass = available; clicking one moves it on. The numbers are of this model only.
import {
  WebGLRenderer, Scene, OrthographicCamera, DirectionalLight, HemisphereLight, Mesh, InstancedMesh, Group,
  BoxGeometry, ConeGeometry, CylinderGeometry, IcosahedronGeometry, PlaneGeometry, CircleGeometry, MeshLambertMaterial, MeshBasicMaterial,
  Color, Matrix4, Vector3, Vector2, Quaternion, Raycaster, PCFSoftShadowMap, SRGBColorSpace, RingGeometry, CanvasTexture, AdditiveBlending, DoubleSide,
} from 'three'

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v))
const lerp = (a, b, t) => a + (b - a) * t
const smooth = (t) => t * t * (3 - 2 * t)
const backOut = (t) => 1 + 2.1 * Math.pow(t - 1, 3) + 1.1 * Math.pow(t - 1, 2)

// four sizes of business: how much is in view, and the light it stands in
const STAGES = [
  { view: 11.5, at: [0, 1.3, 0.5], r: 5.4, sun: '#ffd3a1', sunI: 1.5, sky: '#7fa9d6', ground: '#24505a', skyI: 1.5, dir: [9, 8, 3], night: 0.6, land: '#4b8478' },
  { view: 30, at: [-2.6, 1.6, 1.4], r: 14.4, sun: '#d6e6ff', sunI: 1.5, sky: '#7fb4d8', ground: '#1f4d58', skyI: 1.45, dir: [6, 14, 7], night: 0.8, land: '#3f7a72' },
  { view: 52, at: [-7, 8, -4.4], r: 22, sun: '#c4d2ff', sunI: 1.6, sky: '#7c9ee6', ground: '#1d4a5c', skyI: 1.45, dir: [14, 9, -1], night: 0.9, land: '#326469' },
  { view: 82, at: [-16, 9, -16], r: 39, sun: '#a8f5e0', sunI: 1.5, sky: '#7c80f0', ground: '#1c3a5e', skyI: 1.5, dir: [-4, 14, 9], night: 1, land: '#28525f' },
]
const STATUS = [
  { key: 'available', day: new Color('#5b83ad'), night: new Color('#2b4c78'), glow: new Color('#000000') },
  { key: 'reserved', day: new Color('#ff8fa3'), night: new Color('#ff94ab'), glow: new Color('#6b2436') },
  { key: 'taken', day: new Color('#ffcf7a'), night: new Color('#ffdc97'), glow: new Color('#6e4416') },
]

// a small repeatable random, so the city is the same city every time
let seed = 11
const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647)
const pick = (list) => list[Math.floor(rnd() * list.length)]

const WALLS = ['#f6f1e7', '#ebe4f1', '#e2eaf1', '#f7e6d6', '#eef0ea', '#e6dfd4']
const ROOFS = ['#a95c5c', '#8d4f60', '#4f6391', '#6d5a8c']

function plan() {
  const b = []
  const house = (x, z, from, turn = false) =>
    b.push({ kind: 'house', x, z, w: turn ? 2.4 : 3, d: turn ? 3 : 2.4, floors: 2, fh: 1.15, from, wall: pick(WALLS), roof: pick(ROOFS) })
  // the first house, then its street on both sides of the road
  b.push({ kind: 'house', x: 0, z: 0, w: 3.2, d: 2.8, floors: 2, fh: 1.2, from: -1, wall: '#f8f2e6', roof: '#b0605c' })
  ;[-10.4, -5.2, 5.2].forEach((x, i) => house(x, 0, 0.25 + i * 0.12))
  ;[-10.4, -5.2, 0, 5.2].forEach((x, i) => house(x, 8.2, 0.38 + i * 0.09))
  house(-10.4, -5.6, 0.7, true)
  b.push({ kind: 'block', x: 5.2, z: -5.8, w: 4.2, d: 3, floors: 3, fh: 1.1, from: 0.62, wall: '#e2eaf1' })
  // the developer's project: one finished block, one tower going up
  b.push({ kind: 'tower', x: -15.5, z: -15.5, w: 7, d: 7, floors: 16, built: 11, fh: 1.15, from: 1.3, wall: '#f6f1e7', site: true })
  b.push({ kind: 'block', x: -3.2, z: -15.5, w: 9, d: 4.4, floors: 7, fh: 1.12, from: 1.15, wall: '#ebe4f1' })
  b.push({ kind: 'block', x: -21.5, z: 1.2, w: 5, d: 9, floors: 5, fh: 1.12, from: 1.4, wall: '#f7e6d6' })
  // the group: the city behind, lower towards the front so nothing is hidden
  for (let i = -5; i <= 3; i++) {
    for (let j = -5; j <= 3; j++) {
      const x = i * 11.5 - 5
      const z = j * 11.5 - 5
      const back = -(x + z)
      if (back < 30 || (x > -22 && z > -22) || Math.hypot(x + 16, z + 16) > 33) continue
      const tall = clamp((back - 26) / 70)
      const floors = Math.round(6 + tall * 20 * (0.45 + rnd() * 0.75))
      const w = 5 + rnd() * 2.6
      const d = 5 + rnd() * 2.6
      b.push({ kind: 'tower', x: x + rnd() * 1.4, z: z + rnd() * 1.4, w, d, floors, fh: 1.15, from: 2.1 + rnd() * 0.5, wall: pick(WALLS) })
    }
  }
  // twin towers joined by a bridge
  b.push({ kind: 'tower', x: -29, z: -19, w: 6, d: 6, floors: 31, fh: 1.15, from: 2.35, wall: '#f6f1e7' })
  b.push({ kind: 'tower', x: -19, z: -29, w: 6, d: 6, floors: 27, fh: 1.15, from: 2.3, wall: '#e2eaf1' })
  ;[[16, -6, 5], [-23, 15, 4], [5, -24, 8], [14.6, -17, 7], [-35, 9, 7], [-10, 16, 3]].forEach(([x, z, f], i) =>
    b.push({ kind: 'block', x, z, w: 6, d: 5, floors: f, fh: 1.12, from: 2.2 + i * 0.07, wall: pick(WALLS) }),
  )
  return b
}

function glowTexture() {
  const c = document.createElement('canvas')
  c.width = c.height = 64
  const g = c.getContext('2d')
  const r = g.createRadialGradient(32, 32, 0, 32, 32, 32)
  r.addColorStop(0, 'rgba(255,255,255,1)')
  r.addColorStop(0.35, 'rgba(255,255,255,0.42)')
  r.addColorStop(1, 'rgba(255,255,255,0)')
  g.fillStyle = r
  g.fillRect(0, 0, 64, 64)
  return new CanvasTexture(c)
}

export function start(canvas, { onCount, onPoint, calm = false } = {}) {
  let renderer
  try {
    renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' })
  } catch {
    return null
  }
  const small = Math.min(innerWidth, innerHeight) < 600
  renderer.outputColorSpace = SRGBColorSpace
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, small ? 1.75 : 2))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = PCFSoftShadowMap

  const scene = new Scene()
  const camera = new OrthographicCamera(-10, 10, 10, -10, -200, 400)
  const sun = new DirectionalLight('#fff', 3)
  sun.castShadow = true
  sun.shadow.mapSize.setScalar(small ? 1024 : 2048)
  sun.shadow.bias = -0.0006
  sun.shadow.normalBias = 0.06
  const hemi = new HemisphereLight('#fff', '#ccc', 1.2)
  scene.add(sun, sun.target, hemi)

  const land = new MeshLambertMaterial({ color: '#b9cf9b' })
  // the plate the model stands on: it grows with the business
  const plate = { value: new Vector3(0, 0, 5) } // x, z and radius
  const ground = new Mesh(new CircleGeometry(1, 128), land)
  ground.rotation.x = -Math.PI / 2
  ground.receiveShadow = true
  const edge = new Mesh(new CylinderGeometry(1, 0.985, 1, 128, 1, true), new MeshLambertMaterial({ color: '#1b4552' }))
  // a line of light round the plate and a soft glow under it
  const soft = glowTexture()
  const rim = new Mesh(new RingGeometry(0.996, 1.004, 160), new MeshBasicMaterial({ color: '#9ff5dc', transparent: true, opacity: 0.75, side: DoubleSide }))
  const halo = new Mesh(new PlaneGeometry(1, 1), new MeshBasicMaterial({ map: soft, color: '#2f9c8a', transparent: true, blending: AdditiveBlending, depthWrite: false }))
  rim.rotation.x = halo.rotation.x = -Math.PI / 2
  halo.renderOrder = -1
  scene.add(ground, edge, rim, halo)
  const box = new BoxGeometry(1, 1, 1)

  // roads run on for ever and are cut off at the edge of the plate
  const cut = (material) => {
    material.onBeforeCompile = (sh) => {
      sh.uniforms.plate = plate
      sh.vertexShader = 'varying vec2 onPlate;\n' + sh.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
        vec4 lies = vec4(position, 1.0);
        #ifdef USE_INSTANCING
          lies = instanceMatrix * lies;
        #endif
        onPlate = (modelMatrix * lies).xz;`)
      sh.fragmentShader = 'uniform vec3 plate;\nvarying vec2 onPlate;\n' + sh.fragmentShader.replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
        if (distance(onPlate, plate.xy) > plate.z) discard;`)
    }
    return material
  }
  const tar = cut(new MeshLambertMaterial({ color: '#4a5a74' }))
  const paint = cut(new MeshLambertMaterial({ color: '#f1ecdd' }))
  const flat = (w, d, x, z, m, y) => {
    const p = new Mesh(new PlaneGeometry(w, d), m)
    p.rotation.x = -Math.PI / 2
    p.position.set(x, y, z)
    p.receiveShadow = true
    scene.add(p)
  }
  ;[4.1, -10.2, -38].forEach((z) => flat(110, 2.5, -15, z, tar, 0.02))
  ;[10.6, -26.6].forEach((x) => flat(2.5, 110, x, -15, tar, 0.025))
  const dashes = new InstancedMesh(new PlaneGeometry(1, 0.12), paint, 60)
  dashes.frustumCulled = false
  const M = new Matrix4()
  const Q = new Quaternion()
  const P = new Vector3()
  const K = new Vector3()
  const lie = new Quaternion().setFromAxisAngle(new Vector3(1, 0, 0), -Math.PI / 2)
  for (let i = 0; i < 60; i++) dashes.setMatrixAt(i, M.compose(P.set(-82 + i * 2.3, 0.045, 4.1), lie, K.set(1, 1, 1)))
  scene.add(dashes)

  // ---- buildings ----
  const buildings = plan()
  const walls = new Map()
  const wallOf = (c) => walls.get(c) || walls.set(c, new MeshLambertMaterial({ color: c })).get(c)
  const homes = []
  for (const b of buildings) {
    b.group = new Group()
    b.group.position.set(b.x, 0, b.z)
    scene.add(b.group)
    const solid = b.built || b.floors
    b.h = solid * b.fh + (b.kind === 'house' ? 0.1 : 0.35)
    const add = (geo, mat, sx, sy, sz, x, y, z, cast = true) => {
      const m = new Mesh(geo, mat)
      m.scale.set(sx, sy, sz)
      m.position.set(x, y, z)
      m.castShadow = cast
      m.receiveShadow = true
      b.group.add(m)
      return m
    }
    add(box, wallOf(b.wall), b.w, b.h, b.d, 0, b.h / 2, 0)
    if (b.kind === 'house') {
      const roof = new Mesh(new ConeGeometry(0.7071, 1, 4), wallOf(b.roof))
      roof.rotation.y = Math.PI / 4
      const tilt = new Group()
      tilt.add(roof)
      tilt.scale.set(b.w + 0.7, 1.35, b.d + 0.7)
      tilt.position.y = b.h + 0.67
      roof.castShadow = true
      b.group.add(tilt)
      add(box, wallOf('#6b4b3e'), 0.62, 1.1, 0.08, 0, 0.55, b.d / 2 + 0.03)
      add(box, wallOf('#cbb8a2'), 0.7, 0.05, 1.1, 0, 0.03, b.d / 2 + 0.6, false)
    } else {
      add(box, wallOf('#c9c3d4'), b.w * 0.94, 0.25, b.d * 0.94, 0, b.h + 0.1, 0)
      add(box, wallOf('#aeb4c6'), b.w * 0.3, 0.9, b.d * 0.3, -b.w * 0.15, b.h + 0.5, -b.d * 0.1)
      if (b.kind === 'tower' && !b.site) for (let f = 6; f < b.floors; f += 6) add(box, wallOf('#cfc8da'), b.w + 0.16, 0.16, b.d + 0.16, 0, f * b.fh + 0.02, 0, false)
    }
    if (b.site) {
      // floors still open: slabs and columns
      for (let f = b.built; f < b.floors; f++) {
        const y = f * b.fh + 0.35
        add(box, wallOf('#d8cdbb'), b.w, 0.16, b.d, 0, y + b.fh, 0)
        for (const cx of [-1, 0, 1]) for (const cz of [-1, 0, 1]) add(box, wallOf('#bfb29d'), 0.22, b.fh, 0.22, (cx * (b.w - 0.5)) / 2, y + b.fh / 2, (cz * (b.d - 0.5)) / 2)
      }
      const top = b.floors * b.fh + 6
      const yellow = wallOf('#f2b233')
      add(box, yellow, 0.42, top, 0.42, b.w / 2 + 1.4, top / 2, -b.d / 2 - 0.4)
      b.jib = new Group()
      b.jib.position.set(b.w / 2 + 1.4, top, -b.d / 2 - 0.4)
      const arm = (sx, sy, sz, x, y) => {
        const m = new Mesh(box, yellow)
        m.scale.set(sx, sy, sz)
        m.position.set(x, y, 0)
        m.castShadow = true
        b.jib.add(m)
        return m
      }
      arm(13, 0.3, 0.3, -4, 0)
      arm(0.3, 1.8, 0.3, 0, 0.9)
      arm(1.1, 0.9, 0.8, 2.1, -0.4).material = wallOf('#7a7f92')
      const rope = arm(0.06, 4.2, 0.06, -7.5, -2.1)
      rope.material = wallOf('#565b70')
      arm(1.3, 0.35, 0.9, -7.5, -4.3).material = wallOf('#d9694f')
      b.group.add(b.jib)
    }
    // homes: windows on the two sides that face us
    const across = (len) => Math.max(1, Math.floor(len / (b.kind === 'house' ? 1.35 : 1.25)))
    for (let f = 0; f < solid; f++) {
      const y = f * b.fh + b.fh * 0.56 + (b.kind === 'house' ? 0 : 0.25)
      const nx = across(b.w)
      const nz = across(b.d)
      for (let i = 0; i < nx; i++) {
        const x = ((i + 0.5) / nx - 0.5) * b.w * 0.94
        if (b.kind === 'house' && f === 0 && Math.abs(x) < 0.5) continue
        homes.push({ b, f, n: i + 1, x: b.x + x, y, z: b.z + b.d / 2 + 0.015, w: Math.min(0.72, (b.w / nx) * 0.62), face: 0 })
      }
      for (let i = 0; i < nz; i++) {
        const z = (0.5 - (i + 0.5) / nz) * b.d * 0.94
        homes.push({ b, f, n: nx + i + 1, x: b.x + b.w / 2 + 0.015, y, z: b.z + z, w: Math.min(0.72, (b.d / nz) * 0.62), face: 1 })
      }
    }
  }
  homes.forEach((h) => {
    const r = rnd()
    h.status = r < 0.52 ? 2 : r < 0.63 ? 1 : 0
  })
  // the first house, as its owner finds it: one half let, the rest waiting
  homes.filter((h) => h.b === buildings[0]).forEach((h, i) => (h.status = i % 5 === 0 ? 2 : i % 5 === 3 ? 1 : 0))
  const glass = new MeshBasicMaterial({ color: '#fff', toneMapped: false })
  const windows = new InstancedMesh(box, glass, homes.length)
  windows.frustumCulled = false
  const turned = [new Quaternion(), new Quaternion().setFromAxisAngle(new Vector3(0, 1, 0), Math.PI / 2)]
  scene.add(windows)
  // each lit window spills a little light
  const spill = new InstancedMesh(new PlaneGeometry(1, 1), new MeshBasicMaterial({ map: soft, transparent: true, blending: AdditiveBlending, depthWrite: false, toneMapped: false }), homes.length)
  spill.frustumCulled = false
  spill.renderOrder = 2
  scene.add(spill)

  // ---- trees, cars ----
  const spots = []
  for (let i = 0; i < 420 && spots.length < 150; i++) {
    const a = rnd() * Math.PI * 2
    const r = Math.pow(rnd(), 0.55) * 38
    const x = -16 + Math.cos(a) * r
    const z = -16 + Math.sin(a) * r
    const onRoad = [4.1, -10.2, -38].some((v) => Math.abs(z - v) < 2) || [10.6, -26.6].some((v) => Math.abs(x - v) < 2)
    const inWall = buildings.some((b) => Math.abs(x - b.x) < b.w / 2 + 1.5 && Math.abs(z - b.z) < b.d / 2 + 1.5)
    if (!onRoad && !inWall) spots.push([x, z, 0.7 + rnd() * 0.9])
  }
  ;[[-2.7, 1.6, 0.8], [2.7, -1.8, 1.15], [-2.6, -2.3, 1.3], [2.5, 1.7, 0.6]].forEach((s) => spots.unshift(s))
  const crowns = new InstancedMesh(new IcosahedronGeometry(0.85, 1), new MeshLambertMaterial({ color: '#3f8a78', flatShading: true }), spots.length)
  const trunks = new InstancedMesh(new CylinderGeometry(0.1, 0.13, 1, 5), new MeshLambertMaterial({ color: '#7a5b48' }), spots.length)
  Q.identity()
  function plant() {
    const { x: px, y: pz, z: pr } = plate.value
    spots.forEach(([x, z, full], i) => {
      const k = full * clamp((pr - 0.9 - Math.hypot(x - px, z - pz)) / 1.2)
      crowns.setMatrixAt(i, M.compose(P.set(x, 1.45 * k, z), Q, K.set(k, k * 1.15, k)))
      trunks.setMatrixAt(i, M.compose(P.set(x, 0.4 * k, z), Q, K.set(k, k, k)))
    })
    crowns.instanceMatrix.needsUpdate = trunks.instanceMatrix.needsUpdate = true
  }
  crowns.frustumCulled = trunks.frustumCulled = false
  crowns.castShadow = true
  scene.add(crowns, trunks)
  const cars = Array.from({ length: 12 }, (_, i) => {
    const g = new Group()
    const paintIt = wallOf(pick(['#d9694f', '#f2b233', '#f6f1e7', '#5a6c9c', '#3a8f86']))
    const body = new Mesh(box, paintIt)
    body.scale.set(1.5, 0.42, 0.75)
    body.position.y = 0.36
    const top = new Mesh(box, wallOf('#39415f'))
    top.scale.set(0.8, 0.34, 0.66)
    top.position.y = 0.72
    body.castShadow = true
    g.add(body, top)
    scene.add(g)
    const along = i < 8
    g.scale.setScalar(0.001)
    return { g, along, lane: along ? [4.1, -10.2, -38][i % 3] : [10.6, -26.6][i % 2], dir: i % 2 ? 1 : -1, at: rnd(), v: 0.012 + rnd() * 0.01 }
  })

  // ---- state ----
  let want = 3
  let size = 3
  let intro = calm ? 1 : 0
  let width = 1
  let height = 1
  let shift = 0 // how far right of the middle the model sits (0 to 0.25 of the width)
  let lift = 0
  let sway = 0
  let swayWant = 0
  let drawn = -1
  let dirty = true
  let seen = true
  let hot = -1
  const hotColor = new Color('#ffffff')
  const c1 = new Color()
  const c2 = new Color()

  const mix = (key, i, t) => c1.set(STAGES[i][key]).lerp(c2.set(STAGES[Math.min(3, i + 1)][key]), t)
  const num = (key, i, t) => lerp(STAGES[i][key], STAGES[Math.min(3, i + 1)][key], t)

  function paintWindows(night) {
    homes.forEach((h, i) => {
      const s = STATUS[h.status]
      c1.copy(s.day).lerp(s.night, night)
      if (i === hot) c1.lerp(hotColor, 0.55)
      windows.setColorAt(i, c1)
      spill.setColorAt(i, c2.copy(s.glow).multiplyScalar(night))
    })
    windows.instanceColor.needsUpdate = spill.instanceColor.needsUpdate = true
  }
  function placeWindows() {
    homes.forEach((h, i) => {
      const on = h.b.g * h.b.h > h.y + 0.3 ? 1 : 0
      M.compose(P.set(h.x, h.y, h.z), turned[h.face], K.set(h.w * on, h.b.fh * 0.5 * on, 0.05 * on))
      windows.setMatrixAt(i, M)
      const lit = on && h.status ? 1 : 0
      M.compose(P.set(h.x + (h.face ? 0.09 : 0), h.y, h.z + (h.face ? 0 : 0.09)), turned[h.face], K.set(h.w * 3.4 * lit, h.b.fh * 2.1 * lit, 1))
      spill.setMatrixAt(i, M)
    })
    windows.instanceMatrix.needsUpdate = spill.instanceMatrix.needsUpdate = true
    windows.computeBoundingSphere()
  }
  function count() {
    const n = { available: 0, reserved: 0, taken: 0 }
    for (const h of homes) if (h.b.g > 0.6) n[STATUS[h.status].key]++
    onCount?.(n)
  }

  const L = new Vector3() // what the camera looks at
  function apply() {
    const i = Math.min(2, Math.floor(size))
    const t = smooth(clamp(size - i))
    const night = num('night', i, t)
    sun.color.copy(mix('sun', i, t))
    sun.intensity = num('sunI', i, t)
    hemi.color.copy(mix('sky', i, t))
    hemi.groundColor.copy(mix('ground', i, t))
    hemi.intensity = num('skyI', i, t)
    land.color.copy(mix('land', i, t))
    const from = STAGES[i]
    const to = STAGES[i + 1] || from
    L.set(...from.at).lerp(K.set(...to.at), t)
    const radius = Math.exp(lerp(Math.log(from.r), Math.log(to.r), t)) * (0.86 + 0.14 * smooth(clamp(intro * 1.6)))
    if (plate.value.z !== radius) {
      plate.value.set(L.x, L.z, radius)
      ground.scale.setScalar(radius)
      ground.position.set(L.x, 0, L.z)
      const deep = radius * 0.05
      edge.scale.set(radius, deep, radius)
      edge.position.set(L.x, -deep / 2, L.z)
      rim.scale.setScalar(radius)
      rim.position.set(L.x, 0.03, L.z)
      halo.scale.setScalar(radius * 3.3)
      halo.position.set(L.x, -deep - 0.05, L.z)
      plant()
    }
    // a wide window sees more to the sides, a phone less: hold the model to the shorter side
    const tall = height > width
    const view = Math.exp(lerp(Math.log(from.view), Math.log(to.view), t)) * (tall ? lerp(from.r / from.view, to.r / to.view, t) * 2.06 : 1)
    const aspect = width / height
    const half = tall ? view / 2 / Math.min(aspect, 0.8) : view / 2
    camera.left = -half * aspect
    camera.right = half * aspect
    camera.top = half
    camera.bottom = -half
    const az = Math.PI / 4 + sway * 0.16
    const el = 0.56
    camera.position.set(L.x + Math.sin(az) * Math.cos(el) * 90, L.y + Math.sin(el) * 90, L.z + Math.cos(az) * Math.cos(el) * 90)
    camera.lookAt(L)
    camera.setViewOffset(width, height, -shift * width, -lift * height, width, height)
    camera.updateProjectionMatrix()
    const D = new Vector3().fromArray(from.dir).lerp(new Vector3().fromArray(to.dir), t).normalize()
    sun.target.position.copy(L)
    sun.position.copy(L).addScaledVector(D, 80)
    const reach = view * (tall ? 1.1 : 0.95)
    Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 1, far: 220 })
    sun.shadow.camera.updateProjectionMatrix()

    let moved = false
    for (const b of buildings) {
      let g = b.from < 0 ? 1 : clamp((size - b.from) / 0.38)
      if (intro < 1) g *= clamp((intro * 1.7 - (b.from + 1) * 0.16 - ((b.x + 60) % 7) * 0.02) / 0.7)
      g = g <= 0 ? 0 : g >= 1 ? 1 : backOut(g)
      if (g !== b.g) {
        b.g = g
        moved = true
        b.group.visible = g > 0.01
        b.group.scale.set(Math.min(1, 0.6 + g * 0.4), Math.max(g, 0.001), Math.min(1, 0.6 + g * 0.4))
      }
    }
    if (moved) {
      placeWindows()
      count()
    }
    if (moved || Math.abs(drawn - night) > 0.004 || dirty) {
      drawn = night
      paintWindows(night)
    }
    dirty = false
  }

  let last = performance.now()
  let clock = 0
  let running = false
  function frame(now) {
    if (!running) return
    const dt = Math.min(0.05, (now - last) / 1000)
    last = now
    clock += dt
    if (intro < 1) intro = Math.min(1, intro + dt / 2.1)
    size = calm ? want : Math.abs(want - size) < 0.0005 ? want : lerp(size, want, 1 - Math.exp(-dt * 5.5))
    sway = calm ? 0 : lerp(sway, swayWant + Math.sin(clock * 0.22) * 0.25, 1 - Math.exp(-dt * 2.5))
    for (const b of buildings) if (b.jib && !calm) b.jib.rotation.y = Math.sin(clock * 0.25) * 0.9 + 0.5
    for (const c of cars) {
      if (!calm) c.at = (c.at + dt * c.v * 1.4) % 1
      const s = (c.at - 0.5) * 2 * 55 * c.dir
      if (c.along) c.g.position.set(-15 + s, 0, c.lane + c.dir * 0.6)
      else {
        c.g.position.set(c.lane - c.dir * 0.6, 0, -15 + s)
        c.g.rotation.y = Math.PI / 2
      }
      const { x: px, y: pz, z: pr } = plate.value
      c.g.scale.setScalar(Math.max(0.001, clamp((pr - 0.8 - Math.hypot(c.g.position.x - px, c.g.position.z - pz)) / 0.8)))
    }
    apply()
    renderer.render(scene, camera)
    if (!calm) requestAnimationFrame(frame)
    else running = false
  }
  function wake() {
    if (running || !seen || document.hidden) return
    running = true
    last = performance.now()
    requestAnimationFrame(frame)
  }
  function resize() {
    const r = canvas.getBoundingClientRect()
    width = Math.max(1, r.width)
    height = Math.max(1, r.height)
    renderer.setSize(width, height, false)
    const tall = height > width
    shift = tall ? 0 : width > 1000 ? 0.225 : 0.2
    lift = tall ? 0.17 : 0
    dirty = true
    wake()
  }
  new IntersectionObserver(([e]) => {
    seen = e.isIntersecting
    if (seen) wake()
    else running = false
  }).observe(canvas)
  document.addEventListener('visibilitychange', () => (document.hidden ? (running = false) : wake()))
  addEventListener('resize', resize)
  resize()

  // ---- touching a home ----
  const ray = new Raycaster()
  const at = new Vector2()
  function homeAt(e) {
    const r = canvas.getBoundingClientRect()
    at.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1)
    ray.setFromCamera(at, camera)
    const hit = ray.intersectObject(windows)[0]
    return hit ? hit.instanceId : -1
  }
  function say(i, e) {
    const h = homes[i]
    onPoint?.(h ? { floor: h.f, home: h.n, house: h.b.kind === 'house', status: STATUS[h.status].key, x: e.clientX, y: e.clientY } : null)
  }
  let lastLook = 0
  canvas.addEventListener('pointermove', (e) => {
    if (e.pointerType === 'touch') return
    swayWant = (e.clientX / innerWidth - 0.5) * 1.6
    const now = performance.now()
    if (now - lastLook < 40) return
    lastLook = now
    const i = homeAt(e)
    if (i !== hot) {
      hot = i
      dirty = true
      wake()
    }
    canvas.style.cursor = i >= 0 ? 'pointer' : ''
    say(i, e)
  })
  canvas.addEventListener('pointerleave', () => {
    hot = -1
    dirty = true
    onPoint?.(null)
    wake()
  })
  canvas.addEventListener('click', (e) => {
    const i = homeAt(e)
    if (i < 0) return onPoint?.(null)
    homes[i].status = (homes[i].status + 1) % 3
    placeWindows()
    dirty = true
    count()
    say(i, e)
    wake()
  })

  return {
    /** 0 one house, 1 a street, 2 a project, 3 a city; anything between is on its way */
    setSize(v) {
      want = clamp(v, 0, 3)
      wake()
    },
    get size() {
      return size
    },
    settle() {
      intro = 1
      size = want
      dirty = true
      wake()
    },
  }
}
