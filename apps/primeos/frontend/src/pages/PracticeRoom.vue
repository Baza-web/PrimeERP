<script setup lang="ts">
// The practice room (DECISIONS D62): rehearse a meeting with a made-up buyer, speaking or typing. The
// answers are read by plain rules on this device; nothing said is kept or sent to our server.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { activeCompany } from '../companyStore'
import { errorMessage } from '../docActions'
import { canListen, listener, type Answer } from '../components/studio/objections'
import { BUYERS, meeting, remarks, score, sheet, type Buyer, type Played, type Remark, type Turn } from '../practice'

const projects = ref<{ name: string; project_name: string }[]>([])
const project = ref('')
const answers = ref<Answer[]>([])
const error = ref('')
const loading = ref(true)
let asked = 0
async function loadProjects() {
  const mine = ++asked
  error.value = ''
  loading.value = true
  try {
    const got: any = await call('primeos.sales_pipeline.answers.projects', { company: activeCompany.value || undefined })
    if (mine !== asked) return
    projects.value = got
    if (!got.some((p: { name: string }) => p.name === project.value)) project.value = got[0]?.name || ''
    if (!project.value) loading.value = false
    // the same project as before: nobody else asks for its answers
    else if (project.value === shown && answers.value.length) loading.value = false
    else if (project.value === shown) loadAnswers()
  } catch (e) {
    if (mine === asked) {
      error.value = errorMessage(e)
      loading.value = false
    }
  }
}
/** the project whose answers were asked for last */
let shown = ''
watch(activeCompany, loadProjects, { immediate: true })
watch(project, () => {
  leave()
  answers.value = []
  loadAnswers()
})
async function loadAnswers() {
  const name = (shown = project.value)
  if (!name) return
  error.value = ''
  loading.value = true
  try {
    const got: any = await call('primeos.sales_pipeline.answers.list_for', { project: name })
    if (project.value === name) answers.value = got.answers
  } catch (e) {
    if (project.value === name) error.value = errorMessage(e)
  }
  if (project.value === name) loading.value = false
}
const projectName = computed(() => projects.value.find((p) => p.name === project.value)?.project_name || 'our project')

// ---- the best result of this device
const BEST = 'po-practice'
type Best = Record<string, { best: number; times: number }>
const best = ref<Best>({})
try {
  best.value = JSON.parse(localStorage.getItem(BEST) || '{}') || {}
} catch {
  // it begins anew
}

// ---- the meeting
const buyer = ref<Buyer | null>(null)
const turns = ref<Turn[]>([])
const at = ref(0)
const played = ref<Played[]>([])
const reply = ref('')
const read = ref<Remark[] | null>(null)
const ended = ref(false)
const turn = computed(() => turns.value[at.value])
const result = computed(() => sheet(played.value))
const points = computed(() => score(played.value))
const line = ref<HTMLElement | null>(null)
const answer = ref<HTMLTextAreaElement | null>(null)

function begin(b: Buyer) {
  buyer.value = b
  turns.value = meeting(b, projectName.value, answers.value, best.value[b.key]?.times || 0)
  at.value = 0
  played.value = []
  ended.value = false
  fresh()
}
async function fresh() {
  hush()
  ear?.stop()
  reply.value = ''
  read.value = null
  problem.value = ''
  await nextTick()
  line.value?.focus({ preventScroll: true })
  line.value?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  if (aloud.value) say()
}
function check() {
  ear?.stop()
  if (!reply.value.trim() || !buyer.value) return void (problem.value = 'Say or write your answer first.')
  problem.value = ''
  read.value = remarks(turn.value, reply.value, buyer.value)
  nextTick(() => document.querySelector<HTMLElement>('.po-pr-read')?.focus())
}
function again() {
  read.value = null
  reply.value = ''
  nextTick(() => answer.value?.focus())
}
function next() {
  played.value.push({ turn: turn.value, remarks: read.value! })
  if (at.value + 1 < turns.value.length) {
    at.value++
    return void fresh()
  }
  hush()
  ended.value = true
  const b = buyer.value!.key
  const was = best.value[b] || { best: 0, times: 0 }
  best.value = { ...best.value, [b]: { best: Math.max(was.best, points.value), times: was.times + 1 } }
  try {
    localStorage.setItem(BEST, JSON.stringify(best.value))
  } catch {
    // then it is not remembered
  }
  nextTick(() => document.querySelector<HTMLElement>('.po-pr-end')?.focus())
}
function leave() {
  hush()
  ear?.stop()
  buyer.value = null
}

