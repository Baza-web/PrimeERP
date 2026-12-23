<script setup lang="ts">
import { computed } from 'vue'
import { PRESETS, accounts, company, range, setPreset, today } from '../../accounts'
import { activeCompany, allCompaniesLabel } from '../../companyStore'

// The company and the days a report is for. They are shared: going from the trial balance to the
// ledger keeps them.
const props = defineProps<{ dates?: 'range' | 'day' | 'none'; all?: boolean; day?: string }>()
const emit = defineEmits<{ 'update:day': [value: string] }>()

const chosen = computed({
  get: () => (props.all && !accounts.companies.some((c) => c.name === activeCompany.value) ? '' : company.value),
  set: (name: string) => (company.value = name),
})
function setDate(which: 'from' | 'to', event: Event) {
  const value = (event.target as HTMLInputElement).value
  if (!value) return
  range.preset = 'custom'
  range[which] = value
  // the first day never comes after the last: the other end follows
  if (range.from > range.to) range[which === 'from' ? 'to' : 'from'] = value
}
function setDay(event: Event) {
  emit('update:day', (event.target as HTMLInputElement).value || today())
}
</script>

<template>
  <div class="po-card acc-filters acc-screen">
    <div class="acc-wide">
      <label class="po-label" for="acc-company">Company</label>
      <select id="acc-company" v-model="chosen" class="po-input">
        <option v-if="all" value="">{{ allCompaniesLabel }}</option>
        <option v-for="c in accounts.companies" :key="c.name" :value="c.name">{{ c.name }}</option>
      </select>
    </div>
    <template v-if="(dates || 'range') === 'range'">
      <div class="acc-wide">
        <label class="po-label" for="acc-preset">Period</label>
        <select
          id="acc-preset"
          class="po-input"
          :value="range.preset"
          @change="setPreset(($event.target as HTMLSelectElement).value)"
        >
          <option v-for="p in PRESETS" :key="p.key" :value="p.key">{{ p.label }}</option>
        </select>
      </div>
      <div>
        <label class="po-label" for="acc-from">From</label>
        <input id="acc-from" type="date" class="po-input" :value="range.from" @change="setDate('from', $event)" />
      </div>
      <div>
        <label class="po-label" for="acc-to">To</label>
        <input id="acc-to" type="date" class="po-input" :value="range.to" @change="setDate('to', $event)" />
      </div>
    </template>
    <div v-else-if="dates === 'day'">
      <label class="po-label" for="acc-day">On</label>
      <input id="acc-day" type="date" class="po-input" :value="day" @change="setDay" />
    </div>
    <slot />
  </div>
</template>
