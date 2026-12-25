<script lang="ts">
// The version last chosen, kept while going from home to home.
let lastMode: 'video' | 'pictures' = 'video'
</script>

<script setup lang="ts">
// The walkthrough of one home, from the street to its last room, as one film made of what the
// project already has: the building's picture, the move up to the level, the building opening at
// that level, the home on its floor, the home from above, each of its rooms, its view and its
// walkthrough film. Nothing is invented here: a part the project has no picture for is left out.
// It plays by itself and can be paused, stepped and played again.
// It comes in two versions. The pictures are shown one after the other, each held for a moment. The
// video never stops: the camera goes on through each picture into the next, with the project's own
// films between them, and has one line of time to move along.
import { photosLead, type Landmark, type Sight } from './plate'
import { big, mirrored } from './bigScreen'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { cutout, sheetOf } from './cutout'
import { sideFor, type Around } from './around'

export interface JourneyMedia {
  row: string
  title: string
  url: string
  view_type: string
  ai_generated?: boolean
}
export interface JourneyPin {
  x: number
  y: number
  label: string
  target: string
}

const props = defineProps<{
  project: string
  /** "PM-B0603" */
  code: string
  /** "3 Bedroom · 1,450 ft²" */
  line: string
  /** "Wing B · Level 6" */
  where: string
  /** "Marina view" */
  view?: string | null
  status: string
  price?: string | null
  demoPrice?: boolean
  canBook?: boolean
  building?: { src: string; ai?: boolean; band?: [number, number][] | null; storeys: number; homes: number } | null
  floor?: { src: string; ai?: boolean; pin?: { x: number; y: number } | null; homes: number; place: number; level: string; wing?: string } | null
  cutaway?: { src: string; ai?: boolean; pins: JourneyPin[] } | null
  flyIn?: { src: string; ai?: boolean } | null
  media: JourneyMedia[]
  /** the project's own film, which opens the video version */
  arrival?: { src: string; title: string; ai?: boolean } | null
  /** what this home sees from its own side, near its own floor, by day and in the evening */
  /** `x`: where across the picture the view is at its best */
  outlook?: { day: string; night: string; note?: string; concept?: boolean | null; marks?: Landmark[] | null; x?: number } | null
  /** photographic pictures of what is seen from its side and height: they end the way before the drawn view does */
  sights?: Sight[]
  /** what is around the building, behind the level seen from above */
  around?: Around | null
  /** the home, its price and its status are sample data: say so wherever they are shown */
  sample?: boolean
}>()
const emit = defineEmits<{ explore: []; book: [] }>()

const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

interface Frame {
  /** the point of the picture held in the middle of the stage, % across and down */
  x: number
  y: number
  /** 1 fills the stage */
  zoom: number
}
interface Scene {
  key: string
  kind: 'shot' | 'film' | 'end'
  chapter: string
  title: string
  sub?: string
  src?: string
  from?: Frame
  to?: Frame
  seconds: number
  ai?: boolean
  band?: [number, number][]
  pin?: { x: number; y: number }
  /** how this scene leaves: the picture opens at the level like a book */
  split?: boolean
  /** the picture stands in the surroundings, without its own dark sheet */
  stands?: boolean
  /** the home from above, on its own dark sheet, which is carried on round the picture */
  sheet?: boolean
  /** a film that comes to rest on the next picture: it is shown to its end */
  settles?: boolean
  /** from one room to the next, seen from above: how far the camera rises on the way (0 to 1) */
  rise?: number
}

