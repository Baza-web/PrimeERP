<script setup lang="ts">
// The building, drawn from the real inventory: one slab per floor, one glazed home per apartment,
// its balcony front coloured by availability. The number of floors and apartments is exactly what
// is in PRIME OS. It is dressed like the building in the project's pictures (blue glass, white
// floor lines, the marina in front) so a visitor can walk round it and choose a home.
// Around the homes it draws the structure a visitor recognises from the project's pictures, in
// plain glass and concrete so it is never mistaken for inventory: the ground-floor podium, the
// lift core that joins the wings of one building, and the roof deck.
// Choosing a floor opens the building at it, slowly: the floors above lift away, the rest goes, and
// the camera comes round to look down on that floor alone, its rooms open (the same sample layout as
// the floor plan). Behind it all is the project's own picture of its surroundings, all the way round.
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { big, mirrored } from './bigScreen'
import { levelLabel } from './homeJourney'
import { ROW_H, drawHome, easeInOut, pinOf, type PlateUnit } from './homePlan'
import type { Around } from './around'
import { homeOn, indoors, inset, middle, nearestTower, onFront, onPicture, placeName, within, type Plate, type PlateHome, type Point } from './plate'

export interface StackUnit {
  name: string
  unit_code: string
  status: string
  /** shown as sold or reserved for a demo */
  status_is_demo?: boolean
  /** Floor area, any unit: along a wing a larger home is drawn wider. */
  size?: number | null
  /** What the home looks out on, when the inventory says. */
  view?: string | null
  /** its place on the building's outline, and how many levels it rises through */
  position?: string | null
  span?: number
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
  /** The towers are wings of one building, joined at a lift core (not towers standing apart).
   * A wing has homes on both sides of a corridor down its middle: the first half of a floor's
   * homes look into the court, the rest outwards. Two wings or four make a U open to the front;
   * any other number stand in a line. */
  joined?: boolean
  /** The roof is a deck with a pool and planting, as the project's pictures show. */
  roofGarden?: boolean
  /** what is around the building, shown behind it */
  around?: Around | null
  /** the home just left: its floor is already open, and the camera moves back from it */
  from?: string | null
  /** what the inventory says of a home, to draw its rooms from */
  plan?: (unit: StackUnit) => PlateUnit
  /** the homes a buyer is looking for: they glow and the others go quiet */
  matches?: Set<string> | null
  /** the building's real outline: homes, corridors and grounds are drawn to it instead of from shares */
  plate?: Plate | null
  /** a home's own floor plan, for each level it has */
  planPicture?: (unit: StackUnit, storey: number) => string | null
}>()
const emit = defineEmits<{ pick: [floor: StackFloor]; open: [unit: StackUnit, floor: StackFloor] }>()

const host = ref<HTMLDivElement | null>(null)
const hint = ref<{ x: number; y: number; text: string } | null>(null)

const STATUS_COLOR: Record<string, number> = {
  Available: 0x10b981,
  Reserved: 0xf59e0b,
  Sold: 0x6366f1,
  'Handed Over': 0x6366f1,
}

// a home that fits what the buyer asked for, and one that does not
const FIT = new THREE.Color(0xfbbf24)
const QUIET = new THREE.Color(0x47536b)

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene
let camera: THREE.PerspectiveCamera
let controls: OrbitControls
let frame = 0
let observer: ResizeObserver | null = null
// pivot: the middle of the floor's own wing, which it grows and shrinks about
interface Spot {
  unit: StackUnit
  x: number
  z: number
  long: number
  deep: number
  alongX: boolean
  out: 1 | -1
  /** its place in the row, and on its floor */
  at: number
  place: number
  /** on a real outline: its shape here, and which of its levels this is */
  shape?: PlateHome
  storey?: number
}
const floorGroups: { group: THREE.Group; floor: StackFloor; baseY: number; order: number; pivot: { x: number; z: number }; reach: number; spots: Spot[] }[] = []
const labels: THREE.Sprite[] = []
// podium, core and roof: structure, not homes
let structure: THREE.Group | null = null
let fit = { top: 0, width: 0 }
let sun: THREE.DirectionalLight
let water: THREE.Mesh | null = null
let groundMesh: THREE.Mesh | null = null
let sky: THREE.HemisphereLight
let night = 0
let introStart = 0
const raycaster = new THREE.Raycaster()
const pointer = new THREE.Vector2()
let hovered: (typeof floorGroups)[number] | null = null
let hoveredUnit: string | null = null
let facade: { day: THREE.CanvasTexture; lit: THREE.CanvasTexture } | null = null
let backdrop: THREE.CanvasTexture | null = null
// the building's glass, before a home's status tints it
const GLASS = new THREE.Color(0xc4d8f2)
// deeper, as the brochure shows it between its white balconies
const SEA_GLASS = new THREE.Color(0x86b4e6)
const WHITE = new THREE.Color(0xf6f4ef)

// One window bay, repeated along every home: glass between dark mullions over a white floor
// edge. `lit` is the same bay after dark, the room behind it lit.
function bayTextures() {
  const draw = (lit: boolean) => {
    const c = document.createElement('canvas')
    c.width = 64
    c.height = 128
    const g = c.getContext('2d')!
    if (lit) {
      g.fillStyle = '#000'
      g.fillRect(0, 0, 64, 128)
      const glow = g.createLinearGradient(0, 14, 0, 112)
      glow.addColorStop(0, '#ffd9a0')
      glow.addColorStop(1, '#c98a45')
      g.fillStyle = glow
      g.fillRect(7, 16, 50, 92)
    } else {
      const pane = g.createLinearGradient(0, 0, 0, 128)
      pane.addColorStop(0, '#ffffff')
      pane.addColorStop(0.55, '#dce7f6')
      pane.addColorStop(1, '#bccbe2')
      g.fillStyle = pane
      g.fillRect(0, 0, 64, 128)
      g.fillStyle = 'rgba(255,255,255,0.35)'
      g.fillRect(12, 18, 10, 86)
      // mullions
      g.fillStyle = '#56637a'
      g.fillRect(0, 0, 5, 128)
      g.fillRect(59, 0, 5, 128)
      g.fillRect(30, 12, 3, 100)
      // the floor above
      g.fillStyle = '#eef2f8'
      g.fillRect(0, 0, 64, 10)
    }
    const t = new THREE.CanvasTexture(c)
    t.colorSpace = THREE.SRGBColorSpace
    t.wrapS = THREE.RepeatWrapping
    t.wrapT = THREE.RepeatWrapping
    t.anisotropy = 4
    return t
  }
  return { day: draw(false), lit: draw(true) }
}
let downAt = { x: 0, y: 0 }
let touched = false
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

const UNIT_W = 1.5
const UNIT_D = 1.7
const FLOOR_H = 0.56
const GAP = 0.09
const CORE_W = 1.9
const PODIUM_H = 1.0
// a wing: homes either side of a corridor down the middle, a little wider than in a tower
const WING_UNIT_W = 2.25
const WING_UNIT_D = 2.0
const CORRIDOR = 0.5
const BALCONY = 0.3
const WING_DEPTH = WING_UNIT_D * 2 + CORRIDOR

// A wing floor's homes, split between its two sides: the first half look into the court, the
// rest outwards, counted back along the corridor as the floor plan numbers them.
function sides(units: StackUnit[]): [StackUnit[], StackUnit[]] {
  const half = Math.ceil(units.length / 2)
  return [units.slice(0, half), units.slice(half).reverse()]
}

