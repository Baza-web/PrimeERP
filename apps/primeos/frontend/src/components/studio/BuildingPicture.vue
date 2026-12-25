<script setup lang="ts">
// The building as its own picture shows it, with every level clickable on the facade. The areas
// (one for each face of a tower or wing, marked on the photo) say where the floors are; the levels
// are spaced evenly up each face. Choosing a level here opens that level, as the levels list does.
// With `split`, the picture itself opens at the chosen level like a book: the part of the building
// above it lifts, the part below drops, and the level (whatever the parent puts in the slot) shows
// between the two. It happens slowly: the camera leans in to the level, the rest of the building
// goes quiet, and then it parts. Closing it brings the whole building back.
import { levelLabel } from './homeJourney'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { StackFloor } from './Building3D.vue'

export interface FloorArea {
  tower: string
  floor_from: number
  floor_to: number
  /** bottom left, bottom right, top right, top left: % across and down the picture */
  points: [number, number][]
}

const props = defineProps<{
  src: string
  title: string
  areas: FloorArea[]
  floors: StackFloor[]
  selected?: { tower: string; floor: number } | null
  aiGenerated?: boolean
  split?: boolean
  /** a big screen: the picture runs to every edge */
  fill?: boolean
  /** the level is on its way out: the building comes together while its plan is still shown */
  closing?: boolean
  /** the homes a buyer is looking for: their levels stay bright and the rest of the building dims */
  matches?: Set<string> | null
}>()
const emit = defineEmits<{ pick: [floor: StackFloor]; close: [] }>()

const host = ref<HTMLDivElement | null>(null)
const natural = ref({ w: 16, h: 9 })
const box = ref({ w: 0, h: 0 })
const view = ref({ w: 0, h: 0 })
// A finger cannot hit one storey of a tall building: a tap chooses a level, which can then be
// stepped up or down before it is opened.
const coarse = window.matchMedia('(pointer: coarse)').matches
const active = ref<StackFloor | null>(null)
let observer: ResizeObserver | null = null

function fit() {
  const el = host.value
  if (!el) return
  const aspect = natural.value.w / natural.value.h
  const w = el.clientWidth
  const h = el.clientHeight
  view.value = { w, h }
  // An upright screen would leave a wide picture tiny: fill the height and let it move sideways.
  if (props.fill && w / h > aspect) box.value = { w, h: Math.round(w / aspect) }
  else if (w / h < aspect * 0.7) box.value = { w: Math.round(h * aspect), h }
  else if (w / h > aspect) box.value = { w: Math.round(h * aspect), h }
  else box.value = { w, h: Math.round(w / aspect) }
}
function loaded(event: Event) {
  const img = event.target as HTMLImageElement
  natural.value = { w: img.naturalWidth || 16, h: img.naturalHeight || 9 }
  fit()
  // start a sideways-moving picture on its middle
  requestAnimationFrame(() => {
    const el = host.value
    if (el && el.scrollWidth > el.clientWidth) el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2
  })
}
onMounted(() => {
  observer = new ResizeObserver(fit)
  if (host.value) observer.observe(host.value)
  fit()
})
onBeforeUnmount(() => observer?.disconnect())

const bands = computed(() => {
  const out: { key: string; floor: StackFloor; points: string }[] = []
  props.areas.forEach((area, index) => {
    const [bl, br, tr, tl] = area.points
    const count = area.floor_to - area.floor_from + 1
    if (!bl || !br || !tr || !tl || count < 1) return
    const at = (a: [number, number], b: [number, number], t: number) => `${a[0] + (b[0] - a[0]) * t},${a[1] + (b[1] - a[1]) * t}`
    for (const floor of props.floors) {
      if (floor.tower !== area.tower || floor.floor < area.floor_from || floor.floor > area.floor_to) continue
      const t0 = (floor.floor - area.floor_from) / count
      const t1 = Math.min(1, (floor.floor - area.floor_from + Math.max(1, floor.span || 1)) / count)
      out.push({
        key: `${index}|${floor.tower}|${floor.floor}`,
        floor,
        points: [at(bl, tl, t0), at(br, tr, t0), at(br, tr, t1), at(bl, tl, t1)].join(' '),
      })
    }
  })
  return out
})
const fits = (f: StackFloor) => (props.matches ? f.units.filter((u) => props.matches!.has(u.name)).length : 0)
const same = (a: StackFloor, b?: { tower: string; floor: number } | null) => !!b && a.tower === b.tower && a.floor === b.floor
const label = (f: StackFloor) => {
  const span = Math.max(1, f.span || 1)
  const level = levelLabel(f.floor, span)
  const free = f.units.filter((u) => u.status === 'Available').length
  const what = props.matches ? `${fits(f)} of ${f.units.length} fit` : `${free} of ${f.units.length} available`
  return `${f.tower ? f.tower + ' · ' : ''}${level} · ${what}`
}