const WHOLE: Frame = { x: 50, y: 50, zoom: 1 }
const mode = ref<'video' | 'pictures'>(reduceMotion ? 'pictures' : lastMode)
function setMode(to: 'video' | 'pictures') {
  mode.value = lastMode = to
}
const isVideo = computed(() => mode.value === 'video')
const scenes = computed<Scene[]>(() => {
  const list = isVideo.value ? video.value : pictures.value
  return list.map((s) => ({ ...s, stands: !!s.src && !!props.around && s.src === props.floor?.src, sheet: !!s.src && (s.src === props.cutaway?.src || s.src === props.flyIn?.src) }))
})
const pictures = computed<Scene[]>(() => {
  const out: Scene[] = []
  const b = props.building
  if (b) {
    out.push({
      key: 'building', kind: 'shot', chapter: 'The building', title: props.project,
      sub: `${b.storeys} storeys · ${b.homes} homes`,
      src: b.src, from: { x: 32, y: 52, zoom: 1 }, to: { x: 62, y: 48, zoom: 1.08 }, seconds: 5.5, ai: b.ai,
    })
    if (b.band?.length) {
      const cx = b.band.reduce((a, p) => a + p[0], 0) / b.band.length
      const cy = b.band.reduce((a, p) => a + p[1], 0) / b.band.length
      out.push({
        key: 'level', kind: 'shot', chapter: 'The building', title: props.where, sub: 'Going up to the level',
        src: b.src, from: { x: 62, y: 48, zoom: 1.08 }, to: { x: cx, y: cy, zoom: 2.8 }, seconds: 6, ai: b.ai,
        band: b.band, split: !!(props.floor || props.cutaway),
      })
    }
  }
  const f = props.floor
  if (f) {
    out.push({
      key: 'floor', kind: 'shot', chapter: 'The level', title: f.level, sub: `${f.homes} ${f.homes === 1 ? 'home' : 'homes'}${f.wing ? ' in ' + f.wing : ' on this level'}`,
      src: f.src, from: WHOLE, to: { x: 50, y: 52, zoom: 1.06 }, seconds: 3.5, ai: f.ai,
    })
    if (f.pin) {
      out.push({
        key: 'floor-home', kind: 'shot', chapter: 'The level', title: props.code,
        sub: [`Home ${f.place} of ${f.homes}`, props.view].filter(Boolean).join(' · '),
        src: f.src, from: { x: 50, y: 52, zoom: 1.06 }, to: { x: f.pin.x, y: f.pin.y, zoom: 2.3 }, seconds: 4, ai: f.ai, pin: f.pin,
      })
    }
  }
  if (props.flyIn) {
    out.push({ key: 'fly-in', kind: 'film', chapter: 'The home', title: `Arriving at ${props.code}`, sub: props.line, src: props.flyIn.src, seconds: 30, ai: props.flyIn.ai, settles: true })
  }
  const c = props.cutaway
  const used = new Set<string>()
  const show = (m: JourneyMedia, chapter: string) => {
    used.add(m.row)
    if (m.view_type === 'Video') {
      out.push({ key: `m-${m.row}`, kind: 'film', chapter, title: m.title, src: m.url, seconds: 180, ai: m.ai_generated })
    } else if (m.view_type === 'Panorama') {
      // a wide view: the camera turns slowly from one end to the other. It is a picture of the
      // home's type, not of this home, so it is not captioned with this home's own view.
      out.push({
        key: `m-${m.row}`, kind: 'shot', chapter, title: m.title, sub: 'A view from this type of home',
        src: m.url, from: { x: 15, y: 50, zoom: 1 }, to: { x: 85, y: 50, zoom: 1 }, seconds: 8, ai: m.ai_generated,
      })
    } else {
      const even = out.length % 2 === 0
      out.push({
        key: `m-${m.row}`, kind: 'shot', chapter, title: m.title,
        src: m.url, from: { x: even ? 40 : 60, y: 52, zoom: 1 }, to: { x: even ? 58 : 42, y: 48, zoom: 1.14 }, seconds: 4.5, ai: m.ai_generated,
      })
    }
  }
  if (c) {
    out.push({
      key: 'home', kind: 'shot', chapter: 'The home', title: props.code, sub: [props.line, props.view].filter(Boolean).join(' · '),
      src: c.src, from: WHOLE, to: { x: 50, y: 50, zoom: 1.08 }, seconds: 4, ai: c.ai,
    })
    // room by room: the camera goes to the room on the picture of the home, then into the room
    for (const pin of c.pins) {
      const m = props.media.find((x) => x.row === pin.target)
      if (!m || used.has(m.row) || m.view_type === 'Video' || m.view_type === '360 Tour') continue
      out.push({
        key: `pin-${pin.target}`, kind: 'shot', chapter: 'Room by room', title: pin.label, sub: 'On the way in',
        src: c.src, from: { x: 50, y: 50, zoom: 1.08 }, to: { x: pin.x, y: pin.y, zoom: 2.5 }, seconds: 2.4, ai: c.ai, pin,
      })
      show(m, 'Room by room')
    }
  }
  for (const m of props.media) if (m.view_type === 'Photo' && !used.has(m.row)) show(m, 'Room by room')
  for (const m of props.media) if (m.view_type === 'Panorama' && !used.has(m.row)) show(m, 'The view')
  for (const m of props.media) if (m.view_type === 'Video' && !used.has(m.row)) show(m, 'The walkthrough film')
  out.push(...theView('p', 6))
  const last = [...out].reverse().find((s) => s.kind === 'shot')
  out.push({
    key: 'end', kind: 'end', chapter: 'The home', title: props.code, sub: props.line,
    src: (c || b || f)?.src || last?.src, from: WHOLE, to: { x: 50, y: 50, zoom: 1.1 }, seconds: 600, ai: (c || b || f)?.ai,
  })
  return out
})

// The end of the way: what this very home looks out on, by day and then as the evening comes. The picture
// is as wide as a look from one end of the balcony to the other.
function theView(key: string, seconds: number): Scene[] {
  const o = props.outlook
  if (props.sights?.length && photosLead(props.sights, o))
    return props.sights.slice(0, 2).map((s, i) => ({
      key: `${key}-sight-${i}`, kind: 'shot' as const, chapter: 'The view from this side', title: props.view || props.code, sub: `${s.title} · illustration`, src: s.src, ai: s.ai,
      from: { x: i ? 59 : 41, y: 50, zoom: 1.16 }, to: { x: i ? 41 : 59, y: 50, zoom: 1.24 }, seconds: seconds + 1,
    }))
  if (!o) return []
  const turn = { key: `${key}-view`, kind: 'shot' as const, chapter: 'The view from this home', title: props.view || props.code, sub: o.note, ai: !!o.concept }
  const mid: Frame = { x: 50, y: 50, zoom: 1.04 }
  // a view with a skyline in it shows that by day, and comes back to it when its lights are on
  const best = o.x == null || o.x === 50 ? null : { x: o.x, y: 44, zoom: 1.5 }
  return [
    { ...turn, src: o.day, from: best || { x: 30, y: 50, zoom: 1.04 }, to: mid, seconds },
    { ...turn, key: `${key}-evening`, src: o.night, from: mid, to: best || { x: 66, y: 50, zoom: 1.04 }, seconds },
  ]
}