// A strip of homes on a floor: its centre line on the ground, and how deep the homes are.
interface Strip {
  x0: number
  z0: number
  x1: number
  z1: number
  thick: number
  /** which way its homes look: along +x or +z, or the other way */
  out?: 1 | -1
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
      const row = (z: number, thick: number): Strip => ({ x0, z0: z, x1: x0 + w, z1: z, thick, out: z < 0 ? -1 : 1 })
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
  const depth = WING_DEPTH
  const front = depth / 2
  // the middle of each row of homes, out from the corridor
  const off = CORRIDOR / 2 + WING_UNIT_D / 2
  // how long a wing is: the homes of its fuller side
  const run = (n: number) => Math.max(1, Math.ceil(n / 2)) * WING_UNIT_W
  // a wing along the back of the court, from x = a to x = b: the court side faces the front
  const across = (a: number, b: number, dir: number): Pick<Shape, 'slabs' | 'corridors' | 'pool' | 'palms'> & { court: Strip; outside: Strip } => ({
    court: { x0: a, z0: off, x1: b, z1: off, thick: WING_UNIT_D, out: 1 },
    outside: { x0: a, z0: -off, x1: b, z1: -off, thick: WING_UNIT_D, out: -1 },
    slabs: [{ x: (a + b) / 2, z: 0, w: Math.abs(b - a) + 0.05, d: depth + BALCONY * 2 }],
    corridors: [{ x: (a + b) / 2, z: 0, w: Math.abs(b - a), d: CORRIDOR - 0.04 }],
    pool: { x: (a + b) / 2, z: off, w: Math.abs(b - a) * 0.62, d: 0.7 },
    palms: { x0: a + dir * 0.45, z0: -off, x1: b - dir * 0.45, z1: -off, thick: 0 },
  })
  // a wing coming forward from the corner at x = turn, as far as z = end: the court side is the
  // one nearer the middle. Its outer row runs right back to the corner of the building; the
  // inside of the corner, where it meets the wing beside it, is stairs and services.
  const forward = (turn: number, end: number, dir: number): Pick<Shape, 'slabs' | 'corridors' | 'pool' | 'palms'> & { court: Strip; outside: Strip } => {
    const mid = turn + (dir * depth) / 2
    const centre = (end - depth / 2) / 2
    return {
      court: { x0: mid - dir * off, z0: front, x1: mid - dir * off, z1: end, thick: WING_UNIT_D, out: dir > 0 ? -1 : 1 },
      outside: { x0: mid + dir * off, z0: -depth / 2, x1: mid + dir * off, z1: end, thick: WING_UNIT_D, out: dir > 0 ? 1 : -1 },
      slabs: [{ x: mid, z: centre, w: depth + BALCONY * 2, d: end + depth / 2 + 0.1 }],
      corridors: [
        { x: mid, z: centre, w: CORRIDOR - 0.04, d: end + depth / 2 },
        { x: mid - dir * off, z: 0, w: WING_UNIT_D - 0.04, d: depth - 0.04 },
      ],
      pool: { x: mid - dir * off, z: (front + end) / 2, w: 0.7, d: (end - front) * 0.62 },
      palms: { x0: mid + dir * off, z0: -depth / 2 + 0.6, x1: mid + dir * off, z1: end - 0.6, thick: 0 },
    }
  }
  if (towers.length === 2) {
    // Two wings: a U open to the front. Each wing runs out from the lift core, then turns and
    // comes forward: the first half of its homes on the way out, the rest on the way forward.
    towers.forEach((tower, i) => {
      const dir = i === 0 ? -1 : 1
      const onBase = Math.max(1, Math.ceil(most[i] / 2))
      const inner = (dir * CORE_W) / 2
      const turn = inner + dir * run(onBase)
      const end = front + run(Math.max(1, most[i] - onBase))
      const base = across(inner, turn, dir)
      const arm = forward(turn, end, dir)
      out.push({
        tower,
        place: (units) => {
          // Which side of the corridor a home is on comes first (the same rule as the floor
          // plan); each side then runs out along the base and forward along the arm.
          const [court, outside] = sides(units)
          const onBase = (list: StackUnit[]) => (list.length < 2 ? list.length : Math.ceil(list.length / 2))
          return [
            { strip: base.court, units: court.slice(0, onBase(court)) },
            { strip: base.outside, units: outside.slice(0, onBase(outside)) },
            { strip: arm.court, units: court.slice(onBase(court)) },
            { strip: arm.outside, units: outside.slice(onBase(outside)) },
          ]
        },
        slabs: [...base.slabs, ...arm.slabs],
        corridors: [...base.corridors, ...arm.corridors],
        pool: base.pool,
        palms: arm.palms,
        numbers: i === 0 ? { x: turn + dir * depth - 0.75, z: end + 0.3 } : null,
        name: { x: (inner + turn) / 2, z: 0 },
      })
    })
    cores.push(0)
    return { out, cores, joined }
  }
  if (towers.length === 4) {
    // Four wings: a U open to the front. The two middle wings run out from the lift core; the
    // first and last come forward from their far ends.
    ;[1, 2].forEach((i) => {
      const dir = i === 1 ? -1 : 1
      const inner = (dir * CORE_W) / 2
      const far = inner + dir * run(most[i])
      const wing = across(inner, far, dir)
      out.push({
        tower: towers[i],
        place: (units) => {
          const [court, outside] = sides(units)
          return [
            { strip: wing.court, units: court },
            { strip: wing.outside, units: outside },
          ]
        },
        slabs: wing.slabs,
        corridors: wing.corridors,
        pool: wing.pool,
        palms: wing.palms,
        numbers: null,
        name: { x: (inner + far) / 2, z: 0 },
      })
    })
    ;[0, 3].forEach((i) => {
      const dir = i === 0 ? -1 : 1
      const turn = (dir * CORE_W) / 2 + dir * run(most[i === 0 ? 1 : 2]) // the far end of the wing beside it
      const end = front + run(most[i])
      const wing = forward(turn, end, dir)
      out.push({
        tower: towers[i],
        place: (units) => {
          const [court, outside] = sides(units)
          return [
            { strip: wing.court, units: court },
            { strip: wing.outside, units: outside },
          ]
        },
        slabs: wing.slabs,
        corridors: wing.corridors,
        pool: wing.pool,
        palms: wing.palms,
        numbers: i === 0 ? { x: turn + dir * depth - 0.75, z: end + 0.3 } : null,
        name: { x: turn + (dir * depth) / 2, z: (end - depth / 2) / 2 },
      })
    })
    // back in the order the wings were given
    out.sort((a, b) => towers.indexOf(a.tower) - towers.indexOf(b.tower))
    cores.push(0)
    return { out, cores, joined }
  }
  // Any other number of wings: in a line, a lift core between each pair.
  const widths = most.map((n) => run(n))
  const total = widths.reduce((a, w) => a + w, 0) + (towers.length - 1) * CORE_W
  let x0 = -total / 2
  towers.forEach((tower, i) => {
    const w = widths[i]
    const wing = across(x0, x0 + w, 1)
    out.push({
      tower,
      place: (units) => {
        const [court, outside] = sides(units)
        return [
          { strip: wing.court, units: court },
          { strip: wing.outside, units: outside },
        ]
      },
      slabs: wing.slabs,
      corridors: wing.corridors,
      pool: wing.pool,
      palms: wing.palms,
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
  shown = null
  rooms = null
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
  plantings = []
  facade ||= bayTextures()

  if (props.plate) return buildOnPlate(props.plate)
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
    const reach = Math.max(
      ...shape.slabs.flatMap((r) => [-1, 1].flatMap((i) => [-1, 1].map((j) => Math.hypot(r.x + (i * r.w) / 2 - pivot.x, r.z + (j * r.d) / 2 - pivot.z)))),
    )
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
      const spots: Spot[] = []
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
          const status = new THREE.Color(STATUS_COLOR[unit.status] ?? 0x94a3b8)
          const wide = alongX ? long : strip.thick - 0.07
          const deep = alongX ? strip.thick - 0.07 : long
          const geometry = new THREE.BoxGeometry(wide, height, deep)
          // window bays along the home: about one every 0.55, on every wall
          const uv = geometry.attributes.uv
          for (let n = 0; n < uv.count; n++) {
            const face = Math.floor(n / 4) // +x, -x, +y, -y, +z, -z
            const run = face < 2 ? deep : wide
            uv.setX(n, uv.getX(n) * Math.max(1, Math.round(run / 0.55)))
            uv.setY(n, uv.getY(n) * span)
          }
          const mesh = new THREE.Mesh(
            geometry,
            new THREE.MeshPhysicalMaterial({
              color: GLASS.clone().lerp(status, 0.14),
              map: facade!.day,
              roughness: 0.18,
              metalness: 0.1,
              clearcoat: 0.8,
              emissive: 0xffc98a,
              emissiveMap: facade!.lit,
              emissiveIntensity: 0,
            }),
          )
          const mid = at + share / 2
          const x = alongX ? strip.x0 + mid : strip.x0
          const z = alongX ? strip.z0 : strip.z0 + mid
          mesh.position.set(x, height / 2, z)
          spots.push({ unit, x, z, long, deep: strip.thick - 0.07, alongX, out: strip.out || 1, at: units.indexOf(unit), place: floor.units.indexOf(unit) })
          at += share
          mesh.castShadow = true
          mesh.receiveShadow = true
          mesh.userData.unit = unit
          // not every home has its lights on
          mesh.userData.lit = 0.35 + ((unit.unit_code.charCodeAt(unit.unit_code.length - 1) * 7 + floor.floor * 13) % 10) / 15
          group.add(mesh)
          // The balcony front, all round the home: this is what says available, reserved or sold.
          const band = new THREE.Mesh(
            new THREE.BoxGeometry(alongX ? wide : wide + BALCONY * 0.9, FLOOR_H * 0.3, alongX ? deep + BALCONY * 0.9 : deep),
            new THREE.MeshStandardMaterial({ color: status, roughness: 0.35, emissive: status, emissiveIntensity: 0.35 }),
          )
          band.position.set(x, FLOOR_H * 0.15, z)
          band.userData.band = unit
          band.userData.unit = unit
          group.add(band)
        }
      }
      // the corridor between the homes (and, at a corner, the stairs and services)
      for (const r of shape.corridors) {
        const corridor = new THREE.Mesh(
          new THREE.BoxGeometry(r.w, height, r.d),
          new THREE.MeshStandardMaterial({ color: 0xa9c0e4, roughness: 0.35, emissive: 0xffd9a0, emissiveIntensity: 0.05 }),
        )
        corridor.position.set(r.x, height / 2, r.z)
        corridor.userData.slab = true
        corridor.userData.corridor = true
        corridor.castShadow = true
        group.add(corridor)
      }
      group.position.y = y
      scene.add(group)
      floorGroups.push({ group, floor, baseY: y, order: floor.floor - minFloor, pivot, reach, spots })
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
  const block = (r: Rect, y: number, h: number, material: THREE.Material, kind: 'glass' | 'lit' | 'solid' = 'solid') => {
    const mesh = add(new THREE.Mesh(new THREE.BoxGeometry(r.w, h, r.d), material), kind)
    mesh.position.set(r.x, y + h / 2, r.z)
    return mesh
  }
  const coreFront = WING_DEPTH / 2 + BALCONY + 0.25
  const coreBack = -WING_DEPTH / 2 - BALCONY - 0.6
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

  waterfront(box, base ? 3.4 : 1.6)
  settleIn(box, top, (cores.length ? 1.0 : 0) + (props.roofGarden ? 0.8 : 0.2), base ? 2.5 : 0)
}

// ---- what every building stands in ------------------------------------------------------------
interface Ground {
  x0: number
  x1: number
  z0: number
  z1: number
}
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

// The quay in front of the building, its palms, and the marina beyond it.
function waterfront(box: Ground, out: number) {
  const centre = (box.x0 + box.x1) / 2
  const quay = box.z1 + out
  // With a picture of the surroundings the building stands on its own quay with water all round, as
  // far as the town in the picture; without one, on paving with the water in front.
  const island = !!props.around
  if (setting()) {
    // the ground and the quays come with the place itself; the sea lies 2.6 m under the promenade
    water?.position.set(0, -2.6 * METRE, 0)
    if (groundMesh) groundMesh.visible = false
    standIn()
    return
  }
  if (water) water.position.set(centre, island ? -0.12 : -0.045, island ? 0 : quay + 300)
  if (groundMesh) {
    const wide = Math.max(box.x1 - box.x0, box.z1 - box.z0) * 0.5 + 9
    groundMesh.scale.setScalar(island ? wide / 600 : 1)
    groundMesh.position.set(island ? centre : 0, -0.06, island ? quay - wide : 0)
  }
  const edge = add(
    new THREE.Mesh(new THREE.BoxGeometry(box.x1 - box.x0 + 16, 0.12, 0.9), new THREE.MeshStandardMaterial({ color: 0xe7e2d6, roughness: 0.9 })),
  )
  edge.position.set(centre, 0, quay - 0.45)
  const along = box.x1 - box.x0 + 12
  const spots: THREE.Vector3[] = []
  for (let n = 0, count = Math.max(4, Math.round(along / 2.6)); n < count; n++) spots.push(new THREE.Vector3(centre - along / 2 + (along * n) / (count - 1), 0, quay - 1.3))
  trees(spots, 1)
}
// Palms, all of them in two drawings: their trunks and their crowns.
function trees(spots: THREE.Vector3[], size: number) {
  if (!spots.length) return
  const parts: [THREE.BufferGeometry, number, number][] = [
    [new THREE.CylinderGeometry(0.05, 0.08, 1.3, 6), 0x8b6b4a, 0.65],
    [new THREE.SphereGeometry(0.5, 8, 6).scale(1, 0.5, 1), 0x2f9e58, 1.4],
  ]
  for (const [shape, color, up] of parts) {
    const mesh = new THREE.InstancedMesh(shape, new THREE.MeshStandardMaterial({ color, roughness: 0.95 }), spots.length)
    spots.forEach((p, i) => {
      // not all the same height
      const k = size * (0.85 + ((i * 7) % 5) * 0.07)
      mesh.setMatrixAt(i, new THREE.Matrix4().compose(new THREE.Vector3(p.x, p.y + up * k, p.z), new THREE.Quaternion(), new THREE.Vector3(k, k, k)))
    })
    add(mesh)
    mesh.userData.y = spots[0].y
    plantings.push(mesh)
  }
  treeSpots.push(...spots.map((p) => ({ p, k: size * 1.25 })))
}
// The building is up: look at all of it, and open the floor that was chosen.
function settleIn(box: Ground, top: number, extra: number, margin: number) {
  // seen from the corner, a deep building shows some of its depth as width
  fit = { top: top + extra, width: box.x1 - box.x0 + margin + (box.z1 - box.z0) * 0.6 }
  controls.target.set((box.x0 + box.x1) / 2, (top + extra) * 0.47, (box.z0 + box.z1) / 2)
  frameBuilding()
  introStart = reduceMotion || props.selected ? 0 : performance.now()
  openness = 0
  fadedAt = -1
  paint()
  if (props.selected) openAt(true)
}

// ---- a building with its real outline ------------------------------------------------------------
// The same building, drawn to the developer's floor plans: every home in its own shape and place, the
// corridors and lifts between them, and the gardens, pools and decks round it. The top of the plan is
// the front of the scene.
const METRE = 0.2
const STOREY = FLOOR_H + GAP
const flat = (p: Point): Point => [-p[0] * METRE, -p[1] * METRE]
interface Prism {
  at: Point[]
  y: number
  h: number
}
// Upright blocks on any outline, as one drawing. `bays` repeats the window along the walls.
function prisms(list: Prism[], bays = false) {
  const place: number[] = []
  const uv: number[] = []
  for (const { at, y, h } of list) {
    let pts = at.map(flat).map(([x, z]) => new THREE.Vector2(x, z))
    if (THREE.ShapeUtils.area(pts) < 0) pts = pts.reverse()
    pts.forEach((a, i) => {
      const b = pts[(i + 1) % pts.length]
      const run = bays ? Math.max(1, Math.round(a.distanceTo(b) / 0.55)) : 1
      const rows = bays ? Math.max(1, Math.round(h / STOREY)) : 1
      place.push(a.x, y, a.y, a.x, y + h, a.y, b.x, y + h, b.y, a.x, y, a.y, b.x, y + h, b.y, b.x, y, b.y)
      uv.push(0, 0, 0, rows, run, rows, 0, 0, run, rows, run, 0)
    })
    for (const [i, j, k] of THREE.ShapeUtils.triangulateShape(pts, [])) {
      for (const n of [k, j, i]) place.push(pts[n].x, y + h, pts[n].y)
      for (const n of [i, j, k]) place.push(pts[n].x, y, pts[n].y)
      for (let n = 0; n < 6; n++) uv.push(0.5, 0.96)
    }
  }
  const shape = new THREE.BufferGeometry()
  shape.setAttribute('position', new THREE.Float32BufferAttribute(place, 3))
  shape.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
  shape.computeVertexNormals()
  return shape
}
const homeSpan = (u: StackUnit) => Math.max(1, u.span || 1)
function buildOnPlate(plate: Plate) {
  // a home that is not on the outline has no place in the drawing; it stays in the lists
  const placed = props.floors.flatMap((floor) => floor.units.flatMap((unit) => (unit.position && plate.homes[unit.position] ? [{ floor, unit, shape: plate.homes[unit.position] }] : [])))
  if (!placed.length) return
  const towers = [...new Set(placed.map((p) => p.floor.tower))]
  const seen = [...new Map(placed.map((p) => [`${p.floor.tower}|${p.unit.position}`, { tower: p.floor.tower, at: middle(p.shape.at) }])).values()]
  const parts = plate.structure.map((s) => ({ ...s, tower: nearestTower(s.at, seen) }))
  const lowest = Math.min(...props.floors.map((f) => f.floor), 0)
  const yOf = (floor: number) => (floor - lowest) * STOREY
  const box: Ground = { x0: Infinity, x1: -Infinity, z0: Infinity, z1: -Infinity }
  const cover = (b: Ground, at: Point[]) => {
    for (const [x, z] of at.map(flat)) {
      b.x0 = Math.min(b.x0, x)
      b.x1 = Math.max(b.x1, x)
      b.z0 = Math.min(b.z0, z)
      b.z1 = Math.max(b.z1, z)
    }
  }
  let top = 0
  const caps: Prism[] = []
  const lifts: Prism[] = []
  for (const tower of towers) {
    const own: Ground = { x0: Infinity, x1: -Infinity, z0: Infinity, z1: -Infinity }
    const homes = placed.filter((p) => p.floor.tower === tower)
    homes.forEach((p) => cover(own, p.shape.at))
    box.x0 = Math.min(box.x0, own.x0)
    box.x1 = Math.max(box.x1, own.x1)
    box.z0 = Math.min(box.z0, own.z0)
    box.z1 = Math.max(box.z1, own.z1)
    const pivot = { x: (own.x0 + own.x1) / 2, z: (own.z0 + own.z1) / 2 }
    const reach = Math.hypot(own.x1 - own.x0, own.z1 - own.z0) / 2
    const partsOn = (n: number) => parts.filter((s) => s.tower === tower && n >= s.floors[0] && n <= s.floors[1])
    let towerTop = 0
    for (const floor of props.floors.filter((f) => f.tower === tower)) {
      const group = new THREE.Group()
      const spots: Spot[] = []
      const slabs: Prism[] = []
      const above: Prism[] = [] // slabs of the upper levels of homes that rise through several
      const here = homes.filter((p) => p.floor === floor)
      here.forEach(({ unit, shape }) => {
        const levels = Array.from({ length: homeSpan(unit) }, (_, n) => ({ y: n * STOREY, shape: homeOn(plate, unit.position!, floor.floor + n)! }))
        towerTop = Math.max(towerTop, yOf(floor.floor) + levels.length * STOREY)
        slabs.push({ at: shape.at, y: -0.05, h: 0.05 })
        levels.slice(1).forEach((l) => above.push({ at: l.shape.at, y: l.y - 0.05, h: 0.05 }))
        const status = new THREE.Color(STATUS_COLOR[unit.status] ?? 0x94a3b8)
        const mesh = new THREE.Mesh(
          // the walls of a level reach the slab of the next, so a home of several storeys has no gap in it
          prisms(levels.map((l, n) => ({ at: inset(indoors(plate, l.shape), 0.12), y: l.y, h: n < levels.length - 1 ? STOREY - 0.05 : FLOOR_H })), true),
          new THREE.MeshPhysicalMaterial({
            color: GLASS.clone().lerp(status, 0.14),
            map: facade!.day,
            roughness: 0.18,
            metalness: 0.1,
            clearcoat: 0.8,
            emissive: 0xffc98a,
            emissiveMap: facade!.lit,
            emissiveIntensity: 0,
          }),
        )
        mesh.castShadow = true
        mesh.receiveShadow = true
        mesh.userData.unit = unit
        mesh.userData.lit = 0.35 + (([...unit.unit_code].reduce((a, c) => a + c.charCodeAt(0), 0) * 7) % 10) / 15
        group.add(mesh)
        for (const part of [levels.slice(0, 1), levels.slice(1)]) {
          if (!part.length) continue
          const band = new THREE.Mesh(
            prisms(part.map((l) => ({ at: inset(l.shape.at, 0.1), y: l.y, h: FLOOR_H * 0.3 }))),
            new THREE.MeshStandardMaterial({ color: status, roughness: 0.35, emissive: status, emissiveIntensity: 0.35 }),
          )
          Object.assign(band.userData, { band: unit, unit, stands: true, upper: part[0].y > 0 })
          group.add(band)
        }
        spots.push(plateSpot(unit, shape, 0, floor))
        // the roof, where nothing stands on it
        const last = levels[levels.length - 1]
        const next = floor.floor + levels.length
        const c = middle(last.shape.body || last.shape.at)
        if (!homes.some((p) => next >= p.floor.floor && next < p.floor.floor + homeSpan(p.unit) && within(c, homeOn(plate, p.unit.position!, next)!.at)))
          caps.push({ at: last.shape.body || last.shape.at, y: yOf(next) - GAP, h: 0.1 })
      })
      // the upper levels of homes that begin below: drawn with their own floor, chosen from this one too
      for (const p of homes) {
        const storey = floor.floor - p.floor.floor
        if (storey <= 0 || storey >= homeSpan(p.unit)) continue
        const shape = homeOn(plate, p.unit.position!, floor.floor)!
        spots.push(plateSpot(p.unit, shape, storey, floor))
        const ghost = new THREE.Mesh(prisms([{ at: shape.at, y: 0, h: FLOOR_H }]), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false }))
        ghost.userData.ghost = p.unit
        ghost.visible = false
        group.add(ghost)
      }
      const ways = partsOn(floor.floor)
      ways.forEach((s) => slabs.push({ at: s.at, y: -0.05, h: 0.05 }))
      const slab = new THREE.Mesh(prisms(slabs), new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.9 }))
      slab.userData.slab = true
      slab.receiveShadow = true
      group.add(slab)
      if (above.length) {
        const upper = new THREE.Mesh(prisms(above), new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.9 }))
        Object.assign(upper.userData, { slab: true, upper: true })
        group.add(upper)
      }
      if (ways.length) {
        const corridor = new THREE.Mesh(
          prisms(ways.map((s) => ({ at: s.at, y: 0, h: FLOOR_H }))),
          new THREE.MeshStandardMaterial({ color: 0xa9c0e4, roughness: 0.35, emissive: 0xffd9a0, emissiveIntensity: 0.05 }),
        )
        Object.assign(corridor.userData, { slab: true, corridor: true, stands: true })
        corridor.castShadow = true
        group.add(corridor)
      }
      const y = yOf(floor.floor)
      group.position.y = y
      scene.add(group)
      floorGroups.push({ group, floor, baseY: y, order: floor.floor - lowest, pivot, reach, spots })
    }
    for (const s of parts.filter((x) => x.tower === tower)) {
      const y = yOf(s.floors[1] + 1) - GAP
      if (s.kind === 'lifts') lifts.push({ at: s.at, y, h: 0.55 })
      else caps.push({ at: s.at, y, h: 0.1 })
    }
    top = Math.max(top, towerTop)
    if (towers.length > 1 && tower) {
      const name = textLabel(tower, 'center')
      name.position.set(pivot.x, towerTop + 2.3, pivot.z)
      scene.add(name)
      labels.push(name)
    }
  }
  // floor numbers, up the front corner
  const numbers = [...new Set(props.floors.map((f) => f.floor))].sort((a, b) => a - b)
  const highest = numbers[numbers.length - 1]
  for (const n of numbers) {
    if (!(n === highest || n === numbers[0] || n % 5 === 0) || (n !== highest && highest - n < 2)) continue
    const label = textLabel(n ? String(n) : 'G', 'right')
    label.position.set(box.x0 - 0.5, yOf(n) + FLOOR_H / 2, box.z1)
    scene.add(label)
    labels.push(label)
  }

  // ---- the grounds ----
  const solid = (color: number, rough = 0.9) => new THREE.MeshStandardMaterial({ color, roughness: rough })
  const things = (plate.around || []).map((t) => ({ ...t, y: yOf(t.level), h: (t.height || 0) * STOREY }))
  const of = (...kinds: string[]) => things.filter((t) => kinds.includes(t.kind))
  const draw = (list: Prism[], material: THREE.Material, kind: 'glass' | 'lit' | 'solid' = 'solid') => {
    if (!list.length) return material.dispose()
    // one drawing for each height it stands at, so what is above an open floor can go without the rest
    const heights = setting() ? [...new Set(list.map((p) => Math.round(p.y * 100)))] : [0]
    heights.forEach((y, n) => {
      const mesh = add(new THREE.Mesh(prisms(setting() ? list.filter((p) => Math.round(p.y * 100) === y) : list), n ? material.clone() : material), kind)
      mesh.userData.y = y / 100
    })
  }
  draw(caps, concrete())
  draw(lifts, glass(), 'glass')
  draw(of('base').map((t) => ({ at: inset(t.at, 0.5), y: t.y, h: t.h - 0.16 })), litGlass(), 'lit')
  draw(of('base').map((t) => ({ at: t.at, y: t.y + t.h - 0.17, h: 0.12 })), concrete())
  draw(of('deck').map((t) => ({ at: t.at, y: t.y, h: t.h })), solid(0xd8d2c2))
  draw(of('bridge').map((t) => ({ at: t.at, y: t.y, h: 0.3 })), concrete())
  draw(of('bridge').map((t) => ({ at: t.at, y: t.y + t.h - 0.18, h: 0.18 })), concrete())
  draw(of('bridge').map((t) => ({ at: inset(t.at, 1.4), y: t.y + 0.3, h: t.h - 0.48 })), glass(), 'glass')
  draw(of('lawn').map((t) => ({ at: t.at, y: t.y, h: 0.035 })), solid(0x6fae5c))
  draw(of('court').map((t) => ({ at: t.at, y: t.y, h: 0.03 })), solid(0x3f86b8))
  draw(of('play').map((t) => ({ at: t.at, y: t.y, h: 0.03 })), solid(0xe9b67c))
  draw(of('pavilion').map((t) => ({ at: inset(t.at, 0.8), y: t.y, h: t.h - 0.08 })), litGlass(), 'lit')
  draw(of('pavilion').map((t) => ({ at: t.at, y: t.y + t.h - 0.08, h: 0.08 })), solid(0xffffff, 0.6))
  draw(of('pool').map((t) => ({ at: inset(t.at, -0.5), y: t.y, h: 0.045 })), solid(0xf4f1e8))
  draw(of('pool').map((t) => ({ at: t.at, y: t.y, h: 0.06 })), new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0ea5e9, emissiveIntensity: 0.45, roughness: 0.12 }), 'lit')
  treeSpots = []
  for (const y of new Set(of('trees').map((t) => t.y))) trees(of('trees').filter((t) => t.y === y).flatMap((t) => t.at.map(flat).map(([x, z]) => new THREE.Vector3(x, y, z))), 0.5)
  of('deck').forEach((t) => cover(box, t.at))

  waterfront(box, 2.4)
  settleIn(box, top, 1.6, 2)
}
function plateSpot(unit: StackUnit, shape: PlateHome, storey: number, floor: StackFloor): Spot {
  const [x, z] = flat(middle(shape.body || shape.at))
  return { unit, x, z, long: 1, deep: 1, alongX: true, out: 1, at: 0, place: floor.units.indexOf(unit), shape, storey }
}
// The floor plan of each home of an open level, lying where the home is, its walls standing up round it.
// ---- the real place round the building ------------------------------------------------------------
// Its ground, water, marina, bridges and town, drawn to the same plan (property/project_look.py).
// Everything that stands there many times over (palms, boats' parts) is one drawing each.
const setting = () => props.plate?.look?.setting || null
let district: THREE.Group | null = null
let town: THREE.Material[] = []
let treeSpots: { p: THREE.Vector3; k: number }[] = []
let plantings: THREE.InstancedMesh[] = []
// windows of the town, by day and with some lit after dark
let panes: { day: THREE.CanvasTexture; lit: THREE.CanvasTexture } | null = null
function townWindows() {
  const n = 8
  const draw = (lit: boolean) => {
    const c = document.createElement('canvas')
    c.width = c.height = 256
    const g = c.getContext('2d')!
    g.fillStyle = lit ? '#000' : '#fff'
    g.fillRect(0, 0, 256, 256)
    for (let x = 0; x < n; x++)
      for (let y = 0; y < n; y++) {
        const on = (x * 7 + y * 13 + ((x * y) % 5) * 3) % 11 < 3
        if (lit && !on) continue
        g.fillStyle = lit ? '#ffb45e' : ['#8498ab', '#7b90a5', '#91a3b3'][(x * 5 + y * 3) % 3]
        g.fillRect(x * 32 + 2, y * 32 + 6, 28, 21)
      }
    const t = new THREE.CanvasTexture(c)
    t.colorSpace = THREE.SRGBColorSpace
    t.wrapS = t.wrapT = THREE.RepeatWrapping
    // the drawing is in metres: a window every 3.4 m
    t.repeat.setScalar(1 / (3.4 * n))
    t.anisotropy = 4
    return t
  }
  return { day: draw(false), lit: draw(true) }
}
// The eye goes round the building through the town, so a tower it meets would fill the whole picture.
// What stands nearer to the eye than half way to the building fades away, in fine dots.
const TOWN = /^(tw_|low|slab|white|dglass|wall|conc|steel)/
const nearEye = { value: 0 }
function stepAside(material: THREE.Material) {
  material.onBeforeCompile = (shader) => {
    shader.uniforms.nearEye = nearEye
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform float nearEye;')
      .replace(
        '#include <clipping_planes_fragment>',
        `#include <clipping_planes_fragment>
        float seen = smoothstep(nearEye * 0.78, nearEye, 1.0 / gl_FragCoord.w);
        if (seen < 0.996 && seen <= fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))))) discard;`,
      )
  }
  material.customProgramCacheKey = () => 'step-aside'
}
let coming: string | null = null // the drawing asked for and not here yet
function standIn() {
  const src = setting()
  if (district && district.userData.src === src) return plant()
  if (src && coming === src) return
  coming = src
  if (district) {
    dispose(district)
    scene.remove(district)
    district = null
    town = []
  }
  if (!src) return
  new GLTFLoader().load(src, (got) => {
    if (coming === src) coming = null
    if (!renderer || setting() !== src) return
    got.scene.updateMatrixWorld(true)
    const many = new Map<string, { mesh: THREE.Mesh; at: THREE.Matrix4[] }>()
    got.scene.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (!mesh.isMesh) return
      const key = `${mesh.geometry.uuid}|${(mesh.material as THREE.Material).uuid}`
      if (!many.has(key)) many.set(key, { mesh, at: [] })
      many.get(key)!.at.push(mesh.matrixWorld.clone())
    })
    const place = new THREE.Group()
    place.userData.src = src
    panes ||= townWindows()
    for (const { mesh, at } of many.values()) {
      const material = mesh.material as THREE.MeshStandardMaterial
      if (!mesh.geometry.attributes.normal) mesh.geometry.computeVertexNormals()
      if (/^(tw_|low)/.test(material.name) && !material.map) {
        material.map = panes.day
        material.emissive = new THREE.Color(0xffffff)
        material.emissiveMap = panes.lit
        town.push(material)
      }
      if (TOWN.test(material.name)) stepAside(material)
      const copy = at.length > 1 ? new THREE.InstancedMesh(mesh.geometry, material, at.length) : new THREE.Mesh(mesh.geometry, material)
      if (at.length > 1) at.forEach((m, i) => (copy as THREE.InstancedMesh).setMatrixAt(i, m))
      else copy.applyMatrix4(at[0])
      copy.receiveShadow = true
      copy.name = mesh.name
      place.add(copy)
    }
    // the country behind the town, as far as the haze
    const land = got.scene.getObjectByName('land') as THREE.Mesh | undefined
    if (land) {
      const far = new THREE.Mesh(new THREE.PlaneGeometry(8500, 5200).rotateX(-Math.PI / 2), land.material)
      far.position.set(1400 - 4250, -0.3, 1990 + 2600)
      place.add(far)
    }
    place.scale.setScalar(METRE)
    place.rotation.y = Math.PI
    district = place
    scene.add(place)
    plant()
    light()
  }, undefined, () => {
    if (coming === src) coming = null
  })
}
// The trees of the gardens and roofs become the ones that stand in the streets.
function plant() {
  if (!district || !structure || !treeSpots.length) return
  const kinds = ['palm', 'broad'].map((name) => (district!.children as THREE.Mesh[]).filter((m) => m.name.startsWith(name)))
  if (!kinds[0].length) return
  const [palms, broad] = [treeSpots.filter((_, i) => i % 5 < 3), treeSpots.filter((_, i) => i % 5 >= 3)]
  for (const [parts, all] of [[kinds[0], palms], [kinds[1].length ? kinds[1] : kinds[0], broad]] as const) {
    for (const [part, y] of parts.flatMap((m) => [...new Set(all.map((s) => s.p.y))].map((h) => [m, h] as const))) {
      const spots = all.filter((s) => s.p.y === y)
      const mesh = new THREE.InstancedMesh(part.geometry, (part.material as THREE.Material).clone(), spots.length)
      spots.forEach(({ p, k }, i) =>
        mesh.setMatrixAt(i, new THREE.Matrix4().compose(p, new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), i * 2.4), new THREE.Vector3(1, 1, 1).multiplyScalar(METRE * k * (0.85 + ((i * 7) % 5) * 0.08)))),
      )
      mesh.castShadow = true
      Object.assign(mesh.userData, { kind: 'solid', y })
      structure!.add(mesh)
    }
  }
  plantings.forEach((m) => {
    structure!.remove(m)
    m.geometry.dispose()
    ;(m.material as THREE.Material).dispose()
  })
  plantings = []
}

