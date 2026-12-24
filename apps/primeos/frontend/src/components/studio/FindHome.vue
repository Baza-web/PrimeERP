<script setup lang="ts">
// Find my home: one slim bar that stays in sight on every screen of the Studio. It asks for the
// budget, the bedrooms and the view; the parent works out which homes fit and lights them up.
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
  /** a price in few letters, in the currency shown */
  short: (value: number) => string
  /** the projects with homes on sale, when the buyer may choose between several */
  projects?: { name: string; project_name: string }[]
  project?: string
  busy?: boolean
}>()
const emit = defineEmits<{ 'update:modelValue': [wish: Wish]; 'update:project': [name: string]; show: [] }>()

const set = (change: Partial<Wish>) => emit('update:modelValue', { ...props.modelValue, ...change })
const value = (event: Event) => (event.target as HTMLSelectElement).value
// Round figures, as a buyer would say them, spread over the homes there are: more steps where most homes lie.
const budgets = computed(() => {
  const sorted = [...props.prices].sort((a, b) => a - b)
  if (!sorted.length || sorted[0] === sorted[sorted.length - 1]) return []
  const steps = [0.05, 0.15, 0.3, 0.45, 0.6, 0.75, 0.88, 0.96].map((part) => {
    const exact = sorted[Math.floor((sorted.length - 1) * part)]
    const round = Math.pow(10, Math.max(0, Math.floor(Math.log10(exact)) - 1)) * 5
    return Math.ceil(exact / round) * round
  })
  return [...new Set(steps)].filter((b) => b < sorted[sorted.length - 1])
})
const chosen = computed(() => props.modelValue.budget !== null || !!props.modelValue.bedrooms || !!props.modelValue.view)
const first = ref<HTMLElement | null>(null)
defineExpose({ focus: () => first.value?.querySelector<HTMLElement>('select:not(:disabled)')?.focus({ preventScroll: true }) })
</script>

<template>
  <section class="po-find" aria-label="Find my home">
    <div class="po-find-head">
      <div class="po-find-title"><span class="lucide-search size-4" aria-hidden="true" /> Find my home</div>
      <div class="po-find-count" role="status">
        <template v-if="busy && !onSale">Loading the homes…</template>
        <template v-else-if="chosen"><strong>{{ found }}</strong> of {{ onSale }} fit</template>
        <template v-else><strong>{{ onSale }}</strong> on sale</template>
      </div>
    </div>
    <div ref="first" class="po-find-fields">
      <select v-if="projects && projects.length > 1" class="po-find-pick" aria-label="Project" :value="project" @change="emit('update:project', value($event))">
        <option v-for="p in projects" :key="p.name" :value="p.name">{{ p.project_name }}</option>
      </select>
      <select v-if="showPrices" class="po-find-pick" :class="{ 'po-find-set': modelValue.budget !== null }" aria-label="Budget" :disabled="!budgets.length" :value="modelValue.budget ?? ''" @change="set({ budget: Number(value($event)) || null })">
        <option value="">Any budget</option>
        <option v-for="b in budgets" :key="b" :value="b">Up to {{ short(b) }}</option>
      </select>
      <select class="po-find-pick" :class="{ 'po-find-set': modelValue.bedrooms }" aria-label="Bedrooms" :disabled="!bedrooms.length" :value="modelValue.bedrooms" @change="set({ bedrooms: Number(value($event)) })">
        <option :value="0">Any bedrooms</option>
        <option v-for="b in bedrooms" :key="b" :value="b">{{ b }} {{ b === 1 ? 'bedroom' : 'bedrooms' }}</option>
      </select>
      <select class="po-find-pick" :class="{ 'po-find-set': modelValue.view }" aria-label="View" :disabled="!views.length" :value="modelValue.view" @change="set({ view: value($event) })">
        <option value="">Any view</option>
        <option v-for="v in views" :key="v" :value="v">{{ v }}</option>
      </select>
    </div>
    <div v-if="chosen" class="po-find-do">
      <button type="button" class="po-btn-gold" :disabled="!found" @click="emit('show')">Show {{ found === 1 ? 'it' : `the ${found}` }}</button>
      <button type="button" class="po-btn-glass" @click="set({ budget: null, bedrooms: 0, view: '' })">Clear</button>
    </div>
  </section>
</template>
