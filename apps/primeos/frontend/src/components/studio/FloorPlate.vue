<script setup lang="ts">
// One level of the building drawn as a floor plan: each wing a row of homes either side of its
// corridor and lift core, each home as wide as its share of the floor area, with its rooms laid
// out from the number of bedrooms of its type. It is a sample layout drawn from the inventory,
// not the architect's drawing, and says so on screen; the home's live status is its tint and pin.
import { computed, ref } from 'vue'

export interface PlateUnit {
  name: string
  unit_code: string
  status: string
  size: number | null
  label: string
  bedrooms?: number | null
  /** What the home looks out on (Marina view, City view…), when the inventory says. */
  view?: string | null
}
export interface PlateWing {
  tower: string
  units: PlateUnit[]
}

const props = withDefaults(defineProps<{ wings: PlateWing[]; selected?: string | null; columns?: number }>(), { columns: 1 })
const emit = defineEmits<{ pick: [name: string]; hover: [name: string | null] }>()

const ROW_W = 360
const ROW_H = 128
const CORRIDOR = 32
const GAP = 26
const PAD = 14
const TOP = 30
// room under a wing for the name of the side its front row is on
const FOOT = 16
// depths inside a home, from its outside wall to the corridor
const BALCONY = 13
const SERVICE = 42
const HALL = 12

const FILL: Record<string, string> = {
  Available: '#10b981',
  Reserved: '#f59e0b',
  Sold: '#6366f1',
  'Handed Over': '#6366f1',
}

interface Box {
  x: number
  y: number
  w: number
  h: number
  cls: string
  rx?: number
}
interface Dot {
  x: number
  y: number
  r: number
}
interface Label {
  x: number
  y: number
  text: string
}
interface Home {
  unit: PlateUnit
  x: number
  y: number
  w: number
  h: number
  pin: string
  pinAt: { x: number; y: number }
  rooms: Box[]
  furniture: Box[]
  rounds: Dot[]
  labels: Label[]
  walls: string
  gaps: string
  doors: string
  glass: string
}

const n2 = (v: number) => Math.round(v * 100) / 100

// A door in a wall that runs across the plan: the opening from its hinge, the leaf swung into
// the room and the arc it sweeps.
function door(hx: number, hy: number, r: number, along: 1 | -1, into: 1 | -1) {
  return {
    gap: `M${n2(hx)} ${n2(hy)}h${n2(along * r)}`,
    leaf: `M${n2(hx)} ${n2(hy)}v${n2(into * r)}A${n2(r)} ${n2(r)} 0 0 ${along * into > 0 ? 0 : 1} ${n2(hx + along * r)} ${n2(hy)}`,
  }
}