// small waves, for the sun to catch
function waves() {
  const n = 128
  const c = document.createElement('canvas')
  c.width = c.height = n
  const g = c.getContext('2d')!
  const pic = g.createImageData(n, n)
  const T = (2 * Math.PI) / n
  // each runs a whole number of times across the tile, so it repeats without a seam
  const list = [[3, 1, 1], [-2, 5, 0.7], [7, -3, 0.45], [5, 9, 0.3], [-11, 6, 0.2]]
  for (let y = 0; y < n; y++)
    for (let x = 0; x < n; x++) {
      let [dx, dy] = [0, 0]
      list.forEach(([a, b, h], i) => {
        const slope = Math.cos((a * x + b * y) * T + i * 1.7) * h * 0.32
        dx += (slope * a) / Math.hypot(a, b)
        dy += (slope * b) / Math.hypot(a, b)
      })
      pic.data.set([128 - dx * 90, 128 - dy * 90, 235, 255], (y * n + x) * 4)
    }
  g.putImageData(pic, 0, 0)
  const t = new THREE.CanvasTexture(c)
  t.wrapS = t.wrapT = THREE.RepeatWrapping
  t.repeat.setScalar(220)
  t.anisotropy = 8
  return t
}

const planMaps = new Map<string, THREE.Texture>()
function layPlans(f: (typeof floorGroups)[number], plate: Plate) {
  const walls: THREE.Matrix4[] = []
  const rails: THREE.Matrix4[] = []
  for (const s of f.spots) {
    const { shape } = s
    if (!shape) continue
    const src = shape.plan && props.planPicture?.(s.unit, s.storey || 0)
    if (src) {
      let map = planMaps.get(src)
      if (!map) {
        map = new THREE.TextureLoader().load(src)
        map.colorSpace = THREE.SRGBColorSpace
        map.anisotropy = 8
        planMaps.set(src, map)
      }
      const at = shape.at.map(flat).map(([x, z]) => new THREE.Vector2(x, z))
      const place: number[] = []
      const uv: number[] = []
      for (const tri of THREE.ShapeUtils.triangulateShape(at, [])) {
        const up = THREE.ShapeUtils.area(tri.map((n) => at[n])) > 0 ? [tri[2], tri[1], tri[0]] : tri
        for (const n of up) {
          const [u, v] = onPicture(shape.plan!, shape.at[n])
          place.push(at[n].x, 0.03, at[n].y)
          uv.push(u, 1 - v)
        }
      }
      const sheet = new THREE.BufferGeometry()
      sheet.setAttribute('position', new THREE.Float32BufferAttribute(place, 3))
      sheet.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
      const mesh = new THREE.Mesh(sheet, new THREE.MeshBasicMaterial({ map, transparent: true, opacity: 0, toneMapped: false }))
      rooms!.add(mesh)
    }
    const front = onFront(plate, shape)
    shape.at.forEach((p, i) => {
      const q = shape.at[(i + 1) % shape.at.length]
      const [[x1, z1], [x2, z2]] = [flat(p), flat(q)]
      const long = Math.hypot(x2 - x1, z2 - z1)
      if (long < 0.02) return
      const rail = front(p) && front(q)
      const h = rail ? 0.14 : 0.26
      ;(rail ? rails : walls).push(
        new THREE.Matrix4().compose(
          new THREE.Vector3((x1 + x2) / 2, h / 2, (z1 + z2) / 2),
          new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), -Math.atan2(z2 - z1, x2 - x1)),
          new THREE.Vector3(long + 0.03, h, rail ? 0.015 : 0.035),
        ),
      )
    })
    const pin = pinSprite(placeName(s.unit.position || ''), STATUS_COLOR[s.unit.status] ?? 0x64748b)
    pin.position.set(s.x, 0.6, s.z)
    rooms!.add(pin)
  }
  for (const [list, color, most] of [[walls, 0xffffff, 1], [rails, 0x7cc4ee, 0.6]] as const) {
    if (!list.length) continue
    const mesh = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ color, roughness: 0.8, transparent: true, opacity: 0 }), list.length)
    list.forEach((m, i) => mesh.setMatrixAt(i, m))
    mesh.castShadow = most === 1
    mesh.userData.most = most
    rooms!.add(mesh)
  }
}

