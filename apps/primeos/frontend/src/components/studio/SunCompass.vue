<script setup lang="ts">
// Sunlight on a home drawn from its real floor plan: the plan turned the way it stands, north at the
// top, with the sun moving round it, and a day that can be played from sunrise to sunset. It shows
// which side the sun is on and when; it does not guess how far the light reaches into a room.
import { computed, onBeforeUnmount, ref, useId } from 'vue'
import { reducedMotion } from './homePlan'
import { clock, windOf, type SunHome } from './sun'
import { middle, onFront, type PlateHome, type Point } from './plate'

const props = defineProps<{ light: SunHome; shape: PlateHome; up: number; picture?: string | null }>()
const id = useId()
const R = 100
const day = computed(() => props.light.ready!)
const sun = computed(() => props.light.sun!)
const shape = computed<PlateHome>(() => ({ ...props.shape, faces: day.value.faces }))
// the home in the middle of the ring, as large as fits, turned so that north is up
const c = computed(() => middle(shape.value.at))
const scale = computed(() => (R * 0.62) / Math.max(...shape.value.at.map((p) => Math.hypot(p[0] - c.value[0], p[1] - c.value[1]))))
const stand = computed(() => `rotate(${props.up}) scale(${scale.value}) translate(${-c.value[0]} ${-c.value[1]})`)
const line = (at: Point[]) => at.map((p) => p.join(',')).join(' ')
const matrix = computed(() => {
  const p = shape.value.plan
  return p ? `matrix(${p[1][0] - p[0][0]} ${p[1][1] - p[0][1]} ${p[3][0] - p[0][0]} ${p[3][1] - p[0][1]} ${p[0][0]} ${p[0][1]})` : ''
})
const front = computed(() => {
  const is = onFront(props, shape.value)
  const at = shape.value.at
  return at.map((p, i) => [p, at[(i + 1) % at.length]] as const).filter(([p, q]) => is(p) && is(q))
})
const spot = (azimuth: number, elevation = 0) => {
  const a = (azimuth * Math.PI) / 180
  const r = R * (1 - (Math.max(0, elevation) / 90) * 0.28)
  return { x: Math.sin(a) * r, y: -Math.cos(a) * r }
}
const winds = ['N', 'E', 'S', 'W'].map((t, i) => ({ t, x: Math.sin((i * Math.PI) / 2) * (R + 13), y: -Math.cos((i * Math.PI) / 2) * (R + 13) }))
const path = computed(() => {
  const { rise, set, at } = day.value
  if (rise === null || set === null) return ''
  return Array.from({ length: 61 }, (_, i) => {
    const s = at(rise + ((set - rise) * i) / 60)
    const p = spot(s.azimuth, s.elevation)
    return `${p.x.toFixed(1)},${p.y.toFixed(1)}`
  }).join(' ')
})
const dot = computed(() => spot(sun.value.azimuth, sun.value.elevation))
const up = computed(() => sun.value.elevation > -0.833)
const lit = computed(() => day.value.rooms[0].times.some(([a, b]) => props.light.hour >= a - 0.05 && props.light.hour <= b + 0.05))
const low = computed(() => 1 - Math.min(1, Math.max(0, sun.value.elevation) / 35))
const tint = computed(() => `rgb(255 ${Math.round(236 - low.value * 66)} ${Math.round(176 - low.value * 96)})`)
const says = computed(() => (!up.value ? 'The sun is down' : lit.value ? 'Sun on the balcony side' : `The sun is in the ${windOf(sun.value.azimuth)}, behind the home`))

const playing = ref(false)
const still = reducedMotion()
let raf = 0
let last = 0
function stop() {
  playing.value = false
  cancelAnimationFrame(raf)
}
function tick(now: number) {
  const l = props.light
  l.hour = Math.min(l.last, l.hour + (Math.min(100, now - last) / 12000) * (l.last - l.first))
  last = now
  if (l.hour >= l.last) return stop()
  raf = requestAnimationFrame(tick)
}
function play() {
  if (playing.value) return stop()
  const l = props.light
  if (l.hour >= l.last - 0.1) l.hour = l.first
  playing.value = true
  last = performance.now()
  raf = requestAnimationFrame(tick)
}
onBeforeUnmount(stop)
</script>

<template>
  <div class="po-sun po-sun-real">
    <svg viewBox="-125 -122 250 244" class="po-sun-svg" role="img" :aria-label="`${day.unit.unit_code} at ${clock(light.hour)}. ${says}.`">
      <defs>
        <linearGradient v-if="up" :id="`${id}g`" gradientUnits="userSpaceOnUse" :x1="dot.x" :y1="dot.y" :x2="-dot.x * 0.3" :y2="-dot.y * 0.3">
          <stop offset="0" :stop-color="tint" stop-opacity="0.75" />
          <stop offset="1" :stop-color="tint" stop-opacity="0" />
        </linearGradient>
        <clipPath :id="`${id}c`"><polygon :points="line(shape.at)" /></clipPath>
      </defs>
      <circle :r="R" class="po-sun-ring" />
      <circle v-if="up" :r="R" :fill="`url(#${id}g)`" />
      <g :transform="stand">
        <polygon :points="line(shape.at)" class="po-level-paper" />
        <g v-if="picture && matrix" :clip-path="`url(#${id}c)`"><image :href="picture" width="1" height="1" preserveAspectRatio="none" :transform="matrix" /></g>
        <polygon :points="line(shape.at)" class="po-level-line" />
        <line v-for="([p, q], i) in front" :key="i" :x1="p[0]" :y1="p[1]" :x2="q[0]" :y2="q[1]" :stroke="lit ? tint : '#64748b'" stroke-width="0.7" stroke-linecap="round" class="transition-[stroke] duration-300" />
      </g>
      <polyline :points="path" class="po-sun-path" />
      <text v-for="w in winds" :key="w.t" :x="w.x" :y="w.y + 4" class="po-sun-wind">{{ w.t }}</text>
      <circle v-if="up" :cx="dot.x" :cy="dot.y" r="8" :fill="tint" class="po-sun-dot" />
    </svg>
    <div class="po-sun-bar">
      <button v-if="!still" type="button" class="po-sun-play" :aria-label="playing ? 'Pause' : 'Play the day'" @click="play">
        <span :class="playing ? 'lucide-pause' : 'lucide-play'" class="size-5" aria-hidden="true" />
      </button>
      <div class="min-w-0 flex-1">
        <div class="flex items-baseline justify-between gap-3">
          <span class="text-sm">{{ says }}</span>
          <strong class="flex-none text-lg tabular-nums">{{ clock(light.hour) }}</strong>
        </div>
        <label :for="`${id}h`" class="sr-only">Time of day</label>
        <input :id="`${id}h`" v-model.number="light.hour" type="range" :min="light.first" :max="light.last" step="any" :aria-valuetext="`${clock(light.hour)}. ${says}`" @pointerdown="stop" @keydown.left.prevent="light.hour = Math.max(light.first, light.hour - 0.25)" @keydown.right.prevent="light.hour = Math.min(light.last, light.hour + 0.25)" />
      </div>
    </div>
  </div>
</template>
