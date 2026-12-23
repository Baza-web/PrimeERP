// Where the sun is, and where it falls in a home. The sun's place comes from the project's own
// latitude and longitude, the date and the clock of its time zone (the usual low-precision
// formulas of the Astronomical Almanac, good to a small fraction of a degree). The light in a room
// is worked out from the sample layout: its windows, the ceiling, and the balcony of the home above.
// A home drawn from its real floor plan has no rooms measured for it, so there only the side its balcony
// is on is spoken of. Buildings around are not counted, and every screen that shows this says so.
import { computed, reactive, ref, watch } from 'vue'
import { homeAlone, type Home, type PlateUnit } from './homePlan'

export interface SunSite {
  latitude: number
  longitude: number
  time_zone: string
}
export interface SunPlace {
  /** degrees above the horizon */
  elevation: number
  /** compass direction, degrees from north through east */
  azimuth: number
}
const RAD = Math.PI / 180
const J2000 = Date.UTC(2000, 0, 1, 12)

export function sunPlace(at: Date, site: SunSite): SunPlace {
  const d = (at.getTime() - J2000) / 86400000
  const g = (357.529 + 0.98560028 * d) * RAD
  const L = (280.459 + 0.98564736 * d + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * RAD
  const e = (23.439 - 0.00000036 * d) * RAD
  const ra = Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L))
  const decl = Math.asin(Math.sin(e) * Math.sin(L))
  const sidereal = (280.46061837 + 360.98564736629 * d + site.longitude) * RAD
  const ha = sidereal - ra
  const lat = site.latitude * RAD
  const elevation = Math.asin(Math.sin(lat) * Math.sin(decl) + Math.cos(lat) * Math.cos(decl) * Math.cos(ha))
  const azimuth = Math.atan2(-Math.cos(decl) * Math.sin(ha), Math.sin(decl) * Math.cos(lat) - Math.cos(decl) * Math.cos(ha) * Math.sin(lat))
  return { elevation: elevation / RAD, azimuth: (azimuth / RAD + 360) % 360 }
}