// ---- the building opening at a floor ----------------------------------------------------------
const OPEN_MS = 2300
const HOME_MS = 1400
let shown: (typeof floorGroups)[number] | null = null // the floor that is open, or closing
let rooms: THREE.Group | null = null
let openness = 0 // 0 the whole building, 1 only the floor
let opening: { from: number; to: number; t0: number } | null = null
let fadedAt = -1
let skyLight = 1.2
let flight: { target: [THREE.Vector3, THREE.Vector3]; at: [THREE.Spherical, THREE.Spherical]; t0: number; ms: number; done?: () => void } | null = null
let home: { target: THREE.Vector3; at: THREE.Vector3 } | null = null // where the camera was before
const lookDown = () => THREE.MathUtils.degToRad(setting() ? 33 : 40)

// The camera goes to look at a point from a distance, turning the shorter way.
function flyTo(target: THREE.Vector3, at: THREE.Spherical, ms: number, done?: () => void) {
  const now = new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target))
  while (at.theta - now.theta > Math.PI) at.theta -= Math.PI * 2
  while (at.theta - now.theta < -Math.PI) at.theta += Math.PI * 2
  controls.autoRotate = false
  controls.enabled = false
  flight = { target: [controls.target.clone(), target], at: [now, at], t0: performance.now(), ms: reduceMotion ? 1 : ms, done }
}
// ---- where the camera stands, for a big screen that shows the same ---------------------------------
const orbit = ref('')
mirrored('orbit', orbit)
/** as far as the whole building, or the open floor, is looked at to begin with */
const usual = () => (shown ? levelView(shown).at.radius : controls.maxDistance / 2.5)
function tellOrbit() {
  if (big.role !== 'phone' || !touched || flight || opening) return
  const at = new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target))
  orbit.value = [at.theta.toFixed(2), at.phi.toFixed(2), (at.radius / usual()).toFixed(2)].join()
}
function followOrbit() {
  if (big.role !== 'screen' || !orbit.value || !controls || opening) return
  const [theta, phi, far] = orbit.value.split(',').map(Number)
  controls.autoRotate = false
  touched = true
  flyTo(controls.target.clone(), new THREE.Spherical(far * usual(), phi, theta), 420)
}
watch(orbit, () => nextTick(followOrbit))
function levelView(f: (typeof floorGroups)[number]) {
  const half = THREE.MathUtils.degToRad(camera.fov / 2)
  const target = new THREE.Vector3(f.pivot.x, f.baseY + 0.2, f.pivot.z)
  const now = new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target))
  const distance = (f.reach * 0.98) / Math.tan(half * Math.min(1, Math.max(0.45, camera.aspect * 0.8)))
  return { target, at: new THREE.Spherical(distance, Math.PI / 2 - lookDown(), now.theta) }
}
// Open at the selected floor, or bring the building back together. `at once` when this screen
// starts on a floor that is already open.
function openAt(atOnce = false) {
  const f = floorGroups.find((x) => same(x.floor)) || null
  if (f) {
    if (shown !== f) {
      closeRooms()
      const was = shown
      shown = f
      buildRooms(f)
      if (was && openness > 0.5) openness = 0.45 // one floor to another: a shorter opening
    }
    if (!home) home = { target: controls.target.clone(), at: camera.position.clone() }
    controls.minDistance = 3
    const view = levelView(f)
    const left = atOnce && props.from ? f.spots.find((s) => s.unit.name === props.from) : null
    if (atOnce) {
      openness = 1
      const near = left ? new THREE.Vector3(left.x, f.baseY + 0.2, left.z) : view.target
      controls.target.copy(near)
      camera.position.copy(near).add(new THREE.Vector3().setFromSpherical(left ? new THREE.Spherical(4.2, view.at.phi, view.at.theta) : view.at))
    }
    if (!atOnce || left) flyTo(view.target, view.at, left ? HOME_MS : OPEN_MS)
  } else if (home) {
    flyTo(home.target, new THREE.Spherical().setFromVector3(home.at.clone().sub(home.target)), OPEN_MS)
    home = null
  }
  opening = { from: openness, to: f ? 1 : 0, t0: performance.now() }
}
function closeRooms() {
  if (!rooms) return
  rooms.parent?.remove(rooms)
  dispose(rooms)
  rooms.traverse((o) => (o as THREE.Sprite).isSprite && (o as THREE.Sprite).material.map?.dispose())
  rooms = null
}

