<script lang="ts">
// Fly-ins already shown on this visit: coming back from a room goes straight to the picture.
const flown = new Set<string>()
</script>

<script setup lang="ts">
// The home from above: a cutaway picture of the apartment type with its roof lifted off and a pin
// on each room. A pin opens that room's photo, view, 360° view or film. When the type has a fly-in
// film (the camera travelling from the tower down onto the cutaway), it plays first and hands over
// to the picture; people who ask for reduced motion go straight to the picture.
// The same viewer shows a whole floor from above, with a pin on each home coloured by its status.
// When the picture also comes at night, a slider fades from day to night.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { cutout, sheetOf } from './cutout'
import AroundView from './AroundView.vue'
import type { Around } from './around'
import { big, mirrored } from './bigScreen'

export interface RoomPin {
  x: number
  y: number
  label: string
  target: string
  // a home on a floor: its status, which colours the pin
  tone?: string
}
export interface PinTarget {
  row: string
  title: string
  view_type: string
}

const props = defineProps<{
  src: string
  title: string
  pins: RoomPin[]
  flyIn?: string | null
  targets: PinTarget[]
  editing?: boolean
  nightSrc?: string | null
  // what the pins are, for the list under the picture: Rooms or Homes
  listLabel?: string
  // a short stage: the pins on the picture are enough, without the same list under it
  compact?: boolean
  // what is around the building: the picture stands in it instead of on a dark sheet
  around?: Around | null
  // a home, on its own dark sheet, which is carried on to the edges of the stage
  ownSheet?: boolean
  // the view of the home shown (or of each home, by pin target), to turn the surroundings to
  view?: string | null
  views?: Record<string, string | null>
  // a picture as tall as it is wide: a home with its floors standing over each other
  square?: boolean
}>()
const emit = defineEmits<{ open: [target: string]; save: [pins: RoomPin[]]; cancel: [] }>()

// The list under the picture is as tall as its rooms are many; on a phone the picture (and the
// film before it) is kept above the list, so the list never lies over the home.
const bar = ref<HTMLElement | null>(null)
const barHeight = ref(0)
const frame = ref<HTMLElement | null>(null)
const frameWidth = ref(900)
let watchBar: ResizeObserver | null = null
onMounted(() => {
  if (!bar.value || typeof ResizeObserver === 'undefined') return
  watchBar = new ResizeObserver(() => {
    barHeight.value = Math.round(bar.value?.offsetHeight || 0)
    frameWidth.value = frame.value?.offsetWidth || frameWidth.value
  })
  if (frame.value) watchBar.observe(frame.value)
  watchBar.observe(bar.value)
})
onBeforeUnmount(() => watchBar?.disconnect())

const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

// ---- the fly-in, then the picture -----------------------------------------------------------
const firstTime = (url?: string | null) => !!url && !reduceMotion && !flown.has(url)
const phase = ref<'film' | 'picture'>(firstTime(props.flyIn) ? 'film' : 'picture')
if (phase.value === 'film') flown.add(props.flyIn!)
// the film ends on the picture itself, so the picture is simply there
const landed = ref(false)
const film = ref<HTMLVideoElement | null>(null)
function toPicture() {
  landed.value = true
  phase.value = 'picture'
}
function replay() {
  if (!props.flyIn) return
  phase.value = 'film'
  nextTick(() => {
    if (!film.value) return
    film.value.currentTime = 0
    film.value.play().catch(toPicture)
  })
}
watch(
  () => [props.src, props.flyIn],
  () => {
    phase.value = firstTime(props.flyIn) ? 'film' : 'picture'
    if (phase.value === 'film') flown.add(props.flyIn!)
    zoom.value = null
    landed.value = false
  },
)

const night = ref(0) // 0 day, 100 night
mirrored('night', night, true)

// ---- the picture without its dark sheet, to stand in the surroundings -----------------------
const dayGround = ref<string | null>(null)
const nightGround = ref<string | null>(null)
// the sheet round the home darkens with its picture as the day goes
const ground = computed(() => {
  if (!dayGround.value || !nightGround.value || !night.value) return dayGround.value
  const [a, b] = [dayGround.value, nightGround.value].map((c) => c.match(/\d+/g)!.map(Number))
  return `rgb(${a.map((v, i) => Math.round(v + ((b[i] - v) * night.value) / 100)).join(', ')})`
})
const cut = ref<{ day: string; night: string | null } | null>(null)
watch(
  () => [props.src, props.nightSrc],
  async () => {
    cut.value = null
    dayGround.value = nightGround.value = null
    if (props.ownSheet) {
      const { src, nightSrc: dark } = props
      const [light, dim] = await Promise.all([sheetOf(src), dark ? sheetOf(dark) : Promise.resolve(null)])
      if (props.src !== src) return // another floor was chosen meanwhile
      dayGround.value = light
      nightGround.value = dim
      cut.value = { day: props.src, night: props.nightSrc || null }
      return
    }
    const [day, dark] = await Promise.all([cutout(props.src), props.nightSrc ? cutout(props.nightSrc) : Promise.resolve(null)])
    cut.value = { day, night: dark }
  },
  { immediate: true },
)
// a picture that is a whole scene of its own covers the surroundings, as it always did
const stands = computed(() => !!cut.value && cut.value.day !== props.src)
const turn = computed(() => (zoom.value && props.views?.[zoom.value.target]) || pointed.value || props.view || null)
const pointed = ref<string | null>(null)
const point = (pin: RoomPin | null) => (pointed.value = (pin && props.views?.[pin.target]) || null)

