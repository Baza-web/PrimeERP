// A home on several floors is one home. Its pictures are one of each floor and, where there is
// one, a picture of all of them standing over each other: that one has a mark on each floor
// which leads to the floor's own picture, and it is how it is known.
export interface StoreyPicture {
  row: string
  title: string
  hotspots?: { label?: string; target?: string }[] | null
}
export interface Storey {
  row: string
  /** where its picture is among the home's pictures */
  index: number
  name: string
  level: number | null
  bedrooms: string[]
  rooms: string[]
}
export interface HomeStoreys {
  /** where the picture of the whole home is among the pictures, or -1 */
  whole: number
  storeys: Storey[]
  bedrooms: number
  /** in words: where each bedroom is */
  line: string
}

const ORDINAL = ['First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth']
const isBedroom = (label: string) => /bedroom|suite/i.test(label) && !/maid/i.test(label)
const list = (words: string[]) => (words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`)
export const storeyLevel = (level: number | null) => (level == null ? '' : level ? `Level ${level}` : 'Ground floor')

export function homeStoreys(pictures: StoreyPicture[], lowest: number | null | undefined): HomeStoreys | null {
  if (pictures.length < 2) return null
  const rows = new Set(pictures.map((p) => p.row))
  const whole = pictures.findIndex((p) => (p.hotspots || []).some((h) => !!h.target && rows.has(h.target)))
  const storeys = pictures
    .map((picture, index) => ({ picture, index }))
    .filter((x) => x.index !== whole)
    .map(({ picture, index }, n): Storey => {
      const labels = (picture.hotspots || []).map((h) => h.label || '').filter(Boolean)
      return {
        row: picture.row,
        index,
        name: `${ORDINAL[n] || `${n + 1}th`} floor`,
        level: lowest == null ? null : lowest + n,
        bedrooms: labels.filter(isBedroom),
        rooms: labels.filter((l) => !isBedroom(l) && !/view/i.test(l)),
      }
    })
  if (storeys.length < 2) return null
  const bedrooms = storeys.reduce((n, s) => n + s.bedrooms.length, 0)
  const where = storeys
    .filter((s) => s.bedrooms.length)
    .map((s) => `${list(s.bedrooms)} on the ${s.name.toLowerCase()}${s.level == null ? '' : ` (${storeyLevel(s.level).toLowerCase()})`}`)
  const line = `One home on ${storeys.length} floors, joined inside by its lift and stairs.${bedrooms ? ` ${bedrooms} bedroom${bedrooms > 1 ? 's' : ''}: ${where.join('; ')}.` : ''}`
  return { whole, storeys, bedrooms, line }
}

/** under a floor's name: what is on it */
export function storeyHolds(s: Storey): string {
  const beds = s.bedrooms.length ? `${s.bedrooms.length} bedroom${s.bedrooms.length > 1 ? 's' : ''}` : ''
  const rest = s.rooms.slice(0, beds ? 1 : 2).join(', ').toLowerCase()
  return [storeyLevel(s.level), beds || rest].filter(Boolean).join(' · ')
}