// ---- the buyer's voice is the device's own
const speaks = typeof window !== 'undefined' && 'speechSynthesis' in window
const aloud = ref(speaks)
function say(text = turn.value?.says) {
  if (!speaks || !text) return
  speechSynthesis.cancel()
  const u = new SpeechSynthesisUtterance(text)
  u.lang = 'en-GB'
  u.rate = 0.96
  u.pitch = buyer.value?.voice === 'he' ? 0.8 : 1.1
  speechSynthesis.speak(u)
}
const hush = () => void (speaks && speechSynthesis.cancel())
function voice() {
  aloud.value = !aloud.value
  if (aloud.value) say()
  else hush()
}

// ---- answering aloud
const able = canListen()
const on = ref(false)
const problem = ref('')
const agreed = ref(false)
const asking = ref(false)
let parts = new Map<string, string>()
let before = ''
const ear = able
  ? listener({
      words(text, segment) {
        parts.set(segment, text)
        reply.value = [before, ...parts.values()].filter(Boolean).join(' ').slice(0, 1000)
      },
      stopped(why) {
        on.value = false
        problem.value = why.replace('what they said', 'your answer')
      },
    })
  : null
function talk() {
  if (on.value) return ear?.stop()
  if (!agreed.value) return void (asking.value = true)
  hush()
  problem.value = ''
  parts = new Map()
  before = reply.value.trim()
  on.value = true
  ear?.start()
}
function yes() {
  agreed.value = true
  asking.value = false
  talk()
}
const away = () => {
  if (document.visibilityState !== 'hidden') return
  ear?.stop()
  hush()
}
onMounted(() => document.addEventListener('visibilitychange', away))
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', away)
  ear?.stop()
  hush()
})
const praise = computed(() => (points.value >= 90 ? 'Excellent. You are ready for the real meeting.' : points.value >= 70 ? 'Very good. One or two things to polish.' : points.value >= 50 ? 'A good start. Try it once more.' : 'Everybody begins here. Read the good answers, and try again.'))
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div><h1 class="po-page-title">Practice room</h1>
        <p class="po-page-sub">Rehearse a meeting before the real one. The buyers here are made up, and only you see how it went.</p></div>
      <button v-if="buyer" type="button" class="po-btn min-h-11" @click="leave">Leave the meeting</button>
    </div>
    <div v-if="error" class="po-alert" role="alert">{{ error }} <button type="button" class="po-link" @click="loadProjects">Try again</button></div>
    <p v-else-if="loading" class="po-card p-6 text-gray-600">Loading…</p>

    <template v-else-if="!buyer">
      <label v-if="projects.length > 1" class="po-im-project mb-4 block"><span class="po-label">Project</span><select v-model="project" class="po-input"><option v-for="p in projects" :key="p.name" :value="p.name">{{ p.project_name }}</option></select></label>
      <h2 class="po-section-title">Who walks in?</h2>
      <ul class="po-pr-buyers"><li v-for="b in BUYERS" :key="b.key">
        <button type="button" @click="begin(b)"><span class="po-pr-face" aria-hidden="true">{{ b.name.split(' ').at(-1)![0].toUpperCase() }}</span>
          <strong>{{ b.name }}</strong><span>{{ b.who }}</span>
          <em v-if="best[b.key]">Your best: {{ best[b.key].best }} of 100</em><em v-else>Not met yet</em></button>
      </li></ul>
      <p class="mt-4 text-sm text-gray-600">About ten minutes. {{ able ? 'Speak your answers, or type them.' : 'Type your answers. In Chrome or Safari you can speak them.' }}</p>
    </template>

    <section v-else-if="!ended && turn" class="po-pr">
      <div class="po-pr-steps"><p>{{ turn.title }}</p><span>{{ at + 1 }} of {{ turns.length }}</span><progress :value="at + (read ? 1 : 0)" :max="turns.length">{{ at + 1 }} of {{ turns.length }}</progress></div>
      <div ref="line" class="po-pr-line" tabindex="-1">
        <span class="po-pr-face" aria-hidden="true">{{ buyer.name.split(' ').at(-1)![0].toUpperCase() }}</span>
        <div><p class="po-pr-who">{{ buyer.name }} <small>{{ buyer.who }}</small></p><blockquote>“{{ turn.says }}”</blockquote>
          <div v-if="speaks" class="flex flex-wrap gap-2"><button type="button" class="po-btn-glass" @click="say()"><span class="lucide-volume-2 size-4" aria-hidden="true" /> Say it again</button><button type="button" class="po-btn-glass" :aria-pressed="aloud" @click="voice">{{ aloud ? 'Voice off' : 'Voice on' }}</button></div></div>
      </div>

      <form v-if="!read" class="po-card po-pr-answer" novalidate @submit.prevent="check">
        <label for="pr-reply"><strong>What do you say?</strong> <span>{{ turn.aim }}</span></label>
        <textarea id="pr-reply" ref="answer" v-model="reply" class="po-input" rows="4" maxlength="1000" :placeholder="on ? 'Listening…' : able ? 'Tap the microphone, or type' : 'Type your answer'" />
        <div v-if="asking" class="po-pr-ask"><p>Your browser turns your speech into words. Depending on the browser, its maker does that on its own servers. We receive and keep nothing.</p><div class="flex gap-2"><button type="button" class="po-btn-primary min-h-11" @click="yes">Use the microphone</button><button type="button" class="po-btn min-h-11" @click="asking = false">I will type</button></div></div>
        <p v-if="problem" class="po-pr-problem" role="alert">{{ problem }}</p>
        <div class="po-pr-do"><button v-if="able && !asking" type="button" class="po-pr-mic" :aria-pressed="on" @click="talk"><span :class="on ? 'lucide-square' : 'lucide-mic'" class="size-6" aria-hidden="true" /><span>{{ on ? 'I have finished' : 'Speak' }}</span></button>
          <button type="submit" class="po-btn-primary min-h-12 flex-1">See how it was</button></div>
      </form>

      <div v-else class="po-card po-pr-read" tabindex="-1">
        <p class="po-pr-said">You said: “{{ reply.trim() }}”</p>
        <ul><li v-for="r in [...read].sort((a, b) => Number(b.good) - Number(a.good))" :key="r.key" :data-good="r.good"><span :class="r.good ? 'lucide-check' : 'lucide-lightbulb'" class="size-5 flex-none" aria-hidden="true" /><span><span class="sr-only">{{ r.good ? 'Good: ' : 'To improve: ' }}</span>{{ r.say }}</span></li></ul>
        <div class="po-pr-better"><p class="font-bold">A good way to say it</p><p>“{{ turn.better }}”</p></div>
        <div class="po-pr-do"><button type="button" class="po-btn min-h-12" @click="again">Try again</button><button type="button" class="po-btn-primary min-h-12 flex-1" @click="next">{{ at + 1 < turns.length ? 'Go on' : 'End the meeting' }}</button></div>
      </div>
    </section>

    <section v-else class="po-card po-pr-end" tabindex="-1">
      <div class="po-pr-score"><strong>{{ points }}</strong><span>of 100</span></div>
      <h2>{{ praise }}</h2>
      <p class="text-gray-700">Your meeting with {{ buyer.name }}. Your best: {{ best[buyer.key]?.best }}.</p>
      <div class="po-pr-two">
        <div v-if="result.well.length"><h3>What went well every time</h3><ul><li v-for="w in result.well" :key="w" data-good="true"><span class="lucide-check size-5 flex-none" aria-hidden="true" />{{ w }}</li></ul></div>
        <div v-if="result.practise.length"><h3>Practise next</h3><ul><li v-for="p in result.practise" :key="p.say" data-good="false"><span class="lucide-lightbulb size-5 flex-none" aria-hidden="true" /><span>{{ p.say }}<small v-if="p.times > 1" class="ml-2 text-gray-600">({{ p.times }} times)</small></span></li></ul></div>
      </div>
      <p class="text-sm text-gray-600">The remarks follow simple rules from your sales playbook. They help you practise, and nobody else sees them.</p>
      <div class="po-pr-do"><button type="button" class="po-btn-primary min-h-12" @click="begin(buyer)">Meet {{ buyer.name }} again</button><button type="button" class="po-btn min-h-12" @click="leave">Meet somebody else</button></div>
    </section>
  </AppShell>
</template>