// The same way in, as one shot: every move ends where the next one starts, or goes on through the
// picture into the next.
const video = computed<Scene[]>(() => {
  const out: Scene[] = []
  const b = props.building
  if (props.arrival) out.push({ key: 'v-arrival', kind: 'film', chapter: 'Arriving', title: props.project, src: props.arrival.src, seconds: 12, ai: props.arrival.ai })
  if (b) {
    const mid: Frame = { x: 56, y: 50, zoom: 1.12 }
    const band = b.band?.length ? b.band : null
    // a film that arrives at the building has shown it: the camera goes on up to the level
    if (!props.arrival || !band) out.push({
      key: 'v-building', kind: 'shot', chapter: 'The building', title: props.project, sub: `${b.storeys} storeys · ${b.homes} homes`,
      src: b.src, from: { x: 40, y: 52, zoom: 1 }, to: mid, seconds: 3.6, ai: b.ai,
    })
    if (band) {
      const mean = (i: 0 | 1) => band.reduce((a, p) => a + p[i], 0) / band.length
      out.push({
        key: 'v-level', kind: 'shot', chapter: 'The building', title: props.where,
        src: b.src, from: props.arrival ? { x: 52, y: 52, zoom: 1.3 } : mid, to: { x: mean(0), y: mean(1), zoom: 3 }, seconds: 4.2, ai: b.ai, band, split: !!(props.floor || props.cutaway),
      })
    }
  }
  const f = props.floor
  if (f) {
    const near: Frame = { x: 50, y: 51, zoom: 1.12 }
    out.push({ key: 'v-floor', kind: 'shot', chapter: 'The level', title: f.level, sub: f.wing, src: f.src, from: WHOLE, to: near, seconds: 3.4, ai: f.ai })
    if (f.pin) {
      out.push({
        key: 'v-floor-home', kind: 'shot', chapter: 'The level', title: props.code, sub: `Home ${f.place} of ${f.homes}`,
        src: f.src, from: near, to: { x: f.pin.x, y: f.pin.y, zoom: 3 }, seconds: 3, ai: f.ai, pin: f.pin,
      })
    }
  }
  if (props.flyIn) out.push({ key: 'v-fly-in', kind: 'film', chapter: 'The home', title: props.code, sub: props.line, src: props.flyIn.src, seconds: 12, ai: props.flyIn.ai, settles: true })
  const used = new Set<string>()
  const room = (m: JourneyMedia, chapter: string, title = m.title) => {
    used.add(m.row)
    const side = used.size % 2 ? 44 : 56
    const wide = m.view_type === 'Panorama'
    out.push({
      key: `v-${m.row}`, kind: 'shot', chapter, title, sub: wide ? 'A view from this type of home' : undefined, src: m.url,
      from: wide ? { x: 24, y: 50, zoom: 1.02 } : { x: 50, y: 50, zoom: 1 }, to: wide ? { x: 76, y: 50, zoom: 1.08 } : { x: side, y: 50, zoom: 1.2 },
      seconds: wide ? 5.5 : 3.4, ai: m.ai_generated,
    })
  }
  const walks = props.media.filter((m) => m.view_type === 'Video')
  const walk = () => {
    if (!walks.length) return
    for (const m of walks.splice(0)) out.push({ key: `v-${m.row}`, kind: 'film', chapter: 'Walking through', title: m.title, src: m.url, seconds: 60, ai: m.ai_generated })
    for (const m of props.media) if (m.view_type === 'Photo' && /living|lounge|dining/i.test(m.title)) used.add(m.row)
  }
  const c = props.cutaway
  if (c) {
    let at: Frame = { x: 50, y: 50, zoom: 1.12 }
    out.push({ key: 'v-home', kind: 'shot', chapter: 'The home', title: props.code, sub: props.view || undefined, src: c.src, from: WHOLE, to: at, seconds: 3, ai: c.ai })
    // the walk through the living room comes first: the camera goes down into the living room and the film
    // takes over. The pictures of the same room are not shown again after it.
    if (walks.length) {
      const living = c.pins.find((p) => /living|lounge/i.test(p.label))
      if (living) {
        const to: Frame = { x: living.x, y: living.y, zoom: 2.4 }
        out.push({ key: 'v-into', kind: 'shot', chapter: 'The home', title: living.label, src: c.src, from: at, to, seconds: 2.6, ai: c.ai, pin: living })
        at = to
      }
      walk()
    }
    for (const pin of c.pins) {
      const m = props.media.find((x) => x.row === pin.target)
      if (!m || used.has(m.row) || !['Photo', 'Panorama'].includes(m.view_type)) continue
      const to: Frame = { x: pin.x, y: pin.y, zoom: 2.6 }
      out.push({ key: `v-pin-${pin.target}`, kind: 'shot', chapter: 'Room by room', title: pin.label, src: c.src, from: at, to, seconds: at.zoom > 2 ? 2.8 : 2.2, rise: at.zoom > 2 ? 0.6 : 0, ai: c.ai, pin })
      room(m, 'Room by room', pin.label)
      at = to
    }
  }
  walk()
  for (const m of props.media) if (m.view_type === 'Photo' && !used.has(m.row)) room(m, 'Room by room')
  for (const m of props.media) if (m.view_type === 'Panorama' && !used.has(m.row)) room(m, 'The view')
  out.push(...theView('v', 4.6))
  const last = pictures.value[pictures.value.length - 1]
  return [...out, { ...last, key: 'v-end' }]
})