/** The moment it is `hour` o'clock (6.5 = 06:30) on a day ("2026-12-23") by the project's own clock. */
export function clockAt(day: string, hour: number, zone: string): Date {
  const [y, m, d] = day.split('-').map(Number)
  const guess = Date.UTC(y, m - 1, d) + hour * 3600000
  const offset = (t: number) => {
    const p = Object.fromEntries(
      new Intl.DateTimeFormat('en-US', { timeZone: zone, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric' })
        .formatToParts(new Date(t))
        .map((x) => [x.type, Number(x.value)]),
    )
    return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute) - Math.floor(t / 60000) * 60000
  }
  return new Date(guess - offset(guess - offset(guess)))
}
export const today = (zone: string) => new Intl.DateTimeFormat('en-CA', { timeZone: zone }).format(new Date())
export const clock = (hour: number) => {
  const minutes = Math.round(hour * 60)
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
}
const WINDS = ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west']
export const windOf = (degrees: number) => WINDS[Math.round((((degrees % 360) + 360) % 360) / 45) % 8]

// ---- the home, in metres ---------------------------------------------------------------------------
export const CEILING = 2.7
/** the top of the windows and the balcony doors */
export const HEAD = 2.3
const SQM = 0.09290304

/** Metres to one unit of the drawing: the drawing covers the home's own floor area. */
export const metres = (home: Home) => Math.sqrt(((home.unit.size || 1000) * SQM) / (home.w * home.h))

/** The compass direction of the top of the drawing, for a home whose windows look towards `faces`. */
export const upward = (home: Home, faces: number) => (home.outerUp ? faces : faces + 180) % 360

/** Towards the sun: across and down the drawing, and how much it climbs for each unit across the ground. */
function ray(sun: SunPlace, up: number) {
  const a = (sun.azimuth - up) * RAD
  return { x: Math.sin(a), y: -Math.cos(a), climb: Math.tan(sun.elevation * RAD) }
}

/** A room's name inside a sentence. */
export const inWords = (r: { key: string; label: string }) => (r.key === 'living' ? 'living room' : r.label.toLowerCase())

export interface SunnyRoom {
  key: string
  label: string
  /** when the sun falls in it, as [from, to] hours */
  times: [number, number][]
}
/** The share of a room's floor in direct sun, 0 to 1. */
export function sunlit(home: Home, zoneKey: string, sun: SunPlace, faces: number): number {
  const zone = home.zones.find((z) => z.key === zoneKey)
  if (!zone || zone.side !== 'view' || sun.elevation <= 0.5) return 0
  const s = metres(home)
  const r = ray(sun, upward(home, faces))
  const facade = home.panes[0]?.[1]
  const edge = home.outerUp ? home.y : home.y + home.h
  if (facade === undefined) return 0
  // the sun has to stand on the side of the windows
  if ((edge - facade) * r.y <= 0) return 0
  const pane = home.panes.find((p) => (p[0] + p[2]) / 2 > zone.x && (p[0] + p[2]) / 2 < zone.x + zone.w)
  const N = 14
  let lit = 0
  for (let i = 0; i < N; i++) {
    for (let j = 0; j < N; j++) {
      const x = zone.x + (zone.w * (i + 0.5)) / N
      const y = zone.y + (zone.h * (j + 0.5)) / N
      // under the balcony of the home above
      if (((edge - y) / r.y) * s * r.climb > CEILING) continue
      if (zoneKey !== 'balcony') {
        const t = (facade - y) / r.y
        const at = x + r.x * t
        if (!pane || at < pane[0] || at > pane[2] || t * s * r.climb > HEAD) continue
      }
      lit++
    }
  }
  return lit / (N * N)
}

const STEP = 1 / 12
/** Whether the sun stands in front of a side that looks towards `faces`. */
const onSide = (sun: SunPlace, faces: number) => sun.elevation > 0 && Math.cos((sun.azimuth - faces) * RAD) > 0.03
/** The day's sunrise and sunset, and when the sun falls in each room on the window side; for a home
 * whose rooms are not measured (`home` is null), when it is on the balcony side. */
export function sunDay(home: Home | null, day: string, site: SunSite, faces: number) {
  const midnight = clockAt(day, 0, site.time_zone).getTime()
  const at = (hour: number) => sunPlace(new Date(midnight + hour * 3600000), site)
  let rise: number | null = null
  let set: number | null = null
  const rooms: SunnyRoom[] = !home ? [{ key: 'side', label: 'Balcony side', times: [] }] : home.zones.filter((z) => z.side === 'view').map((z) => ({ key: z.key, label: z.label, times: [] }))
  for (let i = 0; i <= 24 / STEP; i++) {
    const hour = i * STEP
    const sun = at(hour)
    // the rim of the sun, as the air bends it: the usual meaning of sunrise
    if (sun.elevation > -0.833) {
      if (rise === null) rise = hour
      set = hour
    }
    for (const room of rooms) {
      if (home ? sunlit(home, room.key, sun, faces) < 0.02 : !onSide(sun, faces)) continue
      const last = room.times[room.times.length - 1]
      if (last && hour - last[1] < STEP * 1.5) last[1] = hour
      else room.times.push([hour, hour])
    }
  }
  for (const room of rooms) room.times = room.times.filter(([a, b]) => b - a > 0.1)
  return { rise, set, rooms, at }
}

/** The room that matters most to say when the sun is in it. */
export const mainRoom = (rooms: SunnyRoom[]) => rooms.find((r) => r.key === 'living') || rooms[0]
/** When the sun is in a home's living room today, or on its balcony side where its rooms are not measured. */
export const homeSun = (unit: PlateUnit, neighbours: PlateUnit[], site: SunSite, faces: number, real = false) =>
  mainRoom(sunDay(real ? null : homeAlone(unit, neighbours), today(site.time_zone), site, faces).rooms)?.times || []

/** One home's sunlight for a screen: the day and hour on show, the light then, and the times of the day. */
export function useSunHome(from: () => { unit: PlateUnit; neighbours: PlateUnit[]; site: SunSite; faces: number; real?: boolean } | null) {
  const zone = () => from()?.site.time_zone || 'UTC'
  const now = ref(today(zone()))
  const days = computed(() => {
    const year = now.value.slice(0, 4)
    return [
      { key: now.value, label: 'Today' },
      { key: `${year}-03-20`, label: '20 March' },
      { key: `${year}-06-21`, label: '21 June' },
      { key: `${year}-12-21`, label: '21 December' },
    ].filter((d, i, all) => all.findIndex((x) => x.key === d.key) === i)
  })
  const day = ref(now.value)
  // today where the project stands, looked at again each time a home is opened
  watch(
    () => `${from()?.unit.name} ${zone()}`,
    () => (day.value = now.value = today(zone())),
  )
  const hour = ref(12)
  const ready = computed(() => {
    const f = from()
    if (!f) return null
    const home = homeAlone(f.unit, f.neighbours)
    return { ...f, home, ...sunDay(f.real ? null : home, day.value, f.site, f.faces) }
  })
  /** the main room, and the longest time the sun is in it */
  const best = computed(() => {
    const room = ready.value && mainRoom(ready.value.rooms)
    return [...(room?.times || [])].sort((a, b) => b[1] - b[0] - (a[1] - a[0]))[0] || null
  })
  // begin where there is something to see
  watch(
    () => from()?.unit.name,
    () => (hour.value = best.value ? Math.round((best.value[0] + best.value[1]) * 2) / 4 : 12),
    { immediate: true },
  )
  const sun = computed(() => ready.value?.at(hour.value) || null)
  const first = computed(() => Math.floor((ready.value?.rise ?? 6) * 2) / 2)
  const last = computed(() => Math.ceil((ready.value?.set ?? 18) * 2) / 2)
  watch([first, last], () => (hour.value = Math.min(last.value, Math.max(first.value, hour.value))))
  return reactive({ days, day, hour, ready, best, sun, first, last })
}
export type SunHome = ReturnType<typeof useSunHome>

/** The sun on the floor: each opening's light as a four-cornered patch, with the room it stays in. */
export function patches(home: Home, sun: SunPlace, faces: number) {
  const facade = home.panes[0]?.[1]
  if (facade === undefined || sun.elevation <= 0.5) return []
  const s = metres(home)
  const r = ray(sun, upward(home, faces))
  const edge = home.outerUp ? home.y : home.y + home.h
  const inward = home.outerUp ? 1 : -1
  if ((edge - facade) * r.y <= 0) return []
  const across = Math.abs(r.y)
  // how far in the light reaches, from the balcony's edge (under the balcony above) and from the glass
  const under = Math.min(home.h, (CEILING * across) / (s * r.climb))
  const reach = Math.min(home.h, (HEAD * across) / (s * r.climb), under - Math.abs(edge - facade))
  const lean = -r.x / across
  const out: { key: string; points: string; room: { x: number; y: number; w: number; h: number } }[] = []
  const quad = (x1: number, x2: number, y: number, deep: number) =>
    `${x1},${y} ${x2},${y} ${x2 + lean * deep},${y + inward * deep} ${x1 + lean * deep},${y + inward * deep}`
  const balcony = home.zones.find((z) => z.key === 'balcony')
  if (balcony) {
    const deep = Math.min(balcony.h, under)
    out.push({ key: 'balcony', points: `${home.x},${edge} ${home.x + home.w},${edge} ${home.x + home.w},${edge + inward * deep} ${home.x},${edge + inward * deep}`, room: balcony })
  }
  if (reach <= 0) return out
  for (const [x1, y, x2] of home.panes) {
    const room = home.zones.find((z) => z.side === 'view' && z.key !== 'balcony' && (x1 + x2) / 2 > z.x && (x1 + x2) / 2 < z.x + z.w)
    if (room) out.push({ key: room.key, points: quad(x1, x2, y, reach), room })
  }
  return out
}
