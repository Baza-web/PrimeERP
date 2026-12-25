<script setup lang="ts">
// HR: how many days of each kind each person has in a year (prime_os/leave_desk.py).
import { computed, reactive, ref, watch } from 'vue'
import { call, toast } from 'frappe-ui'
import { activeCompany } from '../../companyStore'
import { act, errorMessage } from '../../docActions'
import { dayText } from '../../leave'

interface Line { given: number; taken: number; waiting: number; left: number }
interface Person { name: string; person: string; company: string; department: string | null; joined: string; joined_in_year: boolean; days: Record<string, Line>; signs_in: boolean; answers: string | null; sample: boolean }
const thisYear = new Date().getFullYear()
const year = ref(thisYear)
const got = ref<{ year: number; people: Person[]; types: string[]; kinds: { name: string; unpaid: number; counts_off: number }[]; may_change: boolean; manages: boolean } | null>(null)
const error = ref('')
let turn = 0
async function load() {
  const mine = ++turn
  error.value = ''
  try {
    const found = await call('primeos.prime_os.leave_desk.people', { company: activeCompany.value || undefined, year: year.value })
    if (mine !== turn) return
    got.value = found as typeof got.value
    chosen.value = chosen.value.filter((n) => got.value!.people.some((p) => p.name === n))
  } catch (e) {
    if (mine === turn) error.value = errorMessage(e)
  }
}
/** the kinds in use this year */
const used = computed(() => (got.value?.types || []).filter((t) => got.value!.people.some((p) => p.days[t])))
const chosen = ref<string[]>([])
const all = computed({
  get: () => !!got.value?.people.length && chosen.value.length === got.value.people.length,
  set: (on: boolean) => (chosen.value = on ? got.value!.people.map((p) => p.name) : []),
})
const form = reactive({ type: '', days: null as number | null, busy: false })
const refused = ref<{ person: string; why: string }[]>([])
const joined = computed(() => (got.value?.people || []).filter((p) => p.joined_in_year && chosen.value.includes(p.name)))
async function give() {
  if (form.busy || form.days === null || !form.type || !chosen.value.length) return
  form.busy = true
  try {
    const out = (await call('primeos.prime_os.leave_desk.give_days', { year: year.value, leave_type: form.type, days: form.days, employees: JSON.stringify(chosen.value) })) as { done: number; same: number; refused: { person: string; why: string }[] }
    refused.value = out.refused
    toast.success(out.done ? `Set for ${out.done} ${out.done === 1 ? 'person' : 'people'}` : 'Nothing to change')
    if (!out.refused.length) chosen.value = []
  } catch (e) {
    toast.error(errorMessage(e))
  }
  form.busy = false
  await load()
}
async function countOff(name: string, counted: boolean) {
  await act('Saved', () => call('primeos.prime_os.leave_desk.count_days_off', { leave_type: name, counted: counted ? 1 : 0 }))
  await load()
}
watch([activeCompany, year], () => { refused.value = []; load() })
load()
</script>

<template>
  <section aria-label="Leave days">
    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <p class="text-gray-700">How many days each person has in the year.</p>
      <div class="po-meet-chips"><button v-for="y in [thisYear, thisYear + 1]" :key="y" type="button" class="po-chip" :aria-pressed="year === y" @click="year = y">{{ y }}</button></div>
    </div>
    <div v-if="error" class="po-alert mb-4" role="alert">{{ error }}</div>
    <p v-if="!got && !error" class="text-sm text-gray-500">Loading…</p>
    <template v-if="got">
      <form v-if="got.may_change && got.people.length" class="po-card mb-4 grid gap-4 p-5" @submit.prevent="give">
        <h3 class="text-lg font-extrabold text-gray-900">Set days for {{ year }}</h3>
        <fieldset><legend class="po-label">Kind of leave</legend><div class="po-meet-chips"><button v-for="t in got.types" :key="t" type="button" class="po-chip" :aria-pressed="form.type === t" @click="form.type = t">{{ t }}</button></div></fieldset>
        <div class="flex flex-wrap items-end gap-3"><div><label class="po-label" for="ld-days">Days in the year</label><input id="ld-days" v-model.number="form.days" type="number" min="0" max="366" step="0.5" class="po-input max-w-36" required /></div>
          <button type="submit" class="po-btn-primary min-h-11" :disabled="form.busy || !form.type || form.days === null || !chosen.length">{{ form.busy ? 'Saving…' : chosen.length ? `Set for ${chosen.length} ${chosen.length === 1 ? 'person' : 'people'}` : 'Choose people below' }}</button></div>
        <p v-if="joined.length" class="text-sm text-amber-800">{{ joined.map((p) => `${p.person} joined on ${dayText(p.joined)}`).join('. ') }}. If the first year counts fewer days, set theirs separately.</p>
        <ul v-if="refused.length" class="text-sm font-semibold text-red-700" role="alert"><li v-for="r in refused" :key="r.person">{{ r.person }}: {{ r.why }}</li></ul>
      </form>
      <p v-if="!got.people.length" class="po-empty">No employees yet.</p>
      <div v-else class="po-card overflow-x-auto p-4"><table class="w-full text-sm">
        <thead class="text-left text-xs uppercase tracking-wide text-gray-500"><tr><th v-if="got.may_change" class="w-10 py-2"><input v-model="all" type="checkbox" class="size-5" aria-label="Choose everybody" /></th><th class="py-2 font-medium">Name</th><th v-for="t in used" :key="t" class="py-2 text-right font-medium">{{ t }}</th><th class="py-2 pl-6 font-medium">Answered by</th></tr></thead>
        <tbody class="divide-y divide-gray-100"><tr v-for="p in got.people" :key="p.name">
          <td v-if="got.may_change" class="py-2"><input v-model="chosen" :value="p.name" type="checkbox" class="size-5" :aria-label="`Choose ${p.person}`" /></td>
          <td class="py-2 font-medium text-gray-900">{{ p.person }} <span v-if="p.sample" class="po-pill bg-gray-100 text-gray-700">Sample</span></td>
          <td v-for="t in used" :key="t" class="py-2 text-right tabular-nums"><template v-if="p.days[t]"><strong>{{ p.days[t].left }}</strong> of {{ p.days[t].given }} left</template><template v-else>–</template></td>
          <td class="py-2 pl-6 text-gray-600">{{ p.answers || 'HR' }}</td></tr></tbody></table></div>
      <div v-if="got.manages" class="po-card mt-4 p-5"><h3 class="text-lg font-extrabold text-gray-900">Weekends and holidays inside a leave</h3>
        <p class="mb-2 text-sm text-gray-600">Friday to Monday with the weekend off is two days, or four if you count the days off too.</p>
        <ul class="divide-y divide-gray-100"><li v-for="k in got.kinds" :key="k.name" class="flex flex-wrap items-center justify-between gap-2 py-2"><span class="text-gray-800">{{ k.name }}</span>
          <div class="po-meet-chips" role="group" :aria-label="k.name"><button type="button" class="po-chip" :aria-pressed="!k.counts_off" @click="k.counts_off && countOff(k.name, false)">Not counted</button><button type="button" class="po-chip" :aria-pressed="!!k.counts_off" @click="!k.counts_off && countOff(k.name, true)">Counted</button></div></li></ul></div>
    </template>
  </section>
</template>