// ---- the stage and the pictures ---------------------------------------------------------------
const host = ref<HTMLDivElement | null>(null)
const stage = ref({ w: 0, h: 0 })
const sizes = reactive(new Map<string, number>()) // picture → its width over its height
const failed = reactive(new Set<string>())
const cuts = reactive(new Map<string, string>()) // picture → the same without its dark sheet
const grounds = reactive(new Map<string, string | null>()) // picture of the home → the colour of its sheet
const lengths = reactive(new Map<string, number>()) // film → how long it is
const early = new Map<string, HTMLVideoElement>() // films fetched before their turn
// One player for each film, fetched before its turn and then put on the stage itself: a second one would
// wait until the first had fetched the whole film.
function filmOf(src: string) {
  let v = early.get(src)
  if (!v) {
    v = document.createElement('video')
    const made = v
    v.preload = 'auto'
    v.defaultMuted = v.muted = true
    v.playsInline = true
    v.setAttribute('playsinline', '')
    v.onloadedmetadata = () => isFinite(made.duration) && lengths.set(src, made.duration)
    // one that failed is not kept: a later turn asks for it afresh
    v.onerror = () => {
      early.delete(src)
      if (scene.value?.src === src) filmFailed()
    }
    v.src = src
    early.set(src, v)
  }
  return v
}
function learn(s?: Scene) {
  if (s?.kind === 'film' && s.src) filmOf(s.src)
  const src = s?.kind === 'film' ? undefined : s?.src
  if (s?.stands && src && !cuts.has(src)) cutout(src).then((url) => cuts.set(src, url))
  if (s?.sheet && src && !grounds.has(src)) sheetOf(src).then((colour) => grounds.set(src, colour))
  if (!src || sizes.has(src) || failed.has(src)) return
  const img = new Image()
  img.onload = () => sizes.set(src, (img.naturalWidth || 16) / (img.naturalHeight || 9))
  img.onerror = () => failed.add(src)
  img.src = src
}
let observer: ResizeObserver | null = null

// Where the picture sits for a frame: it always covers the stage, and the frame's point is held
// in the middle as far as the picture's edges allow.
// A home on its own dark sheet has no edges to keep to: on a narrow screen it is drawn smaller, so the
// whole home is seen, and the sheet goes on round it.
const ground = computed(() => (props.cutaway && grounds.get(props.cutaway.src)) || null)
function sheetWidth() {
  const { w, h } = stage.value
  return Math.max(w, Math.min((h * 16) / 9, w * 1.5))
}
function place(src: string, frame: Frame) {
  const aspect = sizes.get(src) || 16 / 9
  const { w, h } = stage.value
  const W = w / h > aspect ? w : h * aspect
  const H = w / h > aspect ? w / aspect : h
  const s = frame.zoom
  if (src === props.cutaway?.src && ground.value) {
    const W = sheetWidth()
    const H = W / aspect
    return { W, H, s, tx: w / 2 - (s * W * frame.x) / 100, ty: h / 2 - (s * H * frame.y) / 100 }
  }
  const tx = Math.min(0, Math.max(w - s * W, w / 2 - (s * W * frame.x) / 100))
  const ty = Math.min(0, Math.max(h - s * H, h / 2 - (s * H * frame.y) / 100))
  return { W, H, s, tx, ty }
}

// ---- playing ------------------------------------------------------------------------------------
interface Layer {
  id: number
  scene: number
  leaving: boolean
  /** the frame it stopped on, once it is leaving */
  held: Frame | null
  /** it leaves by opening at this height of the stage (px) */
  cut: number | null
  /** when it began to leave: in the video the camera goes on through it meanwhile */
  left?: number
}
const index = ref(0)
const elapsed = ref(0)
const playing = ref(true)
const layers = ref<Layer[]>([])
const scene = computed(() => scenes.value[index.value])
let seq = 0
let frame = 0
let lastTick = 0
const timers = new Set<number>()
// the film on the stage now: the newest picture is the first of the layers
const films = new Map<number, HTMLVideoElement>()
const theFilm = () => films.get(layers.value[0]?.id ?? -1) || null
// A film starts when it is on the stage and the walkthrough is playing. A browser that will not
// start it (autoplay blocked, low power mode) leaves the walkthrough paused, so Play starts it.
function startFilm(v: HTMLVideoElement | null) {
  if (!v || !playing.value) return
  v.play().catch((e: DOMException) => {
    // stopped or failed for another reason: whoever stopped it, or its error, sees to the rest
    if (e?.name === 'NotAllowedError' && v === theFilm()) playing.value = false
  })
}
// Called by the template each time it draws (with nothing first, then with the film's place again), so
// it only acts on a layer it has not seen; a layer's film is forgotten when the layer goes.
function setFilm(id: number, el: unknown, s?: Scene) {
  if (!el || !s?.src || films.has(id)) return
  const v = filmOf(s.src)
  films.set(id, v)
  v.setAttribute('aria-label', s.title)
  ;(el as HTMLElement).append(v)
  if (v.currentTime) v.currentTime = 0
  if (startAt) v.currentTime = startAt
  startAt = 0
  if (layers.value[0]?.id === id) startFilm(v)
}
// where the film on the stage was last seen, and when it last moved (by the clock, not by frames:
// a slow device draws few frames)
let startAt = 0 // where in the film to begin, when someone moved along the line of time
let filmAt = -1
let movedAt = 0
const filmLength = ref(0)

