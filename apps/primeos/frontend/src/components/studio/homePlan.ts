// The sample layout of a home, drawn from what the inventory says about it (bedrooms, floor area,
// view): one source for the plan of a level, the plan of one home and the level opened in 3D, so a
// home has the same rooms in all three. It is not the architect's drawing, and every screen that
// shows it says so.
import { computed, onBeforeUnmount, ref, watch, type Ref } from 'vue'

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
export const ROW_W = 360
export const ROW_H = 128
// depths inside a home, from its outside wall to the corridor
const BALCONY = 13
const SERVICE = 42
const HALL = 12

export interface Box {
  x: number
  y: number
  w: number
  h: number
  cls: string
  rx?: number
}
export interface Dot {
  x: number
  y: number
  r: number
}
export interface Label {
  x: number
  y: number
  text: string
}
/** One room, as it is named and which side of the home it is on. */
export interface Zone {
  key: string
  label: string
  x: number
  y: number
  w: number
  h: number
  /** `view`: on the outside wall, with a window or the balcony. `wall`: on the corridor side. */
  side: 'view' | 'wall'
  note: string
}
export type Segment = [number, number, number, number]
export interface Home {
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
  zones: Zone[]
  /** the walls as lines, broken where a door is */
  segments: Segment[]
  /** the windows and the balcony doors, along the outside wall */
  panes: Segment[]
  outerUp: boolean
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
export function drawHome(unit: PlateUnit, x: number, y: number, w: number, h: number, outerUp: boolean, mirror: boolean, pin: string): Home {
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
    rooms: [], furniture: [], rounds: [], labels: [], zones: [], segments: [], panes: [], outerUp, walls: '', gaps: '', doors: '', glass: '',
  }
  const walls: string[] = []
  const gaps: string[] = []
  const doors: string[] = []
  const glass: string[] = []
  const lines: Segment[] = []
  const openings: Segment[] = []
  const path = (x1: number, y1: number, x2: number, y2: number) => `M${n2(x1)} ${n2(y1)}L${n2(x2)} ${n2(y2)}`
  const line = (x1: number, y1: number, x2: number, y2: number) => {
    lines.push([x1, y1, x2, y2])
    return path(x1, y1, x2, y2)
  }
  const pane = (x1: number, y: number, x2: number) => {
    out.panes.push([x1, y, x2, y])
    return path(x1, y, x2, y)
  }
  const zone = (key: string, label: string, at: { x: number; y: number; w: number; h: number }, side: Zone['side'], note: string) =>
    out.zones.push({ key, label, x: at.x, y: at.y, w: at.w, h: at.h, side, note })

