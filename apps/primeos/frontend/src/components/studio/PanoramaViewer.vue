<script setup lang="ts">
// A wide still (a 180° view from a room or balcony), shown at full height and panned left and
// right: drag, scroll, or use the arrow keys. The dial shows which part of the 180° is in view.
// It does not claim a compass bearing: the picture carries no orientation, so none is shown.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { mirrored } from './bigScreen'

const props = defineProps<{ src: string; title: string; /** an ordinary picture, without the dial that tells how much of a half circle is in view */ plain?: boolean }>()

const host = ref<HTMLDivElement | null>(null)
const size = ref({ w: 0, h: 0 })
const aspect = ref(21 / 9)
const offset = ref(0.5) // 0 = left edge of the picture in view, 1 = right edge
const touched = ref(false)
// the place someone turned it to, which a big screen turns to as well
const held = ref<number | null>(null)
mirrored('pan', held)
watch(held, (to) => {
  if (to === null || to === offset.value) return
  touched.value = true
  offset.value = to
})
watch(offset, (v) => touched.value && (held.value = v))
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

const imageWidth = computed(() => size.value.h * aspect.value)
const overflow = computed(() => Math.max(0, imageWidth.value - size.value.w))
const shift = computed(() => -overflow.value * offset.value)
// The visible share of the 180°, and where its centre sits (0-180).
const span = computed(() => (imageWidth.value ? Math.min(180, (180 * size.value.w) / imageWidth.value) : 180))
const centre = computed(() => span.value / 2 + (180 - span.value) * offset.value)

function onLoad(event: Event) {
  const img = event.target as HTMLImageElement
  if (img.naturalWidth && img.naturalHeight) aspect.value = img.naturalWidth / img.naturalHeight
}

let observer: ResizeObserver | null = null
let frame = 0
let drift = 1
let last = 0
function tick(now: number) {
  frame = requestAnimationFrame(tick)
  const dt = last ? Math.min(0.05, (now - last) / 1000) : 0
  last = now
  if (touched.value || reduceMotion || !overflow.value) return
  // a slow look around until someone takes over
  offset.value += drift * dt * 0.03
  if (offset.value >= 1 || offset.value <= 0) {
    offset.value = Math.min(1, Math.max(0, offset.value))
    drift = -drift
  }
}

let dragFrom: { x: number; offset: number } | null = null
function down(e: PointerEvent) {
  touched.value = true
  dragFrom = { x: e.clientX, offset: offset.value }
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function move(e: PointerEvent) {
  if (!dragFrom || !overflow.value) return
  offset.value = clamp(dragFrom.offset - (e.clientX - dragFrom.x) / overflow.value)
}
const up = () => (dragFrom = null)
// The page scrolls on under the mouse; a sideways move of the wheel or the trackpad looks round.
function wheel(e: WheelEvent) {
  if (!overflow.value || Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return
  e.preventDefault()
  touched.value = true
  offset.value = clamp(offset.value + e.deltaX / overflow.value)
}
function key(e: KeyboardEvent) {
  if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
  e.preventDefault()
  touched.value = true
  offset.value = clamp(offset.value + (e.key === 'ArrowRight' ? 0.08 : -0.08))
}
const clamp = (v: number) => Math.min(1, Math.max(0, v))

onMounted(() => {
  observer = new ResizeObserver(() => {
    if (host.value) size.value = { w: host.value.clientWidth, h: host.value.clientHeight }
  })
  observer.observe(host.value!)
  frame = requestAnimationFrame(tick)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  cancelAnimationFrame(frame)
})
watch(
  () => props.src,
  () => {
    offset.value = 0.5
    touched.value = false
  },
)

// The dial: a half circle, with the part in view drawn as a bright arc.
function point(deg: number, r: number) {
  const a = Math.PI - (deg / 180) * Math.PI
  return { x: 60 + r * Math.cos(a), y: 60 - r * Math.sin(a) }
}
const arc = computed(() => {
  const from = point(centre.value - span.value / 2, 44)
  const to = point(centre.value + span.value / 2, 44)
  return `M ${from.x} ${from.y} A 44 44 0 0 1 ${to.x} ${to.y}`
})
const needle = computed(() => point(centre.value, 34))
</script>

<template>
  <div
    ref="host"
    class="po-pano"
    tabindex="0"
    role="img"
    :aria-label="`${title}${plain ? '' : ': a 180 degree view'}.${overflow ? ' Drag or use the arrow keys to look left and right.' : ''}`"
    @pointerdown="down"
    @pointermove="move"
    @pointerup="up"
    @pointercancel="up"
    @wheel="wheel"
    @keydown="key"
  >
    <img
      :src="src"
      alt=""
      :loading="plain ? 'lazy' : undefined"
      draggable="false"
      class="po-pano-img"
      :style="{ height: '100%', width: overflow ? imageWidth + 'px' : '100%', transform: `translateX(${shift}px)` }"
      @load="onLoad"
    />
    <div v-if="!plain" class="po-pano-dial" aria-hidden="true">
      <svg viewBox="0 0 120 70" width="120" height="70">
        <path d="M 16 60 A 44 44 0 0 1 104 60" fill="none" stroke="rgba(255,255,255,0.25)" stroke-width="6" stroke-linecap="round" />
        <path :d="arc" fill="none" stroke="#fbbf24" stroke-width="6" stroke-linecap="round" />
        <line x1="60" y1="60" :x2="needle.x" :y2="needle.y" stroke="#ffffff" stroke-width="2" stroke-linecap="round" />
        <circle cx="60" cy="60" r="3.5" fill="#ffffff" />
        <text x="12" y="69" fill="rgba(255,255,255,0.7)" font-size="8" text-anchor="middle">0°</text>
        <text x="108" y="69" fill="rgba(255,255,255,0.7)" font-size="8" text-anchor="middle">180°</text>
      </svg>
      <div class="text-[11px] font-semibold tracking-wide">{{ Math.round(centre) }}° of 180°</div>
    </div>
    <div v-if="!touched && overflow" class="po-pano-hint" aria-hidden="true">
      <span class="lucide-move-horizontal size-4" /> Drag to look around
    </div>
  </div>
</template>
