<script setup lang="ts">
// Help with an objection while the buyer is still speaking (DECISIONS D46): listen, or type a word or
// two, and the answer is there to say. Every line said at once needs no facts; facts are shown only
// once a sales manager confirmed them. The listening is the browser's; nothing said is sent to us or kept.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../../docActions'
import { canListen, listener, match, news, plain, type Answer } from './objections'

const props = defineProps<{
  project: string
  /** topics to open with: what the buyer said worried them */
  raised?: string[]
  /** questions already promised in writing; without it there is no meeting to keep a promise in */
  promised?: string
  /** false while nobody can see this: it never listens unseen */
  shown: boolean
  editable?: boolean
}>()
const emit = defineEmits<{ promise: [question: string, topic: string]; heard: [topic: string]; listening: [on: boolean]; edit: [answer: Answer | null] }>()

const root = ref<HTMLElement | null>(null)
const list = ref<Answer[]>([])
const projectName = ref('')
const manager = ref(false)
const loading = ref(true)
const error = ref('')
let asked = 0
async function load() {
  const mine = ++asked
  loading.value = true
  error.value = ''
  try {
    const got = await call('primeos.sales_pipeline.answers.list_for', { project: props.project })
    if (mine !== asked) return
    list.value = got.answers
    projectName.value = got.project_name || ''
    manager.value = got.manager
  } catch (e) {
    if (mine === asked) error.value = errorMessage(e)
  }
  if (mine === asked) loading.value = false
}
onMounted(load)
watch(() => props.project, () => {
  list.value = []
  onTop.value = []
  load()
})

// ---- what is on top: the last thing heard, then what was opened before it
const onTop = ref<string[]>([])
const open = ref('')
const show = (topic: string) => {
  onTop.value = [topic, ...onTop.value.filter((t) => t !== topic)].slice(0, 6)
  open.value = topic
}
/** opened by hand: the card comes into sight, and the keyboard goes with it */
async function pick(topic: string) {
  show(topic)
  await nextTick()
  const card = root.value?.querySelector<HTMLElement>('.po-help-card[data-open]')
  card?.querySelector<HTMLElement>('button')?.focus({ preventScroll: true })
  card?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
const byTopic = (topics: string[]) => topics.map((t) => list.value.find((a) => a.topic === t)).filter((a): a is Answer => !!a)

// ---- listening
const able = canListen()
const asking = ref(false)
const agreed = ref(false)
const on = ref(false)
const problem = ref('')
const said = ref('')
let isNews = news()
// the project's own name says nothing about a worry ("Marina Residences")
const withoutName = (text: string) => plain(text).replaceAll(plain(projectName.value).trim() || '\n', ' ')
const ear = able
  ? listener({
      words(text, segment) {
        said.value = text.split(' ').slice(-14).join(' ')
        // only the last words of a long speech: what was said a minute ago has had its answer
        const topics = match(withoutName(text.split(' ').slice(-24).join(' ')), list.value).map((a) => a.topic)
        for (const topic of isNews(segment, topics, Date.now()).reverse()) {
          show(topic)
          emit('heard', topic)
        }
      },
      stopped(why) {
        on.value = false
        problem.value = why
        isNews = news()
        emit('listening', false)
      },
    })
  : null
function listen() {
  problem.value = ''
  if (!agreed.value) {
    asking.value = true
    return toFocus('.po-help-ear .po-btn-gold')
  }
  asking.value = false
  on.value = true
  said.value = ''
  emit('listening', true)
  ear?.start()
}
function theyAgreed() {
  agreed.value = true
  listen()
  toFocus('.po-help-mic')
}
function notNow() {
  asking.value = false
  toFocus('.po-help-mic')
}
const toFocus = (what: string) => void nextTick(() => root.value?.querySelector<HTMLElement>(what)?.focus({ preventScroll: true }))
const stop = () => ear?.stop()
const away = () => document.visibilityState === 'hidden' && stop()
watch(() => props.shown, (now) => now || stop())
onMounted(() => document.addEventListener('visibilitychange', away))
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', away)
  stop()
})

// ---- typing instead
const typed = ref('')
const found = computed(() => {
  const text = typed.value.trim().toLowerCase()
  if (text.length < 2) return []
  const spoken = match(text, list.value, 4)
  const named = list.value.filter((a) => !spoken.includes(a) && (a.topic.toLowerCase().includes(text) || a.heard.toLowerCase().includes(text)))
  return [...spoken, ...named].slice(0, 6)
})
const cards = computed(() => (typed.value.trim().length > 1 ? found.value : byTopic([...new Set([...onTop.value, ...(props.raised || [])])])))
const isOpen = (a: Answer, i: number) => (open.value && cards.value.some((c) => c.topic === open.value) ? open.value === a.topic : i === 0)
const rest = computed(() => list.value.filter((a) => !cards.value.includes(a)))
const hasPromised = (a: Answer) => (props.promised || '').split('\n').some((l) => l.trim() === a.heard)

defineExpose({ stop, show, load })
</script>

