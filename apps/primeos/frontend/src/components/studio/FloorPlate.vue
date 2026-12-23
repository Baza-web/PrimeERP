<script setup lang="ts">
// One level of the building drawn as a floor plan: each wing a row of homes either side of its
// corridor and lift core, each home as wide as its share of the floor area, with its rooms laid
// out from the number of bedrooms of its type. Outside the balconies is what each side looks out
// on (the view side); the corridor in the middle is the wall side. Choosing a home moves the
// drawing slowly in on it, the others fade, and then it opens. It is a sample layout drawn from the
// inventory, not the architect's drawing, and says so on screen; a home's status is its tint and pin.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import ViewEdge from './ViewEdge.vue'
import type { Around } from './around'
import { ROW_H, ROW_W, ZOOM_MS, frameOn, reducedMotion, rowHomes, rowsOf, useCamera, type Frame, type PlateUnit } from './homePlan'

export type { PlateUnit }
export interface PlateWing {
  tower: string
  units: PlateUnit[]
}

const props = withDefaults(
  defineProps<{
    wings: PlateWing[]
    selected?: string | null
    columns?: number
    /** the home just left: the drawing starts on it and moves back to the whole level */
    from?: string | null
    around?: Around | null
    /** the homes a buyer is looking for: the others fade */
    matches?: Set<string> | null
  }>(),
  { columns: 1 },
)
const emit = defineEmits<{ pick: [name: string]; hover: [name: string | null] }>()

const CORRIDOR = 32
const GAP = 26
const PAD = 14
// the name of the wing, then the strip of view above its homes, and the strip below them
const TITLE = 24
const EDGE = 24
const TOP = TITLE + EDGE

const FILL: Record<string, string> = {
  Available: '#10b981',
  Reserved: '#f59e0b',
  Sold: '#6366f1',
  'Handed Over': '#6366f1',
}

// Wings are stacked one above the other in a narrow panel, side by side where there is room.
const WING_H = TOP + ROW_H * 2 + CORRIDOR + EDGE
// What one side of a wing looks out on: the views of its homes, each said once.
const sideOf = (units: PlateUnit[]) => [...new Set(units.map((u) => u.view).filter(Boolean))].join(' · ')
const layout = computed(() => {
  const cols = Math.max(1, Math.min(props.columns, props.wings.length || 1))
  const wings = props.wings.map((wing, wi) => {
    const x0 = PAD + (wi % cols) * (ROW_W + GAP)
    const y0 = Math.floor(wi / cols) * (WING_H + GAP)
    const { front, back } = rowsOf(wing.units)
    const yBack = y0 + TOP
    const yCorridor = yBack + ROW_H
    const yFront = yCorridor + CORRIDOR
    const homes = [
      ...rowHomes(front, x0, yFront, false, (i) => i),
      ...(back.length ? rowHomes(back, x0, yBack, true, (i) => wing.units.length - 1 - i) : []),
    ]
    return { tower: wing.tower, x0, y0, yCorridor, yFoot: yFront + ROW_H, homes, hasBack: !!back.length, sideFront: sideOf(front), sideBack: sideOf(back) }
  })
  const rows = Math.ceil((props.wings.length || 1) / cols)
  const width = PAD * 2 + cols * ROW_W + (cols - 1) * GAP
  const height = rows * WING_H + (rows - 1) * GAP + PAD
  return { wings, width, height }
})

// ---- going to a home: the drawing moves in on it and only it stays --------------------------
const diving = ref<string | null>(null)
const whole = computed<Frame>(() => ({ x: 0, y: 0, w: layout.value.width, h: layout.value.height }))
const frameOf = (name?: string | null): Frame | null => {
  const home = name ? layout.value.wings.flatMap((w) => w.homes).find((h) => h.unit.name === name) : null
  // with the strip of view on its outer side
  return home ? frameOn({ x: home.x, y: home.outerUp ? home.y - EDGE : home.y, w: home.w, h: home.h + EDGE }, whole.value) : null
}
const target = computed(() => frameOf(diving.value) || whole.value)
const { viewBox } = useCamera(target, frameOf(props.from))
// the others come back as the drawing moves out
const alone = ref<string | null>(props.from && !reducedMotion() ? props.from : null)
onMounted(() => requestAnimationFrame(() => requestAnimationFrame(() => (alone.value = diving.value))))
let timer: number | undefined
function pick(name: string) {
  if (diving.value) return
  if (reducedMotion()) return emit('pick', name)
  diving.value = name
  alone.value = name
  timer = window.setTimeout(() => emit('pick', name), ZOOM_MS + 80)
}
onBeforeUnmount(() => window.clearTimeout(timer))
// another level, or another wing: from the start
watch(
  () => props.wings.map((w) => w.units.map((u) => u.name).join()).join('|'),
  () => {
    window.clearTimeout(timer)
    diving.value = null
    alone.value = null
  },
)

const hovered = ref<string | null>(null)
function enter(name: string | null) {
  hovered.value = name
  emit('hover', name)
}
function keyPick(e: KeyboardEvent, name: string) {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault()
    pick(name)
  }
}
</script>

