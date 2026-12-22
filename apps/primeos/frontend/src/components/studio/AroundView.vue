<script setup lang="ts">
// What is around the building, all the way round: one long picture whose two ends meet, turned
// like a head turning. It drifts slowly by itself, a drag looks further round, and each side that
// has a name (the skyline, the marina) can be turned to. `turn` turns it to the side a home looks
// out on. With no picture for the project it is a plain sky, never a black screen.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { easeInOut, reducedMotion } from './homePlan'
import { sideFor, type Around, type Side } from './around'

const props = defineProps<{
  around: Around | null
  /** the view to turn to ("City view") */
  turn?: string | null
  /** no buttons and no dragging: only a background */
  quiet?: boolean
}>()

const host = ref<HTMLDivElement | null>(null)
const box = ref({ w: 0, h: 0 })
const ratio = ref(6)
const TALL = 1.18 // the picture is a little taller than the stage, and stands on its lower edge
const wide = computed(() => box.value.h * TALL * ratio.value)
// where we look: the point of the picture in the middle of the stage, 0 to 1
const at = ref(0)
const reduce = reducedMotion()
const DRIFT = 1 / 420 // of a full turn a second
let raf = 0
let last = 0
let swing: { from: number; by: number; t0: number } | null = null
let still = false // someone has taken hold of it

const wrap = (v: number) => ((v % 1) + 1) % 1
function turnTo(x: number) {
  still = true
  const to = x / 100
  // the shorter way round
  let by = wrap(to - at.value)
  if (by > 0.5) by -= 1
  if (reduce) at.value = wrap(to)
  else swing = { from: at.value, by, t0: performance.now() }
}
const SWING_MS = 2400
function tick(now: number) {
  raf = requestAnimationFrame(tick)
  const dt = Math.min(0.1, (now - last) / 1000)
  last = now
  if (swing) {
    const t = Math.min(1, (now - swing.t0) / SWING_MS)
    at.value = wrap(swing.from + swing.by * easeInOut(Math.max(0, t)))
    if (t >= 1) swing = null
  } else if (!still && !reduce) at.value = wrap(at.value + dt * DRIFT)
}
const sideOf = (view?: string | null) => sideFor(props.around, view)
watch(
  () => props.turn,
  (view) => {
    const s = sideOf(view)
    if (s) turnTo(s.x)
  },
)
const facing = computed(() => {
  const list = props.around?.sides || []
  const gap = (s: Side) => Math.min(wrap(s.x / 100 - at.value), wrap(at.value - s.x / 100))
  return [...list].sort((a, b) => gap(a) - gap(b))[0] || null
})

const strip = computed(() => {
  const w = wide.value || 1
  return { width: `${w * 2 + box.value.w}px`, backgroundSize: `${w}px 100%`, height: `${TALL * 100}%`, transform: `translate3d(${-(wrap(at.value - box.value.w / 2 / w) * w)}px, 0, 0)`, backgroundImage: `url("${props.around?.src}")` }
})

let grip: { x: number; at: number } | null = null
function down(e: PointerEvent) {
  if (props.quiet || !props.around) return
  grip = { x: e.clientX, at: at.value }
  swing = null
  still = true
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function move(e: PointerEvent) {
  if (grip) at.value = wrap(grip.at - (e.clientX - grip.x) / (wide.value || 1))
}
const up = () => (grip = null)

let observer: ResizeObserver | null = null
watch(
  () => props.around?.src,
  (src) => {
    if (!src) return
    const img = new Image()
    img.onload = () => (ratio.value = img.naturalWidth / (img.naturalHeight || 1))
    img.src = src
    at.value = wrap((sideOf(props.turn) || props.around!.sides[0] || { x: 0 }).x / 100)
  },
  { immediate: true },
)
onMounted(() => {
  const size = () => host.value && (box.value = { w: host.value.clientWidth, h: host.value.clientHeight })
  observer = new ResizeObserver(size)
  observer.observe(host.value!)
  size()
  last = performance.now()
  raf = requestAnimationFrame(tick)
})
onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  observer?.disconnect()
})
</script>

<template>
  <div ref="host" class="po-around" :class="{ 'is-quiet': quiet }" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up">
    <div v-if="around" class="po-around-strip" :style="strip" role="img" :aria-label="`${around.title}. Facing ${facing?.label || 'out'}.`" />
    <div class="po-around-haze" aria-hidden="true" />
    <div v-if="around && !quiet && around.sides.length > 1" class="po-around-sides" role="group" aria-label="Look towards">
      <button v-for="s in around.sides" :key="s.label" type="button" :aria-pressed="facing?.label === s.label" @pointerdown.stop @click="turnTo(s.x)">{{ s.label }}</button>
    </div>
  </div>
</template>
