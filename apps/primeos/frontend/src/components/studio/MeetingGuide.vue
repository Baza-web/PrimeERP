<script setup lang="ts">
// The sales playbook beside the Studio (docs/playbook): eight stages of a meeting, what to ask at
// each, and the buyer's answers taken by a tap. For the salesperson's eyes: the Studio never shows it
// while presenting. The answers are the client sheet, kept on the buyer's lead as they are given.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import LinkField from '../LinkField.vue'
import AnswerHelp from './AnswerHelp.vue'
import ThankYou from './ThankYou.vue'
import { errorMessage } from '../../docActions'
import {
  CONCERNS, DECIDERS, FLOORS, FUNDINGS, METHODS, PLANS, PRIORITIES, PURPOSES, TEMPERATURES, TIMELINES,
  bandsOf, homesFor, inTheirWords, noAnswers, temperatureOf, type Answers, type Band, type Home, type Temperature,
} from './meeting'

interface Kept {
  name: string
  lead: string
  buyer_name: string
  stage: number
  sheet: Partial<Answers> & { nationality?: string; profession?: string; notes?: string; open_questions?: string; temperature?: string; temperature_by_hand?: number }
  homes: string[]
  first_choice?: string | null
  second_choice?: string | null
  held_on: string
  /** homes opened with them, whether they liked them or not */
  looked_at?: string[]
  not_to_contact?: boolean
}

const props = defineProps<{
  project: { name: string; project_name: string }
  homes: Home[]
  views: string[]
  bedrooms: number[]
  picked: string[]
  /** homes opened in the Studio since the meeting began, the latest last */
  looked: string[]
  most: number
  /** the salesperson can see the guide now */
  shown: boolean
  showPrices: boolean
  demoPrices: boolean
  /** some homes are only shown as sold: no number of open homes is true then */
  demoSales: boolean
  canSell: boolean
  codeOf: (name: string) => string
  money: (value: number) => string
}>()
const emit = defineEmits<{ close: []; hide: []; buyer: [name: string]; liked: [names: string[]]; together: [on: boolean]; open: [name: string]; pick: [name: string]; sell: [name: string] }>()

const STAGES = [
  { name: 'Prepare', aim: 'Know the buyer and today’s homes before they arrive.' },
  { name: 'Greet', aim: 'Two or three minutes of small talk. Then agree what you will do together.' },
  { name: 'Understand', aim: 'Ask, listen, take notes. Do not pitch yet.' },
  { name: 'Budget', aim: 'Find out what suits them, without asking how much money they have.' },
  { name: 'Present', aim: 'Show only what matters to this buyer, in 15 to 20 minutes.' },
  { name: 'Questions', aim: 'Ask “What questions do you have so far?” Answer briefly, then check: “Does that answer it?”' },
  { name: 'Close', aim: 'Say back what they want, recommend one home, and ask for the decision.' },
  { name: 'Follow up', aim: 'Agree the next step and its date before they leave.' },
]
const PREPARE = [
  'Looked up who they are and how they found us', 'Know who decides', 'Checked which homes are open today',
  'Brochure, prices and payment plans ready', 'Sales suite, refreshments and parking arranged',
]
const NEXT = ['Second visit', 'Call with the family', 'Video call', 'Send written answers', 'Reserve the home', 'Call back']

// ---- who it is for -------------------------------------------------------------------------------
const meeting = ref<Kept | null>(null)
const known = ref(false)
const start = reactive({ lead: '' as string | null, name: '', phone: '', busy: false, error: '' })
const waiting = ref<{ name: string; buyer_name: string; stage: number; held_on: string }[]>([])
const stage = ref(1)
const answers = reactive<Answers>(noAnswers())
const more = reactive({ nationality: '', profession: '', notes: '', open_questions: '' })
const byHand = ref<Temperature | ''>('')
const ready = ref<string[]>([])
const first = ref<string | null>(null)
const second = ref<string | null>(null)
const finished = ref(false)
// a meeting picked up again keeps what they saw the first time
const before = ref<string[]>([])
const lookedAt = computed(() => [...before.value.filter((n) => !props.looked.includes(n)), ...props.looked])

// before the buyer is there, and after they have left, a home is opened for the salesperson only
watch(() => !!meeting.value && stage.value > 1 && !finished.value, (on) => emit('together', on))

