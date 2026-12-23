// What a buyer's private link gives (property/buyer_link.py), and the words both of its pages use:
// the page on the phone and the printed brochure say the same things.
import { computed, type Ref } from 'vue'
import { levelLabel, type JourneyPicture } from './homeJourney'
import { useSunHome, type SunSite } from './sun'

export interface Instalment {
  label: string
  percent: number
  amount: number
  due: string | null
  on_stage: boolean
}
export interface BuyerPage {
  open: boolean
  business: string
  buyer: string
  expires_on: string
  contact: { name: string; phone: string }
  project: { name: string; homes: number; storeys: number; media: JourneyPicture[] }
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
    residence_class: string | null
    place: number
    sun: null | (SunSite & { faces: number })
    homes_on_level: number
    media: (JourneyPicture & { night_url?: string })[]
  }
  price: null | { currency: string; amount: number; plan: null | { rows: Instalment[] } }
}

export const number = (v: number) => new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(v)
export const day = (v: string | null) =>
  v ? new Date(`${v}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : ''

/** Read these only once the page is open: before that there is no home to speak of. */
export function useBuyerPage(page: Ref<BuyerPage | null>) {
  const home = computed(() => page.value!.home)
  const project = computed(() => page.value!.project)
  const contact = computed(() => page.value!.contact)
  const span = computed(() => (home.value.residence_class === 'Duplex' ? 2 : 1))
  const inProject = (kind: string) => project.value.media.find((m) => m.view_type === kind) || null
  const ofHome = (kind: string) => home.value.media.filter((m) => m.view_type === kind)
  const money = (v: number) => `${page.value!.price?.currency || ''} ${number(v)}`.trim()
  const size = computed(() => (home.value.size_sqft ? `${number(home.value.size_sqft)} ft² (${number(home.value.size_sqft * 0.09290304)} m²)` : null))
  const bedrooms = computed(() => (home.value.bedrooms ? `${home.value.bedrooms} bedroom${home.value.bedrooms > 1 ? 's' : ''}` : ''))
  const where = computed(() => [home.value.tower, home.value.floor != null ? levelLabel(home.value.floor, span.value) : ''].filter(Boolean).join(', '))
  const status = computed(() => ({ Available: 'Available', Reserved: 'Reserved' })[home.value.status] || 'No longer available')
  const facts = computed(() =>
    [
      { label: 'Size', value: size.value },
      { label: 'Bedrooms', value: home.value.bedrooms },
      { label: 'Where', value: where.value },
      { label: 'Looks out on', value: home.value.view },
    ].filter((f) => f.value),
  )
  const light = useSunHome(() => {
    const h = page.value?.open ? page.value.home : null
    if (!h?.sun || h.bedrooms == null) return null
    const unit = { name: h.code, unit_code: h.code, status: h.status, size: h.size_sqft, label: h.type_name || '', bedrooms: h.bedrooms, view: h.view }
    // its place in its row, so the rooms stand the way they do in the Studio; the others are only a number
    const neighbours = h.place ? Array.from({ length: h.homes_on_level }, (_, i) => (i === h.place - 1 ? unit : { ...unit, name: `${i}`, unit_code: '' })) : []
    return { unit, neighbours, site: h.sun, faces: h.sun.faces }
  })
  return { home, project, contact, span, inProject, ofHome, money, size, bedrooms, where, status, facts, light }
}