// ---- day to night ------------------------------------------------------------------------------
watch(
  () => props.nightSrc,
  () => (night.value = 0),
)
const dusk = computed(() => (night.value < 34 ? 'Day' : night.value < 67 ? 'Dusk' : 'Night'))

// ---- going into a room: the camera dives into the pin, then the room opens -------------------
// Slowly, and everything but the room chosen goes dark.
const DIVE_MS = 1500
const zoom = ref<RoomPin | null>(null)
let timer: number | undefined
function enter(pin: RoomPin) {
  if (props.editing || zoom.value) return
  if (reduceMotion) return emit('open', pin.target)
  zoom.value = pin
  timer = window.setTimeout(() => {
    emit('open', pin.target)
    // still here when that room has no picture: come back out
    nextTick(() => (zoom.value = null))
  }, DIVE_MS)
}
onBeforeUnmount(() => window.clearTimeout(timer))
// a big screen goes into the room together with the phone
const dive = ref('')
mirrored('dive', dive)
watch(zoom, (pin) => (dive.value = pin?.target || ''))
watch(dive, (target) => {
  const pin = big.role === 'screen' && target && !zoom.value ? props.pins.find((p) => p.target === target) : null
  if (pin && phase.value === 'picture') enter(pin)
})

// The spotlight reaches past the picture by 60% on every side, so a point of the picture is
// somewhere else, in percent, on the spotlight.
const spotAt = (v: number) => (60 + v) / 2.2
const pictureStyle = computed(() =>
  zoom.value ? { transformOrigin: `${zoom.value.x}% ${zoom.value.y}%`, transform: 'scale(3.1)' } : {},
)

// ---- placing pins (for whoever may edit the apartment type) ----------------------------------
const draft = ref<RoomPin[]>([])
const chosen = ref('')
watch(
  () => props.editing,
  (on) => {
    if (on) {
      draft.value = props.pins.map((p) => ({ ...p }))
      chosen.value = props.targets[0]?.row || ''
      phase.value = 'picture'
    }
  },
  { immediate: true },
)
const shown = computed(() => (props.editing ? draft.value : props.pins))
// Where the name of each pin goes, so no name lies on another pin or name: right of its pin, left of it, or
// only when the pin is pointed at (every room is in the list under the picture as well). In percent of the
// picture, which is at most reckoned 900 wide: the picture of a whole home is square and far narrower.
const nameAt = computed(() => {
  const dots = shown.value.map((p) => ({ x0: p.x - 1.4, x1: p.x + 1.4, y0: p.y - 2.4, y1: p.y + 2.4 }))
  const taken = [...dots]
  return shown.value.map((p, i) => {
    if (props.editing) return ''
    const wide = (p.label.length * 7.4 + 26) / (Math.min(900, frameWidth.value) / 100)
    for (const [side, x0] of [['', p.x + 1.7], ['is-left', p.x - 1.7 - wide]] as const) {
      const box = { x0, x1: x0 + wide, y0: p.y - 3, y1: p.y + 3 }
      if (box.x0 < 0.5 || box.x1 > 99.5) continue // it would be cut off at the edge of the picture
      if (taken.some((t, n) => n !== i && box.x0 < t.x1 && box.x1 > t.x0 && box.y0 < t.y1 && box.y1 > t.y0)) continue
      taken.push(box)
      return side
    }
    return 'is-quiet'
  })
})
const titleOf = (row: string) => props.targets.find((t) => t.row === row)?.title || ''

function place(event: MouseEvent) {
  if (!props.editing || !chosen.value) return
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const x = ((event.clientX - box.left) / box.width) * 100
  const y = ((event.clientY - box.top) / box.height) * 100
  draft.value.push({ x: Math.round(x * 100) / 100, y: Math.round(y * 100) / 100, label: titleOf(chosen.value), target: chosen.value })
}
</script>