function take(found: Kept) {
  meeting.value = found
  stage.value = found.stage || 1
  const s = found.sheet
  Object.assign(answers, noAnswers(), Object.fromEntries(Object.entries(s).filter(([k, v]) => k in answers && v !== null && v !== undefined)))
  Object.assign(more, { nationality: s.nationality || '', profession: s.profession || '', notes: s.notes || '', open_questions: s.open_questions || '' })
  byHand.value = s.temperature_by_hand ? ((s.temperature || '') as Temperature) : ''
  first.value = found.first_choice || null
  second.value = found.second_choice || null
  before.value = found.looked_at || []
  // the list on the screen becomes this buyer's: another buyer's homes never reach their sheet
  emit('liked', found.homes)
  emit('buyer', found.buyer_name)
}
async function begin(existing?: string) {
  if (start.busy) return
  start.busy = true
  start.error = ''
  try {
    take(await call('primeos.sales_pipeline.meeting.' + (existing ? 'resume' : 'start'), existing
      ? { meeting: existing }
      : { project: props.project.name, lead: known.value ? start.lead : undefined, name: known.value ? undefined : start.name.trim(), phone: known.value ? undefined : start.phone.trim() }))
  } catch (e) {
    start.error = errorMessage(e)
  }
  start.busy = false
}
const canStart = computed(() => (known.value ? !!start.lead : !!start.name.trim()))
onMounted(async () => {
  try {
    waiting.value = await call('primeos.sales_pipeline.meeting.unfinished', { project: props.project.name })
  } catch {
    // picking up an earlier meeting is extra: a new one can still begin
    waiting.value = []
  }
})

// ---- keeping what is said ------------------------------------------------------------------------
const saving = ref<'' | 'waiting' | 'busy' | 'saved' | 'failed'>('')
const saveError = ref('')
const leaving = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined
// what has been said, and how much of it is kept: the difference is still to be saved
let said = 0
let kept = 0
let sending: Promise<boolean> | null = null
const unsaved = () => !!meeting.value && !finished.value && said > kept
const sheet = () => ({
  ...answers, ...more, stage: stage.value, temperature: temperature.value || '', temperature_by_hand: byHand.value ? 1 : 0,
  // the home recommended in Close counts as the first choice, chosen by a tap or not
  homes: props.picked, looked_at: lookedAt.value, first_choice: first.value || (stage.value >= 7 && firstHome.value?.name) || null,
  second_choice: second.value || (stage.value >= 7 && secondHome.value?.name) || null,
})
async function send(done: boolean): Promise<boolean> {
  const upTo = said
  saving.value = 'busy'
  try {
    await call('primeos.sales_pipeline.meeting.save', { meeting: meeting.value!.name, sheet: JSON.stringify(sheet()), finished: done ? 1 : 0 })
    kept = upTo
    saveError.value = ''
    saving.value = said > kept ? 'waiting' : 'saved'
    return true
  } catch (e) {
    saving.value = 'failed'
    // a request that never arrived has only the browser's own words for it
    saveError.value = e instanceof TypeError ? 'There is no connection, so the last answers are not saved.' : errorMessage(e)
    return false
  }
}
/** Keep it now, after the one on its way. */
async function save(done = false): Promise<boolean> {
  clearTimeout(timer)
  if (!meeting.value) return true
  while (sending) await sending
  sending = send(done)
  const ok = await sending
  sending = null
  return ok
}
function later() {
  if (!meeting.value || finished.value) return
  said++
  leaving.value = false
  if (saving.value !== 'busy') saving.value = 'waiting'
  clearTimeout(timer)
  timer = setTimeout(() => save(), 900)
}
async function finish() {
  if (await save(true)) {
    clearTimeout(timer)
    finished.value = true
  }
}
async function leave(anyway = false) {
  // closing never loses an answer without saying so
  if (unsaved() && !anyway && !(await save())) {
    leaving.value = true
    return
  }
  kept = said
  emit('close')
}
const warn = (e: BeforeUnloadEvent) => {
  if (unsaved()) e.preventDefault()
}
onMounted(() => window.addEventListener('beforeunload', warn))
onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', warn)
  if (unsaved()) save()
  clearTimeout(timer)
})

