<script setup lang="ts">
// Sunlight in one home: the plan of the home with the sun lying on its floor at the hour chosen,
// where the sun stands, and a day that can be played from sunrise to sunset. What is counted and
// what is not is said underneath (SunTimes.vue).
import { computed, onBeforeUnmount, ref, useId } from 'vue'
import { reducedMotion } from './homePlan'
import { clock, inWords, patches, upward, type SunHome } from './sun'

const props = defineProps<{ light: SunHome }>()
const id = useId()
const EDGE = 16
const day = computed(() => props.light.ready!)
const home = computed(() => day.value.home)
const sun = computed(() => props.light.sun!)
const lit = computed(() => patches(home.value, sun.value, day.value.faces))
const box = computed(() => `${home.value.x - 12} ${home.value.y - EDGE} ${home.value.w + 24} ${home.value.h + EDGE * 2}`)
const outside = computed(() => (home.value.outerUp ? home.value.y - 5 : home.value.y + home.value.h + 9))
const inside = computed(() => (home.value.outerUp ? home.value.y + home.value.h + 9 : home.value.y - 5))

// gold when the sun is low, nearly white at noon
const low = computed(() => 1 - Math.min(1, Math.max(0, sun.value.elevation) / 35))
const up = computed(() => Math.min(1, Math.max(0, (sun.value.elevation + 4) / 10)))
const tint = computed(() => `rgb(255 ${Math.round(236 - low.value * 66)} ${Math.round(176 - low.value * 96)})`)
const sky = computed(() => ({
  background: `linear-gradient(180deg, color-mix(in srgb, #0b1030, #2b5fa8 ${up.value * (1 - low.value * 0.55) * 100}%) 0%, color-mix(in srgb, #141a52, ${low.value > 0.5 ? '#a8643f' : '#6f9fd0'} ${up.value * (0.25 + Math.abs(low.value - 0.5)) * 100}%) 100%)`,
}))

// ---- the dial: the compass turned the way the plan stands, the sun nearer the middle as it climbs --
const R = 40
const turn = computed(() => upward(home.value, day.value.faces))
const spot = (azimuth: number, elevation: number) => {
  const a = ((azimuth - turn.value) * Math.PI) / 180
  const r = (R * (90 - Math.max(0, elevation))) / 90
  return { x: Math.sin(a) * r, y: -Math.cos(a) * r }
}
const winds = computed(() => ['N', 'E', 'S', 'W'].map((t, i) => ({ t, ...spot(i * 90, 0) })))
const path = computed(() => {
  const { rise, set, at } = day.value
  if (rise === null || set === null) return ''
  return Array.from({ length: 41 }, (_, i) => {
    const s = at(rise + ((set - rise) * i) / 40)
    const p = spot(s.azimuth, s.elevation)
    return `${p.x.toFixed(1)},${p.y.toFixed(1)}`
  }).join(' ')
})
const dot = computed(() => spot(sun.value.azimuth, sun.value.elevation))

// ---- the day, played: about twelve seconds from sunrise to sunset ----------------------------------
const playing = ref(false)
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
const still = reducedMotion()
const says = computed(() => {
  if (sun.value.elevation <= -0.833) return 'The sun is down'
  const rooms = day.value.rooms.filter((r) => lit.value.some((p) => p.key === r.key) && r.times.some(([a, b]) => props.light.hour >= a - 0.05 && props.light.hour <= b + 0.05))
  if (!rooms.length) return 'Daylight, no direct sun inside'
  if (rooms.length > 2 && rooms.length === day.value.rooms.length) return `Sun in every room on the ${day.value.unit.view || 'view'} side`
  return `Sun in the ${rooms.map(inWords).join(', ').replace(/, ([^,]*)$/, ' and $1')}`
})
</script>

<template>
  <div class="po-sun" :style="sky">
    <svg :viewBox="box" class="po-sun-svg" role="img" :aria-label="`${day.unit.unit_code} at ${clock(light.hour)}. ${says}.`">
      <defs>
        <filter :id="`${id}b`" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="0.7" /></filter>
        <clipPath v-for="p in lit" :id="`${id}${p.key}`" :key="p.key"><rect :x="p.room.x" :y="p.room.y" :width="p.room.w" :height="p.room.h" /></clipPath>
        <mask :id="`${id}m`" maskUnits="userSpaceOnUse" :x="home.x" :y="home.y" :width="home.w" :height="home.h">
          <rect :x="home.x" :y="home.y" :width="home.w" :height="home.h" fill="#fff" />
          <g v-for="p in lit" :key="p.key" :clip-path="`url(#${id}${p.key})`"><polygon :points="p.points" fill="#000" :filter="`url(#${id}b)`" /></g>
        </mask>
      </defs>
      <rect v-for="(r, i) in home.rooms" :key="`r${i}`" :x="r.x" :y="r.y" :width="r.w" :height="r.h" :class="`po-plan-${r.cls}`" />
      <rect v-for="(f, i) in home.furniture" :key="`f${i}`" :x="f.x" :y="f.y" :width="Math.max(1, f.w)" :height="Math.max(1, f.h)" :rx="f.rx || 0" :class="`po-plan-fit po-plan-${f.cls}`" />
      <circle v-for="(c, i) in home.rounds" :key="`c${i}`" :cx="c.x" :cy="c.y" :r="c.r" class="po-plan-fit" />
      <!-- the light: everything out of the sun is in shade, and the sun itself is warm -->
      <rect :x="home.x" :y="home.y" :width="home.w" :height="home.h" fill="#0c1240" :opacity="0.72 - up * 0.32" :mask="`url(#${id}m)`" />
      <g v-for="p in lit" :key="`l${p.key}`" :clip-path="`url(#${id}${p.key})`"><polygon :points="p.points" :fill="tint" :opacity="0.38 + low * 0.24" :filter="`url(#${id}b)`" class="po-sun-patch" /></g>
      <path :d="home.walls" class="po-plan-wall" />
      <path :d="home.gaps" class="po-plan-gap" />
      <path :d="home.doors" class="po-plan-door" />
      <path :d="home.glass" class="po-plan-glass" />
      <text v-for="l in home.labels" :key="l.text" :x="l.x" :y="l.y" class="po-sun-room">{{ l.text }}</text>
      <text :x="home.x + home.w / 2" :y="outside" class="po-sun-side">{{ day.unit.view || 'View side' }}</text>
      <text :x="home.x + home.w / 2" :y="inside" class="po-sun-side" opacity="0.75">Corridor</text>
    </svg>

    <svg class="po-sun-dial" viewBox="-54 -54 108 108" aria-hidden="true">
      <circle :r="R" class="po-sun-ring" />
      <text v-for="w in winds" :key="w.t" :x="w.x * 1.22" :y="w.y * 1.22 + 3.6">{{ w.t }}</text>
      <polyline :points="path" class="po-sun-path" />
      <rect x="-7" y="-5" width="14" height="10" rx="1.5" fill="#fff" opacity="0.85" />
      <circle v-if="sun.elevation > -0.833" :cx="dot.x" :cy="dot.y" r="6" :fill="tint" class="po-sun-dot" />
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
