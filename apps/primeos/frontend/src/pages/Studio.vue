<script setup lang="ts">
// Studio: what a salesperson shows a client. Projects, then the building, a floor, an apartment
// and a walk through its rooms. Every number comes from the live inventory; every picture, plan,
// film, 360° view and 3D model is one the team uploaded. Pictures made with an AI tool carry an
// "Concept" label wherever they appear, and sample inventory says it is sample data.
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, reactive, ref, toRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { call, createResource, Dialog, FileUploader } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DialogActions from '../components/DialogActions.vue'
import { act, setValues } from '../docActions'
import { activeCompany } from '../companyStore'
import { can, loadPermissions } from '../permissions'
import type { Hotspot } from '../components/studio/PanoViewer.vue'
import type { StackFloor } from '../components/studio/Building3D.vue'
import BuildingPicture from '../components/studio/BuildingPicture.vue'
import type { FloorArea } from '../components/studio/BuildingPicture.vue'
import FloorPlate, { type PlateWing } from '../components/studio/FloorPlate.vue'
import LevelPlan, { type LevelHome } from '../components/studio/LevelPlan.vue'
import { asSeen, homeOn, photosLead, SIGHTS_NOTE, windOf, type Plate, type Sight } from '../components/studio/plate'
import ProjectAbout from '../components/studio/ProjectAbout.vue'
import ProfileEdit from '../components/studio/ProfileEdit.vue'
import type { Profile } from '../components/studio/profile'
import CutawayViewer, { type RoomPin } from '../components/studio/CutawayViewer.vue'
import StoreyBar from '../components/studio/StoreyBar.vue'
import { homeStoreys } from '../components/studio/storeys'
import { opensAcross } from '../components/studio/landmarks'
import HomePlan from '../components/studio/HomePlan.vue'
import AroundView from '../components/studio/AroundView.vue'
import type { Around } from '../components/studio/around'
import type { PlateUnit } from '../components/studio/homePlan'
import HomeJourney from '../components/studio/HomeJourney.vue'
import { journeyOf, levelLabel, outlookLine, partName, type JourneyPicture } from '../components/studio/homeJourney'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import ProjectSetup from '../components/studio/ProjectSetup.vue'
import FindHome, { type Wish } from '../components/studio/FindHome.vue'
import MeetingGuide from '../components/studio/MeetingGuide.vue'
import type { Home as MeetingHome } from '../components/studio/meeting'
import SellHome from '../components/studio/SellHome.vue'
import HomeQr from '../components/studio/HomeQr.vue'
import MakeOffer from '../components/studio/MakeOffer.vue'
import ShareHome from '../components/studio/ShareHome.vue'
import SunStage from '../components/studio/SunStage.vue'
import SunCompass from '../components/studio/SunCompass.vue'
import SunTimes from '../components/studio/SunTimes.vue'
import SunSetup from '../components/studio/SunSetup.vue'
import CompareHomes, { type Compared } from '../components/studio/CompareHomes.vue'
import { useSunHome, type SunSite } from '../components/studio/sun'
import HeartMark from '../components/studio/HeartMark.vue'
import ScreenPhone from '../components/studio/ScreenPhone.vue'
import ScreenStage from '../components/studio/ScreenStage.vue'
import { big, carryOn, drawn, join, mirrored, put, rest, shown as shownThere, type OnScreen } from '../components/studio/bigScreen'
import WelcomeShow from '../components/studio/WelcomeShow.vue'
import ProjectTimeline, { type Timeline } from '../components/ProjectTimeline.vue'

// three.js is only downloaded when someone opens a building, a tour or a model.
const Building3D = defineAsyncComponent(() => import('../components/studio/Building3D.vue'))
const PanoViewer = defineAsyncComponent(() => import('../components/studio/PanoViewer.vue'))
const ModelViewer = defineAsyncComponent(() => import('../components/studio/ModelViewer.vue'))
const HomeView = defineAsyncComponent(() => import('../components/studio/HomeView.vue'))
const PanoramaViewer = defineAsyncComponent(() => import('../components/studio/PanoramaViewer.vue'))
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

interface Media {
  row: string
  title: string
  url: string
  view_type: 'Plan' | 'Photo' | 'Panorama' | '360 Tour' | 'Video' | '3D Model' | 'Cutaway' | 'Fly-in' | 'Floor Cutaway' | 'Site Map'
  ai_generated?: boolean
  floor_from?: number | null
  floor_to?: number | null
  // 360° views: doorways (yaw, pitch). Cutaways: room pins (x, y as % of the picture).
  // Floor cutaways: home pins (x, y, and the home's place on the floor).
  hotspots?: (Hotspot & RoomPin & { position?: number })[]
  // cutaways: the same picture at night
  night_url?: string
  // project photos: the chapter they belong to (Rooftop, Arrival…)
  chapter?: string
  // a photo of the building: where its floors are on it
  floor_areas?: FloorArea[]
}
interface UnitType {
  name: string
  type_name: string
  kind: string
  bedrooms: number | null
  bathrooms?: number | null
  /** how many levels it rises through */
  storeys?: number
  features?: string[]
  size_sqft: number | null
  residence_class?: string | null
  customisable?: boolean
  is_sample_data?: boolean
  media: Media[]
}
interface Unit {
  name: string
  unit_code: string
  tower: string | null
  floor_no: number | null
  unit_type: string | null
  size_sqft: number | null
  status: string
  list_price: number | null
  /** a price for showing the software, until the real one is set */
  price_is_demo?: boolean
  /** shown as sold or reserved for a demo, with no sale behind it */
  status_is_demo?: boolean
  view?: string | null
  /** which of the outline's pictures shows what it sees */
  outlook?: number | null
  /** all of them on its side of the building, the nearest first */
  looks?: number[]
  sights?: number[]
  /** its place on the building's outline */
  position?: string | null
  is_sample_data?: boolean
}

const router = useRouter()
const route = useRoute()
loadPermissions(['Property Quotation', 'Reservation', 'Customer', 'Buyer Link', 'Client Meeting', 'Lead', 'Project'])
const projects = createResource({
  url: 'primeos.property.studio.projects',
  makeParams: () => ({ company: activeCompany.value || undefined }),
  auto: true,
})
watch(activeCompany, () => {
  back('projects')
  projects.reload()
})

const building = createResource({ url: 'primeos.property.studio.building' })
const stage = ref<'projects' | 'building'>('projects')
const floorKey = ref<{ tower: string; floor: number } | null>(null)
const unitName = ref<string | null>(null)
const showPrices = ref(true)
const presenting = ref(false)
const filled = ref(false)
const root = ref<HTMLElement | null>(null)

/** the project that is asked for: an answer about another one that comes in late is not shown */
const wanted = ref('')
const data = computed(() => (building.data?.project.name === wanted.value ? building.data : null) as null | {
  project: {
    name: string
    project_name: string
    company: string
    currency: string
    sun?: (SunSite & { faces: Record<string, number> }) | null
    plate?: Plate | null
    profile?: Profile | null
    usd_rate?: { rate: number; date: string } | null
    rates?: { currency: string; rate: number | null; date: string | null }[]
  }
  can_manage: { project: boolean; unit_type: boolean; unit: boolean; profile?: boolean }
  media: Media[]
  timeline?: Timeline
  unit_types: Record<string, UnitType>
  units: Unit[]
})
watch(
  () => building.data,
  (got) => {
    if (got && wanted.value && got.project.name !== wanted.value) building.submit({ project: wanted.value })
  },
)
const built = computed(() => {
  const t = data.value?.timeline
  return t && t.milestones.length && t.percent_complete !== null ? Math.floor(t.percent_complete) : null
})

// ---- a new project: its name first, then what it needs, step by step ---------------------------
const newProject = ref(false)
const projectFields: FieldDef[] = [
  { fieldname: 'project_name', label: 'Project name', type: 'text', reqd: true },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true, help: 'The company that builds and sells it. It cannot be changed later.' },
  { fieldname: 'expected_start_date', label: 'Expected start', type: 'date' },
  { fieldname: 'expected_end_date', label: 'Expected finish', type: 'date' },
]
const projectDefaults = computed(() => ({ company: activeCompany.value || '' }))
const settingUp = ref(false)
function projectAdded(doc: { name?: string }) {
  projects.reload()
  if (doc?.name) openProject(doc.name)
}

// Find my home stands on the first screen too: the homes of one project are read for it there.
const finder = ref<InstanceType<typeof FindHome> | null>(null)
let handled: unknown = null
const homeNext = ref('')
const withHomes = computed(() => ((projects.data || []) as { name: string; project_name: string; available: number }[]).filter((p) => p.available))
function read(name: string) {
  if (wanted.value === name && (data.value || building.loading)) return
  wanted.value = name
  wish.value = noWish()
  building.submit({ project: name })
}
watch([withHomes, stage], ([list, at]) => {
  if (at !== 'projects' || !list.length || list.some((p) => p.name === wanted.value)) return
  read([...list].sort((a, b) => b.available - a.available)[0].name)
})
// ?find=1 puts the person in the finder, ?project=…&home=… goes to one home
watch(
  [() => route.query, () => projects.data],
  async ([query, list]) => {
    if (!list || handled === query) return
    handled = query
    const project = String(query.project || '')
    if (project && list.some((p: any) => p.name === project)) {
      openProject(project)
      homeNext.value = String(query.home || '')
    } else if (query.find) {
      await nextTick()
      finder.value?.focus()
    }
  },
)
watch(data, async (now) => {
  if (!now || !homeNext.value) return
  await nextTick()
  openUnitByName(homeNext.value)
  homeNext.value = ''
})

function openProject(name: string) {
  settingUp.value = false
  homeNext.value = ''
  pinningHomes.value = false
  window.clearTimeout(closeTimer)
  closing.value = false
  lastUnit.value = null
  floorKey.value = null
  unitName.value = null
  band.value = null
  choseDiagram = false
  buyer.value = ''
  meeting.on = false
  picked.value = []
  comparing.value = false
  selling.value = false
  stage.value = 'building'
  if (wanted.value !== name) wish.value = noWish()
  wanted.value = name
  // the building already read for the finder is shown at once, and read again for what has changed since
  buildingView.value = facadePhoto.value ? 'picture' : 'stack'
  building.submit({ project: name })
}
/** The keyboard goes on from the bar when what it was on has gone. */
const toBar = () =>
  nextTick(() => (root.value?.querySelector<HTMLElement>('.po-compare-bar .po-compare-go') || root.value?.querySelector<HTMLElement>('.po-compare-bar button'))?.focus())
function back(to: 'projects' | 'building' | 'floor') {
  if (to === 'projects') {
    stage.value = 'projects'
    meeting.on = false
    picked.value = []
    comparing.value = false
  }
  if (to === 'building' && !unitName.value) closeLevel()
  else if (to !== 'floor') floorKey.value = null
  unitName.value = null
  hoverUnit.value = null
}

// Opening and leaving a level. On the building's picture the two parts come together slowly, and the
// level stays on show until they have; everywhere else it closes at once.
const closing = ref(false)
let closeTimer: number | undefined
function openLevel(f: { tower: string; floor: number }) {
  window.clearTimeout(closeTimer)
  closing.value = false
  lastUnit.value = null
  floorKey.value = { tower: f.tower, floor: f.floor }
}
function closeLevel() {
  if (!floorKey.value || closing.value) return
  lastUnit.value = null
  hoverUnit.value = null
  if (buildingView.value !== 'picture' || reduceMotion) {
    floorKey.value = null
    return
  }
  closing.value = true
  closeTimer = window.setTimeout(() => {
    closing.value = false
    floorKey.value = null
  }, 1650)
}
onBeforeUnmount(() => window.clearTimeout(closeTimer))
// the home just left, so its level starts on it and moves back out
const lastUnit = ref<string | null>(null)

// ---- the building ---------------------------------------------------------------------
const floors = computed<StackFloor[]>(() => {
  const map = new Map<string, StackFloor>()
  for (const u of data.value?.units || []) {
    if (u.floor_no === null || u.floor_no === undefined) continue
    const tower = u.tower || ''
    const key = `${tower}|${u.floor_no}`
    if (!map.has(key)) map.set(key, { tower, floor: u.floor_no, units: [] })
    // a larger home is drawn wider: its own size, or its type's
    const size = u.size_sqft || (u.unit_type && data.value?.unit_types[u.unit_type]?.size_sqft) || null
    map.get(key)!.units.push({ ...u, size, span: spanOf(u) })
  }
  const list = [...map.values()]
  // a level whose homes all rise through two storeys counts both
  for (const f of list) f.span = Math.min(...f.units.map((u) => u.span || 1))
  for (const f of list) f.units.sort((a, b) => a.unit_code.localeCompare(b.unit_code, undefined, { numeric: true }))
  return list.sort((a, b) => a.tower.localeCompare(b.tower) || a.floor - b.floor)
})
// "Wing A", "Wing B": parts of one building, joined at the lift core. Towers stand apart.
const wingsOfOneBuilding = computed(() => {
  const names = [...new Set(floors.value.map((f) => f.tower))]
  return names.length > 1 && names.every((n) => /^wing\b/i.test(n))
})
// The roof is drawn as a deck with a pool where the project's own pictures show one.
const hasRoofDeck = computed(() =>
  (data.value?.media || []).some((m) => m.view_type === 'Photo' && /roof|sky deck|pool/i.test(`${m.chapter || ''} ${m.title || ''}`)),
)
const partWord = computed(() => partName(wings.value))
const spanOf = (u: Unit) => (u.unit_type && data.value?.unit_types[u.unit_type]?.storeys) || (classOf(u) === 'Duplex' ? 2 : 1)
const classOf = (u: Unit) => (u.unit_type && data.value?.unit_types[u.unit_type]?.residence_class) || ''

// Bands of floors by the kind of home on them (residences, sky residences, duplexes,
// penthouses), read from the unit types: a quick way to jump to the part of the tower that matters.
const bands = computed(() => {
  const map = new Map<string, { key: string; from: number; to: number; homes: number; available: number }>()
  for (const f of floors.value) {
    for (const u of f.units) {
      const key = classOf(u as Unit) || 'Homes'
      const top = f.floor + (u.span || 1) - 1
      const b = map.get(key) || { key, from: f.floor, to: top, homes: 0, available: 0 }
      b.from = Math.min(b.from, f.floor)
      b.to = Math.max(b.to, top)
      b.homes++
      if (u.status === 'Available') b.available++
      map.set(key, b)
    }
  }
  return [...map.values()].sort((a, b) => a.from - b.from)
})
const band = ref<string | null>(null)
const bandName = (key: string) => ({ Standard: 'Residences', 'Sky Residence': 'Sky residences', Duplex: 'Duplexes', Penthouse: 'Penthouses' })[key] || key
const floorsTopDown = computed(() =>
  [...floors.value]
    .filter((f) => !band.value || f.units.some((u) => (classOf(u as Unit) || 'Homes') === band.value))
    .sort((a, b) => b.floor - a.floor || a.tower.localeCompare(b.tower)),
)
const unplaced = computed(() => (data.value?.units || []).filter((u) => u.floor_no === null || u.floor_no === undefined))
const currentFloor = computed(
  () => floors.value.find((f) => floorKey.value && f.tower === floorKey.value.tower && f.floor === floorKey.value.floor) || null,
)
const floorPlan = computed(() => {
  const f = floorKey.value
  if (!f) return null
  return (
    (data.value?.media || []).find(
      (m) => m.view_type === 'Plan' && m.floor_from != null && f.floor >= m.floor_from && f.floor <= (m.floor_to ?? m.floor_from),
    ) || null
  )
})
// The open level from above: the floor cutaway that covers it, with a pin on each home of this
// wing, coloured by the home's live status. One picture serves every floor of a layout.
const floorCutaway = computed(() => {
  const f = floorKey.value
  if (!f) return null
  return (
    (data.value?.media || []).find(
      (m) => m.view_type === 'Floor Cutaway' && m.floor_from != null && f.floor >= m.floor_from && f.floor <= (m.floor_to ?? m.floor_from),
    ) || null
  )
})
const floorPins = computed<RoomPin[]>(() => {
  const cut = floorCutaway.value
  const f = currentFloor.value
  if (!cut || !f) return []
  return (cut.hotspots || []).flatMap((p) => {
    const u = f.units[(p.position || 0) - 1]
    return u ? [{ x: p.x, y: p.y, label: u.unit_code, target: u.name, tone: u.status }] : []
  })
})
// Placing the home pins (whoever may edit the project): pin N stands for the Nth home of the floor.
const pinningHomes = ref(false)
// Where the building has its own picture, choosing a level opens that picture at the level.
// Otherwise a level with a floor cutaway opens on it; leaving it (or a level without one) goes
// back to the tower.
watch([floorKey, floorCutaway], ([f, cut], [oldF]) => {
  // the same level set again (opening one of its homes does that) is not a change of level
  const moved = f ? !oldF || f.tower !== oldF.tower || f.floor !== oldF.floor : !!oldF
  if (moved) pinningHomes.value = false
  const onPicture = !!facadePhoto.value && !choseDiagram
  if (f && moved && onPicture) buildingView.value = 'picture'
  else if (buildingView.value === 'picture') return
  else if (f && cut) {
    // the 3D building opens at the level itself, so it stays on show
    if (moved && buildingView.value !== 'stack') buildingView.value = 'floor'
  } else if (buildingView.value === 'floor') buildingView.value = onPicture ? 'picture' : 'stack'
})
// the plan of a level has room for its wings side by side on a wide stage
const homeSlots = computed(() =>
  (currentFloor.value?.units || []).map((u, i) => ({ row: String(i + 1), title: `Home ${i + 1} (${u.unit_code})`, view_type: 'Home' })),
)
const homeDraft = computed<RoomPin[]>(() =>
  (floorCutaway.value?.hotspots || []).map((p) => ({ x: p.x, y: p.y, label: `Home ${p.position}`, target: String(p.position) })),
)
async function saveHomePins(pins: RoomPin[]) {
  if (!floorCutaway.value || !data.value) return
  const ok = await act('Home pins saved', () =>
    call('primeos.property.studio.save_home_pins', {
      project: data.value!.project.name,
      row: floorCutaway.value!.row,
      pins: JSON.stringify(pins.map((p) => ({ x: p.x, y: p.y, position: Number(p.target) }))),
    }),
  )
  if (ok) {
    pinningHomes.value = false
    reload()
  }
}