const ease = (t: number) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2)
function frameOf(s: Scene, t: number): Frame {
  const a = s.from || WHOLE
  const b = s.to || a
  if (reduceMotion) return b
  const u = Math.min(1, Math.max(0, t))
  if (isVideo.value) {
    // never quite at rest at either end, and a steady approach whatever the distance
    const k = s.rise ? ease(u) : 0.45 * u + 0.55 * u * u * (3 - 2 * u)
    const steady = a.zoom * Math.pow(b.zoom / a.zoom, k)
    const zoom = Math.max(1, steady * (1 - (s.rise || 0) * Math.sin(Math.PI * u)))
    // going in, the point aimed at moves evenly on the screen
    const p = !s.rise && Math.abs(b.zoom - a.zoom) > 0.2 ? (1 / a.zoom - 1 / steady) / (1 / a.zoom - 1 / b.zoom) : k
    return { x: a.x + (b.x - a.x) * p, y: a.y + (b.y - a.y) * p, zoom }
  }
  const k = ease(u)
  return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, zoom: a.zoom + (b.zoom - a.zoom) * k }
}
const ready = computed(() => {
  const s = scene.value
  if (!s || s.kind === 'film' || !s.src) return true
  return (sizes.has(s.src) && (!s.stands || cuts.has(s.src)) && (!s.sheet || grounds.has(s.src))) || failed.has(s.src)
})

function go(to: number, forward = true) {
  const list = scenes.value
  if (!list.length) return
  to = Math.min(list.length - 1, Math.max(0, to))
  // the picture on the stage now is the first of the layers; any after it are already leaving
  const top = layers.value[0]
  const old = top ? list[top.scene] : null
  const next = list[to]
  // the same picture carries on (the building, then up to its level): no cut
  const carriesOn = !!top && !!old && !top.leaving && old.kind !== 'film' && next.kind !== 'film' && old.src === next.src && !(old.split && forward)
  if (carriesOn) {
    top.scene = to
  } else {
    if (top && old && !top.leaving) {
      top.held = old.kind === 'film' ? null : frameOf(old, old === scene.value ? elapsed.value / old.seconds : 1)
      const opens = !!old.split && forward && to === top.scene + 1 && !reduceMotion && !!old.src
      if (opens) {
        const p = place(old.src!, old.to || WHOLE)
        top.held = old.to || WHOLE
        top.cut = Math.min(stage.value.h - 8, Math.max(8, p.ty + (p.s * p.H * (old.to?.y ?? 50)) / 100))
      }
      top.leaving = true
      top.left = clock.value
      if (!isVideo.value) films.get(top.id)?.pause()
      const id = top.id
      const timer = window.setTimeout(
        () => {
          timers.delete(timer)
          films.delete(id)
          layers.value = layers.value.filter((l) => l.id !== id)
        },
        opens ? 2600 : isVideo.value ? 1100 : 800,
      )
      timers.add(timer)
    }
    // the new picture lies under the one that is leaving
    layers.value = [{ id: ++seq, scene: to, leaving: false, held: null, cut: null }, ...layers.value]
  }
  index.value = to
  elapsed.value = 0
  filmAt = -1
  movedAt = performance.now()
  filmLength.value = 0
  // someone who asked for less motion starts each film themselves
  if (next.kind === 'film' && reduceMotion) playing.value = false
  learn(list[to])
  learn(list[to + 1])
  learn(list[to + 2])
}

const clock = ref(0)
function tick(now: number) {
  frame = requestAnimationFrame(tick)
  const dt = Math.min(0.1, (now - lastTick) / 1000)
  lastTick = now
  clock.value = now
  const s = scene.value
  if (!s || !playing.value || !ready.value || s.kind === 'end') return
  if (s.kind === 'film') {
    const v = theFilm()
    if (v) {
      elapsed.value = Math.min(s.seconds, v.currentTime)
      if (v.duration && isFinite(v.duration)) filmLength.value = Math.min(v.duration, s.seconds)
    }
    // a film that does not move (it will not load, or the network has stalled) is passed over
    const at = v ? v.currentTime : -1
    if (at !== filmAt) {
      filmAt = at
      movedAt = now
    }
    // the video leaves a film while it still moves, so the two run into each other
    const until = s.settles ? (filmLength.value ? filmLength.value - 0.06 : s.seconds) : isVideo.value && filmLength.value > 3 ? filmLength.value - 1 : s.seconds
    if (elapsed.value >= until || (v && v.ended) || now - movedAt > 6000) go(index.value + 1)
    return
  }
  elapsed.value += dt
  if (elapsed.value < s.seconds) return
  // the picture stays a little longer while the film after it is still coming
  const next = scenes.value[index.value + 1]
  if (next?.kind === 'film' && next.src && elapsed.value < s.seconds + 2.5 && filmOf(next.src).readyState < 3) return
  go(index.value + 1)
}
const progress = (i: number) => {
  if (i < index.value) return 1
  if (i > index.value) return 0
  const s = scene.value
  if (!s || s.kind === 'end') return 1
  if (s.kind === 'film') return filmLength.value ? Math.min(1, elapsed.value / filmLength.value) : 0
  return Math.min(1, elapsed.value / s.seconds)
}