// ---- the answers -----------------------------------------------------------------------------------
type One = 'purpose' | 'view' | 'floors' | 'timeline' | 'deciders' | 'payment_plan' | 'payment_method' | 'funding' | 'next_step'
const choose = (field: One, value: string) => (answers[field] = answers[field] === value ? '' : value)
function toggle(field: 'priorities' | 'concerns', value: string) {
  answers[field] = answers[field].includes(value) ? answers[field].filter((v) => v !== value) : [...answers[field], value]
}
const bands = computed(() => bandsOf(props.homes))
const isBand = (b: Band) => answers.budget_to === b.to && answers.budget_from === b.from
const chooseBand = (b: Band) => Object.assign(answers, isBand(b) ? { budget_from: null, budget_to: null } : { budget_from: b.from, budget_to: b.to })
const worked = computed(() => temperatureOf(answers))
const temperature = computed<Temperature | ''>(() => byHand.value || worked.value?.value || '')
const fits = computed(() => homesFor(props.homes, answers, props.showPrices))
const offered = computed(() => [...fits.value.best, ...(fits.value.backup ? [fits.value.backup] : [])])
const homeOf = (name: string | null) => props.homes.find((h) => h.name === name) || null
// the first choice starts as what the buyer liked, or else the best fit; the salesperson can change it
const liked = computed(() => props.picked.map((n) => homeOf(n)).filter((h): h is Home => !!h))
// one that was chosen and is no longer open is not quietly replaced by another
const gone = computed(() => (first.value && !homeOf(first.value) ? props.codeOf(first.value) : ''))
const firstHome = computed(() => (first.value ? homeOf(first.value) : liked.value[0] || fits.value.best[0]?.home || null))
const secondHome = computed(() => homeOf(second.value) || liked.value.find((h) => h.name !== firstHome.value?.name) || offered.value.find((f) => f.home.name !== firstHome.value?.name)?.home || null)
const closers = computed(() => {
  const names = new Set([...props.picked, ...offered.value.map((f) => f.home.name), first.value || '', second.value || ''])
  return [...names].map((n) => homeOf(n)).filter((h): h is Home => !!h)
})
function sellFirst() {
  if (!firstHome.value) return
  first.value = firstHome.value.name
  emit('sell', firstHome.value.name)
}
function setFirst(name: string) {
  first.value = name
  if (second.value === name) second.value = null
}
const alike = computed(() => {
  const h = firstHome.value
  return h ? props.homes.filter((x) => x.type === h.type && x.view === h.view).length : 0
})
const range = computed(() => (answers.budget_to && props.showPrices ? `up to ${props.money(answers.budget_to)}` : ''))
const words = computed(() => inTheirWords(answers, range.value))
const answered = computed(() => [answers.purpose, answers.bedrooms, answers.view || answers.floors, answers.budget_to, answers.payment_plan, answers.payment_method, answers.timeline, answers.deciders, answers.concerns.length, answers.next_step_on, temperature.value].filter(Boolean).length)
watch([answers, more, byHand, stage, first, second, () => props.picked, () => props.looked], later, { deep: true })

// ---- help with an objection: over any stage, and part of Questions --------------------------------
const helping = ref(false)
// kept once it was opened, so that it goes on listening while the stages change
const helped = ref(false)
const hearing = ref(false)
const justHeard = ref('')
const helpOpen = computed(() => helping.value || stage.value === 6)
watch(helpOpen, (now) => {
  if (now) helped.value = true
  justHeard.value = ''
})
function toHelp() {
  helping.value = !helping.value
  body.value?.scrollTo({ top: 0 })
}
function heardOne(topic: string) {
  // somebody who is writing is not moved away from it
  if (helpOpen.value) document.activeElement?.matches('input:not([type=checkbox]), textarea') || body.value?.scrollTo({ top: 0, behavior: 'smooth' })
  else justHeard.value = topic
}
function promise(question: string, topic: string) {
  const lines = more.open_questions.split('\n').filter((l) => l.trim())
  if (!lines.includes(question) && [...lines, question].join('\n').length <= 1000) more.open_questions = [...lines, question].join('\n')
  if (!answers.concerns.includes(topic)) answers.concerns = [...answers.concerns, topic]
}
// what will be made when the meeting is finished (primeos/sales_pipeline/follow_up.py)
const promises = computed(() => {
  let agreed = answers.next_step_on ? `${answers.next_step || 'Call back'}: ${sayDay(answers.next_step_on)}` : ''
  const writing = more.open_questions.trim() ? 'Written answers: tomorrow at the latest' : ''
  if (writing && answers.next_step === 'Send written answers') agreed = ''
  return meeting.value?.not_to_contact ? [agreed, writing].filter(Boolean) : ['Thank-you: today', writing, 'Call: in 3 days', 'One useful update every week', agreed].filter(Boolean)
})

