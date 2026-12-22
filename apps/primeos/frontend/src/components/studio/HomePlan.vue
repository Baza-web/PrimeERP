<script setup lang="ts">
// The plan of one home, on its own: which side has the view, which side is the wall to the
// corridor, and what is on either side of it. Choosing a room moves the drawing slowly in on that
// room and only that room stays; "Whole home" moves back out. The same sample layout as the plan of
// the level (homePlan.ts), so the home stands the way it does there.
import { computed, ref, watch } from 'vue'
import ViewEdge from './ViewEdge.vue'
import AroundView from './AroundView.vue'
import type { Around } from './around'
import { ROW_H, drawHome, frameOn, rowHomes, rowsOf, useCamera, type Frame, type PlateUnit, type Zone } from './homePlan'

const props = defineProps<{
  unit: PlateUnit
  /** the homes of its wing on its level, in the floor's order; empty when it has no floor */
  neighbours: PlateUnit[]
  /** the pictures of this type of home, to go from a room on the plan to the room itself */
  pictures: { row: string; title: string }[]
  around?: Around | null
}>()
const emit = defineEmits<{ open: [row: string] }>()

const EDGE = 34
const WALL = 26
const SIDE = 26

const place = computed(() => {
  const { front, back } = rowsOf(props.neighbours)
  const inBack = back.some((u) => u.name === props.unit.name)
  const row = inBack ? back : front
  const at = row.findIndex((u) => u.name === props.unit.name)
  if (at < 0) return { home: drawHome(props.unit, 0, 0, 150, ROW_H, true, false, ''), left: null, right: null, known: false }
  const n = props.neighbours.length
  const home = rowHomes(row, 0, 0, inBack, (i) => (inBack ? n - 1 - i : i))[at]
  return { home, left: row[at - 1] || null, right: row[at + 1] || null, known: true }
})
const home = computed(() => place.value.home)
const edgeY = computed(() => (home.value.outerUp ? home.value.y - EDGE : home.value.y + home.value.h))
const wallY = computed(() => (home.value.outerUp ? home.value.y + home.value.h : home.value.y - WALL))
const whole = computed<Frame>(() => ({
  x: home.value.x - SIDE,
  y: home.value.y - (home.value.outerUp ? EDGE : WALL) - 4,
  w: home.value.w + SIDE * 2,
  h: home.value.h + EDGE + WALL + 8,
}))

const chosen = ref<string | null>(null)
const room = computed<Zone | null>(() => home.value.zones.find((z) => z.key === chosen.value) || null)
const target = computed(() => (room.value ? frameOn(room.value, whole.value, 1.5) : whole.value))
const { viewBox } = useCamera(target)
watch(
  () => props.unit.name,
  () => (chosen.value = null),
)
const sideLine = (z: Zone) => (z.side === 'view' ? `View side${props.unit.view ? ` · ${props.unit.view}` : ''}` : 'Wall side')

// The picture of a room, when the type has one whose title says so. Two rooms never share one:
// "Bedroom 2" is not shown the master bedroom.
const WORDS: Record<string, RegExp> = {
  balcony: /balcony|terrace/i,
  living: /living|lounge|dining|studio/i,
  kitchen: /kitchen|pantry/i,
  entrance: /entrance|foyer|entry/i,
  bed1: /master|bedroom 1\b|^bedroom$/i,
  bath1: /bathroom|master bath|en.?suite/i,
}
function picture(z: Zone) {
  const n = /^(bed|bath)(\d)$/.exec(z.key)
  const words = WORDS[z.key] || (n ? new RegExp(`${n[1] === 'bed' ? 'bed(room)?' : 'bath(room)?'} ${n[2]}\\b`, 'i') : null)
  const fits = (t: string) => (z.key === 'bed1' ? !/bath/i.test(t) : z.key === 'living' ? !/balcony|terrace/i.test(t) : true)
  return words ? props.pictures.find((p) => words.test(p.title) && fits(p.title)) || null : null
}
const shown = computed(() => (room.value ? picture(room.value) : null))
const toggle = (key: string) => (chosen.value = chosen.value === key ? null : key)
function onKey(e: KeyboardEvent, key: string) {
  if (e.key !== 'Enter' && e.key !== ' ') return
  e.preventDefault()
  toggle(key)
}
</script>

