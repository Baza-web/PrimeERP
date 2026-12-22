<script setup lang="ts">
// The building, drawn from the real inventory: one slab per floor, one block per apartment,
// coloured by availability. The number of floors and apartments is exactly what is in PRIME OS.
// Around the homes it draws the structure a visitor recognises from the project's pictures, in
// plain glass and concrete so it is never mistaken for inventory: the ground-floor podium, the
// lift core that joins the wings of one building, and the roof deck.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'

export interface StackUnit {
  name: string
  unit_code: string
  status: string
  /** Floor area, any unit: along a wing a larger home is drawn wider. */
  size?: number | null
}
export interface StackFloor {
  tower: string
  floor: number
  units: StackUnit[]
  /** How many storeys these homes rise through: 2 for a duplex level. */
  span?: number
}

const props = defineProps<{
  floors: StackFloor[]
  selected?: { tower: string; floor: number } | null
  /** Hour of the day, 6-22: where the sun is over Colombo, and whether the windows are lit. */
  hour?: number
  /** The towers are wings of one building, one home deep with a corridor behind, joined at a
   * lift core (not towers standing apart). Two wings or four make a U open to the front; any
   * other number stand in a line. */
  joined?: boolean
  /** The roof is a deck with a pool and planting, as the project's pictures show. */
  roofGarden?: boolean
}>()
const emit = defineEmits<{ pick: [floor: StackFloor] }>()

const host = ref<HTMLDivElement | null>(null)
const hint = ref<{ x: number; y: number; text: string } | null>(null)

const STATUS_COLOR: Record<string, number> = {
  Available: 0x10b981,
  Reserved: 0xf59e0b,
  Sold: 0x6366f1,
  'Handed Over': 0x6366f1,
}

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene
let camera: THREE.PerspectiveCamera
let controls: OrbitControls
let frame = 0
let observer: ResizeObserver | null = null
// pivot: the middle of the floor's own wing, which it grows and shrinks about
const floorGroups: { group: THREE.Group; floor: StackFloor; baseY: number; order: number; pivot: { x: number; z: number } }[] = []
const labels: THREE.Sprite[] = []
// podium, core and roof: structure, not homes
let structure: THREE.Group | null = null
let fit = { top: 0, width: 0 }
let sun: THREE.DirectionalLight
let sky: THREE.HemisphereLight
let night = 0
let introStart = 0
const raycaster = new THREE.Raycaster()
const pointer = new THREE.Vector2()
let hovered: (typeof floorGroups)[number] | null = null
let downAt = { x: 0, y: 0 }
let touched = false
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

const UNIT_W = 1.5
const UNIT_D = 1.7
const FLOOR_H = 0.56
const GAP = 0.09
const CORE_W = 1.9
const PODIUM_H = 1.0
// a wing: homes a little wider than in a tower, and a corridor along the back
const WING_UNIT_W = 1.85
const WING_UNIT_D = 2.7
const CORRIDOR = 0.5
const BALCONY = 0.32

// A strip of homes on a floor: its centre line on the ground, and how deep the homes are.
interface Strip {
  x0: number
  z0: number
  x1: number
  z1: number
  thick: number
}
// A rectangle on the ground: its centre and its size.
interface Rect {
  x: number
  z: number
  w: number
  d: number
}
// How one tower or wing stands on the ground.
interface Shape {
  tower: string
  /** which strip each home of a floor goes in */
  place: (units: StackUnit[]) => { strip: Strip; units: StackUnit[] }[]
  slabs: Rect[]
  corridors: Rect[]
  pool: Rect
  palms: Strip
  numbers: { x: number; z: number } | null
  name: { x: number; z: number }
}