// The rooms of the open floor, from the same layout as its plan: floors, walls, windows and
// furniture, with the number of each home over it in the colour of its status.
const ROOM: Record<string, number> = { balcony: 0xc9d8c4, bath: 0xbfdceb, kitchen: 0xead9ba, room: 0xf1e6d6 }
const WALL_H = 0.34
function buildRooms(f: (typeof floorGroups)[number]) {
  rooms = new THREE.Group()
  if (props.plate) {
    layPlans(f, props.plate)
    f.group.add(rooms)
    fadedAt = -1
    return
  }
  const boxes: Record<'floor' | 'wall' | 'glass' | 'fit', { m: THREE.Matrix4; c: THREE.Color }[]> = { floor: [], wall: [], glass: [], fit: [] }
  for (const s of f.spots) {
    const unit: PlateUnit = props.plan?.(s.unit) || { ...s.unit, size: s.unit.size || null, label: '', bedrooms: null }
    const k = s.deep / ROW_H
    const plan = drawHome(unit, 0, 0, s.long / k, ROW_H, true, s.at % 2 === 1, '')
    // a point of the plan (along the home, and in from its outside wall) on the floor
    const put = (px: number, py: number): [number, number] => {
      const along = px * k - s.long / 2
      const out = s.out * (s.deep / 2 - py * k)
      return s.alongX ? [s.x + along, s.z + out] : [s.x + out, s.z + along]
    }
    const box = (kind: keyof typeof boxes, x: number, y: number, w: number, h: number, low: number, high: number, colour: number) => {
      const [cx, cz] = put(x + w / 2, y + h / 2)
      const size = s.alongX ? new THREE.Vector3(w * k, high - low, h * k) : new THREE.Vector3(h * k, high - low, w * k)
      boxes[kind].push({ m: new THREE.Matrix4().compose(new THREE.Vector3(cx, (low + high) / 2, cz), new THREE.Quaternion(), size), c: new THREE.Color(colour) })
    }
    for (const r of plan.rooms) box('floor', r.x, r.y, r.w, r.h, 0.005, r.cls === 'balcony' ? 0.02 : r.cls === 'kitchen' ? 0.032 : 0.025, ROOM[r.cls] ?? ROOM.room)
    const thick = 2.6
    for (const [x1, y1, x2, y2] of plan.segments) box('wall', Math.min(x1, x2) - thick / 2, Math.min(y1, y2) - thick / 2, Math.abs(x2 - x1) + thick, Math.abs(y2 - y1) + thick, 0, WALL_H, 0xffffff)
    for (const [x1, y1, x2, y2] of plan.panes) box('glass', Math.min(x1, x2), Math.min(y1, y2) - 0.8, Math.abs(x2 - x1), 1.6, 0, WALL_H * 0.92, 0x7cc4ee)
    for (const b of plan.furniture) box('fit', b.x, b.y, Math.max(1, b.w), Math.max(1, b.h), 0.025, b.cls === 'pillow' ? 0.13 : b.cls === 'tub' ? 0.1 : 0.1, b.cls === 'pillow' ? 0xffffff : b.cls === 'tub' ? 0xf8fbff : b.cls === 'soft' ? 0x9fb2cf : 0xb08a62)
    const pin = pinSprite(pinOf(s.unit.unit_code, s.place), STATUS_COLOR[s.unit.status] ?? 0x64748b)
    pin.position.set(s.x, WALL_H + 0.42, s.z)
    rooms.add(pin)
  }
  const shape = new THREE.BoxGeometry(1, 1, 1)
  for (const [kind, list] of Object.entries(boxes)) {
    if (!list.length) continue
    const material = new THREE.MeshStandardMaterial({ roughness: 0.85, transparent: true, opacity: 0, depthWrite: true })
    const mesh = new THREE.InstancedMesh(shape, material, list.length)
    list.forEach((b, i) => {
      mesh.setMatrixAt(i, b.m)
      mesh.setColorAt(i, b.c)
    })
    mesh.castShadow = kind === 'wall' || kind === 'fit'
    mesh.receiveShadow = true
    mesh.userData.most = kind === 'glass' ? 0.55 : 1
    rooms.add(mesh)
  }
  f.group.add(rooms)
  fadedAt = -1
}
function pinSprite(text: string, colour: number) {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 96
  const g = canvas.getContext('2d')!
  g.beginPath()
  g.arc(48, 48, 41, 0, Math.PI * 2)
  g.fillStyle = '#' + new THREE.Color(colour).getHexString()
  g.fill()
  g.lineWidth = 7
  g.strokeStyle = '#ffffff'
  g.stroke()
  g.font = `700 ${text.length > 4 ? 25 : text.length > 2 ? 32 : 42}px Inter, system-ui, sans-serif`
  g.textAlign = 'center'
  g.textBaseline = 'middle'
  g.fillStyle = colour === STATUS_COLOR.Reserved ? '#1f1300' : '#ffffff'
  g.fillText(text, 48, 51)
  const map = new THREE.CanvasTexture(canvas)
  map.colorSpace = THREE.SRGBColorSpace
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map, transparent: true, opacity: 0, depthTest: false, toneMapped: false }))
  sprite.scale.setScalar(0.62)
  sprite.renderOrder = 5
  return sprite
}