// The rooms of one home. `outerUp`: its outside wall (and balcony) is at the top of the drawing,
// the corridor at the bottom. `mirror`: the living room is on the right instead of the left.
function drawHome(unit: PlateUnit, x: number, y: number, w: number, h: number, outerUp: boolean, mirror: boolean, pin: string): Home {
  const Y = (d: number) => (outerUp ? y + d : y + h - d)
  const band = (d0: number, d1: number) => ({ y: Math.min(Y(d0), Y(d1)), h: d1 - d0 })
  const inward: 1 | -1 = outerUp ? -1 : 1 // from the corridor into the home
  const balcony = band(0, BALCONY)
  const main = band(BALCONY, h - SERVICE)
  const hall = band(h - SERVICE, h - SERVICE + HALL)
  const bath = band(h - SERVICE + HALL, h)
  const service = band(h - SERVICE, h)
  const yFacade = Y(BALCONY)
  const yMid = Y(h - SERVICE)
  const yHall = Y(h - SERVICE + HALL)
  const yCorridor = Y(h)

  const beds = Math.max(0, Math.min(5, Math.round(unit.bedrooms || 0)))
  const weights = [beds ? 1.55 : 1, ...Array(beds).fill(1)]
  const total = weights.reduce((a, b) => a + b, 0)
  const widths = weights.map((v) => (w * v) / total)
  // bays left to right: the living room first, or last when mirrored
  const order = weights.map((_, i) => i)
  if (mirror) order.reverse()
  const out: Home = {
    unit, x, y, w, h, pin, pinAt: { x: x + w / 2, y: main.y + main.h / 2 },
    rooms: [], furniture: [], rounds: [], labels: [], walls: '', gaps: '', doors: '', glass: '',
  }
  const walls: string[] = []
  const gaps: string[] = []
  const doors: string[] = []
  const glass: string[] = []
  const line = (x1: number, y1: number, x2: number, y2: number) => `M${n2(x1)} ${n2(y1)}L${n2(x2)} ${n2(y2)}`

  out.rooms.push({ x, y: balcony.y, w, h: balcony.h, cls: 'balcony' })
  if (w >= 96) out.labels.push({ x: x + w / 2, y: balcony.y + balcony.h / 2 + 2.6, text: unit.bedrooms && unit.bedrooms >= 4 ? 'Terrace' : 'Balcony' })

  let bx = x
  order.forEach((bay, at) => {
    const bw = widths[bay]
    const first = at === 0
    // the side of this bay that faces the living room (bedrooms), or the home's outer side (living)
    const livingSide: 1 | -1 = mirror ? 1 : -1
    if (bay === 0) {
      // living and dining, open to the kitchen and the entrance
      out.rooms.push({ x: bx, y: Math.min(main.y, service.y), w: bw, h: main.h + service.h, cls: 'living' })
      if (!first) walls.push(line(bx, yFacade, bx, yMid), line(bx, yHall, bx, yCorridor))
      const edge = mirror ? bx + bw : bx // the home's outer side wall
      const s = mirror ? -1 : 1
      const kw = bw * (beds ? 0.56 : 0.5)
      const kx = mirror ? bx + bw - kw : bx
      out.rooms.push({ x: kx, y: service.y, w: kw, h: service.h, cls: 'kitchen' })
      // the worktop along the side wall and the corridor wall
      out.furniture.push({ x: Math.min(edge + s * 2, edge + s * 9), y: service.y + 3, w: 7, h: service.h - 6, cls: 'counter' })
      out.furniture.push({ x: kx + (mirror ? 3 : 9), y: outerUp ? yCorridor - 9 : yCorridor + 2, w: kw - 12, h: 7, cls: 'counter' })
      out.rounds.push({ x: edge + s * 5.5, y: service.y + service.h * 0.35, r: 1.5 }, { x: edge + s * 5.5, y: service.y + service.h * 0.6, r: 1.5 })
      if (kw >= 44) out.labels.push({ x: kx + kw / 2 + s * 3, y: service.y + service.h / 2 + 1, text: 'Kitchen' })
      // the entrance, in the corridor wall beside the kitchen
      const fx = mirror ? bx : bx + kw
      const fw = bw - kw
      const r = Math.min(11, fw * 0.55)
      const d = door(fx + (fw - r) / 2, yCorridor, r, 1, inward)
      gaps.push(d.gap)
      doors.push(d.leaf)
      walls.push(line(mirror ? kx : kx + kw, yCorridor, mirror ? kx : kx + kw, yCorridor + inward * (service.h * 0.45)))
      // sofa against the side wall, a low table, and the dining table by the kitchen
      const sofaH = Math.min(34, main.h * 0.52)
      out.furniture.push({ x: Math.min(edge + s * 3, edge + s * 12), y: main.y + (main.h - sofaH) / 2, w: 9, h: sofaH, cls: 'soft', rx: 2.5 })
      if (bw >= 46) out.furniture.push({ x: Math.min(edge + s * 16, edge + s * 23), y: main.y + main.h / 2 - 6, w: 7, h: 12, cls: 'table', rx: 1.5 })
      if (bw >= 62) {
        const tx = (mirror ? bx : bx + bw) - s * 13
        const ty = yMid - inward * 10
        out.rounds.push({ x: tx, y: ty, r: 6.2 })
        for (const [ox, oy] of [[-9, 0], [9, 0], [0, -9], [0, 9]]) out.rounds.push({ x: tx + ox, y: ty + oy, r: 1.9 })
      }
      // sliding doors to the balcony
      glass.push(line(bx + bw * 0.18, yFacade, bx + bw * 0.82, yFacade))
      out.pinAt = { x: bx + bw / 2 + s * 6, y: main.y + main.h / 2 }
      if (bw >= 54) out.labels.push({ x: bx + bw / 2 + s * 6, y: outerUp ? yFacade + 12 : yFacade - 7, text: beds || unit.bedrooms == null ? 'Living' : 'Studio' })
      if (!beds) {
        // a studio: a bathroom in the corner by the entrance
        const bwid = Math.min(fw - 2, 30)
        const bxx = mirror ? bx + 1 : bx + bw - bwid - 1
        if (bwid > 4) out.rooms.push({ x: bxx, y: main.y + (outerUp ? main.h - 22 : 0), w: bwid, h: 22, cls: 'bath' })
      }
    } else {
      // a bedroom, the hall outside its door and its bathroom
      out.rooms.push({ x: bx, y: main.y, w: bw, h: main.h, cls: 'bed' })
      out.rooms.push({ x: bx, y: hall.y, w: bw, h: hall.h, cls: 'hall' })
      out.rooms.push({ x: bx, y: bath.y, w: bw, h: bath.h, cls: 'bath' })
      walls.push(line(bx, yMid, bx + bw, yMid), line(bx, yHall, bx + bw, yHall))
      // walls to the next bay: the hall runs through to the living room
      if (!first) walls.push(line(bx, yFacade, bx, yMid), line(bx, yHall, bx, yCorridor))
      const r = Math.min(10, bw * 0.38)
      const hinge = livingSide < 0 ? bx + 3 : bx + bw - 3
      const d = door(hinge, yMid, r, livingSide < 0 ? 1 : -1, inward)
      gaps.push(d.gap)
      doors.push(d.leaf)
      // the bathroom door is an opening off the hall
      const g = Math.min(8, bw * 0.3)
      gaps.push(line(livingSide < 0 ? bx + bw - 3 - g : bx + 3, yHall, livingSide < 0 ? bx + bw - 3 : bx + 3 + g, yHall))
      // the bed, its head to the outside wall, and a window above it
      const bedW = Math.min(bw * 0.6, 24)
      const bedH = Math.min(main.h * 0.52, 30)
      const bedX = bx + (bw - bedW) / 2
      const bedY = outerUp ? yFacade + 4 : yFacade - 4 - bedH
      out.furniture.push({ x: bedX, y: bedY, w: bedW, h: bedH, cls: 'soft', rx: 2 })
      const pillowY = outerUp ? bedY + 2 : bedY + bedH - 6.5
      out.furniture.push({ x: bedX + 1.5, y: pillowY, w: bedW / 2 - 2.5, h: 4.5, cls: 'pillow', rx: 1.5 })
      out.furniture.push({ x: bedX + bedW / 2 + 1, y: pillowY, w: bedW / 2 - 2.5, h: 4.5, cls: 'pillow', rx: 1.5 })
      glass.push(line(bx + bw * 0.24, yFacade, bx + bw * 0.76, yFacade))
      if (bw >= 34) out.labels.push({ x: bx + bw / 2, y: outerUp ? yMid - 6 : yMid + 11, text: bay === 1 && bw >= 44 ? 'Master' : `Bed ${bay}` })
      // the bath along the corridor wall and a basin
      out.furniture.push({ x: bx + 3, y: outerUp ? yCorridor - 9.5 : yCorridor + 2.5, w: Math.max(6, bw - 6), h: 7, cls: 'tub', rx: 2.5 })
      out.rounds.push({ x: livingSide < 0 ? bx + 6 : bx + bw - 6, y: yHall - inward * 5.5, r: 2.4 })
    }
    bx += bw
  })
  // the walls of the home itself: outside wall, party walls and the corridor wall
  walls.push(`M${n2(x)} ${n2(yFacade)}H${n2(x + w)}V${n2(yCorridor)}H${n2(x)}Z`)
  out.walls = walls.join('')
  out.gaps = gaps.join('')
  out.doors = doors.join('')
  out.glass = glass.join('')
  return out
}