function shapes(towers: string[], most: number[]) {
  const joined = !!props.joined && towers.length > 1
  const cores: number[] = []
  const out: Shape[] = []
  if (!joined) {
    // Towers standing apart: two rows of homes either side of a corridor, balconies front and back.
    const widths = most.map((n) => Math.max(1, Math.ceil(n / 2)) * UNIT_W)
    const total = widths.reduce((a, w) => a + w, 0) + (towers.length - 1) * 3
    let x0 = -total / 2
    towers.forEach((tower, i) => {
      const w = widths[i]
      const perRow = Math.round(w / UNIT_W)
      const row = (z: number, thick: number): Strip => ({ x0, z0: z, x1: x0 + w, z1: z, thick })
      const [frontRow, backRow, whole] = [row(UNIT_D / 2, UNIT_D), row(-UNIT_D / 2, UNIT_D), row(0, UNIT_D * 2)]
      out.push({
        tower,
        place: (units) =>
          units.length > perRow
            ? [
                { strip: frontRow, units: units.slice(0, perRow) },
                { strip: backRow, units: units.slice(perRow) },
              ]
            : [{ strip: whole, units }],
        slabs: [{ x: x0 + w / 2, z: 0, w: w + 0.1, d: UNIT_D * 2 + 0.4 }],
        corridors: [],
        pool: { x: x0 + w / 2, z: UNIT_D - 0.35, w: w * 0.62, d: 0.7 },
        palms: { x0: x0 + 0.45, z0: -UNIT_D + 0.55, x1: x0 + w - 0.45, z1: -UNIT_D + 0.55, thick: 0 },
        numbers: { x: x0 - 0.75, z: UNIT_D + 0.4 },
        name: { x: x0 + w / 2, z: 0 },
      })
      x0 += w + 3
    })
    return { out, cores, joined }
  }
  const depth = WING_UNIT_D + CORRIDOR
  const front = depth / 2
  const homesZ = front - WING_UNIT_D / 2
  if (towers.length === 2) {
    // Two wings: a U open to the front. Each wing runs out from the lift core, then turns and
    // comes forward. The corridor runs along the back.
    towers.forEach((tower, i) => {
      const dir = i === 0 ? -1 : 1
      const onBase = Math.max(1, Math.ceil(most[i] / 2))
      const onArm = Math.max(1, most[i] - onBase)
      const inner = (dir * CORE_W) / 2
      const turn = inner + dir * onBase * WING_UNIT_W // where the arm begins
      const outer = turn + dir * depth
      const armEnd = front + onArm * WING_UNIT_W
      const base: Strip = { x0: inner, z0: homesZ, x1: turn, z1: homesZ, thick: WING_UNIT_D }
      // an arm's homes run right through it, so they show from the court and from outside
      const armX = (turn + outer) / 2
      const arm: Strip = { x0: armX, z0: -depth / 2, x1: armX, z1: armEnd, thick: depth }
      const armZ = (armEnd - depth / 2) / 2
      const armLength = armEnd + depth / 2
      out.push({
        tower,
        place: (units) => {
          const first = units.length < 2 ? units.length : Math.ceil(units.length / 2)
          return [
            { strip: base, units: units.slice(0, first) },
            { strip: arm, units: units.slice(first) },
          ]
        },
        slabs: [
          { x: (inner + turn) / 2, z: BALCONY / 2, w: onBase * WING_UNIT_W + 0.05, d: depth + BALCONY },
          { x: (turn + outer) / 2 - (dir * BALCONY) / 2, z: armZ, w: depth + BALCONY, d: armLength + 0.1 },
        ],
        corridors: [{ x: (inner + turn) / 2, z: -depth / 2 + CORRIDOR / 2, w: onBase * WING_UNIT_W, d: CORRIDOR - 0.04 }],
        pool: { x: (inner + turn) / 2, z: front - 0.4, w: onBase * WING_UNIT_W * 0.7, d: 0.7 },
        palms: { x0: outer - dir * 0.5, z0: -depth / 2 + 0.6, x1: outer - dir * 0.5, z1: armEnd - 0.6, thick: 0 },
        numbers: i === 0 ? { x: outer - 0.75, z: armEnd + 0.3 } : null,
        name: { x: (inner + turn) / 2, z: 0 },
      })
    })
    cores.push(0)
    return { out, cores, joined }
  }
  if (towers.length === 4) {
    // Four wings: a U open to the front. The two middle wings run out from the lift core; the
    // first and last come forward from their far ends. Corridors run round the outside.
    const span = (i: number) => Math.max(1, most[i]) * WING_UNIT_W
    ;[1, 2].forEach((i) => {
      const dir = i === 1 ? -1 : 1
      const inner = (dir * CORE_W) / 2
      const far = inner + dir * span(i)
      out.push({
        tower: towers[i],
        place: (units) => [{ strip: { x0: inner, z0: homesZ, x1: far, z1: homesZ, thick: WING_UNIT_D }, units }],
        slabs: [{ x: (inner + far) / 2, z: BALCONY / 2, w: span(i) + 0.05, d: depth + BALCONY }],
        corridors: [{ x: (inner + far) / 2, z: -depth / 2 + CORRIDOR / 2, w: span(i), d: CORRIDOR - 0.04 }],
        pool: { x: (inner + far) / 2, z: front - 0.4, w: span(i) * 0.62, d: 0.7 },
        palms: { x0: inner + dir * 0.45, z0: -depth / 2 + 0.55, x1: far - dir * 0.45, z1: -depth / 2 + 0.55, thick: 0 },
        numbers: null,
        name: { x: (inner + far) / 2, z: 0 },
      })
    })
    ;[0, 3].forEach((i) => {
      const dir = i === 0 ? -1 : 1
      const turn = (dir * CORE_W) / 2 + dir * span(i === 0 ? 1 : 2) // the far end of the wing beside it
      const outer = turn + dir * depth
      const armEnd = front + span(i)
      // homes face the court; the corridor is the outside wall
      const homesX = turn + (dir * WING_UNIT_D) / 2
      const mid = (armEnd - depth / 2) / 2
      const length = armEnd + depth / 2
      out.push({
        tower: towers[i],
        place: (units) => [{ strip: { x0: homesX, z0: front, x1: homesX, z1: armEnd, thick: WING_UNIT_D }, units }],
        slabs: [{ x: (turn + outer) / 2 - (dir * BALCONY) / 2, z: mid, w: depth + BALCONY, d: length + 0.1 }],
        corridors: [
          { x: outer - (dir * CORRIDOR) / 2, z: mid, w: CORRIDOR - 0.04, d: length },
          // the corner where the wings meet: stairs and services, no homes
          { x: homesX, z: 0, w: WING_UNIT_D - 0.04, d: depth - 0.04 },
        ],
        pool: { x: homesX, z: (front + armEnd) / 2, w: 0.7, d: span(i) * 0.62 },
        palms: { x0: outer - dir * 0.5, z0: -depth / 2 + 0.6, x1: outer - dir * 0.5, z1: armEnd - 0.6, thick: 0 },
        numbers: i === 0 ? { x: outer - 0.75, z: armEnd + 0.3 } : null,
        name: { x: (turn + outer) / 2, z: mid },
      })
    })
    // back in the order the wings were given
    out.sort((a, b) => towers.indexOf(a.tower) - towers.indexOf(b.tower))
    cores.push(0)
    return { out, cores, joined }
  }
  // Any other number of wings: in a line, a lift core between each pair.
  const widths = most.map((n) => Math.max(1, n) * WING_UNIT_W)
  const total = widths.reduce((a, w) => a + w, 0) + (towers.length - 1) * CORE_W
  let x0 = -total / 2
  towers.forEach((tower, i) => {
    const w = widths[i]
    const strip: Strip = { x0, z0: homesZ, x1: x0 + w, z1: homesZ, thick: WING_UNIT_D }
    out.push({
      tower,
      place: (units) => [{ strip, units }],
      slabs: [{ x: x0 + w / 2, z: BALCONY / 2, w: w + 0.1, d: depth + BALCONY }],
      corridors: [{ x: x0 + w / 2, z: -depth / 2 + CORRIDOR / 2, w, d: CORRIDOR - 0.04 }],
      pool: { x: x0 + w / 2, z: front - 0.4, w: w * 0.62, d: 0.7 },
      palms: { x0: x0 + 0.45, z0: -depth / 2 + 0.55, x1: x0 + w - 0.45, z1: -depth / 2 + 0.55, thick: 0 },
      numbers: i === 0 ? { x: x0 - 0.75, z: front + BALCONY + 0.2 } : null,
      name: { x: x0 + w / 2, z: 0 },
    })
    if (i < towers.length - 1) cores.push(x0 + w + CORE_W / 2)
    x0 += w + CORE_W
  })
  return { out, cores, joined }
}