// How much of everything is there, for how far the building is open.
const part = (v: number, a: number, b: number) => Math.min(1, Math.max(0, (v - a) / (b - a)))
function see(o: THREE.Object3D, opacity: number) {
  o.visible = opacity > 0.015
  const m = (o as THREE.Mesh).material as THREE.Material
  if (!m) return
  const clear = opacity < 0.995 || !!o.userData.clear
  if (m.transparent !== clear && !(o as THREE.Sprite).isSprite) {
    m.transparent = clear
    m.needsUpdate = true
  }
  m.opacity = opacity
  m.depthWrite = !clear && !(o as THREE.Sprite).isSprite
}
/** what is no higher than the open floor, where the building stands in its real place */
const stays = (y: number) => !!setting() && !!shown && y <= shown.baseY + 0.01
function fade() {
  const v = openness
  if (v === fadedAt) return
  fadedAt = v
  const others = 1 - part(v, 0.1, 0.72)
  for (const f of floorGroups) {
    const own = f === shown
    for (const o of f.group.children) {
      if (o === rooms) continue
      if (o.userData.ghost) {
        o.visible = own && v > 0.6
        continue
      }
      // In its real place the building stays standing under the floor that opens
      if (!own) see(o, stays(f.baseY) ? 1 : others)
      // what a home has above this level would hide its rooms
      else if (o.userData.upper) see(o, 1 - part(v, 0.2, 0.6))
      else if (o.userData.band) {
        // the status sinks to a coloured edge round the home, so its rooms show
        see(o, 1)
        o.scale.y = 1 - 0.96 * part(v, 0.3, 0.8)
        o.position.y = o.userData.stands ? 0 : FLOOR_H * 0.15 * o.scale.y
      } else if (o.userData.slab && !o.userData.corridor) see(o, 1)
      else if (o.userData.corridor) {
        see(o, 1)
        o.scale.y = 1 - 0.9 * part(v, 0.4, 1)
        o.position.y = o.userData.stands ? 0 : ((o as THREE.Mesh<THREE.BoxGeometry>).geometry.parameters.height * o.scale.y) / 2
      } else {
        // the glass of the open floor goes, but still takes the click for its home
        see(o, 1 - part(v, 0.42, 0.9))
        o.visible = true
      }
    }
  }
  // an open floor is lit from above whatever the hour, as its rooms would be
  const inside = part(v, 0.3, 1)
  if (sky) sky.intensity = skyLight + inside * (1.9 - skyLight * 0.5)
  rooms?.children.forEach((o) => {
    const k = part(v, (o as THREE.Sprite).isSprite ? 0.75 : 0.38, (o as THREE.Sprite).isSprite ? 1 : 0.8)
    const m = (o as THREE.Mesh).material as THREE.Material
    m.opacity = k * ((o.userData.most as number) || 1)
    o.visible = k > 0.01
  })
  structure?.traverse((o) => o.userData.kind && see(o, stays(o.userData.y ?? 0) ? 1 : others))
  labels.forEach((l) => see(l, 1 - part(v, 0, 0.35)))
  // an open floor hangs over the real place; with only a picture of it, the ground goes with the building
  for (const o of [groundMesh, water]) if (o && panorama && !setting()) see(o, 1 - part(v, 0.15, 0.85))
}
// One step of the opening, the camera's move and the surroundings.
function advance(now: number) {
  if (opening) {
    const t = reduceMotion ? 1 : Math.min(1, (now - opening.t0) / OPEN_MS)
    openness = opening.from + (opening.to - opening.from) * easeInOut(t)
    if (t >= 1) {
      openness = opening.to
      opening = null
      if (!openness) {
        closeRooms()
        shown = null
        controls.minDistance = Math.min(6, controls.maxDistance / 6)
        fadedAt = -1
      }
    }
  }
  if (flight) {
    const t = Math.min(1, (now - flight.t0) / flight.ms)
    const k = easeInOut(Math.max(0, t))
    const [a, b] = flight.at
    controls.target.lerpVectors(flight.target[0], flight.target[1], k)
    const at = new THREE.Spherical(Math.exp(Math.log(a.radius) + (Math.log(b.radius) - Math.log(a.radius)) * k), a.phi + (b.phi - a.phi) * k, a.theta + (b.theta - a.theta) * k)
    camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(at))
    camera.lookAt(controls.target)
    if (t >= 1) {
      const done = flight.done
      flight = null
      controls.enabled = true
      done?.()
    }
  }
  if (panorama) {
    // Its horizon is level with the eye. Over an open floor the eye looks down, where there would
    // only be ground, so the surroundings come down with it and stay behind the floor.
    const down = Math.asin(Math.min(1, Math.max(-1, (camera.position.y - controls.target.y) / camera.position.distanceTo(controls.target))))
    const k = setting() ? 0 : easeInOut(part(openness, 0.1, 1))
    const horizon = -Math.tan(Math.min(1.2, down + 0.16)) * AROUND_R * k
    // taller as the eye looks down on it, or it would look squat and end above the edge of the screen
    panorama.scale.y = 1 + k
    panorama.position.set(camera.position.x, camera.position.y + horizon + 0.2066 * AROUND_H * panorama.scale.y, camera.position.z)
  }
}