const projectModel = computed(() => (data.value?.media || []).find((m) => m.view_type === '3D Model') || null)
const projectPhotos = computed(() => (data.value?.media || []).filter((m) => m.view_type === 'Photo'))
const siteMap = computed(() => (data.value?.media || []).find((m) => m.view_type === 'Site Map') || null)
const projectFilms = computed(() => (data.value?.media || []).filter((m) => m.view_type === 'Video'))
// Chapters of the project (Rooftop, Arrival…): its photos grouped by the chapter set on them.
const chapters = computed(() => {
  const map = new Map<string, Media[]>()
  for (const p of projectPhotos.value) {
    if (!p.chapter) continue
    if (!map.has(p.chapter)) map.set(p.chapter, [])
    map.get(p.chapter)!.push(p)
  }
  return [...map.entries()].map(([name, items]) => ({ name, items }))
})
const openChapter = computed(() => chapters.value.find((c) => buildingView.value === `chapter:${c.name}`) || null)
/** the gallery is open, on all its pictures or on one chapter */
const inGallery = computed(() => buildingView.value === 'photos' || !!openChapter.value)
const chapterPick = ref(0)
const chapterShot = computed(() => openChapter.value?.items[chapterPick.value] || openChapter.value?.items[0] || null)
// 'stack' (the tower), 'floor' (the open level from above), 'model', 'photos', 'films', or
// 'chapter:<name>' for one chapter of the project's photos
const buildingView = ref<string>('stack')
// The building's own picture with its floors marked is how a project opens; the coloured diagram
// is one tab away (and stays the opening view where no picture has its floors marked).
// A picture whose areas match no floor (the towers were renamed, the homes removed) has nothing
// to click, so it does not count.
const facadePhoto = computed(
  () =>
    projectPhotos.value.find((p) =>
      p.floor_areas?.some((a) => floors.value.some((f) => f.tower === a.tower && f.floor >= a.floor_from && f.floor <= a.floor_to)),
    ) || null,
)
let choseDiagram = false
watch(
  facadePhoto,
  (photo) => {
    if (photo && buildingView.value === 'stack' && !choseDiagram) buildingView.value = 'picture'
    if (!photo && buildingView.value === 'picture') buildingView.value = 'stack'
  },
  { immediate: true },
)
watch(buildingView, () => (chapterPick.value = 0))

// ---- the opening: the project's first film over its first photo -------------------------
const heroFilm = computed(() => projectFilms.value[0] || null)
const heroCover = computed(() => projectPhotos.value[0] || null)
const heroAi = computed(() => !!(heroFilm.value?.ai_generated || (!heroFilm.value && heroCover.value?.ai_generated)))
/** some homes are only shown as sold or reserved, until the real sales are in */
const demoSales = computed(() => !!data.value?.units.some((u) => u.status_is_demo))
const allSample = computed(() => !!data.value?.units.length && data.value.units.every((u) => u.is_sample_data))
/** A level whose homes all rise through two storeys counts both (as in buyer_link._storeys). */
const storeys = computed(() => Math.max(0, ...floors.value.filter((f) => f.units.length).map((f) => f.floor + Math.min(...f.units.map((u) => u.span || 1)) - 1)))
/** Homes on the ground floor too: the building is that floor and the numbered ones above it. */
const height = computed(() => (!storeys.value ? '' : floors.value.some((f) => f.floor === 0) ? `ground and ${storeys.value} floors` : `${storeys.value} storeys`))
const wings = computed(() => [...new Set(floors.value.map((f) => f.tower).filter(Boolean))])
const fromPrice = computed(() => {
  const prices = (data.value?.units || []).filter((u) => u.status === 'Available' && u.list_price).map((u) => u.list_price!)
  return prices.length ? Math.min(...prices) : null
})
const stageEl = ref<HTMLElement | null>(null)
function explore() {
  // from a page of texts or photos back to the building itself
  if (!['stack', 'floor', 'model', 'picture'].includes(buildingView.value)) buildingView.value = facadePhoto.value && !choseDiagram ? 'picture' : 'stack'
  stageEl.value?.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' })
}
const film = reactive({ open: false, media: null as Media | null })
const playFilm = (m: Media) => Object.assign(film, { open: true, media: m })

// ---- daylight over the tower -------------------------------------------------------------
const hour = ref(17.5)
const hourLabel = computed(() => {
  const h = Math.floor(hour.value)
  const m = Math.round((hour.value - h) * 60)
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
})
// The stage's sky follows the hour: deep blue at night, bright at noon, warm at dusk.
const skyStyle = computed(() => {
  const day = Math.max(0, Math.sin((Math.PI * (hour.value - 6)) / 12.6))
  const dusk = Math.max(0, 1 - Math.abs(hour.value - 18.2) / 1.6)
  const top = mix([8, 12, 40], [56, 120, 196], day)
  const bottom = mix(mix([20, 26, 82], [186, 214, 240], day), [251, 146, 60], dusk * 0.55)
  return { background: `linear-gradient(180deg, rgb(${top}) 0%, rgb(${bottom}) 100%)` }
})
const mix = (a: number[], b: number[], t: number) => a.map((v, i) => Math.round(v + (b[i] - v) * t))

// ---- the level that is open: the chosen wing of it, and the others to step across to ------------------------------------
const plateWings = computed<PlateWing[]>(() => {
  const f = floorKey.value
  if (!f) return []
  return floors.value
    .filter((x) => x.floor === f.floor && x.tower === f.tower)
    .map((x) => ({ tower: x.tower, units: x.units.map((u) => plateUnit(u as Unit)) }))
})
function plateUnit(u: Unit): PlateUnit {
  const t = data.value?.unit_types[u.unit_type || '']
  return {
    name: u.name,
    unit_code: u.unit_code,
    status: u.status,
    size: u.size_sqft || t?.size_sqft || null,
    label: t?.type_name || 'Type not set',
    bedrooms: t?.bedrooms ?? null,
    view: u.view || null,
  }
}
// the same level in the other wings
const levelWings = computed(() => (floorKey.value ? floors.value.filter((x) => x.floor === floorKey.value!.floor && x.tower) : []))
const viewOfHome = computed(() => Object.fromEntries(levelUnits.value.map((u) => [u.name, u.view || null])))
// What is around the building: the project's own wide picture, whose marks say what each side is.
const around = computed<Around | null>(() => {
  const m = (data.value?.media || []).find((x) => x.view_type === 'Panorama')
  if (!m) return null
  const sides = ((m.hotspots || []) as unknown as { x?: number; label?: string; view?: string }[]).filter((s) => typeof s.x === 'number' && s.label)
  return { src: m.url, title: m.title, ai: m.ai_generated, sides: sides as Around['sides'] }
})
const levelUnits = computed(() => plateWings.value.flatMap((w) => w.units))
// A home on several floors is on each of them: the homes that begin lower and rise through a level.
const through = (f: { tower: string; floor: number }) =>
  (data.value?.units || []).filter((u) => (u.tower || '') === f.tower && u.floor_no != null && u.floor_no < f.floor && f.floor < u.floor_no + spanOf(u))
const onLevel = (f: { tower: string; floor: number; units: { name: string; status: string }[] }) => [...f.units, ...through(f)]
// the levels with every home that is on them, for the words on the picture of the building
const floorsWhole = computed(() => floors.value.map((f) => ({ ...f, units: onLevel(f) as typeof f.units })))
// The building's real outline, where it has one: the level is then its real floor plan.
const plate = computed(() => {
  const p = data.value?.project.plate
  return p && data.value!.units.some((u) => u.position && p.homes[u.position]) ? p : null
})
// a building in its real place is first seen in full afternoon light, with the sea lit up
watch(() => plate.value?.look?.setting, (src) => src && hour.value === 17.5 && (hour.value = 16.25), { immediate: true })
const planOf = (u: Unit, storey = 0) => {
  const list = (typeOf(u)?.media || []).filter((m) => m.view_type === 'Plan' && !/\.pdf$/i.test(m.url))
  return (list[storey] || (storey ? null : list[0]))?.url || null
}
/** The home from straight above, furnished, where the project has it; its drawing where it has not. */
const abovePicture = (u: Unit, storey: number) => (u.unit_type && plate.value?.look?.above[u.unit_type]?.[storey]) || planOf(u, storey)
const planPicture = (u: { name: string }, storey: number) => {
  const own = (data.value?.units || []).find((x) => x.name === u.name)
  return own ? abovePicture(own, storey) : null
}
const levelHomes = computed<LevelHome[]>(() => {
  const f = floorKey.value
  if (!plate.value || !f) return []
  return (data.value?.units || []).flatMap((u) => {
    const storey = u.floor_no == null ? -1 : f.floor - u.floor_no
    if ((u.tower || '') !== f.tower || !u.position || storey < 0 || storey >= spanOf(u)) return []
    const shape = homeOn(plate.value!, u.position, f.floor)
    return shape ? [{ key: u.position, shape, name: u.name, code: u.unit_code, label: typeLine(typeOf(u)), status: u.status, view: u.view, picture: abovePicture(u, storey), storey: spanOf(u) > 1 ? { n: storey + 1, of: spanOf(u) } : null }] : []
  })
})
// A level with only a home or two (the ground floor): the outline of the nearest full level is drawn faintly round
// them, so it shows where in the building they are.
const levelGhosts = computed(() => {
  const f = floorKey.value
  if (!plate.value || !f || !levelHomes.value.length || levelHomes.value.length > 3) return null
  const full = floors.value.filter((x) => x.tower === f.tower && x.units.length >= 8).sort((a, b) => Math.abs(a.floor - f.floor) - Math.abs(b.floor - f.floor))[0]
  if (!full) return null
  return full.units.flatMap((u) => { const shape = (u as Unit).position ? homeOn(plate.value!, (u as Unit).position!, full.floor) : null; return shape ? [shape.at] : [] })
})
/** The level's real plan, when every home on it has its place there; if not, all are drawn as boxes. */
const onPlan = computed(() => !!levelHomes.value.length && levelHomes.value.length >= levelUnits.value.length)
const levelParts = computed(() => (plate.value && floorKey.value ? plate.value.structure.filter((x) => floorKey.value!.floor >= x.floors[0] && floorKey.value!.floor <= x.floors[1]) : []))
const hoverUnit = ref<string | null>(null)
const hovered = computed(() => (data.value?.units || []).find((u) => u.name === hoverUnit.value) || null)

const count = (list: { status: string }[], status: string) => list.filter((u) => u.status === status).length
const totals = computed(() => {
  const units = data.value?.units || []
  return {
    total: units.length,
    available: count(units, 'Available'),
    reserved: count(units, 'Reserved'),
    sold: units.filter((u) => u.status === 'Sold' || u.status === 'Handed Over').length,
  }
})

// ---- find my home: what the buyer wants, and the homes on sale that fit ------------------------
const noWish = (): Wish => ({ budget: null, bedrooms: 0, view: '' })
const wish = ref<Wish>(noWish())
const typeOf = (u: Unit) => data.value?.unit_types[u.unit_type || ''] || null
const onSale = computed(() => (data.value?.units || []).filter((u) => u.status === 'Available'))
const salePrices = computed(() => onSale.value.map((u) => u.list_price || 0).filter(Boolean))
const bedroomChoices = computed(() => [...new Set(onSale.value.map((u) => typeOf(u)?.bedrooms || 0).filter(Boolean))].sort((a, b) => a - b))
const viewChoices = computed(() => [...new Set(onSale.value.map((u) => u.view || '').filter(Boolean))].sort())
const wished = computed(() => (showPrices.value && wish.value.budget !== null) || !!wish.value.bedrooms || !!wish.value.view)
const fitting = computed(() =>
  !wished.value
    ? []
    : onSale.value
        .filter((u) => {
          const w = wish.value
          // with prices hidden the budget cannot be seen, so it does not quietly narrow the choice
          if (showPrices.value && w.budget !== null && !(u.list_price && u.list_price <= w.budget)) return false
          if (w.bedrooms && typeOf(u)?.bedrooms !== w.bedrooms) return false
          return !w.view || u.view === w.view
        })
        .sort((a, b) => (a.list_price || Infinity) - (b.list_price || Infinity) || a.unit_code.localeCompare(b.unit_code, undefined, { numeric: true })),
)
const matches = computed(() => (follower.value ? shownThere.value?.lit && new Set(shownThere.value.lit) : wished.value ? new Set(fitting.value.map((u) => u.name)) : null))
function lightUp() {
  if (floorKey.value) closeLevel()
  if (buildingView.value !== 'picture' && buildingView.value !== 'stack') buildingView.value = facadePhoto.value && !choseDiagram ? 'picture' : 'stack'
}
// what is asked for lights up on the building at once
watch(wish, () => {
  if (stage.value === 'building' && data.value && !unit.value && wished.value) lightUp()
})
/** From an open home to the finder, on the building's page. */
async function findAnother() {
  back('building')
  await nextTick()
  finder.value?.focus(!reduceMotion)
}
/** To the homes that fit: the building with its list; on a narrow screen the list itself. */
async function showFound() {
  if (stage.value === 'projects') openProject(wanted.value)
  unitName.value = null
  lightUp()
  await nextTick()
  const list = narrow() ? root.value?.querySelector('.po-fits') : null
  if (list) list.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' })
  else explore()
}
// ---- the homes a buyer likes: up to six to send them, two or three of them to compare side by side ----------------------------------------
const MOST = 6
const SIDE = 3
const picked = ref<string[]>([])
const comparing = ref(false)
const pickedUnits = computed(() => picked.value.map((n) => (data.value?.units || []).find((u) => u.name === n)).filter((u): u is Unit => !!u))
function pick(u: Unit) {
  if (picked.value.includes(u.name)) picked.value = picked.value.filter((n) => n !== u.name)
  else if (picked.value.length < MOST) picked.value = [...picked.value, u.name]
  if (picked.value.length < 2) comparing.value = false
}
const shareable = computed(() => pickedUnits.value.filter(notSold))
const compared = computed<Compared[]>(() =>
  !comparing.value
    ? []
    : pickedUnits.value.map((u) => {
        const t = typeOf(u)
        const plate = plateUnit(u)
        const sqft = plate.size
        const level = floors.value.find((f) => f.floor === u.floor_no && f.tower === (u.tower || ''))
        const pic = t?.media.find((m) => m.view_type === 'Cutaway') || t?.media.find((m) => m.view_type === 'Photo') || null
        const each = u.list_price && sqft ? u.list_price / (areaUnit.value === 'ft' ? sqft : sqft * SQM_PER_SQFT) : null
        return {
          unit: plate,
          neighbours: u.floor_no == null ? [] : (level?.units || []).map((x) => plateUnit(x as Unit)),
          picture: pic ? { url: pic.url, ai: !!pic.ai_generated } : null,
          status: statusOf(u),
          price: u.list_price,
          demoPrice: !!u.price_is_demo,
          priceText: money(u.list_price),
          perArea: each ? `${money(Math.round(each))} / ${areaUnit.value === 'ft' ? 'ft²' : 'm²'}` : '—',
          sizeText: area(sqft),
          level: u.floor_no == null ? '—' : spanOf(u) > 1 ? `${u.floor_no}–${u.floor_no + spanOf(u) - 1}` : u.floor_no ? `${u.floor_no}` : 'Ground',
          wing: u.tower || '',
          sample: !!u.is_sample_data,
          faces: facesOf(u),
          real: !!shapeOf(u),
        }
      }),
)
function openCompared(name: string) {
  comparing.value = false
  openUnitByName(name)
}