function build() {
  for (const f of floorGroups) {
    scene.remove(f.group)
    dispose(f.group)
  }
  floorGroups.length = 0
  for (const l of labels) {
    scene.remove(l)
    l.material.map?.dispose()
    l.material.dispose()
  }
  labels.length = 0
  if (structure) {
    scene.remove(structure)
    dispose(structure)
  }
  structure = new THREE.Group()
  scene.add(structure)

  const towers = [...new Set(props.floors.map((f) => f.tower))]
  const most = towers.map((t) => Math.max(1, ...props.floors.filter((f) => f.tower === t).map((f) => f.units.length)))
  const { out: plan, cores, joined } = shapes(towers, most)
  const minFloor = Math.min(...props.floors.map((f) => f.floor))
  // Homes that start at level 1 stand on a ground floor without homes: the podium.
  const base = minFloor >= 1 ? PODIUM_H : 0
  const storey = FLOOR_H + GAP
  let top = 0
  const tops: number[] = []
  // the ground the whole building covers
  const box = { x0: Infinity, x1: -Infinity, z0: Infinity, z1: -Infinity }
  const cover = (r: Rect) => {
    box.x0 = Math.min(box.x0, r.x - r.w / 2)
    box.x1 = Math.max(box.x1, r.x + r.w / 2)
    box.z0 = Math.min(box.z0, r.z - r.d / 2)
    box.z1 = Math.max(box.z1, r.z + r.d / 2)
  }

  plan.forEach((shape) => {
    shape.slabs.forEach(cover)
    const pivot = {
      x: (Math.min(...shape.slabs.map((r) => r.x - r.w / 2)) + Math.max(...shape.slabs.map((r) => r.x + r.w / 2))) / 2,
      z: (Math.min(...shape.slabs.map((r) => r.z - r.d / 2)) + Math.max(...shape.slabs.map((r) => r.z + r.d / 2))) / 2,
    }
    const own = props.floors.filter((f) => f.tower === shape.tower)
    let towerTop = 0
    for (const floor of own) {
      const group = new THREE.Group()
      const y = base + (floor.floor - minFloor) * storey
      const span = Math.max(1, floor.span || 1)
      const height = span * FLOOR_H + (span - 1) * GAP
      towerTop = Math.max(towerTop, y + height)
      // The slab the homes stand on reaches past them: the line of balconies. A duplex has one
      // at its upper storey too.
      for (let level = 0; level < span; level++) {
        for (const r of shape.slabs) {
          const slab = new THREE.Mesh(
            new THREE.BoxGeometry(r.w, 0.05, r.d),
            new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.9 }),
          )
          slab.position.set(r.x, level * storey - 0.025, r.z)
          slab.userData.slab = true
          slab.receiveShadow = true
          group.add(slab)
        }
      }
      // The homes fill their strip between them, a larger home taking more of it.
      for (const { strip, units } of shape.place(floor.units)) {
        if (!units.length) continue
        const alongX = strip.z0 === strip.z1
        const length = alongX ? strip.x1 - strip.x0 : strip.z1 - strip.z0
        const sized = units.every((u) => (u.size || 0) > 0)
        const sum = units.reduce((a, u) => a + (sized ? u.size! : 1), 0)
        let at = 0
        for (const unit of units) {
          const share = (length * (sized ? unit.size! : 1)) / sum
          const long = Math.max(0.05, Math.abs(share) - 0.07)
          const color = STATUS_COLOR[unit.status] ?? 0x94a3b8
          const mesh = new THREE.Mesh(
            alongX ? new THREE.BoxGeometry(long, height, strip.thick - 0.07) : new THREE.BoxGeometry(strip.thick - 0.07, height, long),
            new THREE.MeshPhysicalMaterial({
              color,
              roughness: 0.25,
              metalness: 0.05,
              clearcoat: 0.6,
              emissive: color,
              emissiveIntensity: 0.12,
            }),
          )
          const mid = at + share / 2
          mesh.position.set(alongX ? strip.x0 + mid : strip.x0, height / 2, alongX ? strip.z0 : strip.z0 + mid)
          at += share
          mesh.castShadow = true
          mesh.receiveShadow = true
          mesh.userData.unit = true
          // a crisp outline, so each apartment reads as its own block
          const edges = new THREE.LineSegments(
            new THREE.EdgesGeometry(mesh.geometry),
            new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.28 }),
          )
          mesh.add(edges)
          group.add(mesh)
        }
      }
      // the corridor behind the homes
      for (const r of shape.corridors) {
        const corridor = new THREE.Mesh(
          new THREE.BoxGeometry(r.w, height, r.d),
          new THREE.MeshStandardMaterial({ color: 0xb9c8e2, roughness: 0.5, emissive: 0xffd9a0, emissiveIntensity: 0.05 }),
        )
        corridor.position.set(r.x, height / 2, r.z)
        corridor.userData.slab = true
        corridor.userData.corridor = true
        corridor.castShadow = true
        group.add(corridor)
      }
      group.position.y = y
      scene.add(group)
      floorGroups.push({ group, floor, baseY: y, order: floor.floor - minFloor, pivot })
    }
    top = Math.max(top, towerTop)
    tops.push(towerTop)

    // Floor numbers: the lowest, every fifth, and the top one. Wings of one building share a
    // single column of numbers; towers standing apart each have their own.
    if (shape.numbers) {
      const highest = Math.max(...own.map((f) => f.floor))
      for (const floor of own) {
        if (!(floor.floor === highest || floor.floor === minFloor || floor.floor % 5 === 0)) continue
        if (floor.floor !== highest && highest - floor.floor < 2) continue
        const label = textLabel(String(floor.floor), 'right')
        label.position.set(shape.numbers.x, base + (floor.floor - minFloor) * storey + FLOOR_H / 2, shape.numbers.z)
        scene.add(label)
        labels.push(label)
      }
    }
    // which wing or tower this is, above its roof
    if (towers.length > 1 && shape.tower) {
      const name = textLabel(shape.tower, 'center')
      name.position.set(shape.name.x, towerTop + (props.roofGarden ? 1.9 : 1.1), shape.name.z)
      scene.add(name)
      labels.push(name)
    }
  })

  // ---- structure around the homes ----
  const concrete = () => new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.85 })
  // blue glass, as on the core and the end walls in the project's pictures
  const glass = () =>
    new THREE.MeshPhysicalMaterial({ color: 0x86a8dc, roughness: 0.15, clearcoat: 1, emissive: 0x1e3a6e, emissiveIntensity: 0.55 })
  // glass with the lights on behind it: the lobby
  const litGlass = () =>
    new THREE.MeshPhysicalMaterial({ color: 0xf3d9ae, roughness: 0.2, clearcoat: 1, emissive: 0xffb65c, emissiveIntensity: 0.3 })
  const add = (mesh: THREE.Mesh, kind: 'glass' | 'lit' | 'solid' = 'solid') => {
    mesh.castShadow = true
    mesh.receiveShadow = true
    mesh.userData.kind = kind
    mesh.userData.day = (mesh.material as THREE.MeshStandardMaterial).emissiveIntensity
    structure!.add(mesh)
    return mesh
  }
  const block = (r: Rect, y: number, h: number, material: THREE.Material, kind: 'glass' | 'lit' | 'solid' = 'solid') => {
    const mesh = add(new THREE.Mesh(new THREE.BoxGeometry(r.w, h, r.d), material), kind)
    mesh.position.set(r.x, y + h / 2, r.z)
    return mesh
  }
  const coreFront = (WING_UNIT_D + CORRIDOR) / 2 + BALCONY + 0.25
  const coreBack = -(WING_UNIT_D + CORRIDOR) / 2 - 1.1
  if (cores.length) box.z0 = Math.min(box.z0, coreBack)
  if (base) {
    // The podium: arrival, club and gym behind glass, wider than the building and further out in
    // front. One under a building of wings (it fills the court between them), one under each tower.
    const grounds: Rect[] = joined
      ? [{ x: (box.x0 + box.x1) / 2, z: (box.z0 + box.z1) / 2, w: box.x1 - box.x0, d: box.z1 - box.z0 }]
      : plan.map((shape) => shape.slabs[0])
    for (const g of grounds) {
      const r = { x: g.x, z: g.z + 0.5, w: g.w + 2.2, d: g.d + 1.6 }
      block(r, 0, PODIUM_H - 0.12, litGlass(), 'lit')
      block({ ...r, w: r.w + 0.3, d: r.d + 0.3 }, PODIUM_H - 0.12, 0.12, concrete())
    }
    const ground = textLabel('G', 'right')
    ground.position.set(box.x0 - 1.5, PODIUM_H / 2, box.z1 + 1.4)
    scene.add(ground)
    labels.push(ground)
  }
  // The lift core between wings: a glass shaft proud of the balconies in front, out behind the
  // corridor where the lifts are, and higher than the roofs, with the lit recess up its face.
  for (const x of cores) {
    const height = top - base + 1.0
    block({ x, z: (coreFront + coreBack) / 2, w: CORE_W, d: coreFront - coreBack }, base, height, glass(), 'glass')
    const strip = block(
      { x, z: coreFront + 0.02, w: 0.36, d: 0.06 },
      base,
      height - 0.8,
      new THREE.MeshStandardMaterial({ color: 0xfff3d6, emissive: 0xffe2a8, emissiveIntensity: 0.9, roughness: 0.6 }),
      'lit',
    )
    strip.castShadow = false
  }
  // The roof of each wing or tower: a parapet slab, and where the project has one, the roof deck
  // with its pool and palms.
  plan.forEach((shape, i) => {
    const y = tops[i]
    for (const r of shape.slabs) block({ ...r, w: r.w + 0.06, d: r.d + 0.06 }, y, 0.14, concrete())
    if (!props.roofGarden) return
    const pool = block(
      shape.pool,
      y + 0.14,
      0.05,
      new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0ea5e9, emissiveIntensity: 0.5, roughness: 0.15 }),
      'lit',
    )
    pool.castShadow = false
    const line = shape.palms
    const run = Math.hypot(line.x1 - line.x0, line.z1 - line.z0)
    const palms = Math.max(2, Math.round(run / 1.1))
    for (let n = 0; n < palms; n++) {
      const t = n / (palms - 1)
      const px = line.x0 + (line.x1 - line.x0) * t
      const pz = line.z0 + (line.z1 - line.z0) * t
      const trunk = add(new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.05, 0.55, 6), new THREE.MeshStandardMaterial({ color: 0x8b6b4a, roughness: 1 })))
      trunk.position.set(px, y + 0.14 + 0.275, pz)
      const crown = add(new THREE.Mesh(new THREE.SphereGeometry(0.24, 8, 6), new THREE.MeshStandardMaterial({ color: 0x2f9e58, roughness: 0.9 })))
      crown.scale.y = 0.55
      crown.position.set(px, y + 0.14 + 0.6, pz)
    }
  })

  const extra = (cores.length ? 1.0 : 0) + (props.roofGarden ? 0.8 : 0.2)
  const margin = base ? 2.5 : 0
  // seen from the corner, a deep building shows some of its depth as width
  fit = { top: top + extra, width: box.x1 - box.x0 + margin + (box.z1 - box.z0) * 0.6 }
  controls.target.set((box.x0 + box.x1) / 2, (top + extra) * 0.47, (box.z0 + box.z1) / 2)
  frameBuilding()
  introStart = reduceMotion ? 0 : performance.now()
  paint()
}