// `place`: where the home at position i of this row comes in the floor's own order
function rowHomes(units: PlateUnit[], x0: number, y: number, outerUp: boolean, place: (i: number) => number): Home[] {
  // a home with no size on record takes an average share, and none is drawn as a sliver
  const known = units.map((u) => u.size || 0).filter((v) => v > 0)
  const mean = known.length ? known.reduce((a, b) => a + b, 0) / known.length : 1
  const weights = units.map((u) => Math.max(u.size || mean, mean * 0.4))
  const total = weights.reduce((a, b) => a + b, 0) || 1
  let x = x0
  return units.map((unit, i) => {
    const w = (ROW_W * weights[i]) / total
    // homes pair up back to back, so their kitchens and bathrooms share a wall
    const home = drawHome(unit, x, y, w, ROW_H, outerUp, i % 2 === 1, pinOf(unit.unit_code, place(i)))
    x += w
    return home
  })
}
// The pin shows the home's number on its floor: the last two digits of its code when they are
// digits, otherwise its place in the row.
function pinOf(code: string, i: number) {
  const m = /(\d{2})$/.exec(code)
  return m ? String(Number(m[1])) : String(i + 1)
}

// Wings are stacked one above the other in a narrow panel, side by side where there is room.
const WING_H = TOP + ROW_H * 2 + CORRIDOR + FOOT
// What one side of a wing looks out on: the views of its homes, each said once.
const sideOf = (units: PlateUnit[]) => [...new Set(units.map((u) => u.view).filter(Boolean))].join(' · ')
const layout = computed(() => {
  const cols = Math.max(1, Math.min(props.columns, props.wings.length || 1))
  const wings = props.wings.map((wing, wi) => {
    const x0 = PAD + (wi % cols) * (ROW_W + GAP)
    const y0 = Math.floor(wi / cols) * (WING_H + GAP)
    const half = Math.ceil(wing.units.length / 2)
    const front = wing.units.slice(0, half)
    // the back row runs the other way, so numbers go round the core like a ring
    const back = wing.units.slice(half).reverse()
    const yBack = y0 + TOP
    const yCorridor = yBack + ROW_H
    const yFront = yCorridor + CORRIDOR
    const homes = [
      ...rowHomes(front, x0, yFront, false, (i) => i),
      ...(back.length ? rowHomes(back, x0, yBack, true, (i) => wing.units.length - 1 - i) : []),
    ]
    return { tower: wing.tower, x0, y0, yCorridor, yFoot: yFront + ROW_H + 11, homes, oneRow: !back.length, sideFront: sideOf(front), sideBack: sideOf(back) }
  })
  const rows = Math.ceil((props.wings.length || 1) / cols)
  const width = PAD * 2 + cols * ROW_W + (cols - 1) * GAP
  const height = rows * WING_H + (rows - 1) * GAP + PAD - FOOT + (wings.some((w) => w.sideFront) ? FOOT : 0)
  return { wings, width, height }
})

