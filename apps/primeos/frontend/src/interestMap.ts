// The thinking behind the interest map (DECISIONS D61): where each home sits on the face of its tower,
// how strong a colour it gets, and which kinds of home are asked for more than there are of them.

export type Sign = 'all' | 'looked' | 'loved' | 'meeting' | 'visit' | 'hold'
export interface Home {
  name: string
  code: string
  tower: string
  floor: number | null
  place: string
  status: string
  demo_status: boolean
  type: string
  bedrooms: number | null
  view: string
  size_sqft: number | null
  storeys: number
  all: number
  looked: number
  loved: number
  meeting: number
  visit: number
  hold: number
  scans: number
}
export interface Cell {
  home: Home
  /** the first column, from 1, and how many it covers */
  from: number
  span: number
}
export interface Face {
  tower: string
  columns: number
  floors: { floor: number | null; cells: Cell[] }[]
}

export const SIGNS: { is: Sign; label: string; said: string }[] = [
  { is: 'all', label: 'All interest', said: 'showed interest' },
  { is: 'looked', label: 'Looked at', said: 'looked at it' },
  { is: 'loved', label: 'Loved', said: 'loved it' },
  { is: 'meeting', label: 'In a meeting', said: 'saw it in a meeting' },
  { is: 'visit', label: 'Visits', said: 'came to see it or booked a visit' },
  { is: 'hold', label: 'Asked to hold', said: 'asked to hold it' },
]
export const forSale = (h: Home) => h.status === 'Available'

/** "TA1A2" is places 1 and 2 of its tower; a name that says no place ("PH3") is null */
function placed(place: string, own: string) {
  const letters = place.match(/^\D+/)?.[0] ?? ''
  const numbers = (place.match(/\d+/g) || []).map(Number)
  return letters === own && numbers.length && numbers.every((n) => n > 0 && n <= 60) ? { from: Math.min(...numbers), to: Math.max(...numbers) } : null
}

/** Each tower as seen from the front: the highest floor on top, a home above the one below it. */
export function faces(homes: Home[]): Face[] {
  const towers = [...new Set(homes.map((h) => h.tower))]
  return towers.map((tower) => {
    const mine = homes.filter((h) => h.tower === tower)
    // the letters most places of this tower begin with
    const count = new Map<string, number>()
    for (const h of mine) {
      const l = h.place.match(/^\D+(?=\d)/)?.[0]
      if (l) count.set(l, (count.get(l) || 0) + 1)
    }
    const own = [...count].sort((a, b) => b[1] - a[1])[0]?.[0] ?? '\n'
    const columns = Math.max(1, ...mine.map((h) => placed(h.place, own)?.to || 0), ...[...new Set(mine.map((h) => h.floor))].map((f) => mine.filter((h) => h.floor === f).length))
    const levels = [...new Set(mine.map((h) => h.floor))].sort((a, b) => (b ?? -999) - (a ?? -999))
    return {
      tower,
      columns,
      floors: levels.map((floor) => ({ floor, cells: row(mine.filter((h) => h.floor === floor), own, columns) })),
    }
  })
}
function row(homes: Home[], own: string, columns: number): Cell[] {
  const taken = new Array(columns + 1).fill(false)
  const cells: Cell[] = []
  const loose: Home[] = []
  for (const home of homes) {
    const at = placed(home.place, own)
    let free = !!at
    for (let c = at?.from ?? 1; at && c <= at.to; c++) free = free && !taken[c]
    if (!at || !free) {
      loose.push(home)
      continue
    }
    taken.fill(true, at.from, at.to + 1)
    cells.push({ home, from: at.from, span: at.to - at.from + 1 })
  }
  if (!loose.length) return cells
  // homes that name no place share the longest stretch that is left
  let best = { from: 0, length: 0 }
  for (let c = 1, start = 1; c <= columns + 1; c++) {
    if (c <= columns && !taken[c]) continue
    if (c - start > best.length) best = { from: start, length: c - start }
    start = c + 1
  }
  if (best.length < loose.length) return homes.map((home, i) => ({ home, from: i + 1, span: 1 }))
  const each = Math.floor(best.length / loose.length)
  const over = best.length - each * loose.length
  let from = best.from
  loose.forEach((home, i) => {
    const span = each + (i < over ? 1 : 0)
    cells.push({ home, from, span })
    from += span
  })
  return cells.sort((a, b) => a.from - b.from)
}