<template>
  <div class="po-cutaway" :class="{ 'is-standing': stands, 'is-compact': compact, 'is-sheet': ground, 'is-square': square }" :style="{ '--po-bar': `${barHeight}px`, ...(ground ? { background: ground } : {}) }">
    <AroundView v-if="phase === 'picture' && !ownSheet" class="po-cutaway-around" :around="around || null" :turn="turn" :quiet="editing" :style="{ '--po-dark': night / 100 }" />
    <!-- the fly-in film -->
    <Transition name="po-fade">
      <div v-if="phase === 'film' && flyIn" class="po-cutaway-film">
        <div class="po-cutaway-frame is-ready"><div class="po-cutaway-picture"><video
          ref="film"
          :src="flyIn"
          class="size-full object-cover"
          autoplay
          muted
          playsinline
          :aria-label="`Flying in to ${title}`"
          @ended="toPicture"
          @error="toPicture"
        /></div></div>
        <button type="button" class="po-cutaway-skip" @click="toPicture">
          Skip <span class="lucide-chevrons-right size-4" aria-hidden="true" />
        </button>
      </div>
    </Transition>

    <!-- the picture and its pins -->
    <div v-show="phase === 'picture'" ref="frame" class="po-cutaway-frame" :class="{ 'po-cutaway-rise': !reduceMotion && !editing && !landed, 'is-ready': cut }">
      <div
        class="po-cutaway-picture"
        :class="{ 'po-cutaway-placing': editing, 'is-diving': zoom }"
        :style="pictureStyle"
        @click="place"
      >
        <div v-if="stands" class="po-cutaway-shade" aria-hidden="true" />
        <img :src="cut?.day || src" :alt="title" class="size-full object-cover" draggable="false" />
        <img
          v-if="nightSrc"
          :src="cut?.night || nightSrc"
          alt=""
          aria-hidden="true"
          class="po-cutaway-night size-full object-cover"
          :style="{ opacity: night / 100 }"
          draggable="false"
        />
        <div
          class="po-cutaway-spot"
          :class="{ 'is-on': zoom }"
          :style="zoom ? { background: `radial-gradient(circle at ${spotAt(zoom.x)}% ${spotAt(zoom.y)}%, transparent 4%, rgba(5, 8, 28, 0.82) 13%)` } : undefined"
          aria-hidden="true"
        />
        <template v-for="(pin, i) in shown" :key="`${pin.target}-${i}`">
          <button
            type="button"
            class="po-pin"
            :class="pin.tone ? ['po-pin-compact', `po-pin-${pin.tone.toLowerCase().replace(/\s+/g, '-')}`] : nameAt[i]"
            :style="{ left: `${pin.x}%`, top: `${pin.y}%`, animationDelay: reduceMotion ? '0s' : `${0.9 + i * 0.12}s` }"
            :aria-label="editing ? `Remove the ${pin.label} pin` : pin.tone ? `${pin.label}, ${pin.tone}` : `Go into the ${pin.label}`"
            @pointerenter="point(pin)"
            @pointerleave="point(null)"
            @click.stop="editing ? draft.splice(i, 1) : enter(pin)"
          >
            <span class="po-pin-dot" aria-hidden="true"><span class="po-pin-num">{{ i + 1 }}</span></span>
            <span class="po-pin-label">{{ pin.label }}<span v-if="editing" class="lucide-x ml-1 size-3.5" aria-hidden="true" /></span>
          </button>
        </template>
      </div>
    </div>

    <!-- below the picture: every room as a plain list, and the controls -->
    <div ref="bar" class="po-cutaway-bar" :class="{ invisible: phase !== 'picture' }">
      <template v-if="!editing">
        <div v-if="!compact && !square" class="flex flex-wrap gap-1.5" role="list" :aria-label="listLabel || 'Rooms'">
          <button
            v-for="(pin, i) in pins"
            :key="i"
            type="button"
            role="listitem"
            class="po-cutaway-room"
            :class="pin.tone ? ['po-cutaway-home', `po-pin-${pin.tone.toLowerCase().replace(/\s+/g, '-')}`] : ''"
            @click="enter(pin)"
          >
            <span class="po-cutaway-num" aria-hidden="true">{{ i + 1 }}</span>{{ pin.label }}
          </button>
        </div>
        <div v-if="nightSrc" class="po-daynight">
          <span class="lucide-sun size-4" aria-hidden="true" />
          <label for="po-daynight" class="sr-only">Day to night</label>
          <input id="po-daynight" v-model.number="night" type="range" min="0" max="100" step="1" :aria-valuetext="dusk" />
          <span class="lucide-moon size-4" aria-hidden="true" />
        </div>
        <button v-if="flyIn && !reduceMotion" type="button" class="po-cutaway-room" @click="replay">
          <span class="lucide-rotate-ccw size-3.5" aria-hidden="true" /> Fly in again
        </button>
      </template>
      <template v-else>
        <label class="flex items-center gap-2 text-sm">
          <span class="text-indigo-100">Click the picture to pin</span>
          <select v-model="chosen" class="po-input !w-auto !py-1 text-gray-900" aria-label="Room the next pin opens">
            <option v-for="t in targets" :key="t.row" :value="t.row">{{ t.title }} ({{ t.view_type === 'Panorama' ? 'view' : t.view_type.toLowerCase() }})</option>
          </select>
        </label>
        <div class="flex gap-2">
          <button type="button" class="po-cutaway-room" @click="emit('cancel')">Cancel</button>
          <button type="button" class="po-cutaway-room po-cutaway-save" @click="emit('save', draft)">Save pins</button>
        </div>
      </template>
    </div>
  </div>
</template>
