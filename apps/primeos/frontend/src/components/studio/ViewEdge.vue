<script setup lang="ts">
// The side of a plan that looks out: a strip of what is out there (water, greenery, the town) with
// the words "View side" and the view on record. A view that is not on record is not made up: the
// strip is then plain sky. Where the project has a picture of its surroundings, the strip is that
// side of it.
import { computed } from 'vue'
import { sideFor, type Around } from './around'

const props = defineProps<{
  x: number
  y: number
  w: number
  h: number
  /** the strip is above the homes (the sky is further from them) or below */
  up: boolean
  view?: string | null
  size?: number
  around?: Around | null
}>()
const kind = computed(() => {
  const v = props.view || ''
  if (/marina|sea|ocean|beach|lake|lagoon|river|water|harbou?r|canal/i.test(v)) return 'water'
  if (/garden|park|green|court|pool|forest|hill|paddy/i.test(v)) return 'green'
  if (/city|town|street|road|skyline|urban/i.test(v)) return 'city'
  return 'sky'
})
const side = computed(() => sideFor(props.around, props.view))
// the part of the long picture round this side: about a third of the way round, with its horizon
// low in the strip so the skyline stands in it
const photo = computed(() => {
  if (!side.value || !props.around) return null
  const wide = Math.max(props.w / 0.32, props.h * 7)
  const tall = wide / 6
  return { x: props.w / 2 - (wide * side.value.x) / 100, y: props.h * 0.74 - tall * 0.7, w: wide, h: tall }
})
const fontSize = computed(() => props.size || 9.5)
// the edge of the strip away from the homes, and the way towards it
const far = computed(() => (props.up ? props.y : props.y + props.h))
const dir = computed(() => (props.up ? 1 : -1))
const waves = computed(() =>
  [0.3, 0.55, 0.8].map((k) => {
    const y = far.value + dir.value * props.h * k
    const step = 12
    let d = `M${props.x + 4} ${y}`
    for (let at = props.x + 4; at + step <= props.x + props.w - 2; at += step) d += `q${step / 4} -1.6 ${step / 2} 0t${step / 2} 0`
    return d
  }),
)
// roofs of different heights, always the same ones for the same strip
const roofs = computed(() => {
  const out: { x: number; w: number; h: number }[] = []
  let at = props.x + 3
  for (let i = 0; at < props.x + props.w - 6; i++) {
    const w = 7 + ((i * 5) % 6)
    out.push({ x: at, w, h: props.h * (0.28 + (((i * 7) % 5) / 5) * 0.42) })
    at += w + 2
  }
  return out
})
const trees = computed(() => Array.from({ length: Math.max(2, Math.floor(props.w / 15)) }, (_, i) => props.x + 8 + i * 15).filter((x) => x < props.x + props.w - 5))
</script>

<template>
  <g class="po-edge" :class="`po-edge-${kind}`" aria-hidden="true">
    <rect :x="x" :y="y" :width="w" :height="h" class="po-edge-bg" />
    <svg v-if="photo" :x="x" :y="y" :width="w" :height="h" :viewBox="`0 0 ${w} ${h}`">
      <image v-for="n in [-1, 0, 1]" :key="n" :href="around!.src" :x="photo.x + n * photo.w" :y="photo.y" :width="photo.w + 0.2" :height="photo.h" preserveAspectRatio="none" />
      <rect :width="w" :height="h" class="po-edge-shade" />
    </svg>
    <template v-else-if="kind === 'water'"><path v-for="(d, i) in waves" :key="i" :d="d" class="po-edge-line" /></template>
    <template v-else-if="kind === 'city'">
      <rect v-for="(r, i) in roofs" :key="i" :x="r.x" :y="y + h - r.h" :width="r.w" :height="r.h" class="po-edge-shape" />
    </template>
    <template v-else-if="kind === 'green'"><circle v-for="(t, i) in trees" :key="i" :cx="t" :cy="y + h * 0.6" :r="Math.min(6, h * 0.24)" class="po-edge-shape" /></template>
    <text :x="x + w / 2" :y="y + h / 2 + fontSize * 0.36" class="po-edge-text" :style="{ fontSize: `${fontSize}px` }">View side{{ view ? ` · ${view}` : '' }}</text>
  </g>
</template>