<template>
  <div class="po-homeplan" @keydown.esc="chosen = null">
    <AroundView v-if="around" class="po-homeplan-behind" :around="around" :turn="unit.view" quiet aria-hidden="true" />
    <svg :viewBox="viewBox" class="po-homeplan-svg" :class="{ 'is-room': room }" role="group" :aria-label="`Sample plan of ${unit.unit_code}. Choose a room to see it closer.`">
      <ViewEdge :around="around" :x="home.x" :y="edgeY" :w="home.w" :h="EDGE - 3" :up="home.outerUp" :view="unit.view" :size="6.5" class="po-homeplan-around" />
      <!-- the corridor: the home's wall side -->
      <g class="po-homeplan-around" aria-hidden="true">
        <rect :x="home.x" :y="wallY" :width="home.w" :height="WALL" class="po-homeplan-wall" />
        <text :x="home.x + home.w / 2" :y="wallY + WALL / 2 + 2.4" class="po-homeplan-note">Wall side · corridor and front door</text>
        <template v-if="place.known">
          <text :transform="`translate(${home.x - SIDE / 2 + 2} ${home.y + home.h / 2}) rotate(-90)`" class="po-homeplan-next">{{ place.left ? `Wall to ${place.left.unit_code}` : 'End wall' }}</text>
          <text :transform="`translate(${home.x + home.w + SIDE / 2 + 2} ${home.y + home.h / 2}) rotate(-90)`" class="po-homeplan-next">{{ place.right ? `Wall to ${place.right.unit_code}` : 'End wall' }}</text>
        </template>
      </g>
      <g class="po-homeplan-home">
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
      </g>
      <!-- everything but the chosen room steps back -->
      <path
        class="po-homeplan-veil"
        fill-rule="evenodd"
        :d="`M${whole.x - 400} ${whole.y - 400}h${whole.w + 800}v${whole.h + 800}h${-whole.w - 800}Z` + (room ? `M${room.x} ${room.y}h${room.w}v${room.h}h${-room.w}Z` : '')"
      />
      <g
        v-for="z in home.zones"
        :key="z.key"
        class="po-homeplan-zone"
        :class="{ 'is-on': chosen === z.key }"
        role="button"
        tabindex="0"
        :aria-label="`${z.label}. ${sideLine(z)}. ${z.note}`"
        :aria-pressed="chosen === z.key"
        @click="toggle(z.key)"
        @keydown="onKey($event, z.key)"
      >
        <rect :x="z.x" :y="z.y" :width="z.w" :height="z.h" />
        <text v-if="!room && z.w >= z.label.split(' ')[0].length * 3" :x="z.x + z.w / 2" :y="z.y + z.h / 2 + (z.side === 'view' && z.key !== 'balcony' ? (home.outerUp ? 1 : -1) * z.h * 0.24 + 1.6 : 1.6)">{{ z.label.split(' ')[0] === 'Bathroom' ? 'Bath' : z.label.replace(/ and dining| bedroom| room/, '') }}</text>
      </g>
    </svg>

    <div class="po-homeplan-card" aria-live="polite">
      <template v-if="room">
        <div class="min-w-0">
          <div class="font-bold">{{ room.label }}</div>
          <div class="text-sm" :class="room.side === 'view' ? 'text-cyan-200' : 'text-indigo-200'">{{ sideLine(room) }}</div>
          <div class="text-sm opacity-80">{{ room.note }}</div>
        </div>
        <div class="flex flex-wrap gap-2">
          <button v-if="shown" type="button" class="po-homeplan-btn is-main" @click="emit('open', shown.row)">
            <span class="lucide-image size-4" aria-hidden="true" /> See the room
          </button>
          <button type="button" class="po-homeplan-btn" @click="chosen = null"><span class="lucide-arrow-left size-4" aria-hidden="true" /> Whole home</button>
        </div>
      </template>
      <div v-else class="text-sm opacity-90">
        <b>{{ unit.unit_code }}</b> · choose a room to go closer. Sample layout drawn from the home's type and size, not the architect's plan.
      </div>
    </div>
  </div>
</template>
