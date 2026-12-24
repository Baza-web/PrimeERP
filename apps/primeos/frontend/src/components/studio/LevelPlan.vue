<script setup lang="ts">
// One level of a building from its real floor plans: each home in its own shape and place, with its
// own plan lying in it, the corridors and lifts between them, and what each side looks out on.
// Choosing a home moves slowly in on it, as FloorPlate does for a building without an outline. Without
// names on the homes (a buyer's page) it only shows where one of them is.
import { computed, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { ZOOM_MS, frameOn, reducedMotion, useCamera, type Frame } from './homePlan'
import { middle, placeName, towards, type PlateHome, type PlatePart, type Point } from './plate'

export interface LevelHome {
  /** its place on the building's outline */
  key: string
  shape: PlateHome
  /** what is chosen by it; none on a buyer's page */
  name?: string
  code?: string
  label?: string
  status?: string
  view?: string | null
  /** its floor plan on this level */
  picture?: string | null
  /** for a home on several floors: which of its floors this is, from 1, and how many it has */
  storey?: { n: number; of: number } | null
}
const props = defineProps<{
  homes: LevelHome[]
  structure: PlatePart[]
  up: number
  /** the home to point out */
  mark?: string | null
  selected?: string | null
  from?: string | null
  matches?: Set<string> | null
  /** the outline of the floors above, where this level has only a home or two: it shows where in the building they are */
  ghosts?: Point[][] | null
}>()
const emit = defineEmits<{ pick: [name: string]; hover: [name: string | null] }>()
const id = useId()

const FILL: Record<string, string> = { Available: '#10b981', Reserved: '#f59e0b', Sold: '#6366f1', 'Handed Over': '#6366f1' }
const line = (at: Point[]) => at.map((p) => p.join(',')).join(' ')
const boundsOf = (points: Point[], pad: number): Frame => {
  const [xs, ys] = [points.map((p) => p[0]), points.map((p) => p[1])]
  const [x, y] = [Math.min(...xs) - pad, Math.min(...ys) - pad]
  return { x, y, w: Math.max(...xs) + pad - x, h: Math.max(...ys) + pad - y }
}
// the whole level, with room round it for the names of its sides
const whole = computed(() => boundsOf([...props.homes.flatMap((h) => h.shape.at), ...(props.ghosts || []).flat()], 6))
const drawn = computed(() =>
  props.homes.map((h, i) => {
    const plan = h.shape.plan
    return {
      ...h,
      id: `${id}h${i}`,
      points: line(h.shape.at),
      at: middle(h.shape.body || h.shape.at),
      mark: placeName(h.key.split('@')[0]),
      // the picture is drawn one metre square and laid over its place
      matrix: plan ? `matrix(${plan[1][0] - plan[0][0]} ${plan[1][1] - plan[0][1]} ${plan[3][0] - plan[0][0]} ${plan[3][1] - plan[0][1]} ${plan[0][0]} ${plan[0][1]})` : '',
    }
  }),
)
// what each side looks out on, written once along it
const sides = computed(() => {
  const groups = new Map<string, { view: string; faces: number; at: Point[] }>()
  for (const h of props.homes) {
    if (!h.view || h.shape.faces === undefined) continue
    const key = `${h.view}|${h.shape.faces}`
    const d = towards(props, h.shape.faces)
    const far = Math.max(...h.shape.at.map((p) => p[0] * d[0] + p[1] * d[1]))
    const c = middle(h.shape.at)
    const by = far - (c[0] * d[0] + c[1] * d[1]) + 2.2
    if (!groups.has(key)) groups.set(key, { view: h.view, faces: h.shape.faces, at: [] })
    groups.get(key)!.at.push([c[0] + d[0] * by, c[1] + d[1] * by])
  }
  return [...groups.values()].map((g) => {
    let turn = (((g.faces - props.up) % 180) + 180) % 180
    if (turn > 90) turn -= 180
    return { view: g.view, turn, x: g.at.reduce((a, p) => a + p[0], 0) / g.at.length, y: g.at.reduce((a, p) => a + p[1], 0) / g.at.length }
  })
})
const north = computed(() => -props.up)
// the compass stands in the corner farthest from the names of the sides
const compass = computed<Point>(() => {
  const w = whole.value
  const corners: Point[] = [[w.x + 4, w.y + 4], [w.x + w.w - 4, w.y + 4], [w.x + 4, w.y + w.h - 4], [w.x + w.w - 4, w.y + w.h - 4]]
  const clear = (c: Point) => Math.min(1e6, ...sides.value.map((s) => Math.hypot(s.x - c[0], (s.y - c[1]) * 2)), ...props.homes.flatMap((h) => h.shape.at.map((p) => Math.hypot(p[0] - c[0], p[1] - c[1]) * 2)))
  return corners.reduce((best, c) => (clear(c) > clear(best) + 0.5 ? c : best), corners[0])
})

const diving = ref<string | null>(null)
const frameOf = (name?: string | null): Frame | null => {
  const home = name ? props.homes.find((h) => h.name === name) : null
  return home ? frameOn(boundsOf(home.shape.at, 1), whole.value) : null
}
const target = computed(() => frameOf(diving.value) || whole.value)
const { viewBox } = useCamera(target, frameOf(props.from))
const alone = ref<string | null>(props.from && !reducedMotion() && props.homes.some((h) => h.name === props.from) ? props.from : null)
onMounted(() => requestAnimationFrame(() => requestAnimationFrame(() => (alone.value = diving.value))))
let timer: number | undefined
function pick(name?: string) {
  if (!name || diving.value) return
  if (reducedMotion()) return emit('pick', name)
  diving.value = alone.value = name
  timer = window.setTimeout(() => emit('pick', name), ZOOM_MS + 80)
}
onBeforeUnmount(() => window.clearTimeout(timer))
watch(
  () => props.homes.map((h) => h.key).join(),
  () => {
    window.clearTimeout(timer)
    diving.value = alone.value = null
  },
)
const hovered = ref<string | null>(null)
function enter(name?: string | null) {
  hovered.value = name || null
  if (name !== undefined) emit('hover', name)
}
</script>

<template>
  <svg
    :viewBox="viewBox"
    :style="{ aspectRatio: `${whole.w} / ${whole.h}` }"
    class="po-plate po-level"
    :class="{ 'is-alone': alone, 'is-quiet': mark }"
    :role="mark ? 'img' : 'group'"
    :aria-label="mark ? 'Where the home is on its floor' : 'Floor plan of this level. Choose a home to see it.'"
  >
    <polygon v-for="(g, i) in ghosts || []" :key="`g${i}`" :points="line(g)" class="po-level-ghost" />
    <polygon v-for="(s, i) in structure" :key="`s${i}`" :points="line(s.at)" :class="s.kind === 'lifts' ? 'po-level-lifts' : 'po-plan-corridor'" />
    <g
      v-for="h in drawn"
      :key="h.key"
      :class="[h.name ? 'po-plate-unit' : '', { 'is-on': !alone && h.name && (selected === h.name || hovered === h.name), 'is-only': h.name && alone === h.name, 'is-unfit': !alone && h.name && matches && !matches.has(h.name) }]"
      :role="h.name ? 'button' : undefined"
      :tabindex="h.name ? 0 : undefined"
      :aria-label="h.name ? `${h.code}, ${h.label}${h.storey ? `, floor ${h.storey.n} of its ${h.storey.of}` : ''}${h.view ? ', ' + h.view : ''}, ${h.status}` : undefined"
      @click="pick(h.name)"
      @keydown.enter.prevent="pick(h.name)"
      @keydown.space.prevent="pick(h.name)"
      @pointerenter="enter(h.name)"
      @pointerleave="h.name && enter(null)"
      @focus="enter(h.name)"
      @blur="h.name && enter(null)"
    >
      <clipPath v-if="h.picture && h.matrix" :id="h.id"><polygon :points="h.points" /></clipPath>
      <polygon :points="h.points" :class="mark ? (h.key === mark ? 'po-level-mine' : 'po-level-other') : 'po-level-paper'" />
      <g v-if="h.picture && h.matrix" :clip-path="`url(#${h.id})`">
        <image :href="h.picture" width="1" height="1" preserveAspectRatio="none" :transform="h.matrix" />
      </g>
      <polygon v-if="!mark" :points="h.points" :fill="FILL[h.status || ''] || '#94a3b8'" class="po-plate-room" />
      <polygon :points="h.points" class="po-level-line" />
      <template v-if="h.name || h.key === mark">
        <rect :x="h.at[0] - (h.mark.length > 2 ? 3 : 1.7)" :y="h.at[1] - 1.45" :width="h.mark.length > 2 ? 6 : 3.4" height="2.9" rx="1.45" :fill="mark ? '#b45309' : FILL[h.status || ''] || '#64748b'" class="po-level-pin" />
        <text :x="h.at[0]" :y="h.at[1] + 0.62" class="po-level-name">{{ h.mark }}</text>
        <text v-if="h.storey" :x="h.at[0]" :y="h.at[1] + 3.3" class="po-level-storey">Floor {{ h.storey.n }} of {{ h.storey.of }}</text>
      </template>
    </g>
    <g class="po-level-out" :class="{ 'is-gone': alone }">
      <text v-for="s in sides" :key="`${s.view}${s.turn}`" :transform="`translate(${s.x} ${s.y}) rotate(${s.turn})`" class="po-level-side">{{ s.view }}</text>
      <g :transform="`translate(${compass[0]} ${compass[1]}) rotate(${north})`">
        <path d="M0 -2.6 L1.1 1.4 L0 0.7 L-1.1 1.4 Z" fill="#fbbf24" />
        <text y="-3.1" class="po-level-side" :transform="`rotate(${-north} 0 -3.7)`">N</text>
      </g>
    </g>
  </svg>
</template>