// Put the camera where the whole building fits the stage, whatever its height and the stage's shape.
function frameBuilding() {
  if (!camera || !fit.top) return
  const half = THREE.MathUtils.degToRad(camera.fov / 2)
  // generous headroom: the near corner of the tower sits closer to the camera than its centre
  const forHeight = (fit.top * 0.8) / Math.tan(half)
  // seen from the corner the building is narrower than its full width: 0.56 of it each side
  // of the centre is enough, and keeps a wide building large on an upright phone
  const forWidth = (fit.width * 0.56) / (Math.tan(half) * Math.max(camera.aspect, 0.4))
  const distance = Math.max(forHeight, forWidth, 9)
  const from = new THREE.Vector3(0.58, 0.2, 0.79).normalize().multiplyScalar(distance)
  camera.position.set(controls.target.x + from.x, controls.target.y + from.y, controls.target.z + from.z)
  controls.maxDistance = distance * 2.5
  controls.minDistance = Math.min(6, distance * 0.4)
  controls.update()
}

function textLabel(text: string, align: 'right' | 'center') {
  const canvas = document.createElement('canvas')
  const wide = align === 'center'
  canvas.width = wide ? 256 : 128
  canvas.height = 64
  const ctx = canvas.getContext('2d')!
  ctx.font = `600 ${wide ? 34 : 40}px Inter, system-ui, sans-serif`
  ctx.textAlign = align
  ctx.textBaseline = 'middle'
  ctx.fillStyle = 'rgba(224, 231, 255, 0.92)'
  ctx.fillText(text, wide ? 128 : 120, 34, canvas.width - 8)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false }))
  sprite.scale.set(wide ? 3 : 1.5, 0.75, 1)
  sprite.center.set(wide ? 0.5 : 1, 0.5)
  return sprite
}