const hovered = ref<string | null>(null)
function enter(name: string | null) {
  hovered.value = name
  emit('hover', name)
}
function keyPick(e: KeyboardEvent, name: string) {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault()
    emit('pick', name)
  }
}
</script>

<template>
  <svg
    :viewBox="`0 0 ${layout.width} ${layout.height}`"
    class="po-plate"
    role="group"
    aria-label="Floor plan of this level. Choose a home to see it."
  >
    <g v-for="wing in layout.wings" :key="wing.tower">
      <text :x="wing.x0" :y="wing.y0 + TOP - 11" class="po-plate-wing">{{ wing.tower || 'Level' }}</text>
      <text :x="wing.x0 + ROW_W" :y="wing.y0 + TOP - 11" class="po-plate-note">Sample layout</text>
      <!-- which way each side of the corridor looks -->
      <text v-if="wing.sideBack" :x="wing.x0 + ROW_W / 2" :y="wing.y0 + TOP - 11" class="po-plate-side">{{ wing.sideBack }}</text>
      <text v-if="wing.sideFront" :x="wing.x0 + ROW_W / 2" :y="wing.yFoot" class="po-plate-side">{{ wing.sideFront }}</text>
      <!-- the corridor with the lifts and the stairs -->
      <rect :x="wing.x0" :y="wing.yCorridor" :width="ROW_W" :height="CORRIDOR" class="po-plan-corridor" />
      <g class="po-plan-core">
        <g v-for="k in 2" :key="k">
          <rect :x="wing.x0 + ROW_W / 2 - 44 + (k - 1) * 20" :y="wing.yCorridor + 7" width="17" :height="CORRIDOR - 14" />
          <path
            :d="`M${wing.x0 + ROW_W / 2 - 44 + (k - 1) * 20} ${wing.yCorridor + 7}l17 ${CORRIDOR - 14}m0 ${-(CORRIDOR - 14)}l-17 ${CORRIDOR - 14}`"
          />
        </g>
        <rect :x="wing.x0 + ROW_W / 2 + 4" :y="wing.yCorridor + 7" width="40" :height="CORRIDOR - 14" />
        <path :d="Array.from({ length: 7 }, (_, i) => `M${wing.x0 + ROW_W / 2 + 9 + i * 5} ${wing.yCorridor + 7}v${CORRIDOR - 14}`).join('')" />
      </g>
      <text :x="wing.x0 + 10" :y="wing.yCorridor + CORRIDOR / 2 + 3" class="po-plan-label po-plan-label-start">Lift lobby</text>

      <g
        v-for="home in wing.homes"
        :key="home.unit.name"
        class="po-plate-unit"
        :class="{ 'is-on': selected === home.unit.name || hovered === home.unit.name }"
        role="button"
        tabindex="0"
        :aria-label="`${home.unit.unit_code}, ${home.unit.label}${home.unit.view ? ', ' + home.unit.view : ''}, ${home.unit.status}`"
        :aria-pressed="selected === home.unit.name"
        @click="emit('pick', home.unit.name)"
        @keydown="keyPick($event, home.unit.name)"
        @pointerenter="enter(home.unit.name)"
        @pointerleave="enter(null)"
        @focus="enter(home.unit.name)"
        @blur="enter(null)"
      >
        <rect v-for="(r, i) in home.rooms" :key="`r${i}`" :x="r.x" :y="r.y" :width="r.w" :height="r.h" :class="`po-plan-${r.cls}`" />
        <rect
          v-for="(f, i) in home.furniture"
          :key="`f${i}`"
          :x="f.x"
          :y="f.y"
          :width="Math.max(1, f.w)"
          :height="Math.max(1, f.h)"
          :rx="f.rx || 0"
          :class="`po-plan-fit po-plan-${f.cls}`"
        />
        <circle v-for="(c, i) in home.rounds" :key="`c${i}`" :cx="c.x" :cy="c.y" :r="c.r" class="po-plan-fit" />
        <path :d="home.walls" class="po-plan-wall" />
        <path :d="home.gaps" class="po-plan-gap" />
        <path :d="home.doors" class="po-plan-door" />
        <path :d="home.glass" class="po-plan-glass" />
        <text v-for="(l, i) in home.labels" :key="`l${i}`" :x="l.x" :y="l.y" class="po-plan-label">{{ l.text }}</text>
        <!-- its live status: a tint over the whole home, and the pin -->
        <rect :x="home.x" :y="home.y" :width="home.w" :height="home.h" :fill="FILL[home.unit.status] || '#94a3b8'" class="po-plate-room" />
        <circle :cx="home.pinAt.x" :cy="home.pinAt.y" r="11" :fill="FILL[home.unit.status] || '#64748b'" class="po-plate-dot" />
        <text :x="home.pinAt.x" :y="home.pinAt.y + 4" class="po-plate-pin">{{ home.pin }}</text>
      </g>
    </g>
  </svg>
</template>
