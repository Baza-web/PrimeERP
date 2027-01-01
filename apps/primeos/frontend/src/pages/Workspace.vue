<script setup lang="ts">
// The person's own day (DECISIONS D47): for those who lead, the morning summary; for those who sell,
// which buyers to contact first and why, with the message begun; and whatever else waits for them.
// Rules over records (sales_pipeline/assistant.py, prime_os/morning.py): no AI model is asked.
import { computed, reactive, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { activeCompany } from '../companyStore'
import { act, errorMessage } from '../docActions'
import { session } from '../session'
import { draft, HOWS, localToday, mailTo, NEXT_STEPS, whatsappTo } from '../salesMessages'

interface Reason {
  kind: string
  why: string
  route: string
  when: string | null
  home: string
  project_name: string
  task: { name: string; kind: string; about: string } | null
}
interface Buyer {
  about_type: string
  about: string
  company: string
  name: string
  temperature: string
  reasons: Reason[]
  person_name: string
  mine: boolean
  sample: boolean
  mobile: string
  email: string
  last: { on: string; how: string; reached: boolean; note: string } | null
}
interface Line {
  key: string
  n: number
  label: string
  amounts: string[]
  route: string
  sample: boolean
}
interface Morning {
  leader: boolean
  happened: Line[]
  /** null: not for this person to read */
  money: Line[] | null
  missed: { key: string; name: string; n: number; first: string }[] | null
  missed_total: number
  waiting: { name: string; rule: string; title: string; detail: string; state: 'soon' | 'waiting' | 'missed'; late: number; route: string; sample: boolean; check: string }[]
  waiting_total: number
  told: boolean
  /** the notice is for those who sell or lead */
  may_tell: boolean
  today: string
}

const morning = ref<Morning | null>(null)
const day = ref<{ sells: boolean; manager: boolean; rows: Buyer[]; total: number; done: number; tried: number; failed: boolean; can_plan: boolean } | null>(null)
const everyone = ref(false)
const errors = reactive({ morning: '', day: '' })
let asked = 0
async function loadMorning() {
  const mine = ++asked
  errors.morning = ''
  try {
    const got = await call('primeos.prime_os.morning.summary', { company: activeCompany.value || undefined })
    if (mine === asked) morning.value = got
  } catch (e) {
    if (mine === asked) errors.morning = errorMessage(e)
  }
}
let turn = 0
async function loadDay() {
  const mine = ++turn
  errors.day = ''
  try {
    const got = await call('primeos.sales_pipeline.assistant.today', { company: activeCompany.value || undefined, everyone: everyone.value ? 1 : 0 })
    if (mine === turn) day.value = got
  } catch (e) {
    if (mine === turn) errors.day = errorMessage(e)
  }
}
// what is on the screen belongs to the company before: it goes at once
watch(
  activeCompany,
  () => {
    morning.value = null
    loadMorning()
  },
  { immediate: true },
)
watch(
  [activeCompany, everyone],
  ([company], [before]) => {
    if (company !== before) day.value = null
    loadDay()
  },
  { immediate: true },
)

const now = new Date()
const greeting = now.getHours() < 12 ? 'Good morning' : now.getHours() < 17 ? 'Good afternoon' : 'Good evening'
const first = computed(() => (session.fullName || '').split(' ')[0])
const dateText = now.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })

// ---- the summary
const happened = computed(() => (morning.value?.happened || []).filter((l) => l.n))
const owed = computed(() => (morning.value?.money || []).filter((l) => l.n))
const sampled = computed(() => [...happened.value, ...owed.value].some((l) => l.sample))
const say = (l: Line) => `${l.n} ${l.label}${l.amounts.length ? ` (${l.amounts.join(', ')})` : ''}`
/** the summary as plain words, to pass on */
const asText = computed(() => {
  const m = morning.value
  if (!m) return ''
  return [
    `${dateText}${sampled.value ? ' (with sample data)' : ''}`,
    m.happened.length ? `Yesterday: ${happened.value.map(say).join(', ') || 'nothing written down'}.` : '',
    owed.value.length ? `Instalments: ${owed.value.map(say).join(', ')}.` : '',
    m.missed ? (m.missed_total ? `Missed: ${m.missed.map((d) => `${d.name} ${d.n}`).join(', ')}.` : 'Nothing was missed.') : '',
  ].filter(Boolean).join('\n')
})
async function setTold(box: HTMLInputElement) {
  const on = box.checked
  const m = morning.value
  if (!m) return
  if (await act(on ? 'You will be told each morning' : 'You will not be told', () => call('primeos.prime_os.morning.tell_me', { on: on ? 1 : 0 }))) m.told = on
  // it was not saved: the box says what is so
  else box.checked = m.told
}