function dispose(root: THREE.Object3D) {
  root.traverse((o) => {
    const mesh = o as THREE.Mesh
    mesh.geometry?.dispose?.()
    const m = mesh.material as THREE.Material | THREE.Material[] | undefined
    if (Array.isArray(m)) m.forEach((x) => x.dispose())
    else m?.dispose?.()
  })
}

function paint() {
  const anySelected = !!props.selected && floorGroups.some((f) => same(f.floor))
  for (const f of floorGroups) {
    const isSelected = same(f.floor)
    f.group.userData.lift = isSelected ? 0.22 : f === hovered ? 0.1 : 0
    f.group.userData.grow = isSelected ? 1.07 : f === hovered ? 1.03 : 1
    const faded = anySelected && !isSelected
    f.group.traverse((o) => {
      if (!o.userData.unit && !o.userData.slab) return
      const m = (o as THREE.Mesh).material as THREE.MeshPhysicalMaterial
      // after dark the homes glow from inside, as lit windows do
      if (o.userData.unit) m.emissiveIntensity = (isSelected ? 0.6 : f === hovered ? 0.35 : 0.12) + night * 0.55
      // and the corridor lights are on
      if (o.userData.corridor) m.emissiveIntensity = 0.05 + night * 0.4
      // the chosen floor stands out: the others step back
      if (m.transparent !== faded) m.needsUpdate = true
      m.transparent = faded
      m.opacity = faded ? (o.userData.slab ? 0.12 : 0.34) : 1
      m.depthWrite = !faded
      for (const child of o.children) ((child as THREE.LineSegments).material as THREE.LineBasicMaterial).opacity = faded ? 0.1 : 0.28
    })
  }
  // The structure steps back with the other floors when one is chosen, and lights up after dark.
  structure?.traverse((o) => {
    const kind = o.userData.kind as string | undefined
    if (!kind) return
    const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial
    if (m.transparent !== anySelected) m.needsUpdate = true
    m.transparent = anySelected
    m.opacity = anySelected ? 0.16 : 1
    m.depthWrite = !anySelected
    if (kind === 'lit') m.emissiveIntensity = (o.userData.day || 0) + night * 0.9
  })
}
const same = (floor: StackFloor) => !!props.selected && props.selected.tower === floor.tower && props.selected.floor === floor.floor

