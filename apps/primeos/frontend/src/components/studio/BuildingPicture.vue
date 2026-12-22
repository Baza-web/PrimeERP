<script setup lang="ts">
// The building as its own picture shows it, with every level clickable on the facade. The areas
// (one for each face of a tower or wing, marked on the photo) say where the floors are; the levels
// are spaced evenly up each face. Choosing a level here opens that level, as the levels list does.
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
}>()
const emit = defineEmits<{ pick: [floor: StackFloor] }>()

const host = ref<HTMLDivElement | null>(null)
const natural = ref({ w: 16, h: 9 })
const box = ref({ w: 0, h: 0 })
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
  // An upright screen would leave a wide picture tiny: fill the height and let it move sideways.
  if (w / h < aspect * 0.7) box.value = { w: Math.round(h * aspect), h }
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
const same = (a: StackFloor, b?: { tower: string; floor: number } | null) => !!b && a.tower === b.tower && a.floor === b.floor
const label = (f: StackFloor) => {
  const span = Math.max(1, f.span || 1)
  const level = span > 1 ? `Levels ${f.floor}–${f.floor + span - 1}` : `Level ${f.floor}`
  const free = f.units.filter((u) => u.status === 'Available').length
  return `${f.tower ? f.tower + ' · ' : ''}${level} · ${free} of ${f.units.length} available`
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
  <div class="po-facade">
    <div ref="host" class="po-facade-scroll">
      <div class="po-facade-box" :style="{ width: box.w + 'px', height: box.h + 'px' }">
        <img :src="src" :alt="title" draggable="false" @load="loaded" />
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <polygon
            v-for="b in bands"
            :key="b.key"
            :points="b.points"
            class="po-facade-band"
            :class="{ 'po-facade-on': same(b.floor, active), 'po-facade-chosen': same(b.floor, selected) }"
            @pointerenter="!coarse && (active = b.floor)"
            @pointerleave="!coarse && (active = null)"
            @click="choose(b.floor)"
          />
        </svg>
      </div>
    </div>
    <span v-if="aiGenerated" class="po-ai-tag po-facade-ai">AI concept visual</span>
    <div class="po-facade-bar" :class="{ 'po-facade-bar-touch': coarse }" aria-live="polite">
      <template v-if="active">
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