// ---- the buyers
const TONE: Record<string, string> = { Hot: 'bg-red-100 text-red-700', Warm: 'bg-amber-100 text-amber-800', Cold: 'bg-sky-100 text-sky-800' }
const ICON: Record<string, string> = {
  visit: 'lucide-map-pin', visit_asked: 'lucide-calendar-check', visit_passed: 'lucide-calendar-x', offer_draft: 'lucide-file-text', offer_waits: 'lucide-file-clock', follow_up: 'lucide-list-checks', new: 'lucide-sparkles', hold: 'lucide-hourglass', offer: 'lucide-file-text',
  opened: 'lucide-eye', hold_asked: 'lucide-key-round', offer_asked: 'lucide-message-circle-question', offer_ending: 'lucide-calendar-clock', family: 'lucide-users', loved: 'lucide-heart', quiet: 'lucide-moon',
}
const text = (b: Buyer) => {
  const r = b.reasons[0]
  return draft({ kind: r.kind, buyer: b.name, project: r.project_name, home: r.home, when: r.when || '', task: r.task }, session.fullName || '')
}
const subject = (b: Buyer) => b.reasons.find((r) => r.project_name)?.project_name || 'Your home'
const shortDay = (v: string) => new Date(v.replace(' ', 'T').slice(0, 19)).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
const today = localToday()
const key = (b: Buyer) => `${b.about_type}/${b.about}/${b.company}`
const isCall = computed(() => doing.how.includes('all'))
/** only a call can go unanswered */
const reached = computed(() => !isCall.value || doing.reached)
const doing = reactive({ who: '', how: '', reached: true, note: '', next: '', on: '', tasks: [] as string[], busy: false })
const tasksOf = (b: Buyer) => b.reasons.map((r) => r.task).filter((t): t is NonNullable<typeof t> => !!t)
const taskName = (t: { kind: string; about: string }) => (t.kind === 'Next step' ? t.about : t.kind === 'Written answers' ? 'The written answers were sent' : t.kind)
function open(b: Buyer, how = '') {
  if (doing.busy) return
  // the form is open already: what was typed stays, only the way changes
  if (how && doing.who === key(b)) {
    doing.how = how
    return
  }
  const again = doing.who === key(b)
  Object.assign(doing, {
    who: again ? '' : key(b), how, reached: true, note: '', next: '', on: '', busy: false,
    // answers in writing are ticked by the one who sent them
    tasks: tasksOf(b).filter((t) => t.kind !== 'Written answers' || tasksOf(b).length === 1 && how !== 'Call').map((t) => t.name),
  })
}
async function save(b: Buyer) {
  if (doing.busy) return
  doing.busy = true
  const plan = reached.value && !!doing.on
  const ok = await act('Written down', () =>
    call('primeos.sales_pipeline.assistant.contacted', {
      about_type: b.about_type, about: b.about, company: b.company, how: doing.how, reached: reached.value ? 1 : 0, note: doing.note,
      tasks: JSON.stringify(reached.value ? doing.tasks : []), next_step: plan ? doing.next : undefined, next_on: plan ? doing.on : undefined,
    }),
  )
  if (ok) doing.who = ''
  doing.busy = false
  // also when it was refused: the list may be behind what somebody else did
  await loadDay()
}
const late = (i: { state: string; late: number }) => (i.state === 'missed' ? 'Missed' : i.state === 'waiting' ? 'Waiting' : 'Coming up')
</script>