// Each frame: floors rise into place once when the building opens, then sit at their height
// (plus the small lift of the hovered or chosen floor).
function settle(now: number) {
  const elapsed = introStart ? (now - introStart) / 1000 : Infinity
  for (const f of floorGroups) {
    const t = Math.min(1, Math.max(0, (elapsed - f.order * 0.035) / 0.5))
    const ease = 1 - Math.pow(1 - t, 3)
    f.group.visible = t > 0
    f.group.position.y = f.baseY + (f.group.userData.lift || 0) - (1 - ease) * 1.4
    const scale = (f.group.userData.grow || 1) * (0.6 + 0.4 * ease)
    f.group.scale.setScalar(scale)
    // grow about the wing's own middle, not the middle of the scene
    f.group.position.x = f.pivot.x * (1 - scale)
    f.group.position.z = f.pivot.z * (1 - scale)
  }
}

function floorAt(event: PointerEvent) {
  if (!renderer) return null
  const rect = renderer.domElement.getBoundingClientRect()
  pointer.set(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1)
  raycaster.setFromCamera(pointer, camera)
  const hit = raycaster
    .intersectObjects(
      floorGroups.map((f) => f.group),
      true,
    )
    .find((h) => (h.object as THREE.Mesh).isMesh)
  if (!hit) return null
  return floorGroups.find((f) => f.group === hit.object.parent) || null
}