// ---- one buyer: the welcome with their name, then holding or quoting the home on show ------------
const buyer = ref('')
const greet = reactive({ asking: false, name: '', on: false })
const welcomePictures = computed(() => {
  const list: { src: string; ai: boolean; wide?: boolean }[] = []
  if (around.value) list.push({ src: around.value.src, ai: !!around.value.ai, wide: true })
  for (const p of projectPhotos.value.slice(0, list.length ? 1 : 2)) list.push({ src: p.url, ai: !!p.ai_generated })
  return list
})
function askName() {
  Object.assign(greet, { asking: true, name: buyer.value })
}
function startWelcome() {
  if (!greet.name.trim()) return
  buyer.value = greet.name.trim()
  Object.assign(greet, { asking: false, on: true })
}
function endWelcome() {
  greet.on = false
  explore()
}
// the sales playbook beside the Studio: for the salesperson, so never on screen while presenting
const meeting = reactive({ on: false, open: false, together: false, looked: [] as string[] })
// the homes opened together, the latest last, for the client sheet and the thank-you
watch([unitName, () => meeting.on, () => meeting.together, () => big.role === 'phone' && big.held], ([name, on, together, held]) => {
  if (!on) Object.assign(meeting, { together: false, looked: [] })
  else if (name && together && !held) meeting.looked = [...meeting.looked.filter((n) => n !== name), name].slice(-12)
})
const meetingShown = computed(() => meeting.on && meeting.open && !presenting.value)
const meetingHomes = computed<MeetingHome[]>(() =>
  !meeting.on
    ? []
    : onSale.value.map((u) => ({
        name: u.name, code: u.unit_code, type: typeOf(u)?.type_name || '', bedrooms: typeOf(u)?.bedrooms || 0,
        size: u.size_sqft || typeOf(u)?.size_sqft || null, price: u.list_price || null, floor: u.floor_no, view: u.view || '',
      })),
)
const narrow = () => window.matchMedia('(max-width: 1023px)').matches
// the homes liked are kept with the buyer's meeting; the next buyer starts with none
function endMeeting() {
  meeting.on = false
  picked.value = []
  comparing.value = false
}
// the keyboard follows the guide in and out
watch(meetingShown, async (shown) => {
  await nextTick()
  root.value?.querySelector<HTMLElement>(shown ? '.po-meet' : '.po-meet-tab')?.focus({ preventScroll: true })
})
function showFromMeeting(name: string) {
  // on a phone the guide covers the home it opens
  if (narrow()) meeting.open = false
  openUnitByName(name)
}
function pickByName(name: string) {
  const u = (data.value?.units || []).find((x) => x.name === name)
  if (u) pick(u)
}
async function sellFromMeeting(name: string) {
  showFromMeeting(name)
  await nextTick()
  selling.value = true
}
const selling = ref(false)
// a private page of this home for one buyer, or the list of those sent for the project
const sharing = ref<'' | 'home' | 'picked' | 'project'>('')
/** the form that offers the home on show to one buyer */
const offering = ref(false)
const showQr = ref(false)
// something lies over the meeting guide: it must not listen where nobody can see it
const covered = computed(() => !!(askScreen.value || selling.value || offering.value || sharing.value || showQr.value || comparing.value || greet.asking || greet.on))
const canSell = computed(() => can('Reservation') || can('Property Quotation'))
const priceNote = computed(() =>
  shownRate.value ? `Shown in ${shownRate.value.currency} at the recorded rate of ${shownRate.value.date}; the sale is in ${baseCurrency.value}.` : null,
)
watch(unitName, () => {
  selling.value = false
  sharing.value = ''
  offering.value = false
  showQr.value = false
})

// ---- one apartment --------------------------------------------------------------------
const unit = computed(() => (data.value?.units || []).find((u) => u.name === unitName.value) || null)
const plannedUnit = computed(() => (unit.value ? plateUnit(unit.value) : null))
const neighbours = computed(() => (unit.value?.floor_no == null ? [] : (currentFloor.value?.units || []).map((u) => plateUnit(u as Unit))))
const unitType = computed(() => (unit.value?.unit_type && data.value?.unit_types[unit.value.unit_type]) || null)
const size = computed(() => unit.value?.size_sqft || unitType.value?.size_sqft || null)
const perSqft = computed(() => (unit.value?.list_price && size.value ? unit.value.list_price / size.value : null))
const homeMedia = computed(() => asSeen(unitType.value?.media || [], plate.value?.look, unit.value?.looks))
const of = (v: Media['view_type']) => homeMedia.value.filter((m) => m.view_type === v)
const tours = computed(() => of('360 Tour'))
const photos = computed(() => of('Photo'))
const views = computed(() => of('Panorama'))
const films = computed(() => of('Video'))
const plans = computed(() => of('Plan'))
const model = computed(() => of('3D Model')[0] || null)
const cutaways = computed(() => of('Cutaway'))
const cutawayPick = ref(0)
const cutaway = computed(() => cutaways.value[cutawayPick.value] || cutaways.value[0] || null)
// A home on several floors: the picture of all of them, and each floor's own.
const manyFloors = computed(() => homeStoreys(cutaways.value, unit.value?.floor_no))
function pickStorey(index: number) {
  cutawayPick.value = index
  const n = manyFloors.value?.storeys.findIndex((s) => s.index === index) ?? -1
  // the drawing of the same floor, for when they turn to the plan
  if (n >= 0 && plans.value.length === manyFloors.value!.storeys.length) planPick.value = n
  if (unitTab.value === 'plan' && n < 0) unitTab.value = 'home'
}
// What this home sees, from its own side of the building and near its own floor.
const outlook = computed(() => (unit.value?.outlook != null && plate.value?.look?.views[unit.value.outlook]) || null)
const sights = computed(() => (unit.value?.sights || []).map((n) => plate.value?.look?.sights?.[n]).filter((s) => !!s) as Sight[])
const hasView = computed(() => !!outlook.value || sights.value.length > 0)
/** the picture of the view that stands under the home, whatever is on the stage */
const balcony = computed(() => {
  if (!hasView.value || !unit.value) return null
  const photo = photosLead(sights.value, outlook.value) ? sights.value[0] : null
  const level = unit.value.floor_no == null ? '' : levelLabel(unit.value.floor_no, unitSpan.value)
  return { src: photo?.src || outlook.value!.day, at: photo ? 50 : opensAcross(outlook.value!), ai: photo ? photo.ai : !!outlook.value!.concept, line: [level, outlook.value && `facing ${windOf(outlook.value.faces)}`, unit.value.view].filter(Boolean).join(' · ') }
})
function toBalcony() {
  fromHome.value = true
  unitTab.value = OUTLOOK
  showStage()
}
/** the marks on the picture of the home; the one for the view only where there is a view */
const roomPins = computed(() => (cutaway.value?.hotspots || []).filter((p) => p.target !== OUTLOOK || hasView.value))
const flyIn = computed(() => of('Fly-in')[0] || null)
// What a room pin may open: a room photo, a view, a 360° view or a film of the same type.
const pinTargets = computed(() =>
  [
    ...(unitType.value?.media || []).filter((m) => ['Photo', 'Panorama', '360 Tour', 'Video'].includes(m.view_type)),
    ...(plate.value?.look?.views.length || plate.value?.look?.sights?.length ? [{ row: OUTLOOK, title: 'The view from the home', view_type: 'Panorama' as const }] : []),
  ],
)

// The walkthrough: one film from the building to the home's last room, made of the pictures the
// project and the home's type already have. It needs something of the home itself to show.
const hasJourney = computed(() => !!(cutaway.value || photos.value.length || views.value.length || films.value.length))
// the project's own film opens the video version
const arrival = computed(() => {
  const m = (data.value?.media || []).find((x) => x.view_type === 'Video')
  return m ? { src: m.url, title: m.title, ai: !!m.ai_generated } : null
})
const journey = computed(() => {
  const u = unit.value
  if (!u || !data.value) return null
  const level = currentFloor.value
  return journeyOf(
    {
      tower: u.tower || '',
      floor: u.floor_no ?? null,
      span: unitSpan.value,
      place: level ? level.units.findIndex((x) => x.name === u.name) + 1 : 0,
      homesOnLevel: level?.units.length || 0,
      media: homeMedia.value as JourneyPicture[],
    },
    { photo: facadePhoto.value as JourneyPicture | null, floorCutaway: floorCutaway.value as JourneyPicture | null, storeys: storeys.value, homes: data.value.units.length },
  )
})
// Sunlight: only for a home whose view has a compass direction on record. Whoever may edit the
// project is offered to record it; nobody else sees an empty tab.
const viewNames = computed(() => [...new Set((data.value?.units || []).map((u) => (u.view || '').trim()).filter(Boolean))].sort())
const sunSetup = ref(false)
/** the home's own shape on the building's outline; its direction there comes before its view's */
const shapeOf = (u: Unit) => (plate.value && u.position && plate.value.homes[u.position]) || null
const facesOf = (u: Unit) => shapeOf(u)?.faces ?? data.value?.project.sun?.faces[(u.view || '').trim()] ?? null
const realShape = computed(() => (unit.value ? shapeOf(unit.value) : null))
const light = useSunHome(() => {
  const site = data.value?.project.sun
  const faces = unit.value ? facesOf(unit.value) : null
  return plannedUnit.value && (canDraw.value || realShape.value) && site && faces !== null ? { unit: plannedUnit.value, neighbours: neighbours.value, site, faces, real: !!realShape.value } : null
})
const canSetSun = computed(() => !realShape.value && !!data.value?.can_manage.project && !presenting.value && viewNames.value.length > 0)
const OUTLOOK = 'outlook'
const drawnPick = ref(false)
/** the drawn view is open, not one of the photographic pictures */
const drawnView = computed(() => drawnPick.value || !sights.value.length)
type UnitTab = 'home' | 'outlook' | 'views' | 'film' | 'photos' | 'tour' | 'plan' | 'sun' | 'model'
const unitTab = ref<UnitTab>('photos')
const sceneRow = ref<string | null>(null)
const photoIndex = ref(0)
const viewIndex = ref(0)
const scene = computed(() => tours.value.find((t) => t.row === sceneRow.value) || tours.value[0] || null)
// The sample plan needs to know how many rooms there are; a plot of land has none to draw.
// Where the home has its real floor plan nothing is made up beside it.
const canDraw = computed(() => unitType.value?.bedrooms != null && !(realShape.value && plans.value.length))
const planPick = ref(0)
const plan = computed(() => plans.value[planPick.value] || plans.value[0] || null)
const showDrawn = ref(true)
const allUnitTabs = computed(
  () =>
    [
      { key: 'home', label: 'The home', icon: 'lucide-house', n: cutaway.value ? 1 : 0 },
      { key: 'photos', label: 'Rooms', icon: 'lucide-images', n: photos.value.length },
      { key: 'outlook', label: 'The view', icon: 'lucide-sunset', n: hasView.value ? 1 : 0 },
      { key: 'views', label: hasView.value ? 'Room views' : 'The view', icon: 'lucide-sunset', n: views.value.length },
      { key: 'film', label: 'Walkthrough', icon: 'lucide-clapperboard', n: hasJourney.value ? 1 : 0 },
      { key: 'tour', label: '360° tour', icon: 'lucide-rotate-3d', n: tours.value.length },
      { key: 'plan', label: 'Floor plan', icon: 'lucide-map', n: plans.value.length || (canDraw.value ? 1 : 0) },
      { key: 'sun', label: 'Sunlight', icon: 'lucide-sun', n: light.ready || (canDraw.value && canSetSun.value && unit.value?.view) ? 1 : 0 },
      { key: 'model', label: '3D model', icon: 'lucide-box', n: model.value ? 1 : 0 },
    ] as { key: UnitTab; label: string; icon: string; n: number }[],
)
// Only what this home type has; with nothing at all, the Rooms tab says what to upload.
const unitTabs = computed(() => {
  const some = allUnitTabs.value.filter((t) => t.n)
  return some.length ? some : allUnitTabs.value.filter((t) => t.key === 'photos' || (data.value?.can_manage.unit_type && t.key === 'tour'))
})
// What is on the stage now, so an AI visual is labelled whichever tab shows it.
const onStage = computed<Media | null>(() => {
  if (unitTab.value === 'home') return cutaway.value
  if (unitTab.value === 'photos') return photos.value[photoIndex.value] || null
  if (unitTab.value === 'views') return views.value[viewIndex.value] || null
  if (unitTab.value === 'film') return films.value[0] || null
  if (unitTab.value === 'tour') return scene.value
  if (unitTab.value === 'plan') return plan.value
  if (unitTab.value === 'sun' || unitTab.value === 'outlook') return null
  return model.value
})
// A home chosen from a list further down the page: its picture comes into view, with the tabs over it.
function showStage() {
  const page = homeStage.value?.closest('main')
  if (!page || presenting.value) return
  const top = homeStage.value!.getBoundingClientRect().top - page.getBoundingClientRect().top
  if (top < 0 || top > page.clientHeight * 0.6) page.scrollTo({ top: page.scrollTop + top - 130, behavior: reduceMotion ? 'auto' : 'smooth' })
}
// The stage is drawn once the page before it has faded out.
const homeStage = ref<HTMLElement | null>(null)
watch([homeStage, unitName], () => homeStage.value && unitName.value && nextTick(showStage), { flush: 'post' })
function openUnit(u: Unit) {
  unitName.value = u.name
  lastUnit.value = u.name
  window.clearTimeout(closeTimer)
  closing.value = false
  showDrawn.value = !plans.value.length
  if (u.floor_no !== null && u.floor_no !== undefined) floorKey.value = { tower: u.tower || '', floor: u.floor_no }
  sceneRow.value = null
  photoIndex.value = 0
  planPick.value = 0
  cutawayPick.value = 0
  viewIndex.value = 0
  editing.value = false
  pinning.value = false
  fromHome.value = false
  unitTab.value = unitTabs.value[0]?.key || 'photos'
}
// A room pin on the cutaway opens that room where it lives (a photo, a view, a 360° view, the film).
const fromHome = ref(false)
function openFromPin(target: string) {
  if (target === OUTLOOK) {
    fromHome.value = true
    unitTab.value = 'outlook'
    return
  }
  const m = (unitType.value?.media || []).find((x) => x.row === target)
  if (!m) return
  if (m.view_type === 'Cutaway') return pickStorey(cutaways.value.indexOf(m))   // a floor of the home
  fromHome.value = true
  if (m.view_type === 'Photo') {
    photoIndex.value = Math.max(0, photos.value.indexOf(m))
    unitTab.value = 'photos'
  } else if (m.view_type === 'Panorama') {
    viewIndex.value = Math.max(0, views.value.indexOf(m))
    unitTab.value = 'views'
  } else if (m.view_type === '360 Tour') {
    sceneRow.value = m.row
    unitTab.value = 'tour'
  } else if (m.view_type === 'Video') {
    unitTab.value = 'film'
  }
}
function backToHome() {
  fromHome.value = false
  unitTab.value = 'home'
}
// Placing the room pins (whoever may edit the apartment type).
const pinning = ref(false)
async function savePins(pins: RoomPin[]) {
  if (!unitType.value || !cutaway.value) return
  const ok = await act('Room pins saved', () =>
    call('primeos.property.studio.save_room_pins', { unit_type: unitType.value!.name, row: cutaway.value!.row, pins: JSON.stringify(pins) }),
  )
  if (ok) {
    pinning.value = false
    reload()
  }
}
const openUnitByName = (name: string) => {
  const u = (data.value?.units || []).find((x) => x.name === name)
  if (u) openUnit(u)
}
// From the plan of a level the home opens on its own plan, so the drawing carries on; where the level
// shows the homes furnished, on the furnished home.
function openOnPlan(name: string) {
  openUnitByName(name)
  if (!cutaway.value && unitTabs.value.some((t) => t.key === 'plan')) unitTab.value = 'plan'
}
// "Walk inside": the room views first, then a 360° tour, then the walkthrough film.
const walkTarget = computed<UnitTab | null>(() => (hasJourney.value ? 'film' : views.value.length ? 'views' : tours.value.length ? 'tour' : null))
function walkInside() {
  if (walkTarget.value) unitTab.value = walkTarget.value
}
function bookViewing() {
  if (!unit.value || !data.value) return
  router.push({ path: '/prime-os/sales-pipeline', query: { new: 'visit', project: data.value.project.name, unit: unit.value.name } })
}

// ---- sizes and prices ---------------------------------------------------------------------
const SQM_PER_SQFT = 0.09290304
const areaUnit = ref<'ft' | 'm'>('ft')
const area = (sqft: number | null | undefined) =>
  !sqft ? '—' : areaUnit.value === 'ft' ? `${number(sqft)} ft²` : `${number(sqft * SQM_PER_SQFT)} m²`
const perArea = computed(() =>
  !perSqft.value ? null : areaUnit.value === 'ft' ? perSqft.value : perSqft.value / SQM_PER_SQFT,
)
const usd = (v: number | null | undefined) => {
  const rate = data.value?.project.usd_rate?.rate
  return v && rate && !converting.value ? `≈ USD ${number(v / rate)}` : null
}