const body = ref<HTMLElement | null>(null)
function go(to: number) {
  stage.value = Math.min(STAGES.length, Math.max(1, to))
  helping.value = false
  body.value?.scrollTo({ top: 0 })
}
const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const line = (h: Home) => [h.type, h.floor === null ? '' : h.floor ? `Level ${h.floor}` : 'Ground', h.view].filter(Boolean).join(' · ')
const sayDay = (v: string) => new Date(v.replace(' ', 'T')).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
</script>

<template>
  <aside class="po-meet" tabindex="-1" aria-label="Meeting guide" @keydown.esc.stop="emit('hide')">
    <header class="po-meet-head">
      <div class="min-w-0">
        <div class="truncate text-lg font-extrabold">{{ meeting ? meeting.buyer_name : 'Meeting guide' }}</div>
        <div class="text-xs text-white/75" aria-live="polite">
          <template v-if="!meeting">Only you see this. It hides while you present.</template>
          <template v-else-if="finished">Saved to the CRM</template>
          <template v-else-if="saving === 'failed'">Not saved</template>
          <template v-else-if="saving === 'saved'">Saved · {{ answered }} of 11 answers</template>
          <template v-else-if="saving">Saving…</template>
          <template v-else>{{ answered }} of 11 answers</template>
        </div>
      </div>
      <div class="flex flex-none gap-2">
        <button v-if="meeting && !finished" type="button" class="po-btn-glass !px-3" :aria-pressed="helpOpen" :aria-label="hearing ? 'Help with an objection, listening' : 'Help with an objection'" title="Help with an objection" @click="toHelp"><span :class="hearing ? 'lucide-mic text-amber-300' : 'lucide-message-circle-question-mark'" class="size-5" aria-hidden="true" /></button>
        <button v-if="meeting && !finished" type="button" class="po-btn-glass !px-3" aria-label="Hide the meeting guide" @click="emit('hide')"><span class="lucide-panel-right-close size-5" aria-hidden="true" /></button>
        <button type="button" class="po-btn-glass !px-3" aria-label="Close the meeting guide" @click="leave()"><span class="lucide-x size-5" aria-hidden="true" /></button>
      </div>
    </header>

    <!-- who it is for -->
    <form v-if="!meeting" class="po-meet-body" @submit.prevent="begin()">
      <section v-if="waiting.length">
        <h3 class="po-meet-q">Carry on with</h3>
        <button v-for="w in waiting" :key="w.name" type="button" class="po-meet-row" :disabled="start.busy" @click="begin(w.name)">
          <span class="min-w-0 truncate font-semibold text-gray-900">{{ w.buyer_name }}</span>
          <span class="flex-none text-xs text-gray-500">{{ STAGES[(w.stage || 1) - 1].name }} · {{ sayDay(w.held_on) }}</span>
        </button>
      </section>
      <section>
        <h3 class="po-meet-q">Who are you meeting?</h3>
        <div class="po-seg mb-3" role="group" aria-label="Buyer">
          <button type="button" :aria-pressed="!known" @click="known = false">New buyer</button>
          <button type="button" :aria-pressed="known" @click="known = true">Already a lead</button>
        </div>
        <LinkField v-if="known" v-model="start.lead" doctype="Lead" placeholder="Search leads" input-id="po-meet-lead" />
        <div v-else class="space-y-3">
          <div><label for="po-meet-name" class="po-label">Name</label><input id="po-meet-name" v-model="start.name" class="po-input" maxlength="100" autocomplete="off" /></div>
          <div><label for="po-meet-phone" class="po-label">Mobile (optional)</label><input id="po-meet-phone" v-model="start.phone" class="po-input" type="tel" maxlength="30" autocomplete="off" /></div>
        </div>
      </section>
      <div v-if="start.error" class="po-alert" role="alert">{{ start.error }}</div>
      <button type="submit" class="po-btn-primary min-h-11 w-full justify-center" :disabled="!canStart || start.busy">{{ start.busy ? 'Starting…' : 'Start the meeting' }}</button>
    </form>

    <div v-else-if="finished" class="po-meet-body">
      <div class="text-center">
        <span class="po-sell-tick mx-auto"><span class="lucide-check size-9" aria-hidden="true" /></span>
        <div class="mt-4 text-xl font-extrabold text-gray-900">The client sheet is saved</div>
        <p class="mt-1 text-sm text-gray-600">It is on {{ meeting.buyer_name }}’s lead in the CRM.<template v-if="answers.next_step_on"> Next: {{ (answers.next_step || 'call back').toLowerCase() }}, {{ sayDay(answers.next_step_on) }}.</template></p>
      </div>
      <ThankYou :meeting="meeting.name" :show-prices="showPrices" />
      <router-link to="/prime-os/meetings" class="po-btn min-h-11 w-full justify-center"><span class="lucide-list-checks size-4" aria-hidden="true" /> See your follow-ups</router-link>
      <button type="button" class="po-btn min-h-11 w-full justify-center" @click="emit('close')">Done</button>
    </div>

    <template v-else>
      <nav class="po-meet-steps" aria-label="Stages of the meeting">
        <button v-for="(s, i) in STAGES" :key="s.name" type="button" :aria-current="stage === i + 1 ? 'step' : undefined" :class="{ 'is-past': stage > i + 1 }" :aria-label="`${i + 1}. ${s.name}`" @click="go(i + 1)">{{ i + 1 }}</button>
      </nav>
      <div v-if="saving === 'failed'" class="po-alert mx-5 mt-3 flex-none" role="alert">{{ saveError }} <button type="button" class="po-link min-h-11" @click="save()">Try again</button><button v-if="leaving" type="button" class="po-link ml-3 min-h-11" @click="leave(true)">Close without saving</button></div>
      <div ref="body" class="po-meet-body">
        <div v-if="helping && stage !== 6" class="flex items-center justify-between gap-3">
          <h2 class="text-lg font-extrabold text-gray-900">Help with an objection</h2>
          <button type="button" class="po-link min-h-11" @click="helping = false">Back to {{ STAGES[stage - 1].name }}</button>
        </div>
        <div v-else>
          <h2 class="text-lg font-extrabold text-gray-900">{{ stage }}. {{ STAGES[stage - 1].name }}</h2>
          <p class="text-sm text-gray-600">{{ STAGES[stage - 1].aim }}</p>
        </div>
        <AnswerHelp v-if="helped" v-show="helpOpen" :project="project.name" :raised="answers.concerns" :promised="more.open_questions" :shown="shown" @promise="promise" @heard="heardOne" @listening="(v) => (hearing = v)" />
        <p v-if="meeting.not_to_contact && !helping" class="rounded-lg bg-amber-50 p-3 text-sm font-medium text-amber-800">This lead is marked “Do Not Contact”. Do not call or message them afterwards unless they ask for it today.</p>

        <template v-if="helping && stage !== 6" />

        <template v-else-if="stage === 1">
          <section>
            <label v-for="p in PREPARE" :key="p" class="po-meet-check"><input v-model="ready" type="checkbox" :value="p" /> <span>{{ p }}</span></label>
          </section>
          <section class="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div><label for="po-meet-job" class="po-label">Profession</label><input id="po-meet-job" v-model="more.profession" class="po-input" maxlength="100" autocomplete="off" /></div>
            <div><label for="po-meet-from" class="po-label">Nationality</label><LinkField v-model="more.nationality" doctype="Country" placeholder="Country" input-id="po-meet-from" /></div>
          </section>
          <p class="text-xs text-gray-500"><template v-if="!demoSales">{{ homes.length }} homes are open today. </template>Nationality is for the paperwork only: it changes nothing else here.</p>
        </template>

        <template v-else-if="stage === 2">
          <section>
            <h3 class="po-meet-q">To agree the plan</h3>
            <p class="po-meet-say">“I’d love to learn what you’re looking for, show you {{ project.project_name }}, then answer every question you have. Does that work?”</p>
          </section>
          <section>
            <h3 class="po-meet-q">To start the talk</h3>
            <p class="po-meet-say">“What brings you here today?”</p>
            <p class="po-meet-say">“How did you first hear about {{ project.project_name }}?”</p>
            <p class="po-meet-say">“Tell me a little about what you’re looking for.”</p>
          </section>
        </template>

        <template v-else-if="stage === 3">
          <section><h3 class="po-meet-q">“What would you like this apartment to do for you?”</h3>
            <div class="po-meet-chips" role="group" aria-label="Purpose"><button v-for="v in PURPOSES" :key="v" type="button" class="po-chip" :aria-pressed="answers.purpose === v" @click="choose('purpose', v)">{{ v }}</button></div></section>
          <section v-if="bedrooms.length"><h3 class="po-meet-q">“How do you see yourself or your family using it?”</h3>
            <div class="po-meet-chips" role="group" aria-label="Bedrooms"><button v-for="n in bedrooms" :key="n" type="button" class="po-chip" :aria-pressed="answers.bedrooms === n" @click="answers.bedrooms = answers.bedrooms === n ? 0 : n">{{ n }} bedroom{{ n > 1 ? 's' : '' }}</button></div></section>
          <section><h3 class="po-meet-q">“What matters most to you in a property like this?”</h3>
            <div class="po-meet-chips" role="group" aria-label="What matters most"><button v-for="v in PRIORITIES" :key="v" type="button" class="po-chip" :aria-pressed="answers.priorities.includes(v)" @click="toggle('priorities', v)">{{ v }}</button></div>
            <div v-if="views.length > 1" class="po-meet-chips mt-2" role="group" aria-label="View"><button v-for="v in views" :key="v" type="button" class="po-chip" :aria-pressed="answers.view === v" @click="choose('view', v)">{{ v }}</button></div>
            <div class="po-meet-chips mt-2" role="group" aria-label="Floors"><button v-for="v in FLOORS" :key="v" type="button" class="po-chip" :aria-pressed="answers.floors === v" @click="choose('floors', v)">{{ v }}</button></div></section>
          <section><h3 class="po-meet-q">“How soon are you hoping to make a decision?”</h3>
            <div class="po-meet-chips" role="group" aria-label="Time to decide"><button v-for="v in TIMELINES" :key="v" type="button" class="po-chip" :aria-pressed="answers.timeline === v" @click="choose('timeline', v)">{{ v }}</button></div></section>
          <section><h3 class="po-meet-q">“What would make you hesitate about buying here?”</h3>
            <div class="po-meet-chips" role="group" aria-label="Concerns"><button v-for="v in CONCERNS" :key="v" type="button" class="po-chip" :aria-pressed="answers.concerns.includes(v)" @click="toggle('concerns', v)">{{ v }}</button></div></section>
          <section><h3 class="po-meet-q">“Who else will be part of this decision?”</h3>
            <div class="po-meet-chips" role="group" aria-label="Who decides"><button v-for="v in DECIDERS" :key="v" type="button" class="po-chip" :aria-pressed="answers.deciders === v" @click="choose('deciders', v)">{{ v }}</button></div></section>
          <p class="text-xs text-gray-500">Keep them talking: “Tell me more about that.” “Why is that important to you?”</p>
        </template>

        <template v-else-if="stage === 4">
          <section v-if="showPrices && bands.length"><h3 class="po-meet-q">“Which of these feels closest to what you had in mind?”</h3>
            <button v-for="b in bands" :key="b.label" type="button" class="po-meet-row" :aria-pressed="isBand(b)" @click="chooseBand(b)">
              <span class="min-w-0"><span class="block font-bold tabular-nums text-gray-900">{{ money(b.from) }} to {{ money(b.to) }}</span><span class="text-xs text-gray-500">{{ [b.bedrooms, demoSales ? '' : `${b.homes} open`].filter(Boolean).join(' · ') }}</span></span>
              <span v-if="isBand(b)" class="lucide-check size-5 flex-none text-violet-700" aria-hidden="true" />
            </button>
            <p v-if="demoPrices" class="mt-1 text-xs text-gray-500">From the demo prices. The ranges follow the real price list once it is in.</p></section>
          <p v-else class="text-sm text-gray-600">Prices are hidden, so no price range is shown.</p>
          <section><h3 class="po-meet-q">“What kind of payment plan would be most convenient for you?”</h3>
            <div class="po-meet-chips" role="group" aria-label="Payment plan"><button v-for="v in PLANS" :key="v" type="button" class="po-chip" :aria-pressed="answers.payment_plan === v" @click="choose('payment_plan', v)">{{ v }}</button></div></section>
          <section><h3 class="po-meet-q">“How would you prefer to handle the payment?”</h3>
            <div class="po-meet-chips" role="group" aria-label="Payment method"><button v-for="v in METHODS" :key="v" type="button" class="po-chip" :aria-pressed="answers.payment_method === v" @click="choose('payment_method', v)">{{ v }}</button></div>
            <p v-if="answers.payment_method === 'Cash'" class="mt-2 text-xs font-medium text-amber-800">Cash needs the company’s source-of-funds and identity checks first.</p></section>
          <section><h3 class="po-meet-q">“How are you thinking about funding this?”</h3>
            <div class="po-meet-chips" role="group" aria-label="Funding"><button v-for="v in FUNDINGS" :key="v" type="button" class="po-chip" :aria-pressed="answers.funding === v" @click="choose('funding', v)">{{ v }}</button></div></section>
        </template>

        <template v-else-if="stage === 5">
          <section>
            <h3 class="po-meet-q">Homes that fit</h3>
            <p v-if="!offered.length" class="text-sm text-gray-600">No open home fits that price range. Go back to Budget and try the next one.</p>
            <ul class="space-y-3">
              <li v-for="(f, i) in offered" :key="f.home.name" class="po-meet-home">
                <div class="flex items-start justify-between gap-3">
                  <div class="min-w-0">
                    <div class="font-extrabold text-gray-900">{{ f.home.code }} <span class="text-xs font-semibold text-violet-700">{{ i === fits.best.length ? 'Backup' : i === 0 ? 'Best fit' : '' }}</span></div>
                    <div class="text-xs text-gray-600">{{ line(f.home) }}</div>
                  </div>
                  <div v-if="showPrices && f.home.price" class="flex-none text-right text-sm font-bold tabular-nums text-gray-900">{{ money(f.home.price) }}<span v-if="demoPrices" class="block text-xs font-medium text-amber-800">Demo price</span></div>
                </div>
                <ul class="mt-2 space-y-0.5 text-sm">
                  <li v-for="w in f.why" :key="w" class="flex gap-2 text-gray-700"><span class="lucide-check mt-0.5 size-4 flex-none text-emerald-700" aria-hidden="true" />{{ w.charAt(0).toUpperCase() + w.slice(1) }}</li>
                  <li v-for="w in f.but" :key="w" class="flex gap-2 text-gray-500"><span class="lucide-minus mt-0.5 size-4 flex-none" aria-hidden="true" />{{ w.charAt(0).toUpperCase() + w.slice(1) }}</li>
                </ul>
                <div class="mt-3 flex flex-wrap gap-2">
                  <button type="button" class="po-btn-primary min-h-11" @click="emit('open', f.home.name)">Show it</button>
                  <button type="button" class="po-btn min-h-11" :aria-pressed="picked.includes(f.home.name)" :disabled="!picked.includes(f.home.name) && picked.length >= most" @click="emit('pick', f.home.name)">
                    <span :class="picked.includes(f.home.name) ? 'lucide-check' : 'lucide-plus'" class="size-4" aria-hidden="true" /> {{ picked.includes(f.home.name) ? 'They like it' : 'They like this' }}
                  </button>
                </div>
              </li>
            </ul>
          </section>
          <p class="po-meet-say">“How does that fit with what you told me earlier?”</p>
        </template>

        <template v-else-if="stage === 6">
          <section>
            <label for="po-meet-open" class="po-meet-q block">Questions to answer in writing</label>
            <textarea id="po-meet-open" v-model="more.open_questions" class="po-input min-h-24" rows="3" maxlength="1000" placeholder="One on each line" />
            <p class="mt-1 text-xs text-gray-500">Not sure of an answer? Say so, and promise it in writing within 24 hours. Lease, tax, visa and rental rules need a confirmed answer.</p>
          </section>
        </template>

        <template v-else-if="stage === 7">
          <section><h3 class="po-meet-q">Say it back to them</h3><p class="po-meet-say">“{{ words }}”</p></section>
          <p v-if="gone" class="rounded-lg bg-amber-50 p-3 text-sm font-medium text-amber-800">{{ gone }} is no longer open. If it is held for this buyer, go on to Follow up. If not, recommend another.</p>
          <section v-if="closers.length">
            <h3 class="po-meet-q">Recommend one</h3>
            <div class="po-meet-chips" role="group" aria-label="First choice"><button v-for="h in closers" :key="h.name" type="button" class="po-chip" :aria-pressed="firstHome?.name === h.name" @click="setFirst(h.name)">{{ h.code }}</button></div>
            <template v-if="firstHome && closers.length > 1">
              <h3 class="po-meet-q mt-4">With one behind it</h3>
              <div class="po-meet-chips" role="group" aria-label="Second choice"><button v-for="h in closers.filter((x) => x.name !== firstHome!.name)" :key="h.name" type="button" class="po-chip" :aria-pressed="secondHome?.name === h.name" @click="second = h.name">{{ h.code }}</button></div>
            </template>
            <p v-if="firstHome" class="mt-3 text-sm text-gray-600">{{ firstHome.code }}: {{ line(firstHome) }}<template v-if="showPrices && firstHome.price">, {{ money(firstHome.price) }}<template v-if="demoPrices"> (demo price)</template></template>. <template v-if="demoSales">Some homes are shown as sold for a demo, so do not say how many are left.</template><template v-else>{{ alike === 1 ? 'It is the only open home of this kind with this view.' : `${alike} open homes are of this kind with this view.` }}</template></p>
          </section>
          <p v-if="firstHome" class="po-meet-say">“Shall we reserve this home for you today?”</p>
          <button v-if="firstHome && canSell" type="button" class="po-btn-gold w-full justify-center" @click="sellFirst"><span class="lucide-lock size-4" aria-hidden="true" /> Hold or quote {{ firstHome.code }}</button>
          <p class="text-xs text-gray-500">When they reserve: take the deposit and collect their identity documents.</p>
        </template>

        <template v-else>
          <section><h3 class="po-meet-q">The next step</h3>
            <div class="po-meet-chips" role="group" aria-label="Next step"><button v-for="v in NEXT" :key="v" type="button" class="po-chip" :aria-pressed="answers.next_step === v" @click="choose('next_step', v)">{{ v }}</button></div>
            <label for="po-meet-day" class="po-label mt-3">On</label>
            <input id="po-meet-day" v-model="answers.next_step_on" class="po-input" type="date" :min="today" /></section>
          <section><h3 class="po-meet-q">How warm are they?</h3>
            <div class="po-meet-chips" role="group" aria-label="How warm the buyer is"><button v-for="t in TEMPERATURES" :key="t" type="button" class="po-chip" :aria-pressed="temperature === t" @click="byHand = byHand === t ? '' : t">{{ t }}</button></div>
            <p class="mt-1 text-xs text-gray-500">{{ byHand ? 'Set by you.' : worked ? `Worked out: ${worked.why.join(', ')}. Tap to change it.` : 'Worked out once they say how soon they will decide.' }}</p></section>
          <section><label for="po-meet-notes" class="po-meet-q block">Notes</label>
            <textarea id="po-meet-notes" v-model="more.notes" class="po-input min-h-24" rows="4" maxlength="2000" /></section>
          <section><h3 class="po-meet-q">You will be reminded</h3>
            <ul class="space-y-1 text-sm text-gray-700"><li v-for="w in promises" :key="w" class="flex gap-2"><span class="lucide-bell mt-0.5 size-4 flex-none text-violet-700" aria-hidden="true" />{{ w }}</li></ul>
            <p v-if="!promises.length" class="text-sm text-gray-600">Nothing to follow up. Agree a next step if they want one.</p></section>
          <button type="button" class="po-btn-primary min-h-11 w-full justify-center" :disabled="saving === 'busy'" @click="finish"><span class="lucide-check size-4" aria-hidden="true" /> Finish and save the client sheet</button>
        </template>
      </div>
      <div role="status"><button v-if="justHeard" type="button" class="po-meet-heard" @click="toHelp"><span class="lucide-mic size-5 flex-none" aria-hidden="true" /><span class="min-w-0 flex-1">They raised: <strong>{{ justHeard }}</strong></span><strong class="flex-none underline">Show the answer</strong></button></div>
      <footer class="po-meet-foot">
        <button type="button" class="po-btn min-h-11" :disabled="stage === 1" @click="go(stage - 1)">Back</button>
        <button v-if="stage < STAGES.length" type="button" class="po-btn-primary min-h-11" @click="go(stage + 1)">Next: {{ STAGES[stage].name }}</button>
      </footer>
    </template>
  </aside>
</template>