<template>
  <AppShell>
    <header class="po-day-head">
      <div>
        <h2>{{ greeting }}<template v-if="first">, {{ first }}</template></h2>
        <p>{{ dateText }}<template v-if="day?.sells && day.total"> · {{ day.total }} buyer{{ day.total === 1 ? '' : 's' }} to contact</template></p>
      </div>
      <label v-if="morning?.may_tell" class="po-day-tell"><input type="checkbox" class="size-5" :checked="morning.told" @change="setTold($event.target as HTMLInputElement)" /> Tell me in the bell each morning</label>
    </header>

    <div v-if="errors.morning" class="po-alert mb-5" role="alert">{{ errors.morning }} <button type="button" class="po-link min-h-11" @click="loadMorning">Try again</button></div>
    <section v-if="morning?.leader" class="po-card mb-6 p-4 sm:p-5" aria-labelledby="po-day-sum">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h3 id="po-day-sum" class="text-lg font-extrabold text-gray-900">Morning summary <span v-if="sampled" class="po-pill ml-1 bg-amber-100 text-amber-800">With sample data</span></h3>
        <a :href="`https://wa.me/?text=${encodeURIComponent(asText)}`" target="_blank" rel="noopener" class="po-btn min-h-11"><span class="lucide-share-2 size-4" aria-hidden="true" /> Send on WhatsApp</a>
      </div>
      <div class="mt-3 grid gap-5 lg:grid-cols-3">
        <div v-if="morning.happened.length">
          <h4 class="po-day-label">Yesterday</h4>
          <p v-if="!happened.length" class="text-sm text-gray-600">Nothing was written down yesterday.</p>
          <ul class="space-y-1"><li v-for="l in happened" :key="l.key"><router-link :to="`/prime-os/${l.route}`" class="po-day-line"><strong>{{ l.n }}</strong><span>{{ l.label }}<small v-if="l.amounts.length">{{ l.amounts.join(', ') }}</small></span></router-link></li></ul>
        </div>
        <div v-if="morning.money">
          <h4 class="po-day-label">Instalments from buyers</h4>
          <p v-if="!owed.length" class="text-sm text-gray-600">Nothing is due this week, and nothing is overdue.</p>
          <ul class="space-y-1"><li v-for="l in owed" :key="l.key"><router-link :to="`/prime-os/${l.route}`" class="po-day-line" :data-late="l.key === 'late' || undefined"><strong>{{ l.n }}</strong><span>{{ l.label }}<small v-if="l.amounts.length">{{ l.amounts.join(', ') }}</small></span></router-link></li></ul>
        </div>
        <div v-if="morning.missed">
          <h4 class="po-day-label">Missed</h4>
          <p v-if="!morning.missed.length" class="text-sm text-gray-600">Nothing was missed.</p>
          <ul class="space-y-1"><li v-for="d in morning.missed" :key="d.key"><router-link to="/prime-os/panel" class="po-day-line" data-late><strong>{{ d.n }}</strong><span>{{ d.name }}<small v-if="d.first">{{ d.first }}<template v-if="d.n > 1"> and {{ d.n - 1 }} more</template></small></span></router-link></li></ul>
        </div>
      </div>
    </section>

    <div v-if="errors.day" class="po-alert mb-5" role="alert">{{ errors.day }} <button type="button" class="po-link min-h-11" @click="loadDay">Try again</button></div>
    <section v-if="day?.sells" class="mb-6" aria-labelledby="po-day-buyers">
      <div class="mb-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <h3 id="po-day-buyers" class="text-lg font-extrabold text-gray-900">Who to contact today</h3>
        <label v-if="day.manager" class="flex min-h-11 items-center gap-2 text-sm font-semibold text-gray-800"><input v-model="everyone" type="checkbox" class="size-5" /> The whole team</label>
      </div>
      <p v-if="day.done || day.tried" class="mb-3 flex items-center gap-2 text-sm font-semibold text-emerald-800"><span class="lucide-check size-4" aria-hidden="true" /> {{ day.done }} contacted today<template v-if="day.tried">, {{ day.tried }} without an answer</template></p>
      <p v-if="day.failed" class="po-alert mb-3" role="alert">Part of the list could not be read just now.</p>
      <div v-if="!day.rows.length" class="po-empty">{{ day.done && !day.tried ? 'That is everybody for today. Well done.' : day.tried ? 'That is everybody for today. Those who did not answer come back tomorrow.' : everyone ? 'Nobody has a buyer waiting today.' : 'No buyer is waiting for you today.' }}</div>
      <ol v-else class="space-y-3">
        <li v-for="(b, i) in day.rows" :key="key(b)" class="po-card po-day-buyer" :data-first="i === 0 || undefined">
          <span class="po-day-no" aria-hidden="true">{{ i + 1 }}</span>
          <div class="min-w-0 flex-1">
            <h4 class="font-bold text-gray-900">{{ b.name }}
              <span v-if="b.temperature" class="po-pill ml-1" :class="TONE[b.temperature]">{{ b.temperature }}</span>
              <span v-if="b.sample" class="po-pill ml-1 bg-gray-100 text-gray-700">Sample</span></h4>
            <p v-if="b.reasons[0].project_name || !b.mine" class="text-sm text-gray-600">{{ [b.reasons[0].project_name, b.mine ? '' : b.person_name || 'Nobody looks after them yet'].filter(Boolean).join(' · ') }}</p>
            <ul class="mt-2 space-y-1"><li v-for="(r, k) in b.reasons" :key="k" class="flex gap-2 text-sm" :class="k ? 'text-gray-600' : 'font-semibold text-gray-900'"><span :class="ICON[r.kind]" class="mt-0.5 size-4 flex-none text-violet-700" aria-hidden="true" />{{ r.why }}</li></ul>
            <p v-if="b.last" class="mt-2 text-xs text-gray-600">Last: {{ shortDay(b.last.on) }}, {{ b.last.how }}{{ b.last.reached ? '' : ', no answer' }}<template v-if="b.last.note">. “{{ b.last.note }}”</template></p>
            <div class="mt-3 flex flex-wrap gap-2">
              <a v-if="b.mobile" :href="`tel:+${b.mobile}`" class="po-btn min-h-11" @click="open(b, 'Call')"><span class="lucide-phone size-4" aria-hidden="true" /> Call</a>
              <a v-if="b.mobile" :href="whatsappTo(b.mobile, text(b))" target="_blank" rel="noopener" class="po-btn min-h-11" @click="open(b, 'WhatsApp')"><span class="lucide-message-circle size-4" aria-hidden="true" /> WhatsApp</a>
              <a v-if="b.email" :href="mailTo(b.email, subject(b), text(b))" class="po-btn min-h-11" @click="open(b, 'Email')"><span class="lucide-mail size-4" aria-hidden="true" /> Email</a>
              <button type="button" class="po-btn-primary min-h-11" :aria-expanded="doing.who === key(b)" @click="open(b)"><span class="lucide-check size-4" aria-hidden="true" /> Done</button>
              <router-link :to="`/prime-os/${b.reasons[0].route}`" class="po-link inline-flex min-h-11 items-center px-1">Open</router-link>
            </div>
            <details v-if="b.mobile || b.email" class="mt-1 text-sm text-gray-600"><summary class="flex min-h-11 cursor-pointer items-center gap-1 font-semibold text-gray-700"><span class="lucide-chevron-right size-4" aria-hidden="true" /> See the message</summary><p class="whitespace-pre-line rounded-lg bg-gray-50 p-3">{{ text(b) }}</p></details>

            <form v-if="doing.who === key(b)" class="po-todo-form" @submit.prevent="save(b)">
              <fieldset><legend class="po-label">How were you in touch?</legend>
                <div class="po-meet-chips"><button v-for="h in HOWS" :key="h" type="button" class="po-chip" :aria-pressed="doing.how === h" @click="doing.how = h">{{ h }}</button></div></fieldset>
              <fieldset v-if="isCall"><legend class="po-label">Did they answer?</legend>
                <div class="po-meet-chips"><button type="button" class="po-chip" :aria-pressed="doing.reached" @click="doing.reached = true">Yes</button><button type="button" class="po-chip" :aria-pressed="!doing.reached" @click="doing.reached = false">No answer</button></div>
                <p v-if="!doing.reached" class="mt-2 text-sm text-gray-600">They come back on your list tomorrow.</p></fieldset>
              <template v-if="reached">
                <fieldset v-if="tasksOf(b).length"><legend class="po-label">This takes care of</legend>
                  <label v-for="t in tasksOf(b)" :key="t.name" class="flex min-h-11 items-center gap-2 text-sm"><input v-model="doing.tasks" type="checkbox" class="size-5 flex-none" :value="t.name" /> {{ taskName(t) }}</label></fieldset>
                <div><label class="po-label" :for="`n-${b.about}`">What they said (optional)</label><textarea :id="`n-${b.about}`" v-model="doing.note" class="po-input" rows="2" maxlength="1000" /></div>
                <fieldset v-if="b.about_type === 'Lead' && day.can_plan"><legend class="po-label">Next step, if you agreed one</legend>
                  <div class="po-meet-chips"><button v-for="n in NEXT_STEPS" :key="n" type="button" class="po-chip" :aria-pressed="doing.next === n" @click="doing.next = doing.next === n ? '' : n">{{ n }}</button></div>
                  <label class="po-label mt-3" :for="`d-${b.about}`">On</label><input :id="`d-${b.about}`" v-model="doing.on" class="po-input max-w-60" type="date" :min="today" :required="!!doing.next" /></fieldset>
              </template>
              <div class="flex flex-wrap gap-2">
                <button type="submit" class="po-btn-primary min-h-11" :disabled="!doing.how || doing.busy">{{ doing.busy ? 'Saving…' : 'Save' }}</button>
                <button type="button" class="po-btn min-h-11" @click="doing.who = ''">Cancel</button>
              </div>
            </form>
          </div>
        </li>
      </ol>
      <p v-if="day.total > day.rows.length" class="mt-3 text-sm text-gray-600">The first {{ day.rows.length }} of {{ day.total }} are shown.</p>
      <p class="mt-3 text-xs text-gray-600">The order comes from fixed rules: visits first, then what was promised, holds that end, new enquiries, buyers who opened their page, and those gone quiet.</p>
    </section>

    <section v-if="morning && (morning.waiting.length || !(day?.sells || morning.leader))" aria-labelledby="po-day-wait">
      <h3 id="po-day-wait" class="mb-3 text-lg font-extrabold text-gray-900">{{ day?.sells ? 'Also waiting for you' : 'Waiting for you' }}</h3>
      <div v-if="!morning.waiting.length" class="po-empty">Nothing waits for you today.</div>
      <ul v-else class="po-card divide-y divide-gray-100">
        <li v-for="w in morning.waiting" :key="w.rule + w.name"><router-link :to="`/prime-os/${w.route}`" class="flex min-h-14 items-center justify-between gap-3 p-4 hover:bg-gray-50">
          <span class="min-w-0"><span class="block text-xs font-semibold text-gray-600">{{ w.check }}</span><strong class="block text-gray-900">{{ w.title }}</strong><span v-if="w.detail" class="block text-sm text-gray-600">{{ w.detail }}</span></span>
          <span v-if="w.sample" class="po-pill flex-none bg-gray-100 text-gray-700">Sample</span>
          <span class="po-pill flex-none" :class="w.state === 'missed' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-800'">{{ late(w) }}</span></router-link></li>
      </ul>
      <p v-if="morning.waiting_total > morning.waiting.length" class="mt-3 text-sm text-gray-600">And {{ morning.waiting_total - morning.waiting.length }} more in the <router-link to="/prime-os/panel" class="po-link">Management Panel</router-link>.</p>
    </section>
    <p v-if="(!morning && !errors.morning) || (!day && !errors.day)" class="text-sm text-gray-500">Loading your day…</p>
  </AppShell>
</template>