// ---- the picture open at a level ------------------------------------------------------------
const chosen = computed(() => (props.split && props.selected ? props.floors.find((f) => same(f, props.selected)) || null : null))
const opened = ref(false)
// the camera leaning in to the level, before the building parts
const aiming = ref(false)
const AIM_MS = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 750
let aimTimer: number | undefined
onBeforeUnmount(() => window.clearTimeout(aimTimer))
// set for the one frame in which a closed picture moves its parting line, so that does not animate
const jump = ref(false)
// where the picture parts: the middle of the chosen level on it, % down. It stays where it was
// while the picture closes, so the two parts meet where they left.
const cutAt = ref(50)
const cutX = ref(50)
watch(
  [chosen, bands, () => props.closing],
  () => {
    if (!chosen.value || props.closing) {
      window.clearTimeout(aimTimer)
      aiming.value = false
      opened.value = false
      return
    }
    const corners = bands.value.filter((b) => same(b.floor, chosen.value)).flatMap((b) => b.points.split(' ').map((p) => p.split(',').map(Number)))
    const middle = (i: number) => (corners.length ? corners.reduce((a, c) => a + c[i], 0) / corners.length : 50)
    const next = middle(1)
    active.value = null
    if (opened.value) {
      cutAt.value = next
      return
    }
    // closed: put the parting line on the level first, then open from there
    jump.value = true
    cutAt.value = next
    cutX.value = middle(0)
    requestAnimationFrame(() =>
      requestAnimationFrame(() => {
        jump.value = false
        if (!chosen.value || props.closing) return
        aiming.value = true
        window.clearTimeout(aimTimer)
        aimTimer = window.setTimeout(() => {
          aiming.value = false
          opened.value = !!chosen.value && !props.closing
        }, AIM_MS)
      }),
    )
  },
  { immediate: true },
)
const TILT = 9
const geo = computed(() => {
  const H = view.value.h
  const P = box.value.h
  const cut = Math.round((cutAt.value / 100) * P)
  const y = (props.fill ? (H - P) / 2 : Math.max(0, (H - P) / 2)) + cut // the parting line, down the stage
  const strip = Math.min(96, Math.max(44, H * 0.13)) // how much of each part stays in view
  const top = Math.min(y, strip)
  const bottom = Math.min(H - y, strip)
  return { P, cut, y, top, bottom, up: y - top, down: H - bottom - y, floor: Math.max(0, H - top - bottom) }
})
const LEAN = 1.07
const topStyle = computed(() => ({
  clipPath: `inset(0 0 ${Math.max(0, geo.value.P - geo.value.cut - 0.5)}px 0)`,
  transformOrigin: `${cutX.value}% ${geo.value.cut}px`,
  transform: opened.value ? `translateY(${-geo.value.up}px) rotateX(${TILT}deg) scale(${LEAN})` : aiming.value ? `translateY(0px) rotateX(0deg) scale(${LEAN})` : 'translateY(0px) rotateX(0deg) scale(1)',
}))
const bottomStyle = computed(() => ({
  clipPath: `inset(${geo.value.cut}px 0 0 0)`,
  transformOrigin: `${cutX.value}% ${geo.value.cut}px`,
  transform: opened.value ? `translateY(${geo.value.down}px) rotateX(${-TILT}deg) scale(${LEAN})` : aiming.value ? `translateY(0px) rotateX(0deg) scale(${LEAN})` : 'translateY(0px) rotateX(0deg) scale(1)',
}))
const floorStyle = computed(() => ({
  top: `${geo.value.top}px`,
  height: `${geo.value.floor}px`,
}))
// the level above or below the open one, in the same tower
function beside(by: number) {
  if (!chosen.value) return null
  const own = props.floors.filter((f) => f.tower === chosen.value!.tower).sort((a, b) => a.floor - b.floor)
  return own[own.findIndex((f) => f.floor === chosen.value!.floor) + by] || null
}
function stepOpen(by: number) {
  const next = beside(by)
  if (next) emit('pick', next)
}

