<script lang="ts">
import { reactive } from 'vue'
import { ask } from '../../accounts'

export interface AccountRow {
  name: string
  account_name: string
  account_number: string | null
  root_type: string
  account_type: string | null
  account_currency: string
}
// A company's accounts, read once and shared by every picker on the page.
const lists = reactive<Record<string, AccountRow[]>>({})
const asked: Record<string, Promise<any>> = {}
export function accountsOf(company: string, again = false) {
  if (!asked[company] || again) {
    asked[company] = ask('reports.accounts', { company })
      .then((rows: AccountRow[]) => (lists[company] = rows))
      .catch(() => delete asked[company])
  }
  return asked[company]
}
export const accountRow = (company: string, name: string) => (lists[company] || []).find((a) => a.name === name)
</script>

<script setup lang="ts">
import { computed, watch } from 'vue'
import { changed } from '../../accounts'

const props = defineProps<{
  modelValue: string
  company: string
  kinds?: string[]
  roots?: string[]
  inputId?: string
  placeholder?: string
  label?: string
}>()
defineEmits<{ 'update:modelValue': [value: string] }>()

watch(
  () => [props.company, changed.value] as const,
  ([name], old) => name && accountsOf(name, !!old && old[1] !== changed.value),
  { immediate: true },
)
const NAMES: Record<string, string> = {
  Asset: 'What we own',
  Liability: 'What we owe',
  Equity: 'Capital',
  Income: 'Income',
  Expense: 'Expenses',
}
const groups = computed(() => {
  const rows = (lists[props.company] || []).filter(
    (a) =>
      (!props.kinds || props.kinds.includes(a.account_type || '')) && (!props.roots || props.roots.includes(a.root_type)),
  )
  return Object.keys(NAMES)
    .map((root) => ({ title: NAMES[root], rows: rows.filter((a) => a.root_type === root) }))
    .filter((g) => g.rows.length)
})
// a heading, or an account out of use, can be the one in view though it is not offered
const other = computed(
  () => !!props.modelValue && !groups.value.some((g) => g.rows.some((a) => a.name === props.modelValue)),
)
</script>

<template>
  <select
    :id="inputId"
    class="po-input"
    :value="modelValue"
    :aria-label="label"
    @change="$emit('update:modelValue', ($event.target as HTMLSelectElement).value)"
  >
    <option value="">{{ placeholder || 'Choose an account…' }}</option>
    <option v-if="other" :value="modelValue">{{ modelValue.replace(/ - [^-]+$/, '') }}</option>
    <optgroup v-for="g in groups" :key="g.title" :label="g.title">
      <option v-for="a in g.rows" :key="a.name" :value="a.name">
        {{ a.account_number ? a.account_number + ' ' : '' }}{{ a.account_name }}
      </option>
    </optgroup>
  </select>
</template>
