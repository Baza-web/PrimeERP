// What a buyer's private link gives (property/buyer_link.py), and the words both of its pages use:
// the page on the phone and the printed brochure say the same things.
import { computed, type Ref } from 'vue'
import { levelLabel, type JourneyPicture } from './homeJourney'
import type { LevelHome } from './LevelPlan.vue'
import type { Outlook, Sight, PlateHome, PlatePart, Point } from './plate'
import type { Profile } from './profile'
import { useSunHome, type SunSite } from './sun'

export interface Instalment {
  label: string
  percent: number
  amount: number
  due: string | null
  on_stage: boolean
}
export interface HomeCard {
  code: string
  status: string
  type_name: string | null
  bedrooms: number | null
  size_sqft: number | null
  floor: number | null
  tower: string
  view: string | null
  price: number | null
  price_is_demo?: boolean
  picture: string | null
  ai: boolean
}
export interface VisitAsked {
  scheduled_on: string
  status: string
}
/** a home they asked us to hold; Held and Signed come from the reservation itself */
export interface HoldAsked {
  code: string
  status: 'Waiting' | 'Held' | 'Signed' | 'Declined' | 'Ended'
  asked_on: string
  until: string | null
  reply: string
}
export interface BuyerPage {
  open: boolean
  /** a QR code of a home that has been sold since */
  sold?: boolean
  /** opened from a home's QR code: nobody's name, and no price */
  qr: boolean
  /** opened by the buyer for their family: no price, and they say what they think */
  family?: boolean
  /** what became of the homes they asked us to hold; null where nobody can ask */
  holds?: HoldAsked[] | null
  /** all the homes of the link when there are several, in the order of ?home= */
  homes: HomeCard[]
  /** the codes they put a heart on; none on the page behind a QR code */
  favourites: string[] | null
  visit: VisitAsked | null
  knows_phone: boolean
  /** the first and last day a visit may be asked for, by the business's calendar */
  visit_days: { first: string; last: string }
  business: string
  buyer: string
  expires_on: string | null
  contact: { name: string; phone: string }
  project: { name: string; homes: number; storeys: number; media: (JourneyPicture & { chapter?: string })[]; profile?: Profile | null }
  home: {
    code: string
    tower: string
    floor: number | null
    view: string | null
    status: string
    sample: boolean
    size_sqft: number | null
    type_name: string | null
    bedrooms: number | null
    bathrooms?: number | null
    features?: string[]
    /** how many levels it rises through */
    storeys?: number
    /** its level in the building's real outline: every home's shape, and which is this one */
    on_plate?: null | { position: string; up: number; homes: Record<string, Point[]>; home: PlateHome; structure: PlatePart[] }
    residence_class: string | null
    place: number
    sun: null | (SunSite & { faces: number })
    homes_on_level: number
    media: (JourneyPicture & { night_url?: string })[]
    /** what it sees from its own side and near its own floor */
    outlook?: Outlook | null
    /** photographic pictures for its side and height, best first */
    sights?: Sight[]
  }
  price: null | { currency: string; amount: number; demo?: boolean; plan: null | { rows: Instalment[] } }
}

export const number = (v: number) => new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(v)
export const areaText = (sqft: number | null) => (sqft ? `${number(sqft)} ft² (${number(sqft * 0.09290304)} m²)` : null)
export const day = (v: string | null) =>
  v ? new Date(`${v}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : ''

/** Read these only once the page is open: before that there is no home to speak of. */
export function useBuyerPage(page: Ref<BuyerPage | null>) {
  const home = computed(() => page.value!.home)
  const project = computed(() => page.value!.project)
  const contact = computed(() => page.value!.contact)
  /** the building and what it offers: its photos after the first, under the chapter set on them */
  const building = computed(() => {
    const groups = new Map<string, BuyerPage['project']['media']>()
    for (const m of project.value.media.filter((x) => x.view_type === 'Photo').slice(1)) {
      const name = m.chapter || 'The building'
      groups.set(name, [...(groups.get(name) || []), m])
    }
    return [...groups].map(([name, pictures]) => ({ name, pictures }))
  })
  const span = computed(() => home.value.storeys || (home.value.residence_class === 'Duplex' ? 2 : 1))
  const onPlate = computed(() => home.value.on_plate || null)
  /** its level, as the plan of it is drawn: only outlines, for where the home is */
  const levelHomes = computed<LevelHome[]>(() => Object.entries(onPlate.value?.homes || {}).map(([key, at]) => ({ key, shape: { at } })))
  const siteMap = computed(() => inProject('Site Map'))
  const inProject = (kind: string) => project.value.media.find((m) => m.view_type === kind) || null
  const ofHome = (kind: string) => home.value.media.filter((m) => m.view_type === kind)
  const money = (v: number) => `${page.value!.price?.currency || ''} ${number(v)}`.trim()
  const size = computed(() => areaText(home.value.size_sqft))
  const bedrooms = computed(() => (home.value.bedrooms ? `${home.value.bedrooms} bedroom${home.value.bedrooms > 1 ? 's' : ''}` : ''))
  const where = computed(() => [home.value.tower, home.value.floor != null ? levelLabel(home.value.floor, span.value) : ''].filter(Boolean).join(', '))
  const status = computed(() => ({ Available: 'Available', Reserved: 'Reserved' })[home.value.status] || 'No longer available')
  const facts = computed(() =>
    [
      { label: 'Size', value: size.value },
      { label: 'Bedrooms', value: home.value.bedrooms },
      { label: 'Bathrooms', value: home.value.bathrooms },
      { label: 'Where', value: where.value },
      { label: 'Looks out on', value: home.value.view },
    ].filter((f) => f.value),
  )
  const light = useSunHome(() => {
    const h = page.value?.open ? page.value.home : null
    if (!h?.sun || (h.bedrooms == null && !h.on_plate)) return null
    const unit = { name: h.code, unit_code: h.code, status: h.status, size: h.size_sqft, label: h.type_name || '', bedrooms: h.bedrooms, view: h.view }
    // its place in its row, so the rooms stand the way they do in the Studio; the others are only a number
    const neighbours = h.place ? Array.from({ length: h.homes_on_level }, (_, i) => (i === h.place - 1 ? unit : { ...unit, name: `${i}`, unit_code: '' })) : []
    return { unit, neighbours, site: h.sun, faces: h.sun.faces, real: !!h.on_plate }
  })
  return { home, project, contact, building, span, onPlate, levelHomes, siteMap, inProject, ofHome, money, size, bedrooms, where, status, facts, light }
}