// ---- the surroundings ------------------------------------------------------------------------
const AROUND_R = 420
const AROUND_H = ((2 * Math.PI * AROUND_R) / 6) * 1.12
const skySrc = () => (setting() && props.plate?.look?.sky) || props.around?.src || null
// the colour of the sky picture where it meets the land
const haze = new THREE.Color(0xb9bfc6)
let panorama: THREE.Mesh<THREE.CylinderGeometry, THREE.MeshBasicMaterial> | null = null
function surround() {
  if (panorama) {
    panorama.material.map?.dispose()
    panorama.material.dispose()
    panorama.geometry.dispose()
    scene.remove(panorama)
    panorama = null
  }
  const src = skySrc()
  if (!src) return
  new THREE.TextureLoader().load(src, (map) => {
    if (!renderer || skySrc() !== src) return map.dispose()
    map.colorSpace = THREE.SRGBColorSpace
    if (setting()) {
      const c = document.createElement('canvas')
      c.width = c.height = 1
      const g = c.getContext('2d', { willReadFrequently: true })!
      const pic = map.image as HTMLImageElement
      g.drawImage(pic, 0, pic.height * 0.67, pic.width, pic.height * 0.03, 0, 0, 1, 1)
      const [red, green, blue] = g.getImageData(0, 0, 1, 1).data
      haze.setRGB(red / 255, green / 255, blue / 255, THREE.SRGBColorSpace)
    }
    map.wrapS = THREE.RepeatWrapping
    // seen from inside, and turned so the marina is in front of the building and the town behind it
    map.repeat.x = -1
    map.offset.x = setting() ? 0.5 : 0.55
    map.anisotropy = 8
    panorama = new THREE.Mesh(
      new THREE.CylinderGeometry(AROUND_R, AROUND_R, AROUND_H, 96, 1, true),
      new THREE.MeshBasicMaterial({ map, side: THREE.BackSide, fog: false, toneMapped: false, depthWrite: false }),
    )
    panorama.renderOrder = -1
    panorama.frustumCulled = false
    scene.add(panorama)
    fadedAt = -1
    light()
  })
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
  // a dark edge, so the words read against a bright sky as well as a night one
  ctx.lineWidth = 6
  ctx.lineJoin = 'round'
  ctx.strokeStyle = 'rgba(10, 14, 40, 0.85)'
  ctx.strokeText(text, wide ? 128 : 120, 34, canvas.width - 8)
  ctx.fillStyle = '#ffffff'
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
    const pointed = f === hovered && !anySelected
    f.group.userData.lift = pointed ? 0.1 : 0
    f.group.userData.grow = pointed ? 1.03 : 1
    f.group.traverse((o) => {
      if (!o.userData.unit && !o.userData.slab) return
      const m = (o as THREE.Mesh).material as THREE.MeshPhysicalMaterial
      const unit = o.userData.unit as StackUnit | undefined
      const pointed = !!unit && unit.name === hoveredUnit
      const fit = unit && props.matches ? props.matches.has(unit.name) : null
      if (unit && fit !== null && !pointed) {
        const tint = fit ? FIT : QUIET
        m.color.copy(tint)
        if (o.userData.band) m.emissive.copy(tint)
        m.emissiveIntensity = o.userData.band ? (fit ? 1.15 : 0.04) : fit ? 0.25 + night * 0.6 : night * 0.05
        return
      }
      if (unit && o.userData.band) {
        const own = STATUS_COLOR[unit.status] ?? 0x94a3b8
        // In its real place the building keeps its own white balconies: a home that is taken stands out,
        // one that is free is only touched with green until it is pointed at.
        const pale = !setting() || pointed || isSelected ? 0 : unit.status === 'Available' ? 0.8 : 0.3
        m.color.set(own).lerp(WHITE, pale)
        m.emissive.set(own).multiplyScalar(1 - pale)
      }
      if (o.userData.band) {
        // the balcony front glows a little, more on the floor or home in hand
        m.emissiveIntensity = (pointed ? 1.1 : isSelected ? 0.75 : f === hovered ? 0.55 : 0.35) + night * 0.35
      } else if (unit) {
        // after dark the rooms are lit, some more than others
        m.emissiveIntensity = night * (o.userData.lit || 0.6) * 0.9
        m.color.copy(setting() ? SEA_GLASS : GLASS).lerp(new THREE.Color(STATUS_COLOR[unit.status] ?? 0x94a3b8), pointed ? 0.55 : isSelected ? 0.3 : setting() ? 0.04 : 0.14)
      }
      // and the corridor lights are on
      if (o.userData.corridor) m.emissiveIntensity = 0.05 + night * 0.4
    })
  }
  // The structure lights up after dark.
  structure?.traverse((o) => {
    const kind = o.userData.kind as string | undefined
    if (!kind) return
    const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial
    if (kind === 'lit') m.emissiveIntensity = (o.userData.day || 0) + night * 0.9
  })
  // the town's windows light up one after another
  town.forEach((m) => ((m as THREE.MeshStandardMaterial).emissiveIntensity = part(night, 0.3, 1) * 0.8))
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
    // open: what is above rises off the floor, what is below sinks from it
    const parted = !shown || f === shown ? 0 : f.baseY > shown.baseY ? 5.5 : f.baseY < shown.baseY && !setting() ? -2.5 : 0
    f.group.position.y = f.baseY + (f.group.userData.lift || 0) - (1 - ease) * 1.4 + parted * openness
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
  // The podium, the lift core and the roof hide the homes behind them, so they take the click too.
  const hit = raycaster
    .intersectObjects([...floorGroups.map((f) => f.group), ...(structure ? [structure] : [])], true)
    .find((h) => (h.object as THREE.Mesh).isMesh && h.object.parent !== rooms && h.object.visible && h.object.parent?.visible
      // the upper storeys of a home on the open floor are out of sight: they do not take the click
      && !(shown && h.object.parent === shown.group && h.point.y > shown.baseY + FLOOR_H + 0.05))
  if (!hit) return null
  const found = floorGroups.find((f) => f.group === hit.object.parent)
  return found ? { ...found, found, unit: ((hit.object.userData.unit || hit.object.userData.ghost) as StackUnit | undefined) || null } : null
}

function onMove(event: PointerEvent) {
  const at = floorAt(event)
  const f = at?.found || null
  const unit = at?.unit || null
  if (f !== hovered || (unit?.name || null) !== hoveredUnit) {
    hovered = f
    hoveredUnit = unit?.name || null
    paint()
  }
  if (f && host.value) {
    const rect = host.value.getBoundingClientRect()
    const free = f.floor.units.filter((u) => u.status === 'Available').length
    const where = `${f.floor.tower ? f.floor.tower + ' · ' : ''}${levelLabel(f.floor.floor)}`
    hint.value = {
      x: Math.min(Math.max(event.clientX - rect.left, Math.min(150, rect.width / 2)), Math.max(rect.width - 150, rect.width / 2)),
      y: Math.max(event.clientY - rect.top, 64),
      text: unit
        ? `${unit.unit_code} · ${where}${unit.view ? ' · ' + unit.view : ''} · ${unit.status}${unit.status_is_demo ? ' (demo)' : ''}${shown ? ' · click to go inside' : ' · click to open the floor'}`
        : `${where} · ${free} of ${f.floor.units.length} available`,
    }
    renderer!.domElement.style.cursor = 'pointer'
  } else {
    hint.value = null
    if (renderer) renderer.domElement.style.cursor = 'grab'
  }
}