// ---- the video's one line of time ------------------------------------------------------------
const long = (s: Scene) => (s.kind === 'end' ? 0 : s.kind === 'film' ? Math.min(s.seconds, Math.max(1, (lengths.get(s.src!) || 11) - (s.settles ? 0 : 1))) : s.seconds)
const starts = computed(() => {
  let at = 0
  return scenes.value.map((s) => {
    const own = at
    at += long(s)
    return own
  })
})
const total = computed(() => scenes.value.reduce((a, s) => a + long(s), 0) || 1)
const now = computed(() => (scene.value ? Math.min(total.value, (starts.value[index.value] || 0) + (scene.value.kind === 'end' ? 0 : Math.min(elapsed.value, long(scene.value)))) : 0))
const clockText = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
function seek(to: number) {
  const at = Math.min(total.value - 0.3, Math.max(0, to))
  let i = starts.value.length - 1
  while (i > 0 && (starts.value[i] > at || !long(scenes.value[i]))) i--
  let into = at - starts.value[i]
  // the last moment of a film is over before its picture arrives: go on to what follows it
  if (scenes.value[i].kind === 'film' && long(scenes.value[i]) - into < 1.5 && i < scenes.value.length - 1) {
    i++
    into = 0
  }
  if (i !== index.value) {
    startAt = scenes.value[i].kind === 'film' ? into : 0
    go(i, false)
  } else if (scenes.value[i].kind === 'film' && theFilm()) theFilm()!.currentTime = into
  elapsed.value = into
  did()
}
let dragging = false
function along(e: PointerEvent) {
  const box = (e.currentTarget as HTMLElement).getBoundingClientRect()
  seek(((e.clientX - box.left - 12) / (box.width - 24)) * total.value)
}
function grab(e: PointerEvent) {
  dragging = true
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  along(e)
}
// a click on the video itself plays or pauses it, as on any video
function tap(e: MouseEvent) {
  if (!isVideo.value || scene.value?.kind === 'end' || (e.target as HTMLElement).closest('button, [role="slider"]')) return
  toggle()
}

function pause() {
  playing.value = false
  // one that is still leaving, too
  for (const v of films.values()) v.pause()
}
function toggle() {
  if (scene.value?.kind === 'end') return replay()
  if (playing.value) return pause()
  playing.value = true
  movedAt = performance.now()
  startFilm(theFilm())
}
function replay() {
  for (const t of timers) clearTimeout(t)
  timers.clear()
  layers.value = []
  for (const v of films.values()) v.pause()
  films.clear()
  playing.value = true
  go(0)
  did()
}
const step = (by: number) => {
  go(index.value + by, by > 0)
  did()
}

// ---- on a big screen: it plays by itself, and is set right each time the phone does something --------
const walk = ref('')
mirrored('walk', walk)
let doings = 0
/** what someone did here, for the screen: how many times, which version, where and whether it plays */
function did() {
  if (big.role === 'phone') walk.value = [++doings, mode.value, index.value, elapsed.value.toFixed(1), playing.value ? 1 : 0].join()
}
watch([playing, mode], () => nextTick(did), { immediate: true })
let heard = ''
watch(walk, (at) => {
  if (big.role !== 'screen' || !at || at === heard) return
  heard = at
  const [, how, i, into, plays] = at.split(',')
  if (how !== mode.value) mode.value = how as 'video' | 'pictures'
  nextTick(() => {
    // a moment behind on the same scene is how it should be: only a jump is followed
    if (+i !== index.value || Math.abs(+into - elapsed.value) > 2.5) {
      startAt = +into
      if (+i !== index.value) go(+i, +i > index.value)
      else if (theFilm()) theFilm()!.currentTime = +into
      elapsed.value = +into
    }
    if (!!+plays !== playing.value) toggle()
  })
})
function key(e: KeyboardEvent) {
  if (e.key === ' ' || e.key === 'k') {
    // Space on one of the buttons inside presses that button, not Play
    if (e.target !== e.currentTarget) return
    e.preventDefault()
    toggle()
  } else if (e.key === 'ArrowRight') step(1)
  else if (e.key === 'ArrowLeft') step(-1)
}
// a film that cannot play is passed over
const filmFailed = () => scene.value?.kind === 'film' && go(index.value + 1)