function onMove(event: PointerEvent) {
  const f = floorAt(event)
  if (f !== hovered) {
    hovered = f
    paint()
  }
  if (f && host.value) {
    const rect = host.value.getBoundingClientRect()
    const free = f.floor.units.filter((u) => u.status === 'Available').length
    hint.value = {
      x: event.clientX - rect.left,
      y: event.clientY - rect.top,
      text: `${f.floor.tower ? f.floor.tower + ' · ' : ''}Floor ${f.floor.floor} · ${free} of ${f.floor.units.length} available`,
    }
    renderer!.domElement.style.cursor = 'pointer'
  } else {
    hint.value = null
    if (renderer) renderer.domElement.style.cursor = 'grab'
  }
}

function onUp(event: PointerEvent) {
  // a click, not the end of a drag
  if (Math.hypot(event.clientX - downAt.x, event.clientY - downAt.y) > 6) return
  const f = floorAt(event)
  if (f) emit('pick', f.floor)
}

onMounted(() => {
  const el = host.value!
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFSoftShadowMap
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.15
  el.appendChild(renderer.domElement)
  scene = new THREE.Scene()
  scene.fog = new THREE.Fog(0x0b1030, 60, 220)
  camera = new THREE.PerspectiveCamera(38, 1, 0.1, 600)
  sky = new THREE.HemisphereLight(0xdbe4ff, 0x1a1552, 1.15)
  scene.add(sky)
  sun = new THREE.DirectionalLight(0xffffff, 2.1)
  sun.position.set(18, 40, 24)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 60, bottom: -10 })
  scene.add(sun)
  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(90, 64),
    new THREE.MeshStandardMaterial({ color: 0x161a4a, roughness: 1 }),
  )
  ground.rotation.x = -Math.PI / 2
  ground.position.y = -0.06
  ground.receiveShadow = true
  scene.add(ground)
  const grid = new THREE.GridHelper(180, 90, 0x4f46e5, 0x272b6b)
  ;(grid.material as THREE.Material).opacity = 0.35
  ;(grid.material as THREE.Material).transparent = true
  grid.position.y = -0.05
  scene.add(grid)
  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.enablePan = false
  controls.maxPolarAngle = Math.PI / 2 - 0.04
  controls.minDistance = 4
  controls.autoRotate = !reduceMotion
  controls.autoRotateSpeed = 0.7
  controls.addEventListener('start', () => {
    controls.autoRotate = false
    touched = true
  })
  build()
  light()
  const resize = () => {
    const w = el.clientWidth
    const h = el.clientHeight
    if (!w || !h || !renderer) return
    renderer.setSize(w, h, false)
    renderer.domElement.style.width = '100%'
    renderer.domElement.style.height = '100%'
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    if (controls.autoRotate || !touched) frameBuilding()
  }
  observer = new ResizeObserver(resize)
  observer.observe(el)
  resize()
  renderer.domElement.addEventListener('pointermove', onMove)
  renderer.domElement.addEventListener('pointerdown', (e) => (downAt = { x: e.clientX, y: e.clientY }))
  renderer.domElement.addEventListener('pointerup', onUp)
  renderer.domElement.addEventListener('pointerleave', () => {
    hovered = null
    hint.value = null
    paint()
  })
  const tick = () => {
    frame = requestAnimationFrame(tick)
    settle(performance.now())
    controls.update()
    renderer!.render(scene, camera)
  }
  tick()
})