/** The steps of the scale: whole buyers, at most five steps, the last one open upwards. */
export function steps(most: number): { from: number; to: number }[] {
  if (most <= 0) return []
  if (most <= 5) return Array.from({ length: most }, (_, i) => ({ from: i + 1, to: i + 1 }))
  const starts = [...new Set([1, 2, ...[0.25, 0.5, 0.75].map((s) => Math.max(3, Math.ceil(most * s)))])]
  return starts.map((from, i) => ({ from, to: i + 1 < starts.length ? starts[i + 1] - 1 : most }))
}
/** 0 is nobody; 1 to 5 from light to dark, the strongest always the darkest */
export function shade(n: number, scale: { from: number; to: number }[]) {
  const at = scale.findIndex((s) => n >= s.from && n <= s.to)
  return at < 0 ? 0 : scale.length === 1 ? 4 : 1 + Math.round((at * 4) / (scale.length - 1))
}

export interface Kind {
  label: string
  interest: number
  /** of all the interest, and of all the homes still for sale, in per cent */
  share: number
  homes: number
  free: number
  stock: number
}
/** Which kinds of home the interest goes to, beside how many of them are left to sell. */
export function kinds(homes: Home[], sign: Sign, by: 'type' | 'bedrooms' | 'view' | 'floors'): Kind[] {
  const top = Math.max(0, ...homes.map((h) => h.floor ?? 0))
  const third = (h: Home) => (h.floor === null ? '' : h.floor <= top / 3 ? 'Lower floors' : h.floor <= (2 * top) / 3 ? 'Middle floors' : 'Higher floors')
  const label = (h: Home) => (by === 'type' ? h.type : by === 'view' ? h.view : by === 'floors' ? third(h) : h.bedrooms ? `${h.bedrooms} bedroom${h.bedrooms > 1 ? 's' : ''}` : '') || 'Not said'
  const groups = new Map<string, Kind>()
  for (const h of homes) {
    const k = groups.get(label(h)) || { label: label(h), interest: 0, share: 0, homes: 0, free: 0, stock: 0 }
    k.interest += h[sign]
    k.homes++
    if (forSale(h)) k.free++
    groups.set(k.label, k)
  }
  const all = [...groups.values()]
  const interest = all.reduce((n, k) => n + k.interest, 0)
  const free = all.reduce((n, k) => n + k.free, 0)
  for (const k of all) {
    k.share = interest ? Math.round((100 * k.interest) / interest) : 0
    k.stock = free ? Math.round((100 * k.free) / free) : 0
  }
  return all.sort((a, b) => b.interest - a.interest || b.free - a.free || a.label.localeCompare(b.label))
}

/** Made-up buyers over the real homes, to see what the map is for. Kept nowhere, and always labelled. */
export function example(homes: Home[]): Home[] {
  let seed = 7
  const next = () => ((seed = (seed * 16807) % 2147483647) / 2147483647)
  const top = Math.max(1, ...homes.map((h) => h.floor ?? 0))
  return homes.map((h) => {
    const height = (h.floor ?? 0) / top
    const pull = 0.15 + 0.55 * height + (/marina|sea|ocean|water/i.test(h.view) ? 0.25 : 0) + (h.bedrooms === 2 ? 0.2 : 0)
    const looked = Math.floor(next() * next() * pull * 16)
    const loved = Math.round(looked * next() * 0.6)
    const meeting = Math.round(looked * next() * 0.5)
    const visit = Math.round(loved * next() * 0.7)
    const hold = visit && next() > 0.75 ? 1 : 0
    return { ...h, looked, loved, meeting, visit, hold, scans: 0, all: looked }
  })
}