// the film that comes down to the home is drawn as large as the picture it hands over to
function filmStyle(layer: Layer) {
  if (!scenes.value[layer.scene]?.sheet || !ground.value) return undefined
  const W = sheetWidth()
  const H = (W * 9) / 16
  const { w, h } = stage.value
  return { position: 'absolute' as const, width: `${W}px`, height: `${H}px`, maxWidth: 'none', left: `${(w - W) / 2}px`, top: `${(h - H) / 2}px` }
}
function layerStyle(layer: Layer) {
  const s = scenes.value[layer.scene]
  if (!s?.src || s.kind === 'film') return {}
  let f = layer.held || (layer.scene === index.value ? frameOf(s, elapsed.value / s.seconds) : s.from || WHOLE)
  // the camera goes on through the picture it is leaving
  if (isVideo.value && layer.leaving && layer.held && layer.cut === null && !reduceMotion) {
    f = { ...f, zoom: f.zoom * Math.exp(0.42 * Math.min(1, Math.max(0, (clock.value - (layer.left || 0)) / 1050))) }
  }
  const p = place(s.src, f)
  return {
    width: `${p.W}px`,
    height: `${p.H}px`,
    transform: `translate3d(${p.tx}px, ${p.ty}px, 0) scale(${p.s})`,
    '--unzoom': String(1 / p.s),
  }
}
// The surroundings behind a picture that stands in them: the side the home looks out on, turning a
// little as the camera goes in.
function aroundStyle(layer: Layer) {
  const s = scenes.value[layer.scene]
  if (!s?.stands || !props.around) return undefined
  const zoom = layer.held?.zoom || (layer.scene === index.value ? frameOf(s, elapsed.value / s.seconds).zoom : 1)
  const x = (sideFor(props.around, props.view) || props.around.sides[0] || { x: 0 }).x
  const tall = stage.value.h * 1.15
  const wide = tall * 6
  return {
    backgroundImage: `url("${props.around.src}")`,
    backgroundSize: `${wide}px ${tall}px`,
    backgroundPosition: `${stage.value.w / 2 - (wide * x) / 100}px 100%`,
    transform: `scale(${1 + (zoom - 1) * 0.12})`,
  }
}
// The two parts of a picture that opens: above the level and below it. A picture that only
// fades is one part.
const opens = computed(() => new Set(scenes.value.filter((s) => s.split && s.src).map((s) => s.src!)))
const parts = (layer: Layer) => (opens.value.has(scenes.value[layer.scene]?.src || '') ? (['top', 'bottom'] as const) : (['whole'] as const))
function partStyle(layer: Layer, part: 'top' | 'bottom' | 'whole') {
  if (part === 'whole') return {}
  // until it opens, the two parts meet at the middle of the stage: one picture to the eye
  const cut = layer.cut ?? stage.value.h / 2
  const open = layer.cut !== null
  if (part === 'top') {
    return { clipPath: `inset(0 0 ${Math.max(0, stage.value.h - cut - 0.5)}px 0)`, transform: open ? `translate3d(0, ${-cut - 6}px, 0)` : undefined }
  }
  return { clipPath: `inset(${cut}px 0 0 0)`, transform: open ? `translate3d(0, ${stage.value.h - cut + 6}px, 0)` : undefined }
}

onMounted(() => {
  observer = new ResizeObserver(() => {
    const el = host.value
    if (el) stage.value = { w: el.clientWidth, h: el.clientHeight }
  })
  if (host.value) {
    observer.observe(host.value)
    stage.value = { w: host.value.clientWidth, h: host.value.clientHeight }
  }
  if (props.cutaway) learn({ key: '', kind: 'shot', chapter: '', title: '', seconds: 0, src: props.cutaway.src, sheet: true })
  go(0)
  lastTick = performance.now()
  frame = requestAnimationFrame(tick)
})
onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  // stop fetching what will not be seen
  for (const v of early.values()) {
    v.pause()
    v.onerror = null
    v.removeAttribute('src')
    v.load()
  }
  observer?.disconnect()
  for (const t of timers) clearTimeout(t)
})
// another home, or other pictures for this one: the film starts again
watch(() => [props.code, scenes.value.map((s) => s.key).join('|')].join('#'), replay)
// the tab is hidden, or the phone locked: wait. The end card stays where it is.
const hidden = () => {
  if (document.hidden && playing.value && scene.value?.kind !== 'end') pause()
}
document.addEventListener('visibilitychange', hidden)
onBeforeUnmount(() => document.removeEventListener('visibilitychange', hidden))
</script>

