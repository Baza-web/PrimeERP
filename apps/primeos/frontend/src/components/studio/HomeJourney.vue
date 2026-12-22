<script setup lang="ts">
// The walkthrough of one home, from the street to its last room, as one film made of what the
// project already has: the building's picture, the move up to the level, the building opening at
// that level, the home on its floor, the home from above, each of its rooms, its view and its
// walkthrough film. Nothing is invented here: a part the project has no picture for is left out.
// It plays by itself and can be paused, stepped and played again.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'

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
  canBook?: boolean
  building?: { src: string; ai?: boolean; band?: [number, number][] | null; storeys: number; homes: number } | null
  floor?: { src: string; ai?: boolean; pin?: { x: number; y: number } | null; homes: number; place: number; level: string; wing?: string } | null
  cutaway?: { src: string; ai?: boolean; pins: JourneyPin[] } | null
  flyIn?: { src: string; ai?: boolean } | null
  media: JourneyMedia[]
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
}

const WHOLE: Frame = { x: 50, y: 50, zoom: 1 }
const scenes = computed<Scene[]>(() => {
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
    out.push({ key: 'fly-in', kind: 'film', chapter: 'The home', title: `Arriving at ${props.code}`, sub: props.line, src: props.flyIn.src, seconds: 30, ai: props.flyIn.ai })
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
  const last = [...out].reverse().find((s) => s.kind === 'shot')
  out.push({
    key: 'end', kind: 'end', chapter: 'The home', title: props.code, sub: props.line,
    src: (c || b || f)?.src || last?.src, from: WHOLE, to: { x: 50, y: 50, zoom: 1.1 }, seconds: 600, ai: (c || b || f)?.ai,
  })
  return out
})

// ---- the stage and the pictures ---------------------------------------------------------------
const host = ref<HTMLDivElement | null>(null)
const stage = ref({ w: 0, h: 0 })
const sizes = reactive(new Map<string, number>()) // picture → its width over its height
const failed = reactive(new Set<string>())
function learn(s?: Scene) {
  const src = s?.kind === 'film' ? undefined : s?.src
  if (!src || sizes.has(src) || failed.has(src)) return
  const img = new Image()
  img.onload = () => sizes.set(src, (img.naturalWidth || 16) / (img.naturalHeight || 9))
  img.onerror = () => failed.add(src)
  img.src = src
}
let observer: ResizeObserver | null = null

// Where the picture sits for a frame: it always covers the stage, and the frame's point is held
// in the middle as far as the picture's edges allow.
function place(src: string, frame: Frame) {
  const aspect = sizes.get(src) || 16 / 9
  const { w, h } = stage.value
  const W = w / h > aspect ? w : h * aspect
  const H = w / h > aspect ? w / aspect : h
  const s = frame.zoom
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
  v.play().catch(() => {
    if (v === theFilm()) playing.value = false
  })
}
// Called by the template each time it draws (with nothing first, then with the film again), so
// it only acts on a film it has not seen; a layer's film is forgotten when the layer goes.
function setFilm(id: number, el: unknown) {
  const v = el as HTMLVideoElement | null
  if (!v || films.get(id) === v) return
  films.set(id, v)
  if (layers.value[0]?.id === id) startFilm(v)
}
// where the film on the stage was last seen, and when it last moved (by the clock, not by frames:
// a slow device draws few frames)
let filmAt = -1
let movedAt = 0
const filmLength = ref(0)

