<script setup lang="ts">
// What a buyer is looking for: budget, bedrooms and the view. The parent works out which homes
// fit, lights them up on the building and lists them.
import { computed } from 'vue'

export interface Wish {
  budget: number | null
  bedrooms: number
  view: string
}

const props = defineProps<{
  modelValue: Wish
  /** the lowest and highest price of the homes on sale, in the project's own currency */
  prices: { low: number; high: number } | null
  bedrooms: number[]
  views: string[]
  found: number
  onSale: number
  showPrices: boolean
  money: (value: number) => string
}>()
const emit = defineEmits<{ 'update:modelValue': [wish: Wish]; close: [] }>()

const set = (change: Partial<Wish>) => emit('update:modelValue', { ...props.modelValue, ...change })
const STEPS = 60
// the slider runs in even steps from the cheapest home to the dearest; its end means any price
const at = computed(() => {
  const p = props.prices
  if (!p || props.modelValue.budget === null || p.high <= p.low) return STEPS
  return Math.round(((props.modelValue.budget - p.low) / (p.high - p.low)) * STEPS)
})
function slide(event: Event) {
  const p = props.prices!
  const step = Number((event.target as HTMLInputElement).value)
  if (step >= STEPS) return set({ budget: null })
  // up to a round figure, as a buyer would say it
  const exact = p.low + ((p.high - p.low) * step) / STEPS
  const round = Math.pow(10, Math.max(0, Math.floor(Math.log10(exact)) - 1)) / 2
  set({ budget: Math.ceil(exact / round) * round })
}
const budgetText = computed(() => (props.modelValue.budget === null ? 'Any price' : `Up to ${props.money(props.modelValue.budget)}`))
const chosen = computed(() => props.modelValue.budget !== null || !!props.modelValue.bedrooms || !!props.modelValue.view)
</script>

<template>
  <section class="po-find" aria-label="Find a home">
    <div class="po-find-head">
      <div>
        <div class="po-find-title">Find my home</div>
        <div class="po-find-count" aria-live="polite">
          <template v-if="chosen"><strong>{{ found }}</strong> of {{ onSale }} homes on sale fit</template>
          <template v-else>Say what the buyer wants and the homes that fit light up.</template>
        </div>
      </div>
      <div class="flex gap-2">
        <button v-if="chosen" type="button" class="po-btn-glass" @click="set({ budget: null, bedrooms: 0, view: '' })">Clear</button>
        <button type="button" class="po-btn-glass !px-3" aria-label="Close find my home" @click="emit('close')">
          <span class="lucide-x size-5" aria-hidden="true" />
        </button>
      </div>
    </div>
    <div class="po-find-fields">
      <div v-if="showPrices && prices && prices.high > prices.low" class="po-find-field">
        <label for="po-find-budget">Budget <span class="po-find-value">{{ budgetText }}</span></label>
        <input id="po-find-budget" type="range" min="0" :max="STEPS" step="1" :value="at" :aria-valuetext="budgetText" @input="slide" />
      </div>
      <div v-if="bedrooms.length > 1" class="po-find-field" role="group" aria-label="Bedrooms">
        <span class="po-find-label">Bedrooms</span>
        <div class="flex flex-wrap gap-2">
          <button type="button" class="po-find-chip" :aria-pressed="!modelValue.bedrooms" @click="set({ bedrooms: 0 })">Any</button>
          <button v-for="b in bedrooms" :key="b" type="button" class="po-find-chip" :aria-pressed="modelValue.bedrooms === b" @click="set({ bedrooms: b })">{{ b }}</button>
        </div>
      </div>
      <div v-if="views.length > 1" class="po-find-field" role="group" aria-label="View">
        <span class="po-find-label">Looks out on</span>
        <div class="flex flex-wrap gap-2">
          <button type="button" class="po-find-chip" :aria-pressed="!modelValue.view" @click="set({ view: '' })">Any</button>
          <button v-for="v in views" :key="v" type="button" class="po-find-chip" :aria-pressed="modelValue.view === v" @click="set({ view: v })">{{ v }}</button>
        </div>
      </div>
    </div>
  </section>
</template>