<template>
  <div
    ref="host"
    class="po-journey"
    :class="{ 'is-video': isVideo }"
    tabindex="0"
    role="group"
    :aria-label="`Walkthrough of ${code}: ${scenes.length} scenes, from the building to its rooms`"
    @keydown="key"
    @click="tap"
  >
    <div
      v-for="layer in layers"
      :key="layer.id"
      class="po-journey-layer"
      :class="{ 'is-leaving': layer.leaving, 'is-opening': layer.cut !== null }"
      :style="scenes[layer.scene]?.sheet && ground ? { background: ground } : undefined"
    >
      <template v-if="scenes[layer.scene]?.kind === 'film'">
        <div
          :ref="(el) => setFilm(layer.id, el, scenes[layer.scene])"
          class="po-journey-film size-full"
          :class="{ 'is-sheet': scenes[layer.scene].sheet && ground }"
          :style="filmStyle(layer)"
        />
      </template>
      <template v-else-if="scenes[layer.scene]?.src">
        <div v-if="scenes[layer.scene].stands" class="po-journey-around" :style="aroundStyle(layer)" aria-hidden="true" />
        <div v-for="part in parts(layer)" :key="part === 'bottom' ? 'b' : 'a'" class="po-journey-part" :style="partStyle(layer, part)">
          <div class="po-journey-pic" :class="{ 'is-sheet': scenes[layer.scene].sheet && ground, 'is-ready': sizes.has(scenes[layer.scene].src!) && (!scenes[layer.scene].stands || cuts.has(scenes[layer.scene].src!)) }" :style="layerStyle(layer)">
            <img :src="(scenes[layer.scene].stands && cuts.get(scenes[layer.scene].src!)) || scenes[layer.scene].src" alt="" draggable="false" />
            <svg v-if="scenes[layer.scene].band" viewBox="0 0 100 100" preserveAspectRatio="none" class="po-journey-band" aria-hidden="true">
              <polygon :points="scenes[layer.scene].band!.map((p) => p.join(',')).join(' ')" />
            </svg>
            <span
              v-if="scenes[layer.scene].pin"
              class="po-journey-pin"
              :style="{ left: scenes[layer.scene].pin!.x + '%', top: scenes[layer.scene].pin!.y + '%' }"
              aria-hidden="true"
            />
          </div>
        </div>
      </template>
    </div>

    <div class="po-journey-shade" aria-hidden="true" />

    <!-- where the film is -->
    <div
      v-if="isVideo"
      class="po-journey-line"
      role="slider"
      tabindex="0"
      aria-label="Where the video is"
      aria-valuemin="0"
      :aria-valuemax="Math.round(total)"
      :aria-valuenow="Math.round(now)"
      :aria-valuetext="`${clockText(now)} of ${clockText(total)}`"
      @pointerdown="grab"
      @pointermove="dragging && along($event)"
      @pointerup="dragging = false"
      @pointercancel="dragging = false"
      @keydown.left.stop.prevent="seek(now - 5)"
      @keydown.right.stop.prevent="seek(now + 5)"
    >
      <i :style="{ transform: `scaleX(${now / total})` }" />
    </div>
    <div v-else class="po-journey-bars" aria-hidden="true">
      <span v-for="(s, i) in scenes" :key="s.key" class="po-journey-bar"><i :style="{ transform: `scaleX(${progress(i)})` }" /></span>
    </div>
    <span v-if="scene?.ai" class="po-ai-tag po-journey-ai"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>

    <div v-show="scene?.kind !== 'end'" class="po-journey-modes" role="group" aria-label="Version of the walkthrough">
      <button type="button" :aria-pressed="isVideo" @click="setMode('video')"><span class="lucide-clapperboard size-4" aria-hidden="true" /> Video</button>
      <button type="button" :aria-pressed="!isVideo" @click="setMode('pictures')"><span class="lucide-images size-4" aria-hidden="true" /> Pictures</button>
    </div>

    <div v-if="!ready" class="po-journey-wait" role="status">Loading the next picture…</div>

    <div class="sr-only" aria-live="polite">{{ scene ? `${scene.chapter}: ${scene.title}` : '' }}</div>
    <Transition name="po-fade" mode="out-in">
      <div v-if="scene && scene.kind !== 'end'" :key="isVideo ? scene.chapter + scene.title : scene.key" class="po-journey-caption">
        <div class="po-journey-chapter">{{ scene.chapter }}</div>
        <div class="po-journey-title">{{ scene.title }}</div>
        <div v-if="scene.sub" class="po-journey-sub">{{ scene.sub }}</div>
      </div>
    </Transition>

    <!-- the end: the home, and what to do next -->
    <Transition name="po-fade">
      <div v-if="scene?.kind === 'end'" class="po-journey-end">
        <div class="po-journey-chapter">{{ where }}</div>
        <div class="po-journey-endcode">{{ code }}</div>
        <div class="po-journey-sub">{{ [line, view].filter(Boolean).join(' · ') }}</div>
        <div v-if="price" class="po-journey-price">{{ price }}<span v-if="demoPrice" class="po-demo ml-2 align-middle">Demo price</span></div>
        <div class="po-journey-status">{{ status }}</div>
        <span v-if="sample" class="po-sample-tag mt-2">Sample data</span>
        <div class="mt-4 flex flex-wrap justify-center gap-2">
          <button type="button" class="po-journey-btn" @click="replay"><span class="lucide-rotate-ccw size-4" aria-hidden="true" /> Watch again</button>
          <button type="button" class="po-journey-btn" @click="emit('explore')"><span class="lucide-house size-4" aria-hidden="true" /> Explore the home</button>
          <button v-if="canBook" type="button" class="po-journey-btn is-gold" @click="emit('book')">
            <span class="lucide-calendar-check size-4" aria-hidden="true" /> Book a viewing
          </button>
        </div>
      </div>
    </Transition>

    <div v-if="scene?.kind !== 'end'" class="po-journey-controls">
      <button type="button" class="po-journey-ctl" aria-label="Previous scene" :disabled="index === 0" @click="step(-1)">
        <span class="lucide-skip-back size-5" aria-hidden="true" />
      </button>
      <button type="button" class="po-journey-ctl is-main" :aria-label="playing ? 'Pause the walkthrough' : 'Play the walkthrough'" @click="toggle">
        <span :class="playing ? 'lucide-pause' : 'lucide-play'" class="size-5" aria-hidden="true" />
      </button>
      <button type="button" class="po-journey-ctl" aria-label="Next scene" @click="step(1)">
        <span class="lucide-skip-forward size-5" aria-hidden="true" />
      </button>
      <span v-if="isVideo" class="po-journey-time">{{ clockText(now) }} / {{ clockText(total) }}</span>
    </div>
  </div>
</template>