const ease = (t: number) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2)
function frameOf(s: Scene, t: number): Frame {
  const a = s.from || WHOLE
  const b = s.to || a
  if (reduceMotion) return b
  const k = ease(Math.min(1, Math.max(0, t)))
  return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, zoom: a.zoom + (b.zoom - a.zoom) * k }
}
const ready = computed(() => {
  const s = scene.value
  if (!s || s.kind === 'film' || !s.src) return true
  return sizes.has(s.src) || failed.has(s.src)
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
      films.get(top.id)?.pause()
      const id = top.id
      const timer = window.setTimeout(
        () => {
          timers.delete(timer)
          films.delete(id)
          layers.value = layers.value.filter((l) => l.id !== id)
        },
        opens ? 2600 : 800,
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

function tick(now: number) {
  frame = requestAnimationFrame(tick)
  const dt = Math.min(0.1, (now - lastTick) / 1000)
  lastTick = now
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
    if (elapsed.value >= s.seconds || (v && v.ended) || now - movedAt > 6000) go(index.value + 1)
    return
  }
  elapsed.value += dt
  if (elapsed.value >= s.seconds) go(index.value + 1)
}
const progress = (i: number) => {
  if (i < index.value) return 1
  if (i > index.value) return 0
  const s = scene.value
  if (!s || s.kind === 'end') return 1
  if (s.kind === 'film') return filmLength.value ? Math.min(1, elapsed.value / filmLength.value) : 0
  return Math.min(1, elapsed.value / s.seconds)
}

function pause() {
  playing.value = false
  theFilm()?.pause()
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
  films.clear()
  playing.value = true
  go(0)
}
const step = (by: number) => go(index.value + by, by > 0)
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

function layerStyle(layer: Layer) {
  const s = scenes.value[layer.scene]
  if (!s?.src || s.kind === 'film') return {}
  const f = layer.held || (layer.scene === index.value ? frameOf(s, elapsed.value / s.seconds) : s.from || WHOLE)
  const p = place(s.src, f)
  return {
    width: `${p.W}px`,
    height: `${p.H}px`,
    transform: `translate3d(${p.tx}px, ${p.ty}px, 0) scale(${p.s})`,
    '--unzoom': String(1 / p.s),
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
  go(0)
  lastTick = performance.now()
  frame = requestAnimationFrame(tick)
})
onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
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
    tabindex="0"
    role="group"
    :aria-label="`Walkthrough of ${code}: ${scenes.length} scenes, from the building to its rooms`"
    @keydown="key"
  >
    <div
      v-for="layer in layers"
      :key="layer.id"
      class="po-journey-layer"
      :class="{ 'is-leaving': layer.leaving, 'is-opening': layer.cut !== null }"
    >
      <template v-if="scenes[layer.scene]?.kind === 'film'">
        <video
          :ref="(el) => setFilm(layer.id, el)"
          :src="scenes[layer.scene].src"
          class="size-full object-cover"
          playsinline
          muted
          preload="auto"
          :aria-label="scenes[layer.scene].title"
          @error="filmFailed"
        />
      </template>
      <template v-else-if="scenes[layer.scene]?.src">
        <div v-for="part in parts(layer)" :key="part === 'bottom' ? 'b' : 'a'" class="po-journey-part" :style="partStyle(layer, part)">
          <div class="po-journey-pic" :class="{ 'is-ready': sizes.has(scenes[layer.scene].src!) }" :style="layerStyle(layer)">
            <img :src="scenes[layer.scene].src" alt="" draggable="false" />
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
    <div class="po-journey-bars" aria-hidden="true">
      <span v-for="(s, i) in scenes" :key="s.key" class="po-journey-bar"><i :style="{ transform: `scaleX(${progress(i)})` }" /></span>
    </div>
    <span v-if="scene?.ai" class="po-ai-tag po-journey-ai"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> AI concept visual</span>

    <div v-if="!ready" class="po-journey-wait" role="status">Loading the next picture…</div>

    <div class="sr-only" aria-live="polite">{{ scene ? `${scene.chapter}: ${scene.title}` : '' }}</div>
    <Transition name="po-fade" mode="out-in">
      <div v-if="scene && scene.kind !== 'end'" :key="scene.key" class="po-journey-caption">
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
        <div v-if="price" class="po-journey-price">{{ price }}</div>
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
    </div>
  </div>
</template>