<template>
  <div ref="root" class="po-help">
    <div class="po-help-ear" :data-on="on || undefined">
      <template v-if="asking">
        <p class="font-bold">Ask them first</p>
        <p class="po-help-quote">“May my screen listen along, so that I can answer you properly?”</p>
        <p class="text-xs text-white/75">Nothing is recorded or kept. The browser turns the speech into words, and some browsers send the sound to their maker, such as Google or Apple, to do it.</p>
        <div class="mt-3 flex flex-wrap gap-2">
          <button type="button" class="po-btn-gold" @click="theyAgreed">They said yes: listen</button>
          <button type="button" class="po-btn-glass" @click="notNow">Not now</button>
        </div>
      </template>
      <div v-else class="flex items-center gap-3">
        <button v-if="able" type="button" class="po-help-mic" :aria-pressed="on" :aria-label="on ? 'Stop listening' : 'Listen to the buyer'" :disabled="!list.length" @click="on ? stop() : listen()">
          <span :class="on ? 'lucide-square' : 'lucide-mic'" class="size-6" aria-hidden="true" />
        </button>
        <span v-else class="lucide-keyboard size-6 flex-none" aria-hidden="true" />
        <div class="min-w-0">
          <div class="font-bold">{{ on ? 'Listening…' : able ? 'Listen to the buyer' : 'Type what they said' }}</div>
          <p class="po-help-said">{{ on ? (said ? `“${said}”` : 'Waiting for a concern. It hears you too.') : able ? (said ? 'Tap when they speak again.' : 'The answer comes up when they raise a concern.') : 'This browser cannot listen. Chrome, Edge and Safari can.' }}</p>
        </div>
      </div>
      <p v-if="problem" class="mt-3 rounded-lg bg-white/15 px-3 py-2 text-sm" role="alert">{{ problem }}</p>
    </div>

    <div class="relative">
      <span class="lucide-search pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-gray-500" aria-hidden="true" />
      <input v-model="typed" type="search" class="po-input !pl-9" placeholder="Or type what they said" aria-label="Type what the buyer said" maxlength="120" />
    </div>

    <p v-if="loading && !list.length" class="text-sm text-gray-500">Loading the answers…</p>
    <div v-else-if="error" class="po-alert" role="alert">{{ error }} <button type="button" class="po-link min-h-11" @click="load">Try again</button></div>
    <p v-else-if="typed.trim().length > 1 && !found.length" class="text-sm text-gray-600">No answer matches. Say you will find out, and promise it in writing within 24 hours.</p>

    <ul class="space-y-3" aria-live="polite">
      <li v-for="(a, i) in cards" :key="a.topic" class="po-help-card" :data-open="isOpen(a, i) || undefined">
        <button type="button" class="po-help-q" :aria-expanded="isOpen(a, i)" @click="open = a.topic">
          <span class="min-w-0"><span class="po-help-topic">{{ a.topic }}</span><span class="block">“{{ a.heard }}”</span></span>
          <span v-if="!isOpen(a, i)" class="lucide-chevron-down size-5 flex-none text-gray-500" aria-hidden="true" />
        </button>
        <template v-if="isOpen(a, i)">
          <div class="po-help-label">Say now</div>
          <p class="po-help-say">{{ a.say }}</p>
          <template v-if="a.ask"><div class="po-help-label">Then ask</div><p class="po-help-ask">{{ a.ask }}</p></template>
          <div v-if="a.confirmed" class="po-help-fact">
            <div class="flex items-center gap-1.5 text-xs font-bold text-emerald-800"><span class="lucide-badge-check size-4" aria-hidden="true" /> Confirmed facts</div>
            <p class="mt-1 whitespace-pre-line">{{ a.fact }}</p>
          </div>
          <div v-else-if="a.needs" class="po-help-fact" data-open-point>
            <p><strong>No confirmed answer yet.</strong> Do not guess. Promise it in writing within 24 hours.</p>
            <template v-if="promised !== undefined">
              <p v-if="hasPromised(a)" class="mt-2 flex items-center gap-1.5 font-semibold text-emerald-800"><span class="lucide-check size-4" aria-hidden="true" /> On the list to answer in writing</p>
              <button v-else type="button" class="po-btn mt-2 min-h-11" @click="emit('promise', a.heard, a.topic)"><span class="lucide-mail-question-mark size-4" aria-hidden="true" /> Promise it in writing</button>
            </template>
            <p v-if="editable && manager && a.confirm" class="mt-2 text-xs">To confirm: {{ a.confirm }}.</p>
          </div>
          <button v-if="editable && manager" type="button" class="po-link mt-2 min-h-11" @click="emit('edit', a)">Change this answer</button>
        </template>
      </li>
    </ul>

    <section v-if="rest.length && typed.trim().length < 2">
      <h3 class="po-meet-q">{{ cards.length ? 'Other concerns' : 'What are they worried about?' }}</h3>
      <div class="po-meet-chips">
        <button v-for="a in rest" :key="a.topic" type="button" class="po-chip" @click="pick(a.topic)">{{ a.topic }}<span v-if="editable && manager && a.needs" class="ml-1 size-2 rounded-full bg-amber-500" title="No confirmed answer yet"><span class="sr-only">, no confirmed answer yet</span></span></button>
      </div>
    </section>
    <button v-if="editable && manager" type="button" class="po-btn min-h-11" @click="emit('edit', null)"><span class="lucide-plus size-4" aria-hidden="true" /> Add an answer</button>
  </div>
</template>
