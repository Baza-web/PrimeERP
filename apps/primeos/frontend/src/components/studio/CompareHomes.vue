<script setup lang="ts">
// Two or three homes side by side, for a buyer who is choosing between them. Every figure is the
// home's own from the inventory; a line says which home has the lowest price or the most space, and
// nothing is recommended.
import { computed, onBeforeUnmount, nextTick, onMounted, ref, watch } from 'vue'
import { partName } from './homeJourney'
import type { PlateUnit } from './homePlan'
import { clock, homeSun, type SunSite } from './sun'

export interface Compared {
  unit: PlateUnit
  neighbours: PlateUnit[]
  picture: { url: string; ai: boolean } | null
  /** as they are written elsewhere in the Studio */
  status: string
  price: number | null
  demoPrice?: boolean
  priceText: string
  perArea: string
  sizeText: string
  level: string
  wing: string
  sample: boolean
  faces: number | null
  /** drawn from its real floor plan */
  real?: boolean
}
const props = defineProps<{ homes: Compared[]; project: string; showPrices: boolean; site: SunSite | null }>()
const emit = defineEmits<{ close: []; open: [name: string]; remove: [name: string] }>()

/** which homes hold the best of a figure, when they are not all the same */
function best(values: (number | null)[], pick: (...v: number[]) => number) {
  const known = values.filter((v): v is number => !!v)
  if (known.length < values.length || new Set(known).size < 2) return values.map(() => false)
  const top = pick(...known)
  return values.map((v) => v === top)
}
const sun = computed(() =>
  props.homes.map((h) => {
    if (!props.site || h.faces === null || h.unit.bedrooms == null || !h.unit.size) return ''
    const times = homeSun(h.unit, h.neighbours, props.site, h.faces, h.real)
    return times.length ? times.map(([a, b]) => `${clock(a)} to ${clock(b)}`).join(', ') : 'No direct sun'
  }),
)
const rows = computed(() => {
  const h = props.homes
  const plain = (label: string, values: string[]) => ({ label, values, marks: values.map(() => '') })
  const marked = (label: string, values: string[], tops: boolean[], word: string) => ({ label, values, marks: tops.map((t) => (t ? word : '')) })
  return [
    ...(props.showPrices ? [marked(h.some((x) => x.demoPrice && x.price) ? 'List price (demo prices)' : 'List price', h.map((x) => x.priceText), best(h.map((x) => x.price), Math.min), 'Lowest'), plain('Price per area', h.map((x) => x.perArea))] : []),
    marked('Size', h.map((x) => x.sizeText), best(h.map((x) => x.unit.size), Math.max), 'Largest'),
    plain('Bedrooms', h.map((x) => `${x.unit.bedrooms ?? '—'}`)),
    plain('Level', h.map((x) => x.level)),
    plain(partName(props.homes.map((x) => x.wing)), h.map((x) => x.wing || '—')),
    plain('Looks out on', h.map((x) => x.unit.view || '—')),
    ...(sun.value.some(Boolean) ? [plain(props.homes.some((h) => h.real) ? 'Sun on the balcony side today' : 'Sun in the living room today', sun.value.map((s) => s || 'Not set'))] : []),
  ].map((r) => ({ ...r, same: new Set(r.values).size === 1 }))
})

const panel = ref<HTMLElement | null>(null)
const before = document.activeElement as HTMLElement | null
function keys(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.stopPropagation()
    return emit('close')
  }
  if (e.key !== 'Tab' || !panel.value) return
  const all = [...panel.value.querySelectorAll<HTMLElement>('button')]
  const [a, z] = [all[0], all[all.length - 1]]
  if (e.shiftKey ? document.activeElement === a || document.activeElement === panel.value : document.activeElement === z) {
    e.preventDefault()
    ;(e.shiftKey ? z : a).focus()
  }
}
onMounted(() => panel.value?.focus())
// the button that took a home out has gone with it: the keyboard stays in the comparison
watch(() => props.homes.length, () => nextTick(() => panel.value?.focus()))
onBeforeUnmount(() => before?.focus?.())
</script>

<template>
  <div ref="panel" class="po-compare" role="dialog" aria-modal="true" aria-label="Compare homes" tabindex="-1" @keydown="keys">
    <header class="po-compare-head">
      <div>
        <h2>Side by side</h2>
        <p>{{ project }}</p>
      </div>
      <button type="button" class="po-btn-glass !px-3" aria-label="Close" @click="emit('close')"><span class="lucide-x size-5" aria-hidden="true" /></button>
    </header>
    <table class="po-compare-grid po-keep-table">
      <thead>
        <tr>
          <th v-for="(h, i) in homes" :key="h.unit.name" scope="col" :style="{ animationDelay: `${i * 90}ms` }">
            <div class="po-compare-pic">
              <img v-if="h.picture" :src="h.picture.url" alt="" />
              <span v-else class="lucide-house size-10 opacity-60" aria-hidden="true" />
              <button type="button" class="po-compare-off" :aria-label="`Take ${h.unit.unit_code} out`" @click="emit('remove', h.unit.name)"><span class="lucide-x size-4" aria-hidden="true" /></button>
            </div>
            <span v-if="h.picture?.ai" class="po-compare-ai">AI concept visual</span>
            <strong>{{ h.unit.unit_code }}</strong>
            <span class="po-compare-type">{{ h.unit.label }}</span>
            <span class="po-compare-status">{{ h.status }}<template v-if="h.sample"> · Sample data</template></span>
          </th>
        </tr>
      </thead>
      <tbody v-for="r in rows" :key="r.label" :class="{ 'is-same': r.same }">
        <tr><th :colspan="homes.length" scope="rowgroup">{{ r.label }}<span v-if="r.same && homes.length > 1"> · the same</span></th></tr>
        <tr>
          <td v-for="(v, i) in r.values" :key="i">{{ v }}<em v-if="r.marks[i]">{{ r.marks[i] }}</em></td>
        </tr>
      </tbody>
      <tfoot>
        <tr>
          <td v-for="h in homes" :key="h.unit.name"><button type="button" class="po-btn-gold" @click="emit('open', h.unit.name)">Go inside</button></td>
        </tr>
      </tfoot>
    </table>
    <p class="po-compare-note">
      <template v-if="homes.some((h) => h.picture)">Pictures show the apartment type, not this very home. </template>
      <template v-if="sun.some(Boolean)">{{ homes.some((h) => h.real) ? 'Sun times are worked out from the way each home stands; clouds, nearby buildings and the rest of the building are not counted.' : 'Sun times are worked out for a sample layout; clouds, nearby buildings and the other wings are not counted.' }}</template>
    </p>
  </div>
</template>
