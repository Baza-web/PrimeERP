<script setup lang="ts">
// One level of the building as a schematic plate: each wing a ring of homes around its core,
// each home as wide as its share of the floor area, with a numbered pin in its live colour.
// It is drawn from the inventory, not from an architect's plan, and says so on screen.
import { computed, ref } from 'vue'

export interface PlateUnit {
  name: string
  unit_code: string
  status: string
  size: number | null
  label: string
}
export interface PlateWing {
  tower: string
  units: PlateUnit[]
}

const props = defineProps<{ wings: PlateWing[]; selected?: string | null }>()
const emit = defineEmits<{ pick: [name: string]; hover: [name: string | null] }>()

const ROW_W = 380
const ROW_H = 74
const CORRIDOR = 30
const GAP = 46
const PAD = 22
const TOP = 34

const FILL: Record<string, string> = {
  Available: '#10b981',
  Reserved: '#f59e0b',
  Sold: '#6366f1',
  'Handed Over': '#6366f1',
}

interface Cell {
  unit: PlateUnit
  x: number
  y: number
  w: number
  h: number
  pin: string
}

function rowCells(units: PlateUnit[], x0: number, y: number): Cell[] {
  const weights = units.map((u) => u.size || 1)
  const total = weights.reduce((a, b) => a + b, 0) || 1
  let x = x0
  return units.map((unit, i) => {
    const w = (ROW_W * weights[i]) / total
    const cell = { unit, x, y, w, h: ROW_H, pin: pinOf(unit.unit_code, i) }
    x += w
    return cell
  })
}
// The pin shows the home's number on its floor: the last two digits of its code when they are
// digits, otherwise its place in the row.
function pinOf(code: string, i: number) {
  const m = /(\d{2})$/.exec(code)
  return m ? String(Number(m[1])) : String(i + 1)
}

// Wings are stacked one above the other, so the plate reads well in a narrow side panel.
const WING_H = TOP + ROW_H * 2 + CORRIDOR
const layout = computed(() => {
  const wings = props.wings.map((wing, wi) => {
    const x0 = PAD
    const y0 = wi * (WING_H + GAP / 2)
    const half = Math.ceil(wing.units.length / 2)
    const front = wing.units.slice(0, half)
    // the back row runs the other way, so numbers go round the core like a ring
    const back = wing.units.slice(half).reverse()
    const cells = [...rowCells(front, x0, y0 + TOP + ROW_H + CORRIDOR), ...(back.length ? rowCells(back, x0, y0 + TOP) : [])]
    return { tower: wing.tower, x0, y0, cells, oneRow: !back.length }
  })
  const width = PAD * 2 + ROW_W
  const height = props.wings.length * WING_H + Math.max(0, props.wings.length - 1) * (GAP / 2) + PAD
  return { wings, width, height }
})

const hovered = ref<string | null>(null)
function enter(name: string | null) {
  hovered.value = name
  emit('hover', name)
}
function keyPick(e: KeyboardEvent, name: string) {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault()
    emit('pick', name)
  }
}
</script>

<template>
  <svg
    :viewBox="`0 0 ${layout.width} ${layout.height}`"
    class="po-plate"
    role="group"
    aria-label="Homes on this level. Choose one to see it."
  >
    <defs>
      <linearGradient id="po-plate-floor" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="rgba(255,255,255,0.10)" />
        <stop offset="1" stop-color="rgba(255,255,255,0.03)" />
      </linearGradient>
    </defs>
    <g v-for="wing in layout.wings" :key="wing.tower">
      <text :x="wing.x0" :y="wing.y0 + TOP - 12" class="po-plate-wing">{{ wing.tower || 'Level' }}</text>
      <!-- the wing's outline and its core -->
      <rect
        :x="wing.x0 - 6"
        :y="wing.y0 + (wing.oneRow ? TOP + ROW_H + CORRIDOR - 6 : TOP - 6)"
        :width="ROW_W + 12"
        :height="wing.oneRow ? ROW_H + 12 : ROW_H * 2 + CORRIDOR + 12"
        rx="14"
        fill="url(#po-plate-floor)"
        stroke="rgba(255,255,255,0.22)"
      />
      <g v-if="!wing.oneRow">
        <rect :x="wing.x0 + ROW_W / 2 - 34" :y="wing.y0 + TOP + ROW_H + 5" width="68" :height="CORRIDOR - 10" rx="5" fill="rgba(255,255,255,0.12)" />
        <text :x="wing.x0 + ROW_W / 2" :y="wing.y0 + TOP + ROW_H + CORRIDOR / 2 + 4" class="po-plate-core">CORE</text>
      </g>
      <g
        v-for="c in wing.cells"
        :key="c.unit.name"
        class="po-plate-unit"
        :class="{ 'is-on': selected === c.unit.name || hovered === c.unit.name }"
        role="button"
        tabindex="0"
        :aria-label="`${c.unit.unit_code}, ${c.unit.label}, ${c.unit.status}`"
        :aria-pressed="selected === c.unit.name"
        @click="emit('pick', c.unit.name)"
        @keydown="keyPick($event, c.unit.name)"
        @pointerenter="enter(c.unit.name)"
        @pointerleave="enter(null)"
        @focus="enter(c.unit.name)"
        @blur="enter(null)"
      >
        <rect
          :x="c.x + 2"
          :y="c.y + 2"
          :width="Math.max(4, c.w - 4)"
          :height="c.h - 4"
          rx="8"
          :fill="FILL[c.unit.status] || '#94a3b8'"
          class="po-plate-room"
        />
        <circle :cx="c.x + c.w / 2" :cy="c.y + c.h / 2" r="14" fill="#ffffff" />
        <text :x="c.x + c.w / 2" :y="c.y + c.h / 2 + 4.5" class="po-plate-pin">{{ c.pin }}</text>
      </g>
    </g>
  </svg>
</template>