// ---- the currency prices are shown in ----------------------------------------------------
// Prices are recorded in the project's own currency. A buyer can view them in another one, at
// the latest rate recorded in Currency Exchange; a currency with no recorded rate cannot be picked.
const CURRENCY_KEY = 'po-studio-currency'
const shownCurrency = ref<string>(localStorage.getItem(CURRENCY_KEY) || '')
watch(shownCurrency, (v) => localStorage.setItem(CURRENCY_KEY, v))
const baseCurrency = computed(() => data.value?.project.currency || '')
const currencyChoices = computed(() => [
  { currency: baseCurrency.value, rate: 1, date: null as string | null },
  ...(data.value?.project.rates || []),
])
const shownRate = computed(() => {
  const r = data.value?.project.rates?.find((x) => x.currency === shownCurrency.value)
  return r && r.rate ? (r as { currency: string; rate: number; date: string }) : null
})
const converting = computed(() => !!shownRate.value)
function pickCurrency(c: string) {
  shownCurrency.value = c === baseCurrency.value ? '' : c
}
const isShown = (c: string) => (shownRate.value ? shownRate.value.currency === c : c === baseCurrency.value)
const recorded = (v: number | null | undefined) =>
  v === null || v === undefined || !v ? '—' : `${baseCurrency.value} ${number(v)}`.trim()
const unitSpan = computed(() => (unit.value ? spanOf(unit.value) : 1))
const editingProfile = ref(false)
function goScene(target: string) {
  const next = tours.value.find((t) => t.row === target || t.title === target)
  if (next) sceneRow.value = next.row
}

// ---- display helpers ------------------------------------------------------------------
const tone: Record<string, string> = {
  Available: 'bg-green-100 text-green-700',
  Reserved: 'bg-amber-100 text-amber-700',
  Sold: 'bg-indigo-100 text-indigo-700',
  'Handed Over': 'bg-indigo-100 text-indigo-700',
}
const tile: Record<string, string> = {
  Available: 'po-unit-available',
  Reserved: 'po-unit-reserved',
  Sold: 'po-unit-sold',
  'Handed Over': 'po-unit-sold',
}
const statusLabel = (s: string) => (s === 'Handed Over' ? 'Handed over' : s)
const statusOf = (u: Unit) => statusLabel(u.status) + (u.status_is_demo ? ' (demo)' : '')
// shown as sold or reserved for a demo, a home is still to sell
const forSale = (u: Unit) => u.status === 'Available' || !!u.status_is_demo
const notSold = (u: Unit) => !!u.status_is_demo || !['Sold', 'Handed Over'].includes(u.status)
const number = (v: number | null | undefined, digits = 0) =>
  v === null || v === undefined ? '—' : new Intl.NumberFormat('en-US', { maximumFractionDigits: digits }).format(v)
const money = (v: number | null | undefined) => {
  if (v === null || v === undefined || !v) return '—'
  const r = shownRate.value
  return r ? `${r.currency} ${number(v / r.rate)}` : recorded(v)
}
const typeLine = (t: UnitType | null | undefined) =>
  !t ? 'Type not set' : [t.type_name, t.bedrooms ? `${t.bedrooms} bedroom${t.bedrooms > 1 ? 's' : ''}` : null].filter(Boolean).join(' · ')

// ---- presenting to a client -----------------------------------------------------------
async function togglePresent() {
  if (document.fullscreenElement) return document.exitFullscreen()
  if (filled.value) {
    filled.value = presenting.value = false
    return
  }
  try {
    if (!root.value?.requestFullscreen) throw new Error('no full screen')
    await root.value.requestFullscreen()
  } catch {
    // an iPhone gives a page no full screen: the Studio fills the window instead
    filled.value = presenting.value = true
  }
}
const onFullscreen = () => (presenting.value = !!document.fullscreenElement)
onMounted(() => document.addEventListener('fullscreenchange', onFullscreen))
onBeforeUnmount(() => document.removeEventListener('fullscreenchange', onFullscreen))

// ---- media: upload, remove, tour hotspots (for those who may edit the project / unit type) --
const media = reactive({
  open: false,
  parentDoctype: 'Unit Type' as 'Unit Type' | 'Project',
  parent: '',
  title: '',
  viewType: 'Photo' as Media['view_type'],
  floorFrom: null as number | null,
  floorTo: null as number | null,
  chapter: '',
  url: '',
  ai: false,
  busy: false,
})
const mediaRows = computed(() => (media.parentDoctype === 'Project' ? data.value?.media : data.value?.unit_types[media.parent]?.media) || [])
const accept: Record<Media['view_type'], string> = {
  Plan: 'image/*,.pdf',
  Photo: 'image/*',
  Panorama: 'image/*',
  '360 Tour': 'image/*',
  Video: '.mp4,.webm',
  '3D Model': '.glb',
  Cutaway: 'image/*',
  'Fly-in': '.mp4,.webm',
  'Floor Cutaway': 'image/*',
  'Site Map': 'image/*',
}
function manageMedia(parentDoctype: 'Unit Type' | 'Project', parent: string) {
  Object.assign(media, { open: true, parentDoctype, parent, title: '', url: '', floorFrom: null, floorTo: null, chapter: '', ai: false, busy: false })
  media.viewType = parentDoctype === 'Project' ? 'Plan' : 'Photo'
}
const reloads = ref(0)
const reload = () => {
  reloads.value++ // the big screen reads it again too
  return building.submit({ project: data.value!.project.name })
}
async function addMedia() {
  if (media.busy || !media.url || !media.title.trim()) return
  media.busy = true
  const ok = await act('Added', () =>
    call('primeos.property.studio.add_media', {
      parent_doctype: media.parentDoctype,
      parent: media.parent,
      title: media.title.trim(),
      view_type: media.viewType,
      attachment: media.url,
      floor_from: media.floorFrom,
      floor_to: media.floorTo,
      ai_generated: media.ai ? 1 : 0,
      chapter: media.chapter.trim() || undefined,
    }),
  )
  media.busy = false
  if (ok) {
    Object.assign(media, { title: '', url: '', floorFrom: null, floorTo: null, chapter: '', ai: false })
    reload()
  }
}
// The same cutaway at night, for the day and night slider.
async function setNight(row: string, url: string) {
  const ok = await act('Night view added', () =>
    call('primeos.property.studio.set_night_view', { parent_doctype: media.parentDoctype, parent: media.parent, row, attachment: url }),
  )
  if (ok) reload()
}
async function removeMedia(row: string) {
  const ok = await act('Removed', () =>
    call('primeos.property.studio.remove_media', { parent_doctype: media.parentDoctype, parent: media.parent, row }),
  )
  if (ok) reload()
}

const place = reactive({ open: false, floor: '', tower: '', busy: false })
function openPlace() {
  Object.assign(place, { open: true, busy: false, floor: unit.value?.floor_no == null ? '' : String(unit.value.floor_no), tower: unit.value?.tower || '' })
}
async function savePlace() {
  if (place.busy || !unit.value) return
  place.busy = true
  const name = unit.value.name
  const ok = await act('Saved', () => setValues('Property Unit', name, { floor_no: place.floor.trim(), tower: place.tower.trim() }))
  place.busy = false
  if (!ok) return
  place.open = false
  await reload()
  const moved = (data.value?.units || []).find((u) => u.name === name)
  floorKey.value = moved && moved.floor_no != null ? { tower: moved.tower || '', floor: moved.floor_no } : null
}

const editing = ref(false)
const spot = reactive({ open: false, yaw: 0, pitch: 0, label: '', target: '' })
function placeSpot(point: { yaw: number; pitch: number }) {
  Object.assign(spot, { open: true, ...point, label: '', target: tours.value.find((t) => t.row !== scene.value?.row)?.row || '' })
}
async function saveSpots(next: Hotspot[]) {
  if (!scene.value || !unitType.value) return
  const ok = await act('Tour updated', () =>
    call('primeos.property.studio.save_hotspots', { unit_type: unitType.value!.name, row: scene.value!.row, hotspots: next }),
  )
  if (ok) reload()
}
function addSpot() {
  const target = tours.value.find((t) => t.row === spot.target)
  if (!target) return
  spot.open = false
  saveSpots([...(scene.value?.hotspots || []), { yaw: spot.yaw, pitch: spot.pitch, label: spot.label.trim() || target.title, target: target.row }])
}
// ---- the big screen, led from a phone (bigScreen.ts, D58) --------------------------------------------
const askScreen = ref(false)
/** this browser is the big screen: it shows what the phone shows, and nothing on it is pressed */
const follower = computed(() => big.role === 'screen')
const following = computed(() => follower.value && !!shownThere.value && !!data.value)
/** the opening picture is what is looked at, not the building under it */
const atOpening = ref(true)
/** how far down a text or a gallery has been read */
const reading = ref(0)
mirrored('read', reading)
mirrored('sunday', toRef(light, 'day'))
mirrored('sunhour', toRef(light, 'hour'), true)
const theStage = () => root.value?.querySelector<HTMLElement>('.po-stage') || null
function lookedAt(e?: Event) {
  if (big.role !== 'phone' || !root.value) return
  const tall = window.innerHeight
  const hero = root.value.querySelector('.po-cine')?.getBoundingClientRect()
  atOpening.value = !!hero && Math.min(hero.bottom, tall) - Math.max(hero.top, 0) > Math.min(tall, hero.height) * 0.42
  const stage = theStage()
  if (!stage) return
  const inner = e?.target instanceof HTMLElement && stage.contains(e.target) ? e.target : null
  const box = stage.getBoundingClientRect()
  const far = inner ? inner.scrollTop / Math.max(1, inner.scrollHeight - inner.clientHeight) : box.height > tall ? -box.top / (box.height - tall * 0.6) : 0
  reading.value = Math.round(Math.min(1, Math.max(0, far)) * 100) / 100
}
onMounted(() => {
  document.addEventListener('scroll', lookedAt, { capture: true, passive: true })
  carryOn()
})
onBeforeUnmount(() => {
  document.removeEventListener('scroll', lookedAt, { capture: true })
  rest()
})
watch([() => big.role, stage, unitName, buildingView, data], () => nextTick(lookedAt))

const forScreen = computed<OnScreen | null>(() =>
  big.role !== 'phone' || stage.value !== 'building' || !data.value
    ? null
    : {
        project: data.value.project.name, stage: atOpening.value && !unit.value ? 'opening' : 'building',
        view: buildingView.value, tower: floorKey.value && !closing.value ? floorKey.value.tower : null, floor: floorKey.value && !closing.value ? floorKey.value.floor : null,
        home: unitName.value, tab: unitTab.value, photo: photoIndex.value, wide: viewIndex.value, cutaway: cutawayPick.value, plan: planPick.value, drawn: showDrawn.value, tour: sceneRow.value,
        chapter: chapterPick.value, film: film.open ? film.media?.row || null : null, hour: hour.value,
        lit: matches.value && !unit.value ? [...matches.value] : null, liked: picked.value, side_by_side: comparing.value,
        welcome: greet.on ? buyer.value : null, prices: false, currency: shownRate.value?.currency || null, area: areaUnit.value, again: reloads.value % 900,
      },
)
// what cannot be shown (the list of projects) leaves the screen as it is
watch(forScreen, (now) => now && put(now), { deep: true })

// the screen's side: what arrived is put on show in the order the Studio itself would do it
let readAgain = 0
async function follow() {
  const s = shownThere.value
  if (!follower.value || !s?.project) return
  if (stage.value !== 'building' || wanted.value !== s.project) {
    openProject(s.project)
    readAgain = s.again || 0
  }
  if (!data.value) return // comes back here once it is read
  if ((s.again || 0) !== readAgain) {
    readAgain = s.again || 0
    building.submit({ project: s.project })
  }
  showPrices.value = !!s.prices
  shownCurrency.value = s.currency || ''
  areaUnit.value = s.area || 'ft'
  if (s.hour !== undefined) hour.value = s.hour
  if (s.liked?.join() !== picked.value.join()) picked.value = s.liked || []
  comparing.value = !!s.side_by_side
  if (s.welcome) buyer.value = s.welcome
  if (!!s.welcome !== greet.on) greet.on = !!s.welcome
  const level = s.floor === null || s.floor === undefined ? null : { tower: s.tower || '', floor: s.floor }
  const came = unitName.value
  if (s.home) {
    if (s.home !== came) openUnitByName(s.home)
    cutawayPick.value = s.cutaway || 0
    planPick.value = s.plan || 0
    showDrawn.value = !!s.drawn
    photoIndex.value = s.photo || 0
    viewIndex.value = s.wide || 0
    sceneRow.value = s.tour || null
    if (s.tab) unitTab.value = s.tab as UnitTab
    fromHome.value = false
  } else {
    unitName.value = null
    choseDiagram = s.view === 'stack'
    if (level && (!floorKey.value || closing.value || floorKey.value.tower !== level.tower || floorKey.value.floor !== level.floor)) openLevel(level)
    else if (!level && floorKey.value) came ? (floorKey.value = null) : closeLevel()
    await nextTick()
    if (s.view) buildingView.value = s.view
    await nextTick()
    chapterPick.value = s.chapter || 0
  }
  await nextTick()
  drawn()
}
watch([shownThere, data], follow)
// the screen begins and ends with nothing of anyone on it
watch(
  [follower, () => !!shownThere.value],
  ([on, has], [was]) => {
    if (on && !has) {
      showPrices.value = false
      showQr.value = false
      Object.assign(greet, { on: false, asking: false })
      buyer.value = ''
      wish.value = noWish()
      back('projects')
    } else if (!on && was) {
      showPrices.value = true
      back('projects')
    }
  },
  { immediate: true },
)
watch(reading, (far) => {
  if (!follower.value) return
  const long = [theStage(), ...(theStage()?.querySelectorAll<HTMLElement>('*') || [])].find((el) => el && el.scrollHeight > el.clientHeight + 8 && /auto|scroll/.test(getComputedStyle(el).overflowY))
  long?.scrollTo({ top: far * (long.scrollHeight - long.clientHeight), behavior: reduceMotion ? 'auto' : 'smooth' })
})
const screenFilm = computed(() => {
  const m = shownThere.value?.film ? data.value?.media.find((x) => x.row === shownThere.value!.film) : null
  return m ? { src: m.url, title: m.title, ai: !!m.ai_generated } : null
})
/** the one line on the big screen */
const screenWords = computed(() => {
  const none = { title: '', line: '', facts: [] as string[], price: '', demo: false }
  if (!following.value || comparing.value || greet.on || !data.value) return none
  const u = unit.value
  if (u) {
    if (unitTab.value === 'film') return none // the walkthrough says it itself
    const t = unitType.value
    return {
      title: `Apartment ${u.unit_code}`,
      line: [t?.type_name, u.floor_no == null ? '' : levelLabel(u.floor_no, unitSpan.value), u.tower].filter(Boolean).join(' · '),
      facts: [t?.bedrooms ? `${t.bedrooms} bedroom${t.bedrooms > 1 ? 's' : ''}` : '', size.value ? area(size.value) : '', u.view || ''].filter(Boolean),
      price: showPrices.value && u.list_price ? money(u.list_price) : '', demo: !!u.price_is_demo,
    }
  }
  if (shownThere.value?.stage === 'opening' || ['about', 'amenities', 'specification', 'progress', 'films'].includes(buildingView.value) || inGallery.value) return none
  const f = currentFloor.value
  if (f && !closing.value) {
    const homes = onLevel(f)
    return { ...none, title: `${f.tower ? f.tower + ' · ' : ''}${levelLabel(f.floor, f.span)}`, line: data.value.project.project_name, facts: [`${count(homes, 'Available')} of ${homes.length} homes available`] }
  }
  return { ...none, title: data.value.project.project_name, line: [data.value.project.profile?.tagline].filter(Boolean).join(''), facts: matches.value ? [`${matches.value.size} homes match your wishes`] : [`${totals.value.available} homes available`] }
})
function ledFrom() {
  // the screen shows something at once: the project that is open, or the only one there is
  if (stage.value === 'projects' && withHomes.value.length === 1) openProject(withHomes.value[0].name)
}
// ?screen=CODE, from the square on the big screen
watch(
  () => route.query.screen,
  async (code) => {
    if (!code || big.role === 'screen') return
    const { screen: _gone, ...others } = route.query
    router.replace({ query: others })
    if (await join(String(code))) ledFrom()
    else askScreen.value = true
  },
  { immediate: true },
)
watch(withHomes, () => big.role === 'phone' && ledFrom())
const removeSpot = (index: number) => saveSpots((scene.value?.hotspots || []).filter((_, i) => i !== index))
</script>

