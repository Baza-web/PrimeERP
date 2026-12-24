// The outline of a real building, as its developer's floor plans give it (property/project_book.py):
// every home's own shape and place in metres, the corridors and lifts, and what stands round the
// building. x runs across the plan and y down it; `up` is the compass direction of the top of the plan.
export type Point = [number, number]
export interface PlateHome {
  at: Point[]
  /** where its floor plan lies: the picture's top left, top right, bottom right and bottom left corner */
  plan?: Point[]
  /** which way it looks, degrees from north through east */
  faces?: number
  /** the part under a roof, where the rest is an open terrace */
  body?: Point[]
}
export interface PlatePart {
  kind: string
  floors: [number, number]
  at: Point[]
}
export interface PlateThing {
  kind: string
  /** the floor it stands on */
  level: number
  /** how high it is, in storeys */
  height?: number
  at: Point[]
}
/** What a home sees: a picture made from its own side of the building, near its own floor. */
export interface Outlook {
  day: string
  night: string
  /** the compass direction in the middle, and how far round the picture goes, in degrees */
  faces: number
  span: number
  /** the floor it was taken on */
  floor: number
  note?: string
  /** finished by AI to look like a photograph (an AI concept visual), where the others are plain computer pictures */
  concept?: boolean | null
  /** the floor the evening picture was made for, when that is another one */
  night_floor?: number | null
  /** the compass direction it opens towards, when that is not the middle */
  opens?: number | null
  /** the known buildings in it: their names, directions and how high their tops stand, in degrees from level */
  marks?: Landmark[] | null
}
export interface Landmark {
  label: string
  bearing: number
  top: number
}
/** A photographic picture of what is seen from a side of the building at a height: the brochure's or an AI one. */
export interface Sight {
  src: string
  title: string
  ai: boolean
}
/** Whether the pictures of this side of the building open before the home's own view. A picture that looks like a
 *  photograph opens first: the home's own view when it is finished like one, or else the brochure's. A view drawn
 *  plainly by computer never leads where there is a photographic picture. */
export const photosLead = (sights: Sight[], outlook?: { day: string; concept?: boolean | null } | null) =>
  !outlook || (sights.length > 0 && !outlook.concept)
const WINDS = ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west']
/** A bearing in words: 155 is south-east. */
export const windOf = (bearing: number) => WINDS[Math.round((((bearing % 360) + 360) % 360) / 45) % 8]
export const SIGHTS_NOTE =
  'Illustrations of what lies on this side of the building, not taken from this very home. What stands around may change. The picture to look round in shows the direction and the height of this home.'
/** The computer pictures made from the outline and the floor plans (property/project_look.py). */
export interface Look {
  note: string
  /** the ground, water and town round the building, to stand it in */
  setting: string | null
  /** the sky over it, all the way round, with the front of the building in its middle */
  sky: string | null
  /** by type of home: the furnished home from straight above, in the frame of its floor plan, for each storey */
  above: Record<string, string[]>
  views: Outlook[]
  sights?: Sight[]
  /** by the address of a photograph of a room: the same room with another side of the building behind the glass,
   *  by the number of the view it shows */
  rooms?: Record<string, Record<number, string>>
}
/** The pictures of a home's type as this home has them: its rooms with its own side of the building behind the
 *  glass. `looks`: the views on its side, the nearest first. */
export function asSeen<T extends { view_type: string; url: string }>(media: T[], look?: Pick<Look, 'rooms'> | null, looks: number[] = []): T[] {
  if (!look?.rooms || !looks.length) return media
  return media.map((m) => {
    const sides = m.view_type === 'Photo' ? look.rooms![m.url] : null
    const n = sides ? looks.find((x) => sides[x]) : undefined
    return n === undefined ? m : { ...m, url: sides![n] }
  })
}
export interface Plate {
  look?: Look
  up: number
  homes: Record<string, PlateHome>
  structure: PlatePart[]
  around?: PlateThing[]
  note?: string
}

/** The home's shape on a floor: one that rises through several may have another shape higher up. */
export const homeOn = (plate: Plate, position: string, floor: number): PlateHome | null =>
  plate.homes[`${position}@${floor}`] || plate.homes[position] || null

