<script setup lang="ts">
// Who is here on a day, marked by HR or by whoever answers for the people (prime_os/leave_desk.py).
import { computed, reactive, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { activeCompany } from '../../companyStore'
import { act, errorMessage } from '../../docActions'
import { dayText, plus } from '../../leave'

interface Person { name: string; person: string; company: string; department: string | null; job: string | null; status: string; on_leave: boolean; off: string | null; sample: boolean }
interface Totals { name: string; person: string; counts: Record<string, number>; unmarked: number; sample: boolean }
const MARKS = [
  { value: 'Present', label: 'Here', tone: 'here' }, { value: 'Work From Home', label: 'At home', tone: 'home' },
  { value: 'Half Day', label: 'Half day', tone: 'half' }, { value: 'Absent', label: 'Absent', tone: 'absent' },
]
const view = ref<'day' | 'month'>('day')
const date = ref('')
const got = ref<{ date: string; today: string; first: string; people: Person[] } | null>(null)
const totals = ref<{ month: string; people: Totals[] } | null>(null)
const marks = reactive<Record<string, string>>({})
const error = ref('')
const busy = ref(false)
const loading = ref(false)
let turn = 0
async function load() {
  const mine = ++turn
  error.value = ''
  loading.value = true
  const about = { date: date.value || undefined, company: activeCompany.value || undefined }
  try {
    const found = await call(`primeos.prime_os.leave_desk.${view.value}`, about)
    if (mine !== turn) return
    if (view.value === 'month') totals.value = found as typeof totals.value
    else {
      got.value = found as typeof got.value
      date.value = got.value!.date
      for (const key of Object.keys(marks)) delete marks[key]
    }
  } catch (e) {
    if (mine !== turn) return
    error.value = errorMessage(e)
    // the day shown stays the day named
    if (got.value) date.value = got.value.date
  } finally {
    if (mine === turn) loading.value = false
  }
}
const statusOf = (p: Person) => marks[p.name] ?? p.status
const set = (p: Person, value: string) => (marks[p.name] = statusOf(p) === value ? '' : value)
const open = computed(() => (got.value?.people || []).filter((p) => !p.on_leave && !p.off && !statusOf(p)))
const changed = computed(() => (got.value?.people || []).filter((p) => p.name in marks && marks[p.name] !== p.status))
const others = () => open.value.forEach((p) => (marks[p.name] = 'Present'))
async function save() {
  if (busy.value || !got.value) return
  busy.value = true
  const ok = await act('Attendance saved', () => call('primeos.prime_os.leave_desk.mark', {
    date: got.value!.date, marks: JSON.stringify(Object.fromEntries(changed.value.map((p) => [p.name, marks[p.name]]))), company: activeCompany.value || undefined,
  }))
  busy.value = false
  if (ok) await load()
}
const go = (n: number) => { date.value = plus(date.value, n); load() }
const monthName = computed(() => totals.value && new Date(`${totals.value.month}T00:00:00`).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' }))
watch(view, load)
watch(activeCompany, load)
load()
</script>

<template>
  <section aria-label="Attendance">
    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <div class="po-meet-chips"><button type="button" class="po-chip" :aria-pressed="view === 'day'" @click="view = 'day'">One day</button><button type="button" class="po-chip" :aria-pressed="view === 'month'" :disabled="!!changed.length" @click="view = 'month'">The month</button></div>
      <div v-if="got" class="flex items-center gap-2">
        <button type="button" class="po-btn min-h-11 min-w-11" aria-label="The day before" :disabled="date <= got.first || !!changed.length" @click="go(-1)"><span class="lucide-chevron-left size-4" aria-hidden="true" /></button>
        <label class="sr-only" for="at-date">Day</label><input id="at-date" v-model="date" type="date" class="po-input" :min="got.first" :max="got.today" :disabled="!!changed.length" @change="date && load()" />
        <button type="button" class="po-btn min-h-11 min-w-11" aria-label="The day after" :disabled="date >= got.today || !!changed.length" @click="go(1)"><span class="lucide-chevron-right size-4" aria-hidden="true" /></button>
      </div>
    </div>
    <div v-if="error" class="po-alert mb-4" role="alert">{{ error }} <button type="button" class="po-link min-h-11" @click="load">Try again</button></div>

    <template v-if="view === 'day' && got">
      <p v-if="!got.people.length" class="po-empty">No one to mark here yet.</p>
      <template v-else>
        <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
          <p class="text-gray-800">{{ dayText(got.date, true) }}: <template v-if="open.length"><strong>{{ open.length }}</strong> not marked yet</template><template v-else>everybody is marked, or off</template></p>
          <button v-if="open.length" type="button" class="po-btn min-h-11" @click="others">{{ open.length === got.people.length ? 'Everybody is here' : 'All the others are here' }}</button>
        </div>
        <ul class="po-card divide-y divide-gray-100"><li v-for="p in got.people" :key="p.name" class="flex flex-wrap items-center justify-between gap-3 p-4">
          <div class="min-w-0"><strong class="text-gray-900">{{ p.person }}</strong> <span v-if="p.sample" class="po-pill bg-gray-100 text-gray-700">Sample</span><p class="text-sm text-gray-600">{{ [p.job, p.department].filter(Boolean).join(' · ') }}</p></div>
          <span v-if="p.on_leave" class="po-pill bg-sky-100 text-sky-800">{{ p.status === 'Half Day' ? 'Half a day of leave' : 'On leave' }}</span>
          <div v-else class="flex flex-wrap items-center gap-2" role="group" :aria-label="p.person"><span v-if="p.off" class="text-sm text-gray-600">Day off ({{ p.off }})</span>
            <button v-for="m in MARKS" :key="m.value" type="button" class="po-mark" :data-tone="m.tone" :disabled="loading || busy" :aria-pressed="statusOf(p) === m.value" @click="set(p, m.value)">{{ m.label }}</button></div>
        </li></ul>
        <div v-if="changed.length" class="po-save-bar"><span>{{ changed.length }} changed</span><button type="button" class="po-btn min-h-11" :disabled="busy" @click="load">Undo</button><button type="button" class="po-btn-primary min-h-11" :disabled="busy" @click="save">{{ busy ? 'Saving…' : 'Save' }}</button></div>
      </template>
    </template>

    <div v-else-if="view === 'month' && totals" class="po-card overflow-x-auto p-4">
      <h3 class="mb-3 text-lg font-extrabold text-gray-900">{{ monthName }}, up to today</h3>
      <table class="w-full text-sm"><thead class="text-left text-xs uppercase tracking-wide text-gray-500"><tr><th class="py-2 font-medium">Name</th><th v-for="m in MARKS" :key="m.value" class="py-2 text-right font-medium">{{ m.label }}</th><th class="py-2 text-right font-medium">On leave</th><th class="py-2 text-right font-medium">Not marked</th></tr></thead>
        <tbody class="divide-y divide-gray-100"><tr v-for="p in totals.people" :key="p.name"><td class="py-2 font-medium text-gray-900">{{ p.person }} <span v-if="p.sample" class="po-pill bg-gray-100 text-gray-700">Sample</span></td>
          <td v-for="m in MARKS" :key="m.value" class="py-2 text-right tabular-nums">{{ p.counts[m.value] || '–' }}</td><td class="py-2 text-right tabular-nums">{{ p.counts['On Leave'] || '–' }}</td><td class="py-2 text-right tabular-nums" >{{ p.unmarked || '–' }}</td></tr></tbody></table>
    </div>
  </section>
</template>