<template>
  <AppShell>
    <ScreenStage
      v-if="follower"
      :live="following"
      :loading="building.loading && !data"
      :title="screenWords.title"
      :line="screenWords.line"
      :facts="screenWords.facts"
      :price="screenWords.price"
      :demo-price="screenWords.demo"
      :loved="comparing || greet.on ? [] : pickedUnits.map((u) => ({ name: u.name, code: u.unit_code }))"
      :is-loved="!!unit && picked.includes(unit.name)"
      :film="screenFilm"
      :sample="allSample ? 'Sample data' : demoSales ? 'Demo availability' : ''"
    />
    <div ref="root" class="po-studio" :inert="follower" :class="{ 'po-studio-present': presenting, 'po-studio-filled': filled, 'has-meeting': meetingShown, 'po-studio-follow': follower, 'at-opening': follower && shownThere?.stage === 'opening' }">
      <ScreenPhone v-model:asking="askScreen" @joined="ledFrom" />
      <!-- header: where you are, and the presenting controls -->
      <div class="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div class="min-w-0">
          <nav class="flex flex-wrap items-center gap-1.5 text-sm" aria-label="Studio path">
            <button type="button" class="po-crumb" :aria-current="stage === 'projects' ? 'page' : undefined" @click="back('projects')">
              Studio
            </button>
            <template v-if="stage === 'building' && data">
              <span class="lucide-chevron-right size-3.5 text-gray-400" aria-hidden="true" />
              <button type="button" class="po-crumb" @click="back('building')">{{ data.project.project_name }}</button>
              <template v-if="currentFloor">
                <span class="lucide-chevron-right size-3.5 text-gray-400" aria-hidden="true" />
                <button type="button" class="po-crumb" @click="back('floor')">
                  {{ currentFloor.tower ? currentFloor.tower + ' · ' : '' }}{{ levelLabel(currentFloor.floor, currentFloor.span) }}
                </button>
              </template>
              <template v-if="unit">
                <span class="lucide-chevron-right size-3.5 text-gray-400" aria-hidden="true" />
                <span class="po-crumb" aria-current="page">{{ unit.unit_code }}</span>
              </template>
            </template>
          </nav>
          <h2 class="po-page-title mt-1">
            {{ unit ? `Apartment ${unit.unit_code}` : stage === 'building' && data ? data.project.project_name : 'Studio' }}
          </h2>
          <p v-if="stage === 'projects'" class="po-page-sub !mb-0">
            Walk a client through a project: the building, a floor, an apartment and its rooms, with live availability.
          </p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <button v-if="unit && onSale.length" type="button" class="po-btn" @click="findAnother">
            <span class="lucide-search size-4" aria-hidden="true" /> Find my home
          </button>
          <button type="button" class="po-btn" :aria-pressed="showPrices" @click="showPrices = !showPrices">
            <span :class="showPrices ? 'lucide-eye' : 'lucide-eye-off'" class="size-4" aria-hidden="true" />
            {{ showPrices ? 'Prices shown' : 'Prices hidden' }}
          </button>
          <button v-if="!big.role" type="button" class="po-btn" @click="askScreen = true">
            <span class="lucide-monitor-smartphone size-4" aria-hidden="true" /> Big screen
          </button>
          <button type="button" class="po-btn-primary" @click="togglePresent">
            <span :class="presenting ? 'lucide-minimize' : 'lucide-presentation'" class="size-4" aria-hidden="true" />
            {{ presenting ? 'Exit presentation' : 'Present' }}
          </button>
        </div>
      </div>

      <!-- 1. projects -->
      <template v-if="stage === 'projects'">
        <div v-if="projects.loading && !projects.data" class="text-sm text-gray-500">Loading…</div>
        <div v-else-if="projects.error" class="po-alert">
          Could not load projects: {{ projects.error.messages?.[0] || projects.error.message }}
        </div>
        <div v-else-if="!projects.data?.length" class="po-empty">
          <p>No projects yet.</p>
          <button v-if="can('Project', 'create')" type="button" class="po-btn-primary mt-3" @click="newProject = true"><span class="lucide-plus size-4" aria-hidden="true" /> Add new project</button>
        </div>
        <template v-else>
        <FindHome
          v-if="withHomes.length"
          ref="finder"
          v-model="wish"
          :prices="salePrices"
          :bedrooms="bedroomChoices"
          :views="viewChoices"
          :found="fitting.length"
          :on-sale="onSale.length"
          :show-prices="showPrices"
          :money="(v) => money(v)"
          :busy="building.loading"
          :projects="withHomes"
          :project="wanted"
          @update:project="read"
          @show="showFound"
        />
        <div class="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
          <button v-for="p in projects.data" :key="p.name" type="button" class="po-project-card group" @click="openProject(p.name)">
            <div class="po-project-cover">
              <img v-if="p.cover" :src="p.cover" :alt="`${p.project_name}`" class="size-full object-cover transition-transform duration-700 group-hover:scale-105" />
              <span v-else class="lucide-building-2 size-16 text-white/70" aria-hidden="true" />
              <span class="po-project-badge">{{ p.available }} available</span>
              <span v-if="p.cover_ai" class="po-ai-tag">Concept</span>
              <span v-if="p.sample" class="po-sample-tag absolute bottom-3 left-3">Sample data</span>
              <span v-else-if="p.demo_sales" class="po-sample-tag absolute bottom-3 left-3">Demo availability</span>
            </div>
            <div class="p-5 text-left">
              <div class="text-lg font-bold text-gray-900">{{ p.project_name }}</div>
              <div class="mt-0.5 text-sm text-gray-500">{{ p.company }}</div>
              <div class="mt-4 grid grid-cols-4 gap-2 text-center">
                <div><div class="text-lg font-bold text-gray-900">{{ p.total }}</div><div class="po-stat-label">Units</div></div>
                <div><div class="text-lg font-bold text-green-700">{{ p.available }}</div><div class="po-stat-label">Available</div></div>
                <div><div class="text-lg font-bold text-amber-700">{{ p.reserved }}</div><div class="po-stat-label">Reserved</div></div>
                <div><div class="text-lg font-bold text-indigo-700">{{ p.sold }}</div><div class="po-stat-label">Sold</div></div>
              </div>
              <div class="mt-4 flex items-center justify-between text-sm">
                <span class="text-gray-500">{{ p.floors ? `${p.floors} floor${p.floors > 1 ? 's' : ''}` : 'Floors not set' }}</span>
                <span v-if="p.built !== null && p.built !== undefined" class="po-mini-progress mx-3 flex-1 text-gray-700" :aria-label="`${Math.floor(p.built)}% built${p.built_is_sample ? ', sample figure' : ''}`">
                  <span aria-hidden="true"><span :style="{ width: `${p.built}%` }" /></span>{{ Math.floor(p.built) }}% built{{ p.built_is_sample ? ' (sample)' : '' }}
                </span>
                <span class="font-semibold text-indigo-700">Open <span class="lucide-arrow-right inline-block size-4 align-[-3px]" aria-hidden="true" /></span>
              </div>
            </div>
          </button>
          <button v-if="can('Project', 'create') && !presenting" type="button" class="po-project-card po-add-project" @click="newProject = true">
            <span aria-hidden="true"><span class="lucide-plus size-7" /></span>
            <strong class="text-lg text-gray-900">Add new project</strong>
            <span class="text-sm text-gray-600">Its homes, plans, pictures and prices, step by step.</span>
          </button>
        </div>
        </template>
      </template>

      <!-- 2. building, floor and apartment -->
      <template v-else>
        <div v-if="building.loading && !data" class="text-sm text-gray-500">Loading the building…</div>
        <div v-else-if="building.error" class="po-alert">
          Could not open this project: {{ building.error.messages?.[0] || building.error.message }}
        </div>
        <template v-else-if="data">
          <!-- 2a. the apartment -->
          <div v-if="unit" class="po-beside grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
            <div class="min-w-0">
              <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div class="po-tabs" role="tablist" aria-label="Apartment views">
                  <button
                    v-for="t in unitTabs"
                    :key="t.key"
                    type="button"
                    role="tab"
                    :aria-selected="unitTab === t.key"
                    class="po-tab"
                    :class="unitTab === t.key ? 'po-tab-active' : ''"
                    @click="unitTab = t.key"
                  >
                    <span :class="t.icon" class="mr-1.5 inline-block size-4 align-[-3px]" aria-hidden="true" />{{ t.label }}
                  </button>
                </div>
                <div class="flex items-center gap-2">
                  <button v-if="!presenting && unitTab === 'home' && cutaway && data.can_manage.unit_type && pinTargets.length && !(manyFloors && cutawayPick === manyFloors.whole)" type="button" class="po-btn" :aria-pressed="pinning" @click="pinning = !pinning">
                    {{ pinning ? 'Stop editing pins' : 'Edit room pins' }}
                  </button>
                  <button v-if="!presenting && unitTab === 'tour' && scene && data.can_manage.unit_type && tours.length > 1" type="button" class="po-btn" :aria-pressed="editing" @click="editing = !editing">
                    {{ editing ? 'Done' : 'Edit hotspots' }}
                  </button>
                  <button v-if="!presenting && data.can_manage.unit_type && unitType" type="button" class="po-btn" @click="manageMedia('Unit Type', unitType.name)">
                    <span class="lucide-upload size-4" aria-hidden="true" /> Manage media
                  </button>
                </div>
              </div>

              <StoreyBar v-if="manyFloors && (unitTab === 'home' || unitTab === 'plan')" class="mb-3" :home="manyFloors" :pick="unitTab === 'plan' ? (manyFloors.storeys[planPick]?.index ?? -1) : cutawayPick" @pick="pickStorey" />
              <div ref="homeStage" class="po-stage po-stage-dark" :class="{ 'is-view': unitTab === 'outlook' }">
                <button v-if="fromHome && unitTab !== 'home' && unitTab !== 'sun' && cutaway" type="button" class="po-stage-back" @click="backToHome">
                  <span class="lucide-arrow-left size-4" aria-hidden="true" /> The whole home
                </button>
                <Transition name="po-fade" mode="out-in" type="transition">
                  <div :key="unitTab + (onStage?.row || '')" class="size-full">
                    <template v-if="unitTab === 'home'">
                      <CutawayViewer
                        v-if="cutaway"
                        :src="cutaway.url"
                        :title="cutaway.title"
                        :pins="pinning ? cutaway.hotspots || [] : roomPins"
                        :fly-in="cutaway === cutaways[manyFloors?.whole === 0 ? 1 : 0] ? flyIn?.url || null : null"
                        :square="!!manyFloors && cutawayPick === manyFloors.whole"
                        :night-src="cutaway.night_url || null"
                        :targets="pinTargets"
                        :editing="pinning"
                        own-sheet
                        :view="unit.view"
                        @open="openFromPin"
                        @save="savePins"
                        @cancel="pinning = false"
                      />
                    </template>
                    <template v-else-if="unitTab === 'tour'">
                      <template v-if="scene">
                        <PanoViewer :src="scene.url" :hotspots="scene.hotspots || []" :editing="editing" @go="goScene" @place="placeSpot" @remove="removeSpot" />
                        <div class="po-stage-caption">{{ scene.title }}<span v-if="editing"> · click in the room to add a hotspot</span></div>
                      </template>
                      <div v-else class="po-stage-empty">
                        <span class="lucide-rotate-3d size-10" aria-hidden="true" />
                        <div class="mt-3 font-semibold">No 360° tour for this apartment type yet</div>
                        <p class="mt-1 max-w-sm text-sm opacity-80">Upload a 360° image of each room (living room, bedroom, balcony) under Manage media and link them with hotspots.</p>
                      </div>
                    </template>
                    <template v-else-if="unitTab === 'outlook'">
                      <HomeView v-if="hasView" :sights="sights" :outlook="outlook" :label="unit.view" @drawn="drawnPick = $event" />
                    </template>
                    <template v-else-if="unitTab === 'views'">
                      <PanoramaViewer v-if="views[viewIndex]" :src="views[viewIndex].url" :title="views[viewIndex].title" />
                      <div v-if="views[viewIndex]" class="po-stage-caption">{{ views[viewIndex].title }} · a view from this type of home</div>
                    </template>
                    <template v-else-if="unitTab === 'film'">
                      <HomeJourney
                        v-if="journey"
                        :project="data.project.project_name"
                        :code="unit.unit_code"
                        :line="[typeLine(unitType), size ? area(size) : ''].filter(Boolean).join(' · ')"
                        :where="journey.where"
                        :view="unit.view"
                        :status="statusOf(unit)"
                        :price="showPrices && unit.list_price ? money(unit.list_price) : null"
                        :demo-price="!!unit.price_is_demo"
                        :can-book="forSale(unit)"
                        :building="journey.building"
                        :floor="journey.floor"
                        :cutaway="journey.cutaway"
                        :fly-in="flyIn ? { src: flyIn.url, ai: !!flyIn.ai_generated } : null"
                        :media="journey.media"
                        :arrival="arrival"
                        :around="around"
                        :sights="sights"
                        :outlook="outlook ? { day: outlook.day, night: outlook.night, concept: outlook.concept, marks: outlook.marks, x: opensAcross(outlook), note: 'From its own side, near its floor · illustration' } : null"
                        :sample="!!unit.is_sample_data"
                        @explore="unitTab = cutaway ? 'home' : 'photos'"
                        @book="bookViewing"
                      />
                    </template>
                    <template v-else-if="unitTab === 'photos'">
                      <img v-if="photos[photoIndex]" :src="photos[photoIndex].url" :alt="photos[photoIndex].title" class="po-kenburns size-full object-cover" />
                      <div v-else class="po-stage-empty"><span class="lucide-images size-10" aria-hidden="true" /><div class="mt-3 font-semibold">No photos for this apartment type yet</div></div>
                      <div v-if="photos[photoIndex]" class="po-stage-caption">{{ photos[photoIndex].title }}</div>
                      <template v-if="photos.length > 1">
                        <button type="button" class="po-stage-arrow left-3" aria-label="Previous room" @click="photoIndex = (photoIndex + photos.length - 1) % photos.length">
                          <span class="lucide-chevron-left size-5" aria-hidden="true" />
                        </button>
                        <button type="button" class="po-stage-arrow right-3" aria-label="Next room" @click="photoIndex = (photoIndex + 1) % photos.length">
                          <span class="lucide-chevron-right size-5" aria-hidden="true" />
                        </button>
                      </template>
                    </template>
                    <template v-else-if="unitTab === 'plan'">
                      <HomePlan
                        v-if="plannedUnit && canDraw && (showDrawn || !plan)"
                        :unit="plannedUnit"
                        :neighbours="neighbours"
                        :pictures="pinTargets"
                        :around="around"
                        @open="openFromPin"
                      />
                      <template v-else-if="plan">
                        <a v-if="/\.pdf$/i.test(plan.url)" :href="plan.url" target="_blank" rel="noopener" class="po-stage-empty underline">Open the floor plan (PDF)</a>
                        <img v-else :src="plan.url" :alt="plan.title" class="po-stage-plan size-full bg-white object-contain p-3" />
                      </template>
                    </template>
                    <template v-else-if="unitTab === 'sun'">
                      <SunCompass v-if="light.ready && realShape" :light="light" :shape="realShape" :up="plate!.up" :picture="planOf(unit)" />
                      <SunStage v-else-if="light.ready" :light="light" />
                      <div v-else class="po-stage-empty">
                        <span class="lucide-sun size-10" aria-hidden="true" />
                        <div class="mt-3 font-semibold">Which way does {{ unit.view }} look?</div>
                        <p class="mt-1 max-w-sm text-sm opacity-80">Set the compass direction once for the whole project, and every home shows when the sun comes in.</p>
                        <button v-if="canSetSun" type="button" class="po-btn-gold mt-4" @click="sunSetup = true">Set the directions</button>
                      </div>
                    </template>
                    <template v-else>
                      <ModelViewer v-if="model" :src="model.url" />
                    </template>
                  </div>
                </Transition>
                <span v-if="onStage?.ai_generated && unitTab !== 'film'" class="po-ai-tag">
                  <span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept
                </span>
              </div>

              <SunTimes v-if="unitTab === 'sun' && light.ready" :light="light" class="mt-3">
                <button v-if="canSetSun" type="button" class="po-link min-h-11" @click="sunSetup = true">Change the directions</button>
              </SunTimes>
              <div v-if="unitTab === 'home' && cutaways.length > 1 && !manyFloors" class="mt-3 flex flex-wrap gap-2">
                <button v-for="(c, i) in cutaways" :key="c.row" type="button" class="po-chip" :aria-pressed="cutawayPick === i" @click="cutawayPick = i">{{ c.title }}</button>
              </div>
              <p v-if="manyFloors && (unitTab === 'home' || unitTab === 'plan')" class="po-storey-line">{{ manyFloors.line }}<template v-if="unitTab === 'home' && cutawayPick === manyFloors.whole"> Tap a floor to open it.</template></p>
              <p v-if="unitTab === 'outlook' && !drawnView" class="mt-3 text-sm text-gray-600">{{ SIGHTS_NOTE }}</p>
              <p v-else-if="unitTab === 'outlook' && outlook" class="mt-3 text-sm text-gray-600">{{ outlookLine(outlook, plate?.look?.note) }}</p>
              <p v-else-if="unitTab === 'home' && cutaway && plate?.look?.note && !cutaway.ai_generated" class="mt-3 text-sm text-gray-600">{{ plate.look.note }}</p>
              <div v-if="unitTab === 'plan' && plans.length > 1 && !(manyFloors && plans.length === manyFloors.storeys.length)" class="mt-3 flex flex-wrap gap-2">
                <button v-for="(p, i) in plans" :key="p.row" type="button" class="po-chip" :aria-pressed="planPick === i && !(canDraw && showDrawn)" @click="planPick = i; showDrawn = false">{{ p.title }}</button>
              </div>
              <div v-if="unitTab === 'plan' && realShape && levelHomes.length" class="po-where mt-3">
                <LevelPlan :homes="levelHomes.map((h) => ({ key: h.key, shape: h.shape }))" :structure="levelParts" :ghosts="levelGhosts" :up="plate!.up" :mark="unit.position" />
                <p><strong>Where it is on its floor</strong><br />Taken from the building's floor plans. Some homes are the mirror of the plan shown.</p>
              </div>
              <div v-if="unitTab === 'plan' && plans[0] && canDraw" class="mt-3 flex flex-wrap gap-2">
                <button type="button" class="po-chip" :aria-pressed="!showDrawn" @click="showDrawn = false">The plan</button>
                <button type="button" class="po-chip" :aria-pressed="showDrawn" @click="showDrawn = true">Room by room (sample layout)</button>
              </div>
              <div v-if="unitTab === 'tour' && tours.length > 1" class="mt-3 flex flex-wrap gap-2">
                <button v-for="t in tours" :key="t.row" type="button" class="po-chip" :aria-pressed="scene?.row === t.row" @click="sceneRow = t.row">{{ t.title }}</button>
              </div>
              <div v-if="unitTab === 'views' && views.length > 1" class="mt-3 flex flex-wrap gap-2">
                <button v-for="(v, i) in views" :key="v.row" type="button" class="po-chip" :aria-pressed="viewIndex === i" @click="viewIndex = i">{{ v.title }}</button>
              </div>
              <p v-if="unitTab === 'photos' && photos.length && data.project.profile?.picture_note" class="mt-3 text-sm text-gray-600">{{ data.project.profile.picture_note }}</p>
              <div v-if="unitTab === 'photos' && photos.length > 1" class="mt-3 flex gap-2 overflow-x-auto pb-1">
                <button v-for="(p, i) in photos" :key="p.row" type="button" class="po-thumb" :aria-pressed="photoIndex === i" :aria-label="p.title" @click="photoIndex = i">
                  <img :src="p.url" alt="" class="size-full object-cover" />
                </button>
              </div>
              <button v-if="balcony && unitTab !== 'outlook'" type="button" class="po-balcony" @click="toBalcony">
                <img :src="balcony.src" alt="" :style="{ objectPosition: `${balcony.at}% 38%` }" />
                <span class="po-balcony-text">
                  <span class="po-balcony-title">The view from {{ unit.unit_code }}</span>
                  <span>{{ balcony.line }}</span>
                </span>
                <span class="po-btn-gold po-balcony-go"><span class="lucide-sunset size-4" aria-hidden="true" /> Step onto the balcony</span>
                <span class="po-balcony-tag">{{ balcony.ai ? 'Concept' : 'Illustration' }}</span>
              </button>
            </div>

            <aside class="po-card po-unit-card self-start p-6">
              <div class="flex flex-wrap items-center gap-2">
                <span class="po-pill" :class="tone[unit.status] || 'bg-gray-100 text-gray-700'">{{ statusLabel(unit.status) }}</span>
                <span v-if="unit.status_is_demo" class="po-demo">Demo</span>
                <span v-if="unit.is_sample_data" class="po-sample-tag">Sample data</span>
              </div>
              <div class="mt-3 text-3xl font-extrabold tracking-tight text-gray-900">{{ unit.unit_code }}</div>
              <div class="text-sm text-gray-600">{{ typeLine(unitType) }}</div>
              <div v-if="unitType?.residence_class && unitType.residence_class !== 'Standard'" class="po-class-badge mt-3">
                <span class="lucide-crown size-4" aria-hidden="true" />{{ unitType.residence_class }}
              </div>

              <div class="mt-5 flex items-center justify-between">
                <span class="text-xs font-semibold uppercase tracking-wider text-gray-500">Area in</span>
                <div class="po-seg" role="group" aria-label="Area unit">
                  <button type="button" :aria-pressed="areaUnit === 'ft'" @click="areaUnit = 'ft'">ft²</button>
                  <button type="button" :aria-pressed="areaUnit === 'm'" @click="areaUnit = 'm'">m²</button>
                </div>
              </div>
              <dl class="mt-3 grid grid-cols-2 gap-3">
                <div class="po-spec"><dt>Size</dt><dd>{{ area(size) }}</dd></div>
                <div class="po-spec"><dt>Bedrooms</dt><dd>{{ unitType?.bedrooms || '—' }}<small v-if="manyFloors && unitType?.bedrooms" class="block text-xs font-medium text-gray-500">on {{ manyFloors.storeys.length }} floors</small></dd></div>
                <div v-if="unitType?.bathrooms" class="po-spec"><dt>Bathrooms</dt><dd>{{ unitType.bathrooms }}</dd></div>
                <div class="po-spec"><dt>{{ unitSpan > 1 ? 'Levels' : 'Level' }}</dt><dd>{{ unit.floor_no == null ? '—' : unitSpan > 1 ? `${unit.floor_no}–${unit.floor_no + unitSpan - 1}` : unit.floor_no || 'Ground' }}</dd></div>
                <div class="po-spec"><dt>{{ partWord }}</dt><dd>{{ unit.tower || '—' }}</dd></div>
                <div v-if="unit.view" class="po-spec col-span-2"><dt>Looks out on</dt><dd>{{ unit.view }}</dd></div>
              </dl>
              <div v-if="unitType?.features?.length" class="mt-4">
                <div class="text-xs font-semibold uppercase tracking-wider text-gray-500">It has</div>
                <ul class="po-has"><li v-for="f in unitType.features" :key="f">{{ f }}</li></ul>
              </div>

              <div v-if="showPrices" class="po-price mt-5">
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <div class="text-xs font-semibold uppercase tracking-wider text-indigo-700">List price <span v-if="unit.price_is_demo" class="po-demo">Demo price</span></div>
                  <div class="po-seg po-seg-sm" role="group" aria-label="Show prices in">
                    <button
                      v-for="c in currencyChoices"
                      :key="c.currency"
                      type="button"
                      :aria-pressed="isShown(c.currency)"
                      :disabled="!c.rate"
                      :title="c.rate ? `Show prices in ${c.currency}` : `No ${c.currency} rate recorded yet`"
                      @click="pickCurrency(c.currency)"
                    >{{ c.currency }}</button>
                  </div>
                </div>
                <div class="mt-1 text-2xl font-extrabold tabular-nums text-gray-900">{{ unit.list_price ? money(unit.list_price) : 'Not set yet' }}</div>
                <div v-if="usd(unit.list_price)" class="text-sm font-semibold tabular-nums text-gray-700">{{ usd(unit.list_price) }}</div>
                <div v-else-if="converting && unit.list_price" class="text-sm font-semibold tabular-nums text-gray-700">{{ recorded(unit.list_price) }} recorded price</div>
                <div v-if="unit.list_price" class="mt-1 text-sm text-gray-600">
                  {{ perArea ? `${money(Math.round(perArea))} per ${areaUnit === 'ft' ? 'ft²' : 'm²'}` : 'Price per area needs a price and a size' }}
                </div>
                <p v-if="unit.price_is_demo" class="mt-2 text-xs text-gray-600">For showing the software, until the real price is set. A sale cannot be signed on it.</p>
                <div v-if="shownRate" class="mt-2 text-[11px] text-gray-500">
                  Shown in {{ shownRate.currency }} at the recorded rate of 1 {{ shownRate.currency }} = {{ baseCurrency }} {{ number(shownRate.rate, 2) }} on {{ shownRate.date }}. The price is set in {{ baseCurrency }}.
                </div>
                <div v-else-if="usd(unit.list_price) && data.project.usd_rate" class="mt-2 text-[11px] text-gray-500">
                  US dollars at the recorded rate of {{ number(data.project.usd_rate.rate, 2) }} on {{ data.project.usd_rate.date }}.
                </div>
              </div>

              <div v-if="unitType?.customisable" class="po-custom mt-4">
                <span class="lucide-paintbrush size-5 shrink-0" aria-hidden="true" />
                <div>
                  <div class="font-semibold">Interior customisation available</div>
                  <div class="text-sm opacity-90">Offered on this home to buyers purchasing two or more homes in {{ data.project.project_name }}.</div>
                </div>
              </div>

              <div class="mt-5 grid grid-cols-1 gap-2">
                <button type="button" class="po-btn-primary min-h-11 justify-center" :disabled="!walkTarget" @click="walkInside">
                  <span :class="hasJourney ? 'lucide-clapperboard' : 'lucide-footprints'" class="size-4" aria-hidden="true" /> {{ hasJourney ? 'Play the walkthrough' : 'Walk inside' }}
                </button>
                <button v-if="canSell" type="button" class="po-btn-gold justify-center !rounded-[10px]" :disabled="!forSale(unit)" @click="selling = true">
                  <span class="lucide-lock size-4" aria-hidden="true" /> {{ forSale(unit) ? 'Hold or quote this home' : `This home is ${statusLabel(unit.status).toLowerCase()}` }}
                </button>
                <button v-if="can('Buyer Link') && forSale(unit) && unit.list_price" type="button" class="po-btn min-h-11 justify-center" @click="offering = true">
                  <span class="lucide-file-heart size-4" aria-hidden="true" /> Offer this home to a buyer
                </button>
                <button v-if="can('Buyer Link') && notSold(unit)" type="button" class="po-btn min-h-11 justify-center" @click="sharing = 'home'">
                  <span class="lucide-send size-4" aria-hidden="true" /> Share by WhatsApp or email
                </button>
                <button v-if="can('Buyer Link') && notSold(unit)" type="button" class="po-btn min-h-11 justify-center" @click="showQr = true">
                  <span class="lucide-qr-code size-4" aria-hidden="true" /> Show the QR code
                </button>
                <button type="button" class="po-btn min-h-11 justify-center" :aria-pressed="picked.includes(unit.name)" :disabled="!picked.includes(unit.name) && picked.length >= MOST" @click="pick(unit)">
                  <HeartMark :on="picked.includes(unit.name)" /> {{ picked.includes(unit.name) ? 'One of their favourites' : picked.length >= MOST ? `Favourites hold ${MOST} homes` : 'They love this one' }}
                </button>
                <button type="button" :class="canSell ? 'po-btn min-h-11' : 'po-btn-gold !rounded-[10px]'" class="justify-center" :disabled="!forSale(unit)" @click="bookViewing">
                  <span class="lucide-calendar-check size-4" aria-hidden="true" /> Book a viewing
                </button>
              </div>
              <button v-if="!presenting && data.can_manage.unit" type="button" class="po-btn mt-2 w-full justify-center" @click="openPlace">
                <span class="lucide-layers size-4" aria-hidden="true" /> {{ unit.floor_no == null ? 'Set the floor' : 'Change floor' }}
              </button>
              <button type="button" class="po-btn mt-2 w-full justify-center" @click="back('floor')">
                <span class="lucide-arrow-left size-4" aria-hidden="true" /> Back to {{ unit.floor_no == null ? 'the building' : levelLabel(unit.floor_no, unitSpan) }}
              </button>
            </aside>
          </div>

          <!-- 2b. the building and its floors -->
          <template v-else>
            <!-- the opening -->
            <section class="po-cine" :class="{ 'po-cine-bare': !heroFilm && !heroCover }">
              <video
                v-if="heroFilm"
                :key="heroFilm.row"
                class="po-hero-media"
                :src="heroFilm.url"
                :poster="heroCover?.url"
                muted
                loop
                playsinline
                :autoplay="!reduceMotion"
                aria-hidden="true"
              />
              <img v-else-if="heroCover" class="po-hero-media po-kenburns" :src="heroCover.url" alt="" />
              <div class="po-hero-shade" aria-hidden="true" />
              <div class="po-hero-body">
                <div class="flex flex-wrap gap-2">
                  <span v-if="allSample" class="po-sample-tag">Sample data</span>
                  <span v-else-if="demoSales" class="po-sample-tag">Demo availability</span>
                  <span v-if="heroAi" class="po-ai-tag !static"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>
                </div>
                <h1 class="po-hero-title">{{ data.project.project_name }}</h1>
                <p v-if="data.project.profile?.tagline" class="po-hero-tag">{{ data.project.profile.tagline }}</p>
                <p class="po-hero-sub">
                  {{ data.project.profile?.developer || data.project.company }}<template v-if="wings.length > 1"> · {{ wings.length }} {{ partWord.toLowerCase() }}s</template><template v-if="height"> · {{ height }}</template>
                </p>
                <dl class="po-hero-stats">
                  <div><dt>Homes</dt><dd>{{ totals.total }}</dd></div>
                  <div><dt>Available</dt><dd class="text-emerald-300">{{ totals.available }}</dd></div>
                  <div><dt>Reserved</dt><dd class="text-amber-300">{{ totals.reserved }}</dd></div>
                  <div><dt>Sold</dt><dd class="text-indigo-200">{{ totals.sold }}</dd></div>
                  <div v-if="showPrices && fromPrice"><dt>From</dt><dd>{{ money(fromPrice) }}</dd></div>
                  <div v-if="built !== null">
                    <dt>Built{{ data.timeline?.is_sample_data ? ' (sample)' : '' }}</dt>
                    <dd class="text-emerald-300">{{ built }}%</dd>
                  </div>
                </dl>
                <div v-if="showPrices && currencyChoices.length > 1" class="po-hero-currency" role="group" aria-label="Show prices in">
                  <span class="lucide-coins size-4" aria-hidden="true" />
                  <button
                    v-for="c in currencyChoices"
                    :key="c.currency"
                    type="button"
                    :aria-pressed="isShown(c.currency)"
                    :disabled="!c.rate"
                    :title="c.rate ? `Show prices in ${c.currency}` : `No ${c.currency} rate recorded yet`"
                    @click="pickCurrency(c.currency)"
                  >{{ c.currency }}</button>
                </div>
                <div class="mt-6 flex flex-wrap gap-3">
                  <button v-if="data.units.length" type="button" class="po-btn-gold" @click="explore">
                    <span class="lucide-building-2 size-4" aria-hidden="true" /> Explore the {{ wings.length > 1 ? 'building' : 'tower' }}
                  </button>
                  <button v-if="onSale.length" type="button" class="po-btn-glass" @click="finder?.focus(!reduceMotion)">
                    <span class="lucide-search size-4" aria-hidden="true" /> Find my home
                  </button>
                  <button v-if="welcomePictures.length" type="button" class="po-btn-glass" @click="askName">
                    <span class="lucide-sparkles size-4" aria-hidden="true" /> Welcome a buyer
                  </button>
                  <button v-if="!presenting && can('Client Meeting') && can('Lead')" type="button" class="po-btn-glass" @click="Object.assign(meeting, { on: true, open: true })">
                    <span class="lucide-notebook-pen size-4" aria-hidden="true" /> Meeting guide
                  </button>
                  <button v-if="!presenting && can('Buyer Link', 'read')" type="button" class="po-btn-glass" @click="sharing = 'project'">
                    <span class="lucide-send size-4" aria-hidden="true" /> Links sent to buyers
                  </button>
                  <router-link v-if="!presenting && can('Buyer Link')" :to="`/prime-os/studio/qr/${encodeURIComponent(data.project.name)}`" class="po-btn-glass">
                    <span class="lucide-qr-code size-4" aria-hidden="true" /> QR code for every home
                  </router-link>
                  <button v-if="built !== null" type="button" class="po-btn-glass" @click="buildingView = 'progress'; explore()">
                    <span class="lucide-milestone size-4" aria-hidden="true" /> Construction progress
                  </button>
                  <button v-for="f in projectFilms" :key="f.row" type="button" class="po-btn-glass" @click="playFilm(f)">
                    <span class="lucide-play size-4" aria-hidden="true" /> {{ projectFilms.length > 1 || f.title !== data.project.project_name ? f.title : 'Watch the film' }}
                  </button>
                </div>
              </div>
            </section>

            <ProjectSetup
              v-if="!presenting && (settingUp || !data.units.length) && (data.can_manage.project || data.can_manage.unit)"
              class="mb-5"
              :data="data"
              @profile="editingProfile = true"
              @media="manageMedia"
              @changed="settingUp = true; reload()"
              @close="settingUp = false"
            />
            <div v-else-if="!data.units.length" class="po-empty mb-5">The homes of this project are not entered yet.</div>
            <FindHome
              v-if="onSale.length"
              ref="finder"
              v-model="wish"
              :prices="salePrices"
              :bedrooms="bedroomChoices"
              :views="viewChoices"
              :found="fitting.length"
              :on-sale="onSale.length"
              :show-prices="showPrices"
              :money="(v) => money(v)"
              @show="showFound"
            />
            <div v-if="data.units.length || data.media.length || data.project.profile || data.timeline?.milestones.length" ref="stageEl" class="po-beside grid scroll-mt-4 grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_400px]">
              <div class="min-w-0">
                <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div class="po-tabs" role="tablist" aria-label="Building views">
                    <button v-if="facadePhoto" type="button" role="tab" class="po-tab" :class="buildingView === 'picture' ? 'po-tab-active' : ''" :aria-selected="buildingView === 'picture'" @click="buildingView = 'picture'; choseDiagram = false">Building</button>
                    <button type="button" role="tab" class="po-tab" :class="buildingView === 'stack' ? 'po-tab-active' : ''" :aria-selected="buildingView === 'stack'" @click="buildingView = 'stack'; choseDiagram = true">
                      {{ facadePhoto ? 'Availability' : 'Tower' }}
                    </button>
                    <button v-if="floorCutaway && currentFloor" type="button" role="tab" class="po-tab" :class="buildingView === 'floor' ? 'po-tab-active' : ''" :aria-selected="buildingView === 'floor'" @click="buildingView = 'floor'">
                      {{ levelLabel(currentFloor.floor, currentFloor.span) }}
                    </button>
                    <template v-if="data.project.profile">
                      <button type="button" role="tab" class="po-tab" :class="buildingView === 'about' ? 'po-tab-active' : ''" :aria-selected="buildingView === 'about'" @click="buildingView = 'about'">The project</button>
                      <button v-if="siteMap || data.project.profile.lines.some((l) => l.part === 'Amenities')" type="button" role="tab" class="po-tab" :class="buildingView === 'amenities' ? 'po-tab-active' : ''" :aria-selected="buildingView === 'amenities'" @click="buildingView = 'amenities'">Amenities</button>
                      <button v-if="data.project.profile.lines.some((l) => l.part === 'Specification')" type="button" role="tab" class="po-tab" :class="buildingView === 'specification' ? 'po-tab-active' : ''" :aria-selected="buildingView === 'specification'" @click="buildingView = 'specification'">Specification</button>
                    </template>
                    <button v-if="data.timeline?.milestones.length" type="button" role="tab" class="po-tab" :class="buildingView === 'progress' ? 'po-tab-active' : ''" :aria-selected="buildingView === 'progress'" @click="buildingView = 'progress'">Progress</button>
                    <button v-if="projectPhotos.length" type="button" role="tab" class="po-tab" :class="inGallery ? 'po-tab-active' : ''" :aria-selected="inGallery" @click="buildingView = 'photos'">Gallery</button>
                    <button v-if="projectFilms.length" type="button" role="tab" class="po-tab" :class="buildingView === 'films' ? 'po-tab-active' : ''" :aria-selected="buildingView === 'films'" @click="buildingView = 'films'">Films</button>
                    <button v-if="projectModel" type="button" role="tab" class="po-tab" :class="buildingView === 'model' ? 'po-tab-active' : ''" :aria-selected="buildingView === 'model'" @click="buildingView = 'model'">Architect's model</button>
                  </div>
                  <div class="flex flex-wrap gap-2">
                    <button v-if="!presenting && buildingView === 'floor' && floorCutaway && data.can_manage.project && homeSlots.length" type="button" class="po-btn" :aria-pressed="pinningHomes" @click="pinningHomes = !pinningHomes">
                      <span class="lucide-map-pin size-4" aria-hidden="true" /> {{ pinningHomes ? 'Placing home pins' : 'Place home pins' }}
                    </button>
                    <button v-if="!presenting && data.can_manage.profile && (!data.project.profile || ['about', 'amenities', 'specification'].includes(buildingView))" type="button" class="po-btn" @click="editingProfile = true">
                      <span class="lucide-pencil size-4" aria-hidden="true" /> {{ data.project.profile ? 'Edit the texts' : 'Describe the project' }}
                    </button>
                    <button v-if="!presenting && (data.can_manage.project || data.can_manage.unit) && data.units.length && !settingUp" type="button" class="po-btn" @click="settingUp = true">
                      <span class="lucide-list-checks size-4" aria-hidden="true" /> Project set-up
                    </button>
                    <button v-if="!presenting && data.can_manage.project" type="button" class="po-btn" @click="manageMedia('Project', data.project.name)">
                      <span class="lucide-upload size-4" aria-hidden="true" /> Manage media
                    </button>
                  </div>
                </div>
                <div v-if="inGallery && chapters.length" class="mb-3 flex flex-wrap gap-2" role="group" aria-label="Pictures of">
                  <button type="button" class="po-chip" :aria-pressed="buildingView === 'photos'" @click="buildingView = 'photos'">All {{ projectPhotos.length }}</button>
                  <button v-for="c in chapters" :key="c.name" type="button" class="po-chip" :aria-pressed="buildingView === `chapter:${c.name}`" @click="buildingView = `chapter:${c.name}`">{{ c.name }}</button>
                </div>
                <div class="po-stage po-stage-dark" :class="{ 'po-stage-read': ['about', 'amenities', 'specification'].includes(buildingView) }" :style="buildingView === 'stack' && floors.length ? skyStyle : undefined">
                  <ProjectAbout v-if="data.project.profile && (buildingView === 'about' || buildingView === 'amenities' || buildingView === 'specification')" :key="buildingView" :profile="data.project.profile" :part="buildingView" :site="siteMap" />
                  <BuildingPicture
                    v-else-if="buildingView === 'picture' && facadePhoto"
                    :src="facadePhoto.url"
                    :title="facadePhoto.title"
                    :areas="facadePhoto.floor_areas || []"
                    :floors="floorsWhole"
                    :selected="floorKey"
                    :ai-generated="facadePhoto.ai_generated"
                    split
                    :fill="follower"
                    :closing="closing"
                    :matches="matches"
                    @pick="openLevel"
                    @close="closeLevel"
                  >
                    <template v-if="currentFloor">
                      <template v-if="floorCutaway">
                        <CutawayViewer
                          :src="floorCutaway.url"
                          :title="floorCutaway.title"
                          :pins="floorPins"
                          :targets="homeSlots"
                          :night-src="floorCutaway.night_url || null"
                          list-label="Homes"
                          compact
                          :around="around"
                          :views="viewOfHome"
                          @open="openUnitByName"
                        />
                        <span v-if="floorCutaway.ai_generated" class="po-ai-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>
                      </template>
                      <div v-else class="po-facade-plan">
                        <AroundView :around="around" quiet class="po-facade-plan-around" />
                        <LevelPlan v-if="plate && onPlan" :homes="levelHomes" :structure="levelParts" :ghosts="levelGhosts" :up="plate.up" :selected="hoverUnit" :from="lastUnit" :matches="matches" @pick="openOnPlan" @hover="(n) => (hoverUnit = n)" />
                        <FloorPlate v-else :wings="plateWings" :selected="hoverUnit" :from="lastUnit" :around="around" :matches="matches" @pick="openOnPlan" @hover="(n) => (hoverUnit = n)" />
                      </div>
                    </template>
                  </BuildingPicture>
                  <template v-else-if="buildingView === 'stack'">
                    <Building3D
                      v-if="floors.length"
                      :floors="floors"
                      :selected="floorKey"
                      :hour="hour"
                      :joined="wingsOfOneBuilding"
                      :plate="plate"
                      :plan-picture="planPicture"
                      :roof-garden="hasRoofDeck"
                      :around="around"
                      :from="lastUnit"
                      :plan="(u) => plateUnit(u as Unit)"
                      :matches="matches"
                      @pick="openLevel"
                      @open="(u) => openUnitByName(u.name)" />
                    <div v-else class="po-stage-empty">
                      <span class="lucide-layers size-10" aria-hidden="true" />
                      <div class="mt-3 font-semibold">No unit has a floor number yet</div>
                      <p class="mt-1 max-w-sm text-sm opacity-80">Open a unit from the list and set its floor. The building is drawn from those floors.</p>
                    </div>
                    <div v-if="floors.length" class="po-daylight">
                      <span :class="hour >= 6.3 && hour <= 18.4 ? 'lucide-sun' : 'lucide-moon'" class="size-4" aria-hidden="true" />
                      <label for="po-hour" class="sr-only">Time of day</label>
                      <input id="po-hour" v-model.number="hour" type="range" min="6" max="22" step="0.25" :aria-valuetext="hourLabel" />
                      <span class="w-11 text-right tabular-nums">{{ hourLabel }}</span>
                    </div>
                    <div v-if="floors.length" class="po-legend">
                      <span><i style="background: #10b981" />Available</span>
                      <span><i style="background: #f59e0b" />Reserved</span>
                      <span><i style="background: #6366f1" />Sold</span>
                      <span class="opacity-70">{{ plate ? 'Drawn from the floor plans' : 'Drawn from the inventory · indicative layout' }} · drag to walk round · choose a home</span>
                    </div>
                  </template>
                  <template v-else-if="buildingView === 'floor' && floorCutaway && currentFloor">
                    <CutawayViewer
                      :src="floorCutaway.url"
                      :title="floorCutaway.title"
                      :pins="pinningHomes ? homeDraft : floorPins"
                      :targets="homeSlots"
                      :editing="pinningHomes"
                      :around="around"
                      :views="viewOfHome"
                      :night-src="floorCutaway.night_url || null"
                      list-label="Homes"
                      @open="openUnitByName"
                      @save="saveHomePins"
                      @cancel="pinningHomes = false"
                    />
                    <button v-if="!pinningHomes" type="button" class="po-stage-back" @click="closeLevel">
                      <span class="lucide-arrow-left size-4" aria-hidden="true" /> The tower
                    </button>
                    <span v-if="floorCutaway.ai_generated" class="po-ai-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>
                  </template>
                  <div v-else-if="openChapter && chapterShot" class="po-chapter">
                    <!-- type: the fade alone decides when one picture gives way to the next, not the slow zoom on it -->
                    <Transition name="po-fade" mode="out-in" type="transition">
                      <img :key="chapterShot.row" :src="chapterShot.url" :alt="chapterShot.title" class="po-kenburns size-full object-cover" />
                    </Transition>
                    <div class="po-chapter-title">{{ openChapter.name }}<span class="block text-sm font-semibold opacity-85">{{ chapterShot.title }}</span></div>
                    <span v-if="chapterShot.ai_generated" class="po-ai-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>
                    <div v-if="openChapter.items.length > 1" class="po-chapter-strip" role="list" :aria-label="`${openChapter.name} pictures`">
                      <button
                        v-for="(p, i) in openChapter.items"
                        :key="p.row"
                        type="button"
                        role="listitem"
                        class="po-chapter-card"
                        :aria-current="i === chapterPick"
                        @click="chapterPick = i"
                      >
                        <img :src="p.url" alt="" loading="lazy" class="size-full object-cover" />
                        <span>{{ p.title }}</span>
                      </button>
                    </div>
                  </div>
                  <div v-else-if="buildingView === 'progress'" class="size-full overflow-auto p-5 md:p-8">
                    <ProjectTimeline :timeline="data.timeline" dark />
                  </div>
                  <ModelViewer v-else-if="buildingView === 'model' && projectModel" :src="projectModel.url" />
                  <div v-else-if="buildingView === 'films'" class="grid size-full grid-cols-1 gap-3 overflow-auto p-3 md:grid-cols-2">
                    <figure v-for="f in projectFilms" :key="f.row" class="po-media-tile">
                      <video :src="f.url" :poster="heroCover?.url" controls muted playsinline preload="metadata" class="size-full object-cover" :aria-label="f.title" />
                      <figcaption>{{ f.title }}</figcaption>
                      <span v-if="f.ai_generated" class="po-ai-tag">Concept</span>
                    </figure>
                  </div>
                  <div v-else class="grid size-full grid-cols-1 gap-3 overflow-auto p-3 md:grid-cols-2">
                    <figure v-for="p in projectPhotos" :key="p.row" class="po-media-tile">
                      <img :src="p.url" :alt="p.title" loading="lazy" class="size-full object-cover" />
                      <figcaption>{{ p.title }}</figcaption>
                      <span v-if="p.ai_generated" class="po-ai-tag">Concept</span>
                    </figure>
                  </div>
                </div>
              </div>

              <aside class="po-card self-start overflow-hidden">
                <!-- a level is open: its homes on a plate -->
                <template v-if="currentFloor && !closing">
                  <div class="flex items-center justify-between border-b border-gray-100 px-5 py-4">
                    <div>
                      <div class="text-lg font-bold text-gray-900">{{ currentFloor.tower ? currentFloor.tower + ' · ' : '' }}{{ levelLabel(currentFloor.floor, currentFloor.span) }}</div>
                      <div class="text-sm text-gray-500">{{ count(onLevel(currentFloor), 'Available') }} of {{ onLevel(currentFloor).length }} {{ onLevel(currentFloor).length === 1 ? 'home' : 'homes' }} available<template v-if="through(currentFloor).length"> · {{ through(currentFloor).map((u) => u.unit_code).join(', ') }} {{ through(currentFloor).length > 1 ? 'rise' : 'rises' }} through this level from below</template></div>
                    </div>
                    <button type="button" class="po-btn" @click="closeLevel">All levels</button>
                  </div>
                  <div v-if="levelWings.length > 1" class="flex flex-wrap gap-2 border-b border-gray-100 px-5 py-3" role="group" :aria-label="`The same level in another ${partWord.toLowerCase()}`">
                    <button v-for="w in levelWings" :key="w.tower" type="button" class="po-chip" :aria-pressed="w.tower === currentFloor.tower" @click="openLevel(w)">
                      {{ w.tower }} <span class="opacity-70">· {{ count(onLevel(w), 'Available') }}</span>
                    </button>
                  </div>
                  <div class="po-plate-wrap p-4">
                    <img v-if="floorPlan && !/\.pdf$/i.test(floorPlan.url)" :src="floorPlan.url" :alt="floorPlan.title" class="mb-4 w-full rounded-xl border border-gray-100 bg-white object-contain" />
                    <a v-else-if="floorPlan" :href="floorPlan.url" target="_blank" rel="noopener" class="po-link mb-4 block">Open the floor plan (PDF)</a>
                    <LevelPlan v-if="plate && onPlan" :homes="levelHomes" :structure="levelParts" :ghosts="levelGhosts" :up="plate.up" :selected="hoverUnit" :from="lastUnit" :matches="matches" @pick="openOnPlan" @hover="(n) => (hoverUnit = n)" />
                    <FloorPlate v-else :wings="plateWings" :selected="hoverUnit" :from="lastUnit" :around="around" :matches="matches" @pick="openOnPlan" @hover="(n) => (hoverUnit = n)" />
                    <div class="po-plate-card" aria-live="polite">
                      <template v-if="hovered">
                        <div class="flex items-center justify-between gap-2">
                          <span class="font-bold">{{ hovered.unit_code }}</span>
                          <span class="po-pill" :class="tone[hovered.status] || 'bg-gray-100 text-gray-700'">{{ statusOf(hovered) }}</span>
                        </div>
                        <div class="text-sm text-gray-600">
                          {{ typeLine(data.unit_types[hovered.unit_type || '']) }} · {{ area(hovered.size_sqft || data.unit_types[hovered.unit_type || '']?.size_sqft) }}
                        </div>
                        <div v-if="showPrices && hovered.list_price" class="text-sm font-semibold tabular-nums">{{ money(hovered.list_price) }} <span v-if="hovered.price_is_demo" class="po-demo">Demo price</span></div>
                      </template>
                      <span v-else class="text-sm text-gray-500">{{ plate ? 'Choose a home to go inside. Drawn from the floor plans of the project.' : 'Choose a home to go inside. Sample floor plan, drawn from the home types and sizes, not to scale. The architect’s plan takes its place once it is uploaded.' }}</span>
                    </div>
                    <div class="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs font-semibold text-indigo-100">
                      <span class="inline-flex items-center gap-1.5"><i class="size-2.5 rounded-full" style="background: #10b981" />Available</span>
                      <span class="inline-flex items-center gap-1.5"><i class="size-2.5 rounded-full" style="background: #f59e0b" />Reserved</span>
                      <span class="inline-flex items-center gap-1.5"><i class="size-2.5 rounded-full" style="background: #6366f1" />Sold</span>
                    </div>
                  </div>
                </template>
                <!-- the homes that fit what the buyer asked for -->
                <template v-else-if="wished">
                  <div class="po-fits scroll-mt-4 border-b border-gray-100 px-5 py-4">
                    <div class="text-lg font-bold text-gray-900">{{ fitting.length }} {{ fitting.length === 1 ? 'home fits' : 'homes fit' }}</div>
                    <div class="text-sm text-gray-500">{{ showPrices ? 'Lowest price first. ' : '' }}Choose one to go inside.</div>
                  </div>
                  <ul class="max-h-[34rem] divide-y divide-gray-100 overflow-auto">
                    <li v-for="u in fitting" :key="u.name">
                      <div class="flex items-stretch">
                      <button type="button" class="po-fit-row" @click="openUnit(u)">
                        <span class="min-w-0">
                          <span class="block font-bold text-gray-900">{{ u.unit_code }}</span>
                          <span class="block text-sm text-gray-600">{{ typeLine(typeOf(u)) }}</span>
                          <span class="block text-xs text-gray-500">{{ [u.floor_no == null ? '' : levelLabel(u.floor_no, spanOf(u)), u.view, area(u.size_sqft || typeOf(u)?.size_sqft)].filter(Boolean).join(' · ') }}</span>
                        </span>
                        <span v-if="showPrices" class="flex-none text-sm font-bold tabular-nums text-gray-900">{{ money(u.list_price) }}<span v-if="u.price_is_demo" class="po-demo mt-1 !block text-center">Demo price</span></span>
                      </button>
                      <button type="button" class="po-fit-pick" :aria-pressed="picked.includes(u.name)" :disabled="!picked.includes(u.name) && picked.length >= MOST" :aria-label="picked.includes(u.name) ? `Take ${u.unit_code} out of the favourites` : `Add ${u.unit_code} to the favourites`" @click="pick(u)">
                        <HeartMark :on="picked.includes(u.name)" />
                      </button>
                      </div>
                    </li>
                    <li v-if="!fitting.length" class="px-5 py-6 text-sm text-gray-600">No home on sale fits all of this. Try a higher budget, or any view.</li>
                  </ul>
                </template>
                <!-- no level open: bands, then the list of levels -->
                <template v-else>
                  <div class="border-b border-gray-100 px-5 py-4">
                    <div class="text-lg font-bold text-gray-900">Levels</div>
                    <div class="text-sm text-gray-500">Choose a level to see its homes.</div>
                    <div v-if="bands.length > 1" class="mt-3 flex flex-wrap gap-2">
                      <button type="button" class="po-chip" :aria-pressed="!band" @click="band = null">All</button>
                      <button v-for="b in bands" :key="b.key" type="button" class="po-chip" :aria-pressed="band === b.key" @click="band = band === b.key ? null : b.key">
                        {{ bandName(b.key) }} <span class="opacity-70">· {{ b.from ? `L${b.from}` : 'G' }}{{ b.to > b.from ? `–${b.to}` : '' }}</span>
                      </button>
                    </div>
                  </div>
                  <ul class="max-h-[30rem] divide-y divide-gray-100 overflow-auto">
                    <li v-for="f in floorsTopDown" :key="f.tower + f.floor">
                      <button type="button" class="po-floor-row" @click="openLevel(f)">
                        <span class="whitespace-nowrap font-semibold text-gray-900">{{ f.tower ? f.tower + ' · ' : '' }}{{ levelLabel(f.floor, f.span) }}</span>
                        <span class="flex flex-wrap items-center justify-end gap-1" aria-hidden="true">
                          <i v-for="u in onLevel(f)" :key="u.name" class="po-dot" :class="tile[u.status]" />
                        </span>
                        <span class="whitespace-nowrap text-sm text-gray-600">{{ count(onLevel(f), 'Available') }} / {{ onLevel(f).length }}</span>
                      </button>
                    </li>
                    <li v-if="!floorsTopDown.length" class="px-5 py-6 text-sm text-gray-500">No floors yet.</li>
                  </ul>
                  <div v-if="unplaced.length" class="border-t border-gray-100 p-5">
                    <div class="mb-2 text-sm font-semibold text-gray-900">Units without a floor number</div>
                    <div class="grid grid-cols-2 gap-3">
                      <button v-for="u in unplaced" :key="u.name" type="button" class="po-unit" :class="tile[u.status] || ''" @click="openUnit(u)">
                        <span class="text-base font-bold">{{ u.unit_code }}</span>
                        <span class="text-xs">{{ data.unit_types[u.unit_type || '']?.type_name || 'Type not set' }}</span>
                        <span class="mt-1 text-[11px] font-semibold uppercase tracking-wide">{{ statusOf(u) }}</span>
                      </button>
                    </div>
                  </div>
                </template>
              </aside>
            </div>
          </template>
        </template>
      </template>

      <!-- one buyer: their name, the welcome, and holding or quoting the home on show. These lie inside
           the Studio's own element, so they also show while presenting full screen. -->
      <div v-if="greet.asking" class="po-sell" @click.self="greet.asking = false">
        <form class="po-greet" role="dialog" aria-modal="true" aria-label="Welcome a buyer" @submit.prevent="startWelcome" @keydown.esc.stop="greet.asking = false">
          <label for="po-greet-name" class="text-xl font-extrabold text-gray-900">Who are you welcoming?</label>
          <p class="mt-1 text-sm text-gray-600">Their name opens the show on the big screen. It is not saved.</p>
          <input id="po-greet-name" v-model="greet.name" class="po-input mt-4" maxlength="60" autocomplete="off" placeholder="Mr and Mrs …" autofocus />
          <div class="mt-5 flex justify-end gap-2">
            <button type="button" class="po-btn min-h-11" @click="greet.asking = false">Cancel</button>
            <button type="submit" class="po-btn-primary min-h-11" :disabled="!greet.name.trim()">Start the show</button>
          </div>
        </form>
      </div>
      <MeetingGuide
        v-if="meeting.on && data"
        v-show="meetingShown"
        :project="data.project"
        :homes="meetingHomes"
        :views="viewChoices"
        :bedrooms="bedroomChoices"
        :picked="picked"
        :looked="meeting.looked"
        :most="MOST"
        :shown="meetingShown && !covered"
        :show-prices="showPrices"
        :demo-prices="(data.units || []).some((u) => u.price_is_demo)"
        :demo-sales="(data.units || []).some((u) => u.status_is_demo)"
        :can-sell="canSell"
        :money="(v) => money(v)"
        :code-of="(n) => (data!.units || []).find((u) => u.name === n)?.unit_code || n"
        @close="endMeeting"
        @together="(on) => (meeting.together = on)"
        @liked="(names) => (picked = names)"
        @hide="meeting.open = false"
        @buyer="(n) => (buyer = n)"
        @open="showFromMeeting"
        @pick="pickByName"
        @sell="sellFromMeeting"
      />
      <button v-if="meeting.on && !meeting.open && !presenting" type="button" class="po-meet-tab" @click="meeting.open = true">
        <span class="lucide-notebook-pen size-4" aria-hidden="true" /> Meeting guide
      </button>
      <WelcomeShow v-if="greet.on && data" :name="buyer" :project="data.project.project_name" :pictures="welcomePictures" @done="endWelcome" />
      <SellHome
        v-if="selling && unit"
        :unit="unit"
        :line="typeLine(unitType)"
        :buyer="buyer"
        :can-hold="can('Reservation')"
        :can-quote="can('Property Quotation')"
        :can-add-buyer="can('Customer')"
        :show-prices="showPrices"
        :sample="!!unit.is_sample_data"
        :money="(v) => money(v)"
        :note="priceNote"
        @close="selling = false"
        @sold="reload"
      />
      <MakeOffer v-if="offering && unit" :unit="unit.name" :buyer="buyer" :presenting="presenting" @close="offering = false" />
      <div v-if="stage === 'building' && pickedUnits.length && !comparing && data" class="po-compare-bar" role="region" aria-label="The buyer’s favourites">
        <HeartMark on />
        <button v-for="u in pickedUnits" :key="u.name" type="button" class="po-compare-chip" :aria-label="`Take ${u.unit_code} out`" @click="pick(u); toBar()">{{ u.unit_code }} <span class="lucide-x size-3.5" aria-hidden="true" /></button>
        <button v-if="can('Buyer Link') && shareable.length" type="button" class="po-btn-gold min-h-11" @click="sharing = 'picked'"><span class="lucide-send size-4" aria-hidden="true" /> Share {{ shareable.length > 1 ? `${shareable.length} homes` : shareable[0].unit_code }}</button>
        <button v-if="pickedUnits.length > 1 && pickedUnits.length <= SIDE" type="button" class="po-btn-glass po-compare-go min-h-11" @click="comparing = true"><span class="lucide-columns-3 size-4" aria-hidden="true" /> Compare</button>
      </div>
      <CompareHomes
        v-if="stage === 'building' && comparing && data"
        :homes="compared"
        :project="data.project.project_name"
        :show-prices="showPrices"
        :site="data.project.sun || null"
        @close="comparing = false; toBar()"
        @open="openCompared"
        @remove="(n) => pick(pickedUnits.find((u) => u.name === n)!)"
      />
      <DocForm v-model="newProject" title="Add new project" doctype="Project" :fields="projectFields" :defaults="projectDefaults" submit-label="Add project" @saved="projectAdded" />
      <ProfileEdit v-if="data" v-model="editingProfile" :project="data.project.name" :profile="data.project.profile || null" @saved="(p) => ((data!.project.profile = p), (editingProfile = false))" />
      <HomeQr v-if="showQr && unit && data" :unit="unit" :line="typeLine(unitType)" :can-switch="data.can_manage.unit" :presenting="presenting" :project="data.project.name" @close="showQr = false" />
      <SunSetup v-if="sunSetup && data" :project="data.project.name" :views="viewNames" :sun="data.project.sun || null" @close="sunSetup = false" @saved="(s) => ((data!.project.sun = s), (sunSetup = false))" />
      <ShareHome
        v-if="sharing && data"
        :units="sharing === 'home' ? (unit ? [unit] : []) : sharing === 'picked' ? shareable : []"
        :project="data.project"
        :line="typeLine(unitType)"
        :buyer="buyer"
        :show-prices="showPrices"
        :presenting="presenting"
        @close="sharing = ''"
      />

      <!-- media manager -->
      <Dialog v-model="media.open" :title="media.parentDoctype === 'Project' ? 'Project media' : 'Apartment type media'" size="2xl">
        <template #default>
          <ul v-if="mediaRows.length" class="mb-5 divide-y divide-gray-100 rounded-xl border border-gray-100">
            <li v-for="m in mediaRows" :key="m.row" class="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
              <span class="min-w-0 truncate"><span class="font-semibold text-gray-900">{{ m.title }}</span>
                <span class="ml-2 text-gray-500">{{ m.view_type }}{{ m.floor_from != null ? ` · floors ${m.floor_from}–${m.floor_to ?? m.floor_from}` : '' }}{{ m.chapter ? ` · ${m.chapter}` : '' }}{{ m.night_url ? ' · day and night' : '' }}{{ m.ai_generated ? ' · Concept' : '' }}</span></span>
              <span class="flex flex-none items-center gap-3">
                <FileUploader
                  v-if="m.view_type === 'Cutaway' || m.view_type === 'Floor Cutaway'"
                  file-types="image/*"
                  :doctype="media.parentDoctype"
                  :docname="media.parent"
                  @success="(f: any) => setNight(m.row, f.file_url)"
                >
                  <template #default="{ openFileSelector, uploading }">
                    <button type="button" class="po-link" :disabled="uploading" @click="openFileSelector">
                      {{ uploading ? 'Uploading…' : m.night_url ? 'Replace night view' : 'Add night view' }}
                    </button>
                  </template>
                </FileUploader>
                <button v-if="m.view_type !== 'Site Map'" type="button" class="po-link-danger" @click="removeMedia(m.row)">Remove</button>
              </span>
            </li>
          </ul>
          <p v-else class="mb-5 text-sm text-gray-500">Nothing uploaded yet.</p>
          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label class="po-label" for="media-type">What is it?</label>
              <select id="media-type" v-model="media.viewType" class="po-input">
                <option value="Plan">{{ media.parentDoctype === 'Project' ? 'Floor layout / master plan' : 'Floor plan' }}</option>
                <option value="Photo">Photo or render</option>
                <option value="Panorama">Wide view (180°, panned left and right)</option>
                <option v-if="media.parentDoctype === 'Unit Type'" value="360 Tour">360° room view</option>
                <option v-if="media.parentDoctype === 'Unit Type'" value="Cutaway">The home from above (cutaway with room pins)</option>
                <option v-if="media.parentDoctype === 'Unit Type'" value="Fly-in">Fly-in film that lands on the cutaway</option>
                <option v-if="media.parentDoctype === 'Project'" value="Floor Cutaway">A whole floor from above (a pin on each home)</option>
                <option value="Video">Film (.mp4)</option>
                <option value="3D Model">3D model (.glb)</option>
              </select>
            </div>
            <div>
              <label class="po-label" for="media-title">Name <span class="text-red-600">*</span></label>
              <input id="media-title" v-model="media.title" class="po-input" :placeholder="media.viewType === '360 Tour' ? 'Living room, Balcony…' : 'A short name'" />
            </div>
            <template v-if="media.parentDoctype === 'Project' && (media.viewType === 'Plan' || media.viewType === 'Floor Cutaway')">
              <div><label class="po-label" for="media-from">From floor<span v-if="media.viewType === 'Floor Cutaway'" class="text-red-600"> *</span></label><input id="media-from" v-model.number="media.floorFrom" type="number" class="po-input" /></div>
              <div><label class="po-label" for="media-to">To floor</label><input id="media-to" v-model.number="media.floorTo" type="number" class="po-input" /></div>
              <p class="po-help sm:col-span-2">
                {{ media.viewType === 'Plan' ? 'Give the floors this layout applies to. Leave both empty for the master plan.' : 'Give the floors this picture shows. After adding it, open a level and place a pin on each home.' }}
              </p>
            </template>
            <div v-if="media.parentDoctype === 'Project' && media.viewType === 'Photo'" class="sm:col-span-2">
              <label class="po-label" for="media-chapter">Chapter</label>
              <input id="media-chapter" v-model="media.chapter" class="po-input" list="po-chapters" placeholder="Rooftop, Arrival… (optional)" maxlength="40" />
              <datalist id="po-chapters"><option v-for="c in chapters" :key="c.name" :value="c.name" /></datalist>
              <p class="po-help">Photos with the same chapter get their own page next to the tower.</p>
            </div>
            <div class="sm:col-span-2">
              <FileUploader :file-types="accept[media.viewType]" :doctype="media.parentDoctype" :docname="media.parent" @success="(f: any) => (media.url = f.file_url)">
                <template #default="{ openFileSelector, uploading, progress, error }">
                  <button type="button" class="po-btn" :disabled="uploading" @click="openFileSelector">
                    <span class="lucide-upload size-4" aria-hidden="true" />
                    {{ uploading ? `Uploading ${progress}%` : media.url ? 'Choose a different file' : 'Choose a file' }}
                  </button>
                  <span v-if="media.url" class="ml-3 text-sm text-green-700">File ready</span>
                  <p v-if="error" class="mt-1 text-sm text-red-700" role="alert">{{ error }}</p>
                </template>
              </FileUploader>
              <p v-if="media.viewType === '360 Tour'" class="po-help">A 360° image is twice as wide as it is tall (equirectangular), as exported by render software or a 360 camera.</p>
            </div>
            <label class="flex items-start gap-2 text-sm sm:col-span-2">
              <input v-model="media.ai" type="checkbox" class="mt-0.5" />
              <span><span class="font-semibold text-gray-900">Made with an AI tool</span><br /><span class="text-gray-600">It is then labelled "Concept" wherever it is shown, so nobody takes it for the real building.</span></span>
            </label>
          </div>
        </template>
        <template #actions>
          <DialogActions confirm-label="Add" cancel-label="Close" :busy="media.busy" :disabled="!media.url || !media.title.trim()" @cancel="media.open = false" @confirm="addMedia" />
        </template>
      </Dialog>

      <!-- a project film, full size -->
      <Dialog v-model="film.open" :title="film.media?.title || 'Film'" size="5xl">
        <template #default>
          <div v-if="film.media" class="relative overflow-hidden rounded-xl bg-black">
            <video :src="film.media.url" class="aspect-video w-full" controls autoplay muted playsinline />
            <span v-if="film.media.ai_generated" class="po-ai-tag">Concept</span>
          </div>
        </template>
      </Dialog>

      <!-- where a unit sits in the building -->
      <Dialog v-model="place.open" :title="`Where is ${unit?.unit_code || 'this unit'}?`">
        <template #default>
          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label class="po-label" for="place-floor">Floor</label>
              <input id="place-floor" v-model="place.floor" class="po-input" inputmode="numeric" placeholder="21" />
            </div>
            <div>
              <label class="po-label" for="place-tower">Tower / block</label>
              <input id="place-tower" v-model="place.tower" class="po-input" placeholder="Only if there are several" />
            </div>
          </div>
          <p class="po-help">A whole number: 21 for the 21st floor, 0 for the ground floor. Leave it empty for a house or a plot.</p>
        </template>
        <template #actions>
          <DialogActions confirm-label="Save" :busy="place.busy" @cancel="place.open = false" @confirm="savePlace" />
        </template>
      </Dialog>

      <!-- a new hotspot -->
      <Dialog v-model="spot.open" title="Add a hotspot">
        <template #default>
          <label class="po-label" for="spot-target">Goes to</label>
          <select id="spot-target" v-model="spot.target" class="po-input mb-3">
            <option v-for="t in tours.filter((x) => x.row !== scene?.row)" :key="t.row" :value="t.row">{{ t.title }}</option>
          </select>
          <label class="po-label" for="spot-label">Label</label>
          <input id="spot-label" v-model="spot.label" class="po-input" placeholder="Same as the room's name" />
        </template>
        <template #actions>
          <DialogActions confirm-label="Add hotspot" :disabled="!spot.target" @cancel="spot.open = false" @confirm="addSpot" />
        </template>
      </Dialog>
    </div>
  </AppShell>
</template>