function onUp(event: PointerEvent) {
  // a click, not the end of a drag
  if (event.button !== 0 || Math.hypot(event.clientX - downAt.x, event.clientY - downAt.y) > 6) return
  const at = floorAt(event)
  if (!at) return
  // The building opens at the floor first; on an open floor the camera goes to the home chosen,
  // and then it opens.
  if (flight || opening) return
  hint.value = null
  const spot = at.found === shown && at.unit ? at.found.spots.find((s) => s.unit === at.unit) : null
  if (!spot) return emit('pick', at.found.floor)
  const now = new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target))
  flyTo(new THREE.Vector3(spot.x, at.found.baseY + 0.2, spot.z), new THREE.Spherical(4.2, now.phi, now.theta), HOME_MS, () => emit('open', spot.unit, at.found.floor))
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
  scene.fog = new THREE.Fog(0x0b1030, 140, 760)
  camera = new THREE.PerspectiveCamera(38, 1, 0.1, 1500)
  sky = new THREE.HemisphereLight(0xdbe4ff, 0x1a1552, 1.15)
  scene.add(sky)
  sun = new THREE.DirectionalLight(0xffffff, 2.1)
  sun.position.set(18, 40, 24)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 60, bottom: -10 })
  scene.add(sun)
  // The ground: paving round the building, and the marina in front of the court.
  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(600, 64),
    new THREE.MeshStandardMaterial({ color: 0x8f9bb0, roughness: 1 }),
  )
  ground.rotation.x = -Math.PI / 2
  ground.position.y = -0.06
  ground.receiveShadow = true
  scene.add(ground)
  groundMesh = ground
  water = new THREE.Mesh(
    setting() ? new THREE.CircleGeometry(1400, 64) : props.around ? new THREE.CircleGeometry(170, 64) : new THREE.PlaneGeometry(1200, 600),
    new THREE.MeshPhysicalMaterial({ color: 0x2f7fb5, roughness: 0.12, metalness: 0.2, clearcoat: 1, emissive: 0x0b3a63, emissiveIntensity: 0.25 }),
  )
  if (props.around && !setting()) {
    // it fades out into the water and the shore of the picture
    const m = water.material as THREE.MeshPhysicalMaterial
    const c = document.createElement('canvas')
    c.width = c.height = 256
    const g = c.getContext('2d')!
    const fill = g.createRadialGradient(128, 128, 0, 128, 128, 128)
    fill.addColorStop(0, '#fff')
    fill.addColorStop(0.3, '#fff')
    fill.addColorStop(1, '#000')
    g.fillStyle = fill
    g.fillRect(0, 0, 256, 256)
    m.alphaMap = new THREE.CanvasTexture(c)
    m.transparent = true
    m.depthWrite = false
    m.roughness = 0.45
    m.clearcoat = 0.25
    water.userData.clear = true
  }
  if (setting()) {
    const m = water.material as THREE.MeshPhysicalMaterial
    m.normalMap = waves()
    m.normalScale.set(0.5, 0.5)
    m.roughness = 0.32
    m.clearcoat = 0
  }
  water.rotation.x = -Math.PI / 2
  water.receiveShadow = true
  scene.add(water)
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
  controls.addEventListener('change', tellOrbit)
  surround()
  const resize = () => {
    const w = el.clientWidth
    const h = el.clientHeight
    if (!w || !h || !renderer) return
    renderer.setSize(w, h, false)
    renderer.domElement.style.width = '100%'
    renderer.domElement.style.height = '100%'
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    if (!shown && !flight && floorGroups.length && (controls.autoRotate || !touched)) frameBuilding()
  }
  observer = new ResizeObserver(resize)
  observer.observe(el)
  // the camera's shape first: a floor that is already open is framed by it
  resize()
  build()
  light()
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
    const now = performance.now()
    advance(now)
    settle(now)
    fade()
    if (!flight) controls.update()
    nearEye.value = camera.position.distanceTo(controls.target) * 0.5
    renderer!.render(scene, camera)
  }
  tick()
})

watch(() => [props.floors, props.joined, props.roofGarden, props.plate], build)
watch(
  () => (props.selected ? `${props.selected.tower}|${props.selected.floor}` : ''),
  () => {
    paint()
    openAt()
  },
)
watch(skySrc, surround)
watch(() => props.hour, light)
watch(() => props.matches, paint)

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
// The sky behind the building, the water and the paving, for the hour: blue by day, warm at the
// horizon when the sun is low, deep blue with lit windows at night.
const mix = (a: number, b: number, t: number) => new THREE.Color(a).lerp(new THREE.Color(b), t)
function backdropFor(low: number) {
  const top = mix(0x3f7fd6, 0x050818, night)
  const horizon = mix(0xcfe3fb, 0x1a2150, night).lerp(new THREE.Color(0xf6b27a), low * (1 - night) * 0.65)
  const canvas = backdrop?.image || document.createElement('canvas')
  canvas.width = 4
  canvas.height = 256
  const g = canvas.getContext('2d')!
  const fill = g.createLinearGradient(0, 0, 0, 256)
  fill.addColorStop(0, '#' + top.getHexString())
  fill.addColorStop(0.62, '#' + horizon.getHexString())
  fill.addColorStop(1, '#' + horizon.getHexString())
  g.fillStyle = fill
  g.fillRect(0, 0, 4, 256)
  if (!backdrop) {
    backdrop = new THREE.CanvasTexture(canvas)
    backdrop.colorSpace = THREE.SRGBColorSpace
  }
  backdrop.needsUpdate = true
  scene.background = backdrop
  const fog = scene.fog as THREE.Fog
  fog.color.copy(horizon)
  if (setting()) {
    // the haze of the sky picture, so the far town and the sea run into it
    fog.near = 260
    fog.far = 1250
  }
  // the picture was taken by day: evening warms and darkens it
  const tint = mix(0xffffff, 0x1b2148, night).lerp(new THREE.Color(0xf0a878), low * (1 - night) * 0.24)
  panorama?.material.color.copy(tint)
  // the tone curve brightens what it is given, and the picture does not pass through it
  if (setting()) fog.color.copy(haze).multiply(tint).multiplyScalar(0.62)
  ;(groundMesh!.material as THREE.MeshStandardMaterial).color.copy(mix(0x8f9bb0, 0x1c2244, night))
  const sea = water!.material as THREE.MeshPhysicalMaterial
  sea.color.copy(mix(props.around ? 0x5d9dbd : 0x2f7fb5, 0x0a1c3a, night))
  sea.emissive.set(props.around ? 0x2b6a8c : 0x0b3a63)
  sea.emissiveIntensity = (props.around ? 0.55 : 0.25) - night * (props.around ? 0.45 : 0.15)
}
function light() {
  if (!sun || !sky) return
  if (props.hour === undefined) {
    night = 0
    backdropFor(0)
    paint()
    return
  }
  const { elevation, azimuth } = sunAt(props.hour)
  const up = Math.max(0, Math.sin(elevation))
  // the sun's direction in the scene: north is -z, east is +x
  const r = 60
  // On a real outline the front of the scene is a known compass direction, so the sun stands where it
  // does over the building.
  const turn = props.plate ? THREE.MathUtils.degToRad(props.plate.up) + Math.PI : 0
  sun.position.set(
    r * Math.cos(elevation) * Math.sin(azimuth - turn),
    Math.max(2, r * Math.sin(elevation)),
    -r * Math.cos(elevation) * Math.cos(azimuth - turn),
  )
  const low = 1 - Math.min(1, up * 2.2)
  sun.color.setRGB(1, 1 - low * 0.35, 1 - low * 0.6)
  sun.intensity = setting() ? 0.12 + 2.9 * Math.min(1, up * 3.2) : 0.15 + 2.2 * Math.min(1, up * 1.6)
  night = Math.min(1, Math.max(0, (0.12 - Math.sin(elevation)) / 0.24))
  skyLight = (setting() ? 0.62 : 0.35) + (setting() ? 0.58 : 0.85) * (1 - night)
  sky.intensity = skyLight
  fadedAt = -1
  sky.color.setRGB(0.86 - night * 0.45, 0.89 - night * 0.4, 1)
  backdropFor(Math.max(0, 1 - Math.abs(Math.sin(elevation)) / 0.3))
  paint()
}

onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  observer?.disconnect()
  controls?.dispose()
  for (const l of labels) l.material.map?.dispose()
  panorama?.material.map?.dispose()
  if (water) (water.material as THREE.MeshPhysicalMaterial).alphaMap?.dispose()
  if (water) (water.material as THREE.MeshPhysicalMaterial).normalMap?.dispose()
  if (scene) dispose(scene)
  planMaps.forEach((m) => m.dispose())
  facade?.day.dispose()
  facade?.lit.dispose()
  panes?.day.dispose()
  panes?.lit.dispose()
  panes = null
  backdrop?.dispose()
  facade = null
  backdrop = null
  renderer?.dispose()
  renderer?.forceContextLoss()
  renderer?.domElement.remove()
  renderer = null
})
</script>

<template>
  <div ref="host" class="relative size-full select-none" role="img" aria-label="The building, drawn from the inventory. Use the floor list to choose a floor.">
    <div
      v-if="hint"
      class="pointer-events-none absolute z-10 w-max max-w-[280px] -translate-x-1/2 -translate-y-full rounded-lg bg-white px-3 py-1.5 text-center text-xs font-semibold text-gray-900 shadow-lg"
      :style="{ left: hint.x + 'px', top: hint.y - 12 + 'px' }"
    >
      {{ hint.text }}
    </div>
  </div>
</template>