  out.rooms.push({ x, y: balcony.y, w, h: balcony.h, cls: 'balcony' })
  const outside = unit.bedrooms && unit.bedrooms >= 4 ? 'Terrace' : 'Balcony'
  zone('balcony', outside, { x, y: balcony.y, w, h: balcony.h }, 'view', 'Open to the view, along the whole home')
  if (w >= 96) out.labels.push({ x: x + w / 2, y: balcony.y + balcony.h / 2 + 2.6, text: outside })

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
      zone('living', beds || unit.bedrooms == null ? 'Living and dining' : 'Studio room', { x: bx, y: main.y, w: bw, h: main.h }, 'view', 'Sliding doors to the balcony')
      zone('kitchen', 'Kitchen', { x: kx, y: service.y, w: kw, h: service.h }, 'wall', 'On the corridor side, open to the living room')
      zone('entrance', 'Entrance', { x: mirror ? bx : bx + kw, y: service.y, w: bw - kw, h: service.h }, 'wall', 'The front door, from the lift lobby')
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
      openings.push([fx + (fw - r) / 2, yCorridor, fx + (fw - r) / 2 + r, yCorridor])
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
      glass.push(pane(bx + bw * 0.18, yFacade, bx + bw * 0.82))
      out.pinAt = { x: bx + bw / 2 + s * 6, y: main.y + main.h / 2 }
      if (bw >= 54) out.labels.push({ x: bx + bw / 2 + s * 6, y: outerUp ? yFacade + 12 : yFacade - 7, text: beds || unit.bedrooms == null ? 'Living' : 'Studio' })
      if (!beds) {
        // a studio: a bathroom in the corner by the entrance
        const bwid = Math.min(fw - 2, 30)
        const bxx = mirror ? bx + 1 : bx + bw - bwid - 1
        if (bwid > 4) {
          const at = { x: bxx, y: main.y + (outerUp ? main.h - 22 : 0), w: bwid, h: 22 }
          out.rooms.push({ ...at, cls: 'bath' })
          zone('bath1', 'Bathroom', at, 'wall', 'Away from the windows')
        }
      }
    } else {
      // a bedroom, the hall outside its door and its bathroom
      out.rooms.push({ x: bx, y: main.y, w: bw, h: main.h, cls: 'bed' })
      out.rooms.push({ x: bx, y: hall.y, w: bw, h: hall.h, cls: 'hall' })
      out.rooms.push({ x: bx, y: bath.y, w: bw, h: bath.h, cls: 'bath' })
      walls.push(line(bx, yMid, bx + bw, yMid), line(bx, yHall, bx + bw, yHall))
      zone(`bed${bay}`, bay === 1 ? 'Master bedroom' : `Bedroom ${bay}`, { x: bx, y: main.y, w: bw, h: main.h }, 'view', 'A window on the view side')
      zone(`bath${bay}`, beds > 1 ? `Bathroom ${bay}` : 'Bathroom', { x: bx, y: bath.y, w: bw, h: bath.h }, 'wall', 'On the corridor side, no window')
      // walls to the next bay: the hall runs through to the living room
      if (!first) walls.push(line(bx, yFacade, bx, yMid), line(bx, yHall, bx, yCorridor))
      const r = Math.min(10, bw * 0.38)
      const hinge = livingSide < 0 ? bx + 3 : bx + bw - 3
      const d = door(hinge, yMid, r, livingSide < 0 ? 1 : -1, inward)
      gaps.push(d.gap)
      openings.push(livingSide < 0 ? [hinge, yMid, hinge + r, yMid] : [hinge - r, yMid, hinge, yMid])
      doors.push(d.leaf)
      // the bathroom door is an opening off the hall
      const g = Math.min(8, bw * 0.3)
      const gx = livingSide < 0 ? bx + bw - 3 - g : bx + 3
      gaps.push(path(gx, yHall, gx + g, yHall))
      openings.push([gx, yHall, gx + g, yHall])
      // the bed, its head to the outside wall, and a window above it
      const bedW = Math.min(bw * 0.6, 24)
      const bedH = Math.min(main.h * 0.52, 30)
      const bedX = bx + (bw - bedW) / 2
      const bedY = outerUp ? yFacade + 4 : yFacade - 4 - bedH
      out.furniture.push({ x: bedX, y: bedY, w: bedW, h: bedH, cls: 'soft', rx: 2 })
      const pillowY = outerUp ? bedY + 2 : bedY + bedH - 6.5
      out.furniture.push({ x: bedX + 1.5, y: pillowY, w: bedW / 2 - 2.5, h: 4.5, cls: 'pillow', rx: 1.5 })
      out.furniture.push({ x: bedX + bedW / 2 + 1, y: pillowY, w: bedW / 2 - 2.5, h: 4.5, cls: 'pillow', rx: 1.5 })
      glass.push(pane(bx + bw * 0.24, yFacade, bx + bw * 0.76))
      if (bw >= 34) out.labels.push({ x: bx + bw / 2, y: outerUp ? yMid - 17 : yMid + 21, text: bay === 1 && bw >= 44 ? 'Master' : `Bed ${bay}` })
      // the bath along the corridor wall and a basin
      out.furniture.push({ x: bx + 3, y: outerUp ? yCorridor - 9.5 : yCorridor + 2.5, w: Math.max(6, bw - 6), h: 7, cls: 'tub', rx: 2.5 })
      out.rounds.push({ x: livingSide < 0 ? bx + 6 : bx + bw - 6, y: yHall - inward * 5.5, r: 2.4 })
    }
    bx += bw
  })
  // the walls of the home itself: outside wall, party walls and the corridor wall
  walls.push(`M${n2(x)} ${n2(yFacade)}H${n2(x + w)}V${n2(yCorridor)}H${n2(x)}Z`)
  lines.push([x, yFacade, x + w, yFacade], [x, yCorridor, x + w, yCorridor], [x, yFacade, x, yCorridor], [x + w, yFacade, x + w, yCorridor])
  out.segments = lines.flatMap((l) => broken(l, [...openings, ...out.panes]))
  out.walls = walls.join('')
  out.gaps = gaps.join('')
  out.doors = doors.join('')
  out.glass = glass.join('')
  return out
}