<template>
  <svg
    :viewBox="viewBox"
    :style="{ aspectRatio: `${layout.width} / ${layout.height}` }"
    class="po-plate"
    :class="{ 'is-alone': alone }"
    role="group"
    aria-label="Floor plan of this level. Choose a home to see it."
  >
    <g v-for="wing in layout.wings" :key="wing.tower">
      <text :x="wing.x0" :y="wing.y0 + TITLE - 8" class="po-plate-wing">{{ wing.tower || 'Level' }}</text>
      <text :x="wing.x0 + ROW_W" :y="wing.y0 + TITLE - 8" class="po-plate-note">Sample layout</text>
      <!-- what each side of the corridor looks out on -->
      <ViewEdge :around="around" v-if="wing.hasBack" :x="wing.x0" :y="wing.y0 + TITLE" :w="ROW_W" :h="EDGE" up :view="wing.sideBack" />
      <ViewEdge :around="around" :x="wing.x0" :y="wing.yFoot" :w="ROW_W" :h="EDGE" :up="false" :view="wing.sideFront" />
      <!-- the corridor with the lifts and the stairs -->
      <rect :x="wing.x0" :y="wing.yCorridor" :width="ROW_W" :height="CORRIDOR" class="po-plan-corridor" />
      <g class="po-plan-core">
        <g v-for="k in 2" :key="k">
          <rect :x="wing.x0 + ROW_W / 2 - 44 + (k - 1) * 20" :y="wing.yCorridor + 7" width="17" :height="CORRIDOR - 14" />
          <path
            :d="`M${wing.x0 + ROW_W / 2 - 44 + (k - 1) * 20} ${wing.yCorridor + 7}l17 ${CORRIDOR - 14}m0 ${-(CORRIDOR - 14)}l-17 ${CORRIDOR - 14}`"
          />
        </g>
        <rect :x="wing.x0 + ROW_W / 2 + 4" :y="wing.yCorridor + 7" width="40" :height="CORRIDOR - 14" />
        <path :d="Array.from({ length: 7 }, (_, i) => `M${wing.x0 + ROW_W / 2 + 9 + i * 5} ${wing.yCorridor + 7}v${CORRIDOR - 14}`).join('')" />
      </g>
      <text :x="wing.x0 + 10" :y="wing.yCorridor + CORRIDOR / 2 + 3" class="po-plan-label po-plan-label-start">Lift lobby</text>
      <text :x="wing.x0 + ROW_W - 10" :y="wing.yCorridor + CORRIDOR / 2 + 3" class="po-plan-label po-plan-label-end">Wall side</text>

      <g
        v-for="home in wing.homes"
        :key="home.unit.name"
        class="po-plate-unit"
        :class="{ 'is-on': !alone && (selected === home.unit.name || hovered === home.unit.name), 'is-only': alone === home.unit.name, 'is-unfit': !alone && matches && !matches.has(home.unit.name) }"
        role="button"
        tabindex="0"
        :aria-label="`${home.unit.unit_code}, ${home.unit.label}${home.unit.view ? ', view side: ' + home.unit.view : ''}, ${home.unit.status}`"
        :aria-pressed="selected === home.unit.name"
        @click="pick(home.unit.name)"
        @keydown="keyPick($event, home.unit.name)"
        @pointerenter="enter(home.unit.name)"
        @pointerleave="enter(null)"
        @focus="enter(home.unit.name)"
        @blur="enter(null)"
      >
        <rect v-for="(r, i) in home.rooms" :key="`r${i}`" :x="r.x" :y="r.y" :width="r.w" :height="r.h" :class="`po-plan-${r.cls}`" />
        <rect
          v-for="(f, i) in home.furniture"
          :key="`f${i}`"
          :x="f.x"
          :y="f.y"
          :width="Math.max(1, f.w)"
          :height="Math.max(1, f.h)"
          :rx="f.rx || 0"
          :class="`po-plan-fit po-plan-${f.cls}`"
        />
        <circle v-for="(c, i) in home.rounds" :key="`c${i}`" :cx="c.x" :cy="c.y" :r="c.r" class="po-plan-fit" />
        <path :d="home.walls" class="po-plan-wall" />
        <path :d="home.gaps" class="po-plan-gap" />
        <path :d="home.doors" class="po-plan-door" />
        <path :d="home.glass" class="po-plan-glass" />
        <text v-for="(l, i) in home.labels" :key="`l${i}`" :x="l.x" :y="l.y" class="po-plan-label">{{ l.text }}</text>
        <!-- its live status: a tint over the whole home, and the pin -->
        <rect :x="home.x" :y="home.y" :width="home.w" :height="home.h" :fill="FILL[home.unit.status] || '#94a3b8'" class="po-plate-room" />
        <circle :cx="home.pinAt.x" :cy="home.pinAt.y" r="11" :fill="FILL[home.unit.status] || '#64748b'" class="po-plate-dot" />
        <text :x="home.pinAt.x" :y="home.pinAt.y + 4" class="po-plate-pin">{{ home.pin }}</text>
      </g>
    </g>
  </svg>
</template>