function choose(floor: StackFloor) {
  if (coarse) active.value = floor
  else emit('pick', floor)
}
// the level above or below the chosen one, in the same tower
function step(by: number) {
  if (!active.value) return
  const own = props.floors.filter((f) => f.tower === active.value!.tower).sort((a, b) => a.floor - b.floor)
  const next = own[own.findIndex((f) => f.floor === active.value!.floor) + by]
  if (next) active.value = next
}
watch(
  () => props.floors,
  () => (active.value = null),
)
</script>

<template>
  <div class="po-facade" :class="{ 'is-open': opened, 'is-aiming': aiming, 'po-facade-jump': jump }">
    <div ref="host" class="po-facade-scroll" :style="{ overflowX: box.w > view.w && !opened && !aiming ? 'auto' : 'hidden' }">
      <div class="po-facade-box" :style="{ width: box.w + 'px', height: box.h + 'px', perspectiveOrigin: `50% ${geo.cut}px` }">
        <!-- the picture twice, each showing one side of the parting line -->
        <div v-for="part in ['top', 'bottom']" :key="part" class="po-facade-half" :style="part === 'top' ? topStyle : bottomStyle" @click="opened && emit('close')">
          <img v-if="part === 'top'" :src="src" :alt="title" draggable="false" @load="loaded" />
          <img v-else :src="src" alt="" draggable="false" />
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            <template v-if="matches && !opened">
              <mask :id="`po-find-${part}`">
                <rect width="100" height="100" fill="#fff" />
                <polygon v-for="b in bands.filter((x) => fits(x.floor))" :key="b.key" :points="b.points" fill="#000" />
              </mask>
              <rect width="100" height="100" class="po-facade-dim" :mask="`url(#po-find-${part})`" />
            </template>
            <polygon
              v-for="b in bands"
              :key="b.key"
              :points="b.points"
              class="po-facade-band"
              :class="{ 'po-facade-on': same(b.floor, active), 'po-facade-chosen': same(b.floor, selected), 'po-facade-fit': !opened && fits(b.floor) }"
              @pointerenter="!coarse && (active = b.floor)"
              @pointerleave="!coarse && (active = null)"
              @click.stop="choose(b.floor)"
            />
          </svg>
        </div>
      </div>
    </div>
    <div v-if="split" class="po-facade-floor" :style="floorStyle" :inert="!opened || undefined" role="region" :aria-label="chosen ? label(chosen) : undefined">
      <div class="po-facade-level"><slot /></div>
      <button v-if="opened" type="button" class="po-stage-back" @click="emit('close')">
        <span class="lucide-arrow-left size-4" aria-hidden="true" /> Whole building
      </button>
    </div>
    <span v-if="aiGenerated && !opened" class="po-ai-tag po-facade-ai">Concept</span>
    <div class="po-facade-bar" :class="{ 'po-facade-bar-touch': coarse }" aria-live="polite">
      <template v-if="chosen">
        <span class="po-facade-label font-semibold">{{ label(chosen) }}</span>
        <button type="button" class="po-facade-step" aria-label="One level down" :disabled="!beside(-1)" @click="stepOpen(-1)">
          <span class="lucide-chevron-down size-5" aria-hidden="true" />
        </button>
        <button type="button" class="po-facade-step" aria-label="One level up" :disabled="!beside(1)" @click="stepOpen(1)">
          <span class="lucide-chevron-up size-5" aria-hidden="true" />
        </button>
        <button type="button" class="po-facade-open" @click="emit('close')">Whole building</button>
      </template>
      <template v-else-if="active">
        <span class="po-facade-label font-semibold">{{ label(active) }}</span>
        <template v-if="coarse">
          <button type="button" class="po-facade-step" aria-label="One level down" @click="step(-1)">
            <span class="lucide-chevron-down size-5" aria-hidden="true" />
          </button>
          <button type="button" class="po-facade-step" aria-label="One level up" @click="step(1)">
            <span class="lucide-chevron-up size-5" aria-hidden="true" />
          </button>
          <button type="button" class="po-facade-open" @click="emit('pick', active)">Open</button>
        </template>
        <span v-else class="opacity-70">· click to open</span>
      </template>
      <span v-else class="opacity-80">
        <span class="lucide-mouse-pointer-click mr-1.5 inline-block size-4 align-[-3px]" aria-hidden="true" />
        {{ coarse ? 'Tap a floor on the building' : 'Click a floor on the building' }} to open it
        <span class="sr-only">, or choose one from the Levels list</span>
      </span>
    </div>
  </div>
</template>
