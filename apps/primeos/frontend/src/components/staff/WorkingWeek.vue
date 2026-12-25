<script setup lang="ts">
// HR: which weekdays are off, and the holidays of the year, for each company (prime_os/leave_desk.py).
import { reactive, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { activeCompany } from '../../companyStore'
import { act, errorMessage } from '../../docActions'
import { dayText } from '../../leave'

interface Holiday { day: string; what: string }
interface Company { company: string; entered: boolean; week: number[]; holidays: Holiday[]; suggested: Holiday[] }
const WEEK = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const thisYear = new Date().getFullYear()
const year = ref(thisYear)
const got = ref<{ companies: Company[]; manages: boolean } | null>(null)
const error = ref('')
let turn = 0
async function load() {
  const mine = ++turn
  error.value = ''
  try {
    const found = await call('primeos.prime_os.leave_desk.calendar', { company: activeCompany.value || undefined, year: year.value })
    if (mine === turn) got.value = found as typeof got.value
  } catch (e) {
    if (mine === turn) error.value = errorMessage(e)
  }
}
const form = reactive({ company: '', week: [] as number[], holidays: [] as Holiday[], suggested: false, busy: false })
function edit(c: Company) {
  Object.assign(form, { company: c.company, week: c.entered ? [...c.week] : [6], suggested: !c.entered && !!c.suggested.length, holidays: (c.entered ? c.holidays : c.suggested).map((h) => ({ ...h })) })
}
const flip = (n: number) => (form.week = form.week.includes(n) ? form.week.filter((d) => d !== n) : [...form.week, n])
async function save() {
  if (form.busy) return
  form.busy = true
  const holidays = form.holidays.filter((h) => h.day || h.what.trim())
  const ok = await act(`${year.value} is entered for ${form.company}`, () => call('primeos.prime_os.leave_desk.set_calendar', { company: form.company, year: year.value, week: JSON.stringify(form.week), holidays: JSON.stringify(holidays) }))
  form.busy = false
  if (ok) form.company = ''
  await load()
}
watch([activeCompany, year], () => { form.company = ''; load() })
load()
</script>

<template>
  <section aria-label="Holidays">
    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <p class="text-gray-700">Days off are not counted when somebody asks for leave.</p>
      <div class="po-meet-chips"><button v-for="y in [thisYear, thisYear + 1]" :key="y" type="button" class="po-chip" :aria-pressed="year === y" @click="year = y">{{ y }}</button></div>
    </div>
    <div v-if="error" class="po-alert mb-4" role="alert">{{ error }}</div>
    <p v-if="!got && !error" class="text-sm text-gray-500">Loading…</p>
    <ul v-if="got" class="grid gap-3"><li v-for="c in got.companies" :key="c.company" class="po-card p-4">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div class="min-w-0"><h3 class="font-bold text-gray-900">{{ c.company }}</h3>
          <p v-if="c.entered" class="text-sm text-gray-700">Off each week: {{ c.week.map((n) => WEEK[n]).join(', ') || 'no day' }}. {{ c.holidays.length }} {{ c.holidays.length === 1 ? 'holiday' : 'holidays' }}.</p>
          <p v-else class="text-sm font-semibold text-amber-800">{{ year }} is not entered yet. Nobody can ask for leave in it until it is.</p></div>
        <button v-if="got.manages && form.company !== c.company" type="button" class="min-h-11" :class="c.entered ? 'po-btn' : 'po-btn-primary'" @click="edit(c)">{{ c.entered ? 'Change' : `Enter ${year}` }}</button>
      </div>
      <details v-if="c.entered && c.holidays.length && form.company !== c.company" class="po-remind-text text-sm text-gray-700"><summary class="flex min-h-11 cursor-pointer items-center gap-1 font-semibold"><span class="lucide-chevron-right size-4" aria-hidden="true" /> See the holidays</summary>
        <ul class="grid gap-1 sm:grid-cols-2"><li v-for="h in c.holidays" :key="h.day" class="flex gap-3"><span class="w-24 flex-none font-semibold">{{ dayText(h.day, true) }}</span>{{ h.what }}</li></ul></details>

      <form v-if="form.company === c.company" class="po-todo-form" @submit.prevent="save">
        <fieldset><legend class="po-label">Which days are off every week?</legend><div class="po-meet-chips"><button v-for="(d, n) in WEEK" :key="d" type="button" class="po-chip" :aria-pressed="form.week.includes(n)" @click="flip(n)">{{ d }}</button></div></fieldset>
        <fieldset><legend class="po-label">Holidays in {{ year }}</legend>
          <p v-if="form.suggested" class="mb-2 text-sm font-semibold text-amber-800">This list comes from a free public source. Check it against the official one, and remove days your business works.</p>
          <p v-else-if="!c.entered" class="mb-2 text-sm text-gray-700">There is no ready list for {{ year }}. Add the days as they are announced; you can come back.</p>
          <ul class="grid gap-2"><li v-for="(h, i) in form.holidays" :key="i" class="flex flex-wrap items-center gap-2"><input v-model="h.day" type="date" class="po-input max-w-44" :min="`${year}-01-01`" :max="`${year}-12-31`" :aria-label="`Day of holiday ${i + 1}`" required /><input v-model="h.what" type="text" class="po-input min-w-40 flex-1" maxlength="120" :aria-label="`Name of holiday ${i + 1}`" required /><button type="button" class="po-btn min-h-11 min-w-11" :aria-label="`Remove ${h.what || 'this holiday'}`" @click="form.holidays.splice(i, 1)"><span class="lucide-x size-4" aria-hidden="true" /></button></li></ul>
          <button type="button" class="po-btn mt-2 min-h-11" @click="form.holidays.push({ day: '', what: '' })"><span class="lucide-plus size-4" aria-hidden="true" /> Add a holiday</button></fieldset>
        <div class="flex flex-wrap gap-2"><button type="submit" class="po-btn-primary min-h-11" :disabled="form.busy">{{ form.busy ? 'Saving…' : 'Save' }}</button><button type="button" class="po-btn min-h-11" @click="form.company = ''">Cancel</button></div>
      </form>
    </li></ul>
  </section>
</template>