/** A short name for its place, to write on a small mark: TA17 is 17, TA12A13 is 12-13, PH1 stays. */
export function placeName(position: string) {
  const m = /^T[A-Z](\d+)(?:[A-Z](\d+))?$/.exec(position)
  return m ? (m[2] ? `${m[1]}-${m[2]}` : m[1]) : position
}

/** Across and down the plan, towards a compass direction. */
export function towards(plate: { up: number }, bearing: number): Point {
  const a = ((bearing - plate.up) * Math.PI) / 180
  return [Math.sin(a), -Math.cos(a)]
}
export const middle = (at: Point[]): Point => {
  // the centre of the shape's own area, so a long terrace does not pull a mark off the home
  let [a, x, y] = [0, 0, 0]
  at.forEach((p, i) => {
    const q = at[(i + 1) % at.length]
    const c = p[0] * q[1] - q[0] * p[1]
    a += c
    x += (p[0] + q[0]) * c
    y += (p[1] + q[1]) * c
  })
  return Math.abs(a) < 1e-6 ? at[0] : [x / (3 * a), y / (3 * a)]
}
export function within([x, y]: Point, at: Point[]) {
  let inside = false
  at.forEach((p, i) => {
    const q = at[(i + 1) % at.length]
    if (p[1] > y !== q[1] > y && x < ((q[0] - p[0]) * (y - p[1])) / (q[1] - p[1]) + p[0]) inside = !inside
  })
  return inside
}
const BALCONY = 1.5
/** Whether a point is on the side the home looks out of. */
export function onFront(plate: { up: number }, home: PlateHome) {
  const d = towards(plate, home.faces ?? plate.up)
  const far = Math.max(...home.at.map((p) => p[0] * d[0] + p[1] * d[1]))
  return (p: Point) => far - (p[0] * d[0] + p[1] * d[1]) < 0.9
}
/** The rooms behind the balcony: the shape with its front drawn in. */
export function indoors(plate: { up: number }, home: PlateHome): Point[] {
  if (home.body) return home.body
  const d = towards(plate, home.faces ?? plate.up)
  const front = onFront(plate, home)
  return home.at.map((p) => (front(p) ? [p[0] - d[0] * BALCONY, p[1] - d[1] * BALCONY] : p))
}
/** The shape drawn in by `by` metres on every side. */
export function inset(at: Point[], by: number): Point[] {
  const pts = at.filter((p, i) => {
    const q = at[(i + 1) % at.length]
    return Math.hypot(p[0] - q[0], p[1] - q[1]) > 0.05
  })
  const turn = pts.reduce((a, p, i) => a + p[0] * pts[(i + 1) % pts.length][1] - pts[(i + 1) % pts.length][0] * p[1], 0) > 0 ? 1 : -1
  const inward = (p: Point, q: Point): Point => {
    const l = Math.hypot(q[0] - p[0], q[1] - p[1])
    return [(-turn * (q[1] - p[1])) / l, (turn * (q[0] - p[0])) / l]
  }
  return pts.map((p, i) => {
    const a = inward(pts[(i + pts.length - 1) % pts.length], p)
    const b = inward(p, pts[(i + 1) % pts.length])
    const k = by / Math.max(0.35, 1 + a[0] * b[0] + a[1] * b[1])
    return [p[0] + (a[0] + b[0]) * k, p[1] + (a[1] + b[1]) * k]
  })
}
/** Where a point of the plan falls on the home's floor plan picture: across and down, 0 to 1. */
export function onPicture(plan: Point[], p: Point): Point {
  const [o, x, , y] = plan
  const [ax, ay, bx, by] = [x[0] - o[0], x[1] - o[1], y[0] - o[0], y[1] - o[1]]
  const d = ax * by - ay * bx
  const [px, py] = [p[0] - o[0], p[1] - o[1]]
  return [(px * by - py * bx) / d, (ax * py - ay * px) / d]
}
/** The floors a building's part and a home share a tower by: the tower whose homes are nearest to it. */
export function nearestTower(at: Point[], homes: { tower: string; at: Point }[]) {
  const c = middle(at)
  let best = ''
  let far = Infinity
  for (const h of homes) {
    const d = Math.hypot(h.at[0] - c[0], h.at[1] - c[1])
    if (d < far) [best, far] = [h.tower, d]
  }
  return best
}
