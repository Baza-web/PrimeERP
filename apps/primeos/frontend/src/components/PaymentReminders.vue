<script setup lang="ts">
// Whose instalment is late or about to be due, with the message begun (prime_os/reminders.py, D63).
// Nothing is sent from here: the buttons open the person's own WhatsApp, mail or phone.
import { computed, reactive, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { activeCompany } from '../companyStore'
import { errorMessage } from '../docActions'
import { amountOf, askedFor, reminderSubject, reminderText, sumOf, waitedFor, type Reminder } from '../paymentMessages'
import { mailTo, whatsappTo } from '../salesMessages'
import { session } from '../session'
import ReminderForm from './ReminderForm.vue'

const props = defineProps<{ canReceive: boolean }>()
const emit = defineEmits<{ receive: [row: Record<string, unknown>] }>()

const got = ref<{ ask: Reminder[]; rest: Reminder[]; ahead: number; rest_days: number; today: string; furthest: string } | null>(null)
const error = ref('')
let turn = 0
async function load() {
  const mine = ++turn
  error.value = ''
  try {
    const list = await call('primeos.prime_os.reminders.today', { company: activeCompany.value || undefined })
    if (mine === turn) got.value = list as typeof got.value
  } catch (e) {
    if (mine === turn) error.value = errorMessage(e)
  }
}
watch(
  activeCompany,
  () => {
    got.value = null
    doing.who = ''
    load()
  },
)
defineExpose({ load })

const GROUPS = [
  { stage: 'broken', title: 'The day they promised has passed', tone: 'bg-red-100 text-red-700' },
  { stage: 'late', title: 'Late', tone: 'bg-red-100 text-red-700' },
  { stage: 'today', title: 'Due today', tone: 'bg-amber-100 text-amber-800' },
  { stage: 'soon', title: 'Coming up this week', tone: 'bg-sky-100 text-sky-800' },
] as const
const groups = computed(() => GROUPS.map((g) => ({ ...g, rows: (got.value?.ask || []).filter((r) => r.stage === g.stage) })).filter((g) => g.rows.length))
/** what is late, one total for each currency: amounts are never added across currencies */
const lateSums = computed(() => {
  const sums = new Map<string, number>()
  for (const r of [...(got.value?.ask || []), ...(got.value?.rest || [])]) if (r.late_sum) sums.set(r.currency, (sums.get(r.currency) || 0) + r.late_sum)
  return [...sums].map(([currency, n]) => amountOf(currency, Math.round(n * 100) / 100))
})
const sampled = computed(() => [...(got.value?.ask || []), ...(got.value?.rest || [])].some((r) => r.sample))

const now = () => got.value?.today || ''
const text = (r: Reminder) => reminderText(r, session.fullName || '', now())
const shortDay = (v: string) => new Date(`${v.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: v.slice(0, 4) === now().slice(0, 4) ? undefined : 'numeric' })
const daysLate = (r: Reminder) => (r.late_days === 1 ? '1 day late' : `${r.late_days} days late`)
const why = (r: Reminder) =>
  r.rests?.why === 'promised' ? `They will pay by ${shortDay(r.rests.until || '')}.`
  : r.rests?.why === 'no_answer' ? 'No answer today. They come back tomorrow.'
  : r.rests?.until ? `Reminded. They come back on ${shortDay(r.rests.until)}.`
  : 'Reminded today.'

// ---- writing down that they were reminded, or the day they gave afterwards
const doing = reactive({ who: '', how: '' })
function open(r: Reminder, how = '') {
  // the form is open already: what was typed stays, only the way changes
  if (doing.who === r.plan && !how) doing.who = ''
  else Object.assign(doing, { who: r.plan, how })
}
async function done(ok: boolean) {
  if (ok) doing.who = ''
  // also when it was refused: the money may have come in meanwhile
  await load()
}
const toReceive = (r: Reminder) => {
  const o = (r.rests ? waitedFor : askedFor)(r, now())[0] || r.rows[0]
  emit('receive', { ...o, plan: r.plan, customer: r.name, property_unit: r.home, period_label: o.label })
}
load()
</script>

<template>
  <section aria-label="Payment reminders">
    <div v-if="error" class="po-alert mb-4" role="alert">{{ error }} <button type="button" class="po-link min-h-11" @click="load">Try again</button></div>
    <p v-if="!got && !error" class="text-sm text-gray-500">Loading…</p>
    <template v-if="got">
      <div class="mb-4 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <p class="text-gray-800"><strong>{{ got.ask.length }}</strong> buyer{{ got.ask.length === 1 ? '' : 's' }} to remind<template v-if="lateSums.length"> · {{ lateSums.join(', ') }} late in all</template>
          <span v-if="sampled" class="po-pill ml-1 bg-amber-100 text-amber-800">With sample data</span></p>
        <p class="text-xs text-gray-600">You send each message yourself. Nothing goes out on its own.</p>
      </div>
      <div v-if="!got.ask.length" class="po-empty">{{ got.rest.length ? 'Everybody has been reminded. Well done.' : `Nothing is late, and nothing falls due in the next ${got.ahead} days.` }}</div>

      <div v-for="g in groups" :key="g.stage" class="mb-6">
        <h3 class="mb-3 text-lg font-extrabold text-gray-900">{{ g.title }} <span class="po-pill ml-1" :class="g.tone">{{ g.rows.length }}</span></h3>
        <ol class="space-y-3">
          <li v-for="r in g.rows" :key="r.plan" class="po-card p-4">
            <div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
              <div class="min-w-0">
                <h4 class="font-bold text-gray-900">{{ r.name }} <span v-if="r.sample" class="po-pill ml-1 bg-gray-100 text-gray-700">Sample</span></h4>
                <p class="text-sm text-gray-600">{{ [r.home && `Home ${r.home}`, r.project].filter(Boolean).join(' · ') }}</p>
              </div>
              <div class="sm:text-right"><strong class="block text-lg font-extrabold text-gray-900">{{ amountOf(r.currency, sumOf(askedFor(r, got.today))) }}</strong>
                <span v-if="r.late_days" class="text-sm font-semibold text-red-700">{{ daysLate(r) }}</span></div>
            </div>
            <ul class="mt-2 space-y-1 text-sm text-gray-700"><li v-for="o in r.rows" :key="o.row_name" class="flex flex-wrap justify-between gap-x-3"><span>{{ o.label }}, due {{ shortDay(o.due_date) }}<template v-if="o.waits"> (they will pay by {{ shortDay(o.promised_on || '') }})</template><template v-else-if="o.due_date > got.today && askedFor(r, got.today)[0].due_date <= got.today"> (not asked for yet)</template></span><span>{{ amountOf(r.currency, o.outstanding) }}<template v-if="o.paid_amount"> left of {{ amountOf(r.currency, o.amount) }}</template></span></li></ul>
            <p v-if="r.stage === 'broken' && r.promised_on" class="mt-2 text-sm font-semibold text-red-700">They said they would pay by {{ shortDay(r.promised_on) }}.</p>
            <p v-if="r.before.length" class="mt-2 text-xs text-gray-600">Reminded {{ r.times === 1 ? 'once' : `${r.times} times` }}. Last: {{ shortDay(r.before[0].on) }}, {{ r.before[0].how }}, {{ r.before[0].by }}{{ r.before[0].reached ? '' : ', no answer' }}<template v-if="r.before[0].note">. “{{ r.before[0].note }}”</template></p>

            <p v-if="!r.mobile && !r.email" class="mt-3 text-sm font-semibold text-amber-800">No phone number and no email is on record for this buyer.</p>
            <div class="mt-3 flex flex-wrap gap-2">
              <a v-if="r.mobile" :href="whatsappTo(r.mobile, text(r))" target="_blank" rel="noopener" class="po-btn min-h-11" @click="open(r, 'WhatsApp')"><span class="lucide-message-circle size-4" aria-hidden="true" /> WhatsApp</a>
              <a v-if="r.email" :href="mailTo(r.email, reminderSubject(r), text(r))" class="po-btn min-h-11" @click="open(r, 'Email')"><span class="lucide-mail size-4" aria-hidden="true" /> Email</a>
              <a v-if="r.mobile" :href="`tel:+${r.mobile}`" class="po-btn min-h-11" @click="open(r, 'Call')"><span class="lucide-phone size-4" aria-hidden="true" /> Call</a>
              <button type="button" class="po-btn-primary min-h-11" :aria-expanded="doing.who === r.plan" @click="open(r)"><span class="lucide-check size-4" aria-hidden="true" /> Reminded</button>
              <button v-if="props.canReceive" type="button" class="po-btn min-h-11" @click="toReceive(r)"><span class="lucide-hand-coins size-4" aria-hidden="true" /> Receive payment</button>
            </div>
            <details class="po-remind-text mt-1 text-sm text-gray-600"><summary class="flex min-h-11 cursor-pointer items-center gap-1 font-semibold text-gray-700"><span class="lucide-chevron-right size-4" aria-hidden="true" /> See the message</summary><p class="whitespace-pre-line rounded-lg bg-gray-50 p-3">{{ text(r) }}</p></details>

            <ReminderForm v-if="doing.who === r.plan" v-model:how="doing.how" :reminder="r" :rows="askedFor(r, got.today)" :today="got.today" :furthest="got.furthest" :rest-days="got.rest_days" @done="done" @cancel="doing.who = ''" />
          </li>
        </ol>
      </div>

      <details v-if="got.rest.length" class="po-remind-text" :open="!got.ask.length || undefined">
        <summary class="flex min-h-11 cursor-pointer items-center gap-1 font-bold text-gray-900"><span class="lucide-chevron-right size-4" aria-hidden="true" /> Reminded, waiting for the money ({{ got.rest.length }})</summary>
        <ul class="po-card mt-2 divide-y divide-gray-100">
          <li v-for="r in got.rest" :key="r.plan" class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 p-4">
            <div class="min-w-0"><strong class="text-gray-900">{{ r.name }}</strong> <span v-if="r.sample" class="po-pill ml-1 bg-gray-100 text-gray-700">Sample</span>
              <p class="text-sm text-gray-600">{{ [r.home && `Home ${r.home}`, amountOf(r.currency, sumOf(waitedFor(r, got.today)))].filter(Boolean).join(' · ') }}</p>
              <p class="text-sm font-semibold text-emerald-800">{{ why(r) }}</p>
              <p v-if="r.before[0]?.note" class="text-xs text-gray-600">“{{ r.before[0].note }}”</p></div>
            <div class="flex flex-wrap gap-2">
              <button type="button" class="po-btn min-h-11" :aria-expanded="doing.who === r.plan" @click="open(r)"><span class="lucide-calendar-check size-4" aria-hidden="true" /> They answered</button>
              <button v-if="props.canReceive" type="button" class="po-btn min-h-11" @click="toReceive(r)"><span class="lucide-hand-coins size-4" aria-hidden="true" /> Receive payment</button>
            </div>
            <ReminderForm v-if="doing.who === r.plan" v-model:how="doing.how" class="w-full" answered :reminder="r" :rows="waitedFor(r, got.today)" :today="got.today" :furthest="got.furthest" :rest-days="got.rest_days" @done="done" @cancel="doing.who = ''" />
          </li>
        </ul>
      </details>
    </template>
  </section>
</template>
