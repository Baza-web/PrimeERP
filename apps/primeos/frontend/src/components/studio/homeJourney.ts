// The way to one home, for its walkthrough: the building with the home's level marked, the level with
// the home on it, the home from above, and its rooms. Used by the Studio and by the buyer's own page.
import type { FloorArea } from './BuildingPicture.vue'
import type { JourneyMedia } from './HomeJourney.vue'

interface Pin {
  x: number
  y: number
  label?: string
  target?: string
  position?: number
}
export interface JourneyPicture extends JourneyMedia {
  hotspots?: Pin[]
  floor_areas?: FloorArea[]
}
export interface JourneyHome {
  tower: string
  floor: number | null
  /** how many levels it rises through: 2 for a duplex */
  span: number
  /** its place on its level, from 1; 0 when not known */
  place: number
  homesOnLevel: number
  /** the media of its type */
  media: JourneyPicture[]
}
/** What a project calls its parts, from their own names. */
export const partName = (names: string[]) => (names.some((n) => /^tower\b/i.test(n)) ? 'Tower' : 'Wing')
export const levelLabel = (floor: number, span = 1) => (span > 1 ? `Levels ${floor || 'G'}–${floor + span - 1}` : floor ? `Level ${floor}` : 'Ground floor')
/** What a home's own view is, in words under it: how high it was made, and what kind of picture it is. */
export const outlookLine = (view: { floor: number; night_floor?: number | null; concept?: boolean | null }, note = '') =>
  [
    `What this side of the building sees from about ${levelLabel(view.floor).toLowerCase()}.`,
    view.night_floor == null ? '' : `The evening picture is from about ${levelLabel(view.night_floor).toLowerCase()}.`,
    view.concept ? 'An AI concept visual made from the plans of the building, not a photograph. What stands around may change.' : note,
  ]
    .filter(Boolean)
    .join(' ')

export function journeyOf(
  home: JourneyHome,
  building: { photo: JourneyPicture | null; floorCutaway: JourneyPicture | null; storeys: number; homes: number },
) {
  const { tower, floor, span } = home
  const media = home.media.filter((m) => ['Photo', 'Panorama', 'Video'].includes(m.view_type))
  const above = home.media.find((m) => m.view_type === 'Cutaway')
  const cutaway = above
    ? { src: above.url, ai: !!above.ai_generated, pins: (above.hotspots || []).filter((p) => p.target).map((p) => ({ x: p.x, y: p.y, label: p.label || '', target: p.target! })) }
    : null
  // A home with no floor on record (a house, a plot) has no way up the building to show: its
  // walkthrough is the home itself.
  if (floor == null) return { where: tower, building: null, floor: null, cutaway, media }
  const photo = building.photo
  const area = photo?.floor_areas?.find((a) => a.tower === tower && floor >= a.floor_from && floor <= a.floor_to)
  let band: [number, number][] | null = null
  if (area && area.points?.length === 4 && area.points.every((p) => Array.isArray(p) && p.length === 2)) {
    // the level's strip of the face, as the picture of the building marks its floors
    const [bl, br, tr, tl] = area.points
    const count = area.floor_to - area.floor_from + 1
    const at = (a: [number, number], b: [number, number], t: number): [number, number] => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
    const t0 = (floor - area.floor_from) / count
    const t1 = Math.min(1, (floor - area.floor_from + span) / count)
    band = [at(bl, tl, t0), at(br, tr, t0), at(br, tr, t1), at(bl, tl, t1)]
  }
  const cut = building.floorCutaway
  // A floor picture that shows its homes in one row cannot say where a home is on a floor that
  // has homes on both sides of the corridor: it is shown as the level, without pointing at a home.
  const spots = (cut?.hotspots || []).filter((p) => p.position)
  const oneRow = spots.length > 1 && Math.max(...spots.map((p) => p.y)) - Math.min(...spots.map((p) => p.y)) < 8
  const bothSides = !!tower && home.homesOnLevel > 1
  const pin = oneRow && bothSides ? null : cut?.hotspots?.find((p) => p.position === home.place)
  return {
    where: [tower, levelLabel(floor, span)].filter(Boolean).join(' · '),
    building: photo ? { src: photo.url, ai: !!photo.ai_generated, band, storeys: building.storeys, homes: building.homes } : null,
    floor:
      cut && home.homesOnLevel
        ? { src: cut.url, ai: !!cut.ai_generated, pin: pin ? { x: pin.x, y: pin.y } : null, homes: home.homesOnLevel, place: home.place, level: levelLabel(floor, span), wing: tower }
        : null,
    cutaway,
    media,
  }
}
