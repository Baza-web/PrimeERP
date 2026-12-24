<script setup lang="ts">
// Find my home: what a buyer is looking for, by budget, bedrooms and view. A panel in the page, always
// open; the parent works out which homes fit, lights them up on the building and lists them.
import { computed, ref } from 'vue'

export interface Wish {
  budget: number | null
  bedrooms: number
  view: string
}

const props = defineProps<{
  modelValue: Wish
  /** the prices of the homes on sale, in the project's own currency */
  prices: number[]
  bedrooms: number[]
  views: string[]
  found: number
  onSale: number
  showPrices: boolean
  money: (value: number) => string
  /** the projects with homes on sale, when the buyer may choose between several */
  projects?: { name: string; project_name: string }[]
  project?: string
  busy?: boolean
}>()
const emit = defineEmits<{ 'update:modelValue': [wish: Wish]; 'update:project': [name: string]; show: [] }>()

const set = (change: Partial<Wish>) => emit('update:modelValue', { ...props.modelValue, ...change })
// The slider goes through the homes from the cheapest to the dearest, so that a few very dear ones
// do not take up most of it. Each step is a round figure, as a buyer would say it; its end means any price.
const STEPS = 40
const budgets = computed(() => {
  const sorted = [...props.prices].sort((a, b) => a - b)
  if (!sorted.length || sorted[0] === sorted[sorted.length - 1]) return []
  const all = Array.from({ length: STEPS }, (_, i) => {
    const exact = sorted[Math.floor(((sorted.length - 1) * i) / STEPS)]
    const round = Math.pow(10, Math.max(0, Math.floor(Math.log10(exact)) - 1)) / 2
    return Math.ceil(exact / round) * round
  })
  return [...new Set(all)].filter((b) => b < sorted[sorted.length - 1])
})
const at = computed(() => {
  const b = props.modelValue.budget
  const i = b === null ? -1 : budgets.value.findIndex((x) => x >= b)
  return i < 0 ? budgets.value.length : i
})
const slide = (event: Event) => set({ budget: budgets.value[Number((event.target as HTMLInputElement).value)] ?? null })
const budgetText = computed(() => (props.modelValue.budget === null ? 'Any price' : `Up to ${props.money(props.modelValue.budget)}`))
const chosen = computed(() => (props.showPrices && props.modelValue.budget !== null) || !!props.modelValue.bedrooms || !!props.modelValue.view)
const root = ref<HTMLElement | null>(null)
defineExpose({
  /** bring the panel into sight, with the keyboard in it */
  focus(smooth = true) {
    root.value?.scrollIntoView({ behavior: smooth ? 'smooth' : 'auto', block: 'start' })
    const to = root.value?.querySelector<HTMLElement>('input') || root.value?.querySelector<HTMLElement>('.po-find-chip')
    to?.focus({ preventScroll: true })
  },
})
</script>

<template>
  <section ref="root" class="po-find scroll-mt-4" aria-label="Find my home">
    <div class="po-find-head">
      <div>
        <div class="po-find-title">Find my home</div>
        <div class="po-find-count" role="status">
          <template v-if="busy && !onSale">Loading the homes…</template>
          <template v-else-if="chosen"><strong>{{ found }}</strong> of {{ onSale }} homes on sale fit</template>
          <template v-else>Say what the buyer wants and the homes that fit light up. <strong>{{ onSale }}</strong> on sale.</template>
        </div>
      </div>
      <button v-if="chosen" type="button" class="po-btn-glass flex-none" @click="set({ budget: null, bedrooms: 0, view: '' })">Clear</button>
    </div>
    <div class="po-find-fields">
      <div v-if="projects && projects.length > 1" class="po-find-field po-find-wide" role="group" aria-label="Project">
        <span class="po-find-label">Project</span>
        <div class="po-find-chips">
          <button v-for="p in projects" :key="p.name" type="button" class="po-find-chip" :aria-pressed="project === p.name" @click="emit('update:project', p.name)">{{ p.project_name }}</button>
        </div>
      </div>
      <div v-if="showPrices && budgets.length" class="po-find-field">
        <label for="po-find-budget">Budget <span class="po-find-value">{{ budgetText }}</span></label>
        <input id="po-find-budget" type="range" min="0" :max="budgets.length" step="1" :value="at" :aria-valuetext="budgetText" @input="slide" />
      </div>
      <div v-if="bedrooms.length > 1" class="po-find-field" role="group" aria-label="Bedrooms">
        <span class="po-find-label">Bedrooms</span>
        <div class="po-find-chips">
          <button type="button" class="po-find-chip" :aria-pressed="!modelValue.bedrooms" @click="set({ bedrooms: 0 })">Any</button>
          <button v-for="b in bedrooms" :key="b" type="button" class="po-find-chip" :aria-pressed="modelValue.bedrooms === b" @click="set({ bedrooms: b })">{{ b }}</button>
        </div>
      </div>
      <div v-if="views.length > 1" class="po-find-field" role="group" aria-label="View">
        <span class="po-find-label">Looks out on</span>
        <div class="po-find-chips">
          <button type="button" class="po-find-chip" :aria-pressed="!modelValue.view" @click="set({ view: '' })">Any</button>
          <button v-for="v in views" :key="v" type="button" class="po-find-chip" :aria-pressed="modelValue.view === v" @click="set({ view: v })">{{ v }}</button>
        </div>
      </div>
    </div>
    <button v-if="chosen" type="button" class="po-btn-gold po-find-show" :disabled="!found" @click="emit('show')">
      {{ !found ? 'No home fits yet' : found === 1 ? 'Show the home that fits' : `Show the ${found} homes that fit` }}
    </button>
  </section>
</template>