// A wall that runs across the plan, less the doors in it.
function broken(wall: Segment, openings: Segment[]): Segment[] {
  if (Math.abs(wall[1] - wall[3]) > 0.01) return [wall]
  const y = wall[1]
  let parts: [number, number][] = [[Math.min(wall[0], wall[2]), Math.max(wall[0], wall[2])]]
  for (const o of openings) {
    if (Math.abs(o[1] - y) > 0.01) continue
    parts = parts.flatMap(([a, b]): [number, number][] => (o[2] <= a || o[0] >= b ? [[a, b]] : [[a, o[0]], [o[2], b]]))
  }
  return parts.filter(([a, b]) => b - a > 0.5).map(([a, b]) => [a, y, b, y])
}

// The pin shows the home's number on its floor: the last two digits of its code when they are
// digits, otherwise its place in the row.
export function pinOf(code: string, i: number) {
  const m = /(\d{2})$/.exec(code)
  return m ? String(Number(m[1])) : String(i + 1)
}

/** The homes of a wing, split between its two sides: the back row runs the other way, so the
 * numbers go round the core like a ring. */
export function rowsOf(units: PlateUnit[]) {
  const half = Math.ceil(units.length / 2)
  return { front: units.slice(0, half), back: units.slice(half).reverse() }
}

/** One row of homes, each as wide as its share of the floor area. `place`: where the home at
 * position i of this row comes in the floor's own order. */
export function rowHomes(units: PlateUnit[], x0: number, y: number, outerUp: boolean, place: (i: number) => number): Home[] {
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

/** One home as it stands in its row on its level, with who is on either side; on its own when it has no floor. */
export function homeInRow(unit: PlateUnit, neighbours: PlateUnit[]) {
  const { front, back } = rowsOf(neighbours)
  const inBack = back.some((u) => u.name === unit.name)
  const row = inBack ? back : front
  const at = row.findIndex((u) => u.name === unit.name)
  if (at < 0) return { home: drawHome(unit, 0, 0, 150, ROW_H, true, false, ''), left: null, right: null, known: false }
  const n = neighbours.length
  const home = rowHomes(row, 0, 0, inBack, (i) => (inBack ? n - 1 - i : i))[at]
  return { home, left: row[at - 1] || null, right: row[at + 1] || null, known: true }
}

/** The same home drawn alone, always in the same proportions for its bedrooms, so that what is measured
 * on it does not depend on how wide its neighbours are; the rooms stand the way they do in its row. */
export function homeAlone(unit: PlateUnit, neighbours: PlateUnit[]): Home {
  const { front, back } = rowsOf(neighbours)
  const at = Math.max(front.findIndex((u) => u.name === unit.name), back.findIndex((u) => u.name === unit.name))
  const beds = Math.max(0, Math.min(5, Math.round(unit.bedrooms || 0)))
  return drawHome(unit, 0, 0, 84 + 33 * beds, ROW_H, back.some((u) => u.name === unit.name), at % 2 === 1, '')
}

// ---- a camera over a drawing: the part of it on show, moved slowly --------------------------
export interface Frame {
  x: number
  y: number
  w: number
  h: number
}
/** The frame round a part of the drawing, in the shape of the whole, so the drawing keeps its size. */
export function frameOn(part: Frame, whole: Frame, room = 1.12): Frame {
  const aspect = whole.w / whole.h
  const w = Math.max(part.w, part.h * aspect) * room
  return { x: part.x + part.w / 2 - w / 2, y: part.y + part.h / 2 - w / aspect / 2, w, h: w / aspect }
}
export const ZOOM_MS = 1300
export const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
export const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2)
export function useCamera(target: Ref<Frame>, start?: Frame | null, ms = ZOOM_MS) {
  const at = ref<Frame>({ ...(start || target.value) })
  const moving = ref(false)
  let raf = 0
  const go = (to: Frame) => {
    cancelAnimationFrame(raf)
    if (reducedMotion()) {
      at.value = { ...to }
      return
    }
    const from = { ...at.value }
    const t0 = performance.now()
    moving.value = true
    const step = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - t0) / ms))
      const k = easeInOut(t)
      const mix = (a: number, b: number) => a + (b - a) * k
      at.value = { x: mix(from.x, to.x), y: mix(from.y, to.y), w: mix(from.w, to.w), h: mix(from.h, to.h) }
      if (t < 1) raf = requestAnimationFrame(step)
      else moving.value = false
    }
    raf = requestAnimationFrame(step)
  }
  watch(target, (to, was) => {
    if (to.x !== was.x || to.y !== was.y || to.w !== was.w || to.h !== was.h) go(to)
  })
  if (start) go(target.value)
  onBeforeUnmount(() => cancelAnimationFrame(raf))
  return { moving, viewBox: computed(() => `${n2(at.value.x)} ${n2(at.value.y)} ${n2(at.value.w)} ${n2(at.value.h)}`) }
}