watch(() => [props.floors, props.joined, props.roofGarden], build)
watch(() => props.selected, paint)
watch(() => props.hour, light)

// Where the sun stands over Colombo (6.93° N) at this hour today: the usual declination and
// hour-angle formulas, as in an ordinary sunlight study. Night is simply the sun below the horizon.
const LATITUDE = THREE.MathUtils.degToRad(6.93)
function sunAt(hour: number) {
  const now = new Date()
  const day = Math.floor((now.getTime() - new Date(now.getFullYear(), 0, 0).getTime()) / 86400000)
  const decl = THREE.MathUtils.degToRad(23.44) * Math.sin(((2 * Math.PI) / 365) * (284 + day))
  const ha = THREE.MathUtils.degToRad(15 * (hour - 12))
  const elevation = Math.asin(Math.sin(LATITUDE) * Math.sin(decl) + Math.cos(LATITUDE) * Math.cos(decl) * Math.cos(ha))
  const azimuth = Math.atan2(-Math.sin(ha), Math.tan(decl) * Math.cos(LATITUDE) - Math.sin(LATITUDE) * Math.cos(ha))
  return { elevation, azimuth }
}
function light() {
  if (!sun || !sky) return
  if (props.hour === undefined) {
    night = 0
    paint()
    return
  }
  const { elevation, azimuth } = sunAt(props.hour)
  const up = Math.max(0, Math.sin(elevation))
  // the sun's direction in the scene: north is -z, east is +x
  const r = 60
  sun.position.set(
    r * Math.cos(elevation) * Math.sin(azimuth),
    Math.max(2, r * Math.sin(elevation)),
    -r * Math.cos(elevation) * Math.cos(azimuth),
  )
  const low = 1 - Math.min(1, up * 2.2)
  sun.color.setRGB(1, 1 - low * 0.35, 1 - low * 0.6)
  sun.intensity = 0.15 + 2.2 * Math.min(1, up * 1.6)
  night = Math.min(1, Math.max(0, (0.12 - Math.sin(elevation)) / 0.24))
  sky.intensity = 0.35 + 0.85 * (1 - night)
  sky.color.setRGB(0.86 - night * 0.45, 0.89 - night * 0.4, 1)
  paint()
}

onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  observer?.disconnect()
  controls?.dispose()
  for (const l of labels) l.material.map?.dispose()
  if (scene) dispose(scene)
  renderer?.dispose()
  renderer?.domElement.remove()
  renderer = null
})
</script>

<template>
  <div ref="host" class="relative size-full select-none" role="img" aria-label="Building diagram. Use the floor list to choose a floor.">
    <div
      v-if="hint"
      class="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full whitespace-nowrap rounded-lg bg-white px-3 py-1.5 text-xs font-semibold text-gray-900 shadow-lg"
      :style="{ left: hint.x + 'px', top: hint.y - 12 + 'px' }"
    >
      {{ hint.text }}
    </div>
  </div>
</template>
