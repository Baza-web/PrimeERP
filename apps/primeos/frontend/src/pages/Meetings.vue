<script setup lang="ts">
// After the meeting guide (docs/playbook, DECISIONS D46): what each salesperson has to do for their
// buyers, the answers to objections, and for a sales manager what the meetings show.
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { call } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import AnswerForm from '../components/AnswerForm.vue'
import AnswerHelp from '../components/studio/AnswerHelp.vue'
import { STAGE_NAMES } from '../components/studio/meeting'
import type { Answer } from '../components/studio/objections'
import { activeCompany } from '../companyStore'
import { act, errorMessage } from '../docActions'
import { confirmAct } from '../confirm'
import { session } from '../session'

type Tab = 'todo' | 'answers' | 'overview'
interface Task {
  name: string
  lead: string
  buyer_name: string
  project_name: string
  kind: 'Thank-you' | 'Written answers' | 'Call' | 'Next step' | 'Weekly update'
  about: string
  due_on: string
  person: string
  temperature: string
  deciders: string
  mobile: string
  email: string
  late: number
  mine: boolean
}
interface Count {
  what: any
  n: number
}
interface Overview {
  days: number
  meetings: number
  finished: number
  buyers: number
  stopped: number
  stages: Count[]
  temperature: Record<string, number>
  concerns: (Count & { unanswered: { project: string; name: string }[] })[]
  purposes: Count[]
  bedrooms: Count[]
  hot: { total: number; rows: { lead: string; buyer_name: string; held_on: string; person: string }[] }
  people: { person: string; meetings: number; finished: number; done: number; late: number }[]
}

const route = useRoute()
const router = useRouter()
const tab = ref<Tab>(['answers', 'overview'].includes(String(route.query.tab)) ? (route.query.tab as Tab) : 'todo')
const manager = ref(false)
watch(tab, (t) => router.replace({ query: t === 'todo' ? {} : { tab: t } }))

// ---- follow-ups --------------------------------------------------------------------------------------
const tasks = ref<Task[]>([])
const everyone = ref(false)
const more = ref(false)
const team = ref(0)
const begun = ref<{ name: string; buyer_name: string; project_name: string; person: string; held_on: string; stage: number; mine: boolean }[]>([])
const loading = ref(true)
const error = ref('')
let asked = 0
async function load() {
  const mine = ++asked
  loading.value = true
  error.value = ''
  try {
    const got = await call('primeos.sales_pipeline.follow_up.to_do', { company: activeCompany.value || undefined, everyone: everyone.value ? 1 : 0 })
    if (mine !== asked) return
    tasks.value = got.rows
    more.value = got.more
    team.value = got.team
    begun.value = got.unfinished
    manager.value = got.manager
  } catch (e) {
    if (mine === asked) error.value = errorMessage(e)
  }
  if (mine === asked) loading.value = false
}
watch([activeCompany, everyone], load, { immediate: true })
const groups = computed(() =>
  [
    { key: 'late', name: 'Late', rows: tasks.value.filter((t) => t.late > 0) },
    { key: 'today', name: 'Today', rows: tasks.value.filter((t) => t.late === 0) },
    { key: 'soon', name: 'Coming up', rows: tasks.value.filter((t) => t.late < 0) },
  ].filter((g) => g.rows.length),
)
const ICON: Record<Task['kind'], string> = { 'Thank-you': 'lucide-heart-handshake', 'Written answers': 'lucide-mail-question-mark', Call: 'lucide-phone', 'Next step': 'lucide-footprints', 'Weekly update': 'lucide-newspaper' }
const title = (t: Task) => ({ 'Thank-you': 'Thank them', 'Written answers': 'Send the answers you promised', Call: 'Call them', 'Next step': t.about, 'Weekly update': 'Send one useful update' })[t.kind]
const family = (t: Task) => /spouse|family/.test(t.deciders)
const hint = (t: Task) => ({
  'Thank-you': 'With the floor plan, the prices and the film of the home they liked.',
  'Written answers': t.about,
  Call: family(t) ? 'Ask: “What did your family think?”' : 'Ask: “What have you been thinking since we met?”',
  'Next step': '',
  'Weekly update': 'Building progress, homes sold or news of the area. One thing, and only what is true.',
})[t.kind]
const due = (t: Task) => (t.late > 0 ? `${t.late} day${t.late > 1 ? 's' : ''} late` : t.late === 0 ? 'Today' : t.late === -1 ? 'Tomorrow' : day(t.due_on))
const day = (v: string) => new Date(`${v.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
/** a message to begin with; the salesperson reads it, changes it and sends it */
function draft(t: Task) {
  const hello = `Hello ${t.buyer_name},`
  const at = t.project_name ? ` about ${t.project_name}` : ''
  const body = {
    'Thank-you': `Thank you for meeting me${at}. It was good to talk with you. If a question comes up, write to me here.`,
    'Written answers': `Here are the answers I promised you${at}:\n\n${t.about.split('\n').filter((l) => l.trim()).map((l, i) => `${i + 1}. ${l.trim()}\n`).join('\n')}`,
    Call: '',
    'Next step': '',
    'Weekly update': `A short update${at}: `,
  }[t.kind]
  return [hello, body, session.fullName || ''].filter(Boolean).join('\n\n')
}
const whatsapp = (t: Task) => `https://wa.me/${t.mobile}?text=${encodeURIComponent(draft(t))}`
const mail = (t: Task) => `mailto:${encodeURIComponent(t.email)}?subject=${encodeURIComponent(t.project_name || 'Our meeting')}&body=${encodeURIComponent(draft(t).replace(/\n/g, '\r\n'))}`

const HOWS = ['WhatsApp', 'Email', 'Call', 'Video call', 'Met in person']
const NEXT = ['Second visit', 'Call with the family', 'Video call', 'Send written answers', 'Reserve the home', 'Call back']
const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const doing = reactive({ name: '', what: '' as '' | 'done' | 'move', how: '', note: '', next: '', on: '', busy: false })
function open(t: Task, what: 'done' | 'move', how = '') {
  Object.assign(doing, { name: t.name, what: doing.name === t.name && doing.what === what && !how ? '' : what, how, note: '', next: '', on: '', busy: false })
}
async function run(label: string, method: string, args: Record<string, any>) {
  if (doing.busy) return
  doing.busy = true
  if (await act(label, () => call(`primeos.sales_pipeline.follow_up.${method}`, args))) {
    doing.what = ''
    await load()
  }
  doing.busy = false
}
const putAway = (name: string) =>
  confirmAct({
    title: 'Put this meeting away?',
    message: 'Nobody is reminded of it any more, and no follow-ups are made. The answers written down stay with the buyer.',
    confirmLabel: 'Put it away',
    done: 'Put away',
    action: () => call('primeos.sales_pipeline.meeting.leave_off', { meeting: name }),
    then: load,
  })
const saveDone = (t: Task) => run('Written down', 'done', { name: t.name, how: doing.how, note: doing.note, next_step: doing.on ? doing.next : undefined, next_on: doing.on || undefined })

// ---- answers -----------------------------------------------------------------------------------------
const projects = ref<{ name: string; project_name: string }[]>([])
const project = ref('')
const projectsError = ref('')
const editing = ref<{ answer: Answer | null } | null>(null)
const help = ref<InstanceType<typeof AnswerHelp> | null>(null)
async function loadProjects() {
  projectsError.value = ''
  try {
    projects.value = await call('primeos.sales_pipeline.answers.projects', { company: activeCompany.value || undefined })
    if (!projects.value.some((p) => p.name === project.value)) {
      const wanted = String(route.query.project || '')
      project.value = projects.value.find((p) => p.name === wanted)?.name || projects.value[0]?.name || ''
    }
  } catch (e) {
    projectsError.value = errorMessage(e)
  }
}
watch(activeCompany, loadProjects, { immediate: true })
const projectName = computed(() => projects.value.find((p) => p.name === project.value)?.project_name || '')
async function answerSaved(topic: string) {
  await help.value?.load()
  if (topic) help.value?.show(topic)
}
function write(topic: string, at: string) {
  project.value = at
  wanted.value = topic
  tab.value = 'answers'
}
const wanted = ref('')
watch(help, (h) => {
  if (h && wanted.value) h.show(wanted.value)
  wanted.value = ''
})

// ---- what the meetings show --------------------------------------------------------------------------
const PERIODS = [{ days: 7, name: '7 days' }, { days: 30, name: '30 days' }, { days: 90, name: '90 days' }, { days: 365, name: 'A year' }]
const days = ref(30)
const seen = ref<Overview | null>(null)
const seeing = ref(false)
const seenError = ref('')
let looked = 0
async function look() {
  if (tab.value !== 'overview') return
  const mine = ++looked
  seeing.value = true
  seenError.value = ''
  try {
    const got = await call('primeos.sales_pipeline.meeting_report.overview', { company: activeCompany.value || undefined, days: days.value })
    if (mine === looked) seen.value = got
  } catch (e) {
    if (mine === looked) seenError.value = errorMessage(e)
  }
  if (mine === looked) seeing.value = false
}
watch([tab, days, activeCompany], look, { immediate: true })
const share = (c: Count, all: Count[]) => `${Math.max(4, (c.n / Math.max(...all.map((x) => x.n))) * 100)}%`
const lists = computed(() => {
  const o = seen.value
  if (!o) return []
  return [
    { title: 'Where unfinished meetings stopped', none: 'Every meeting was finished.', rows: o.stages.map((s) => ({ ...s, label: `${s.what}. ${STAGE_NAMES[s.what - 1] || ''}` })) },
    { title: 'What the home is for', none: 'No buyer has said yet.', rows: o.purposes.map((s) => ({ ...s, label: s.what })) },
    { title: 'Bedrooms they want', none: 'No buyer has said yet.', rows: o.bedrooms.map((s) => ({ ...s, label: `${s.what} bedroom${s.what > 1 ? 's' : ''}` })) },
  ]
})
const TEMPERATURES = [{ key: 'Hot', tone: 'bg-red-100 text-red-700' }, { key: 'Warm', tone: 'bg-amber-100 text-amber-800' }, { key: 'Cold', tone: 'bg-sky-100 text-sky-800' }]
const toneOf = (t: string) => TEMPERATURES.find((x) => x.key === t)?.tone || ''
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Meetings</h2>
        <p class="po-page-sub">What to do for each buyer after a meeting, and what to say when they hesitate.</p>
      </div>
      <div class="po-page-actions"><router-link to="/prime-os/studio" class="po-btn min-h-11"><span class="lucide-sparkles size-4" aria-hidden="true" /> Start a meeting in the Studio</router-link></div>
    </div>

    <div class="mb-5"><div class="po-seg" role="group" aria-label="What to see">
      <button type="button" class="!min-h-11" :aria-pressed="tab === 'todo'" @click="tab = 'todo'">Follow-ups</button>
      <button type="button" class="!min-h-11" :aria-pressed="tab === 'answers'" @click="tab = 'answers'">Answers</button>
      <button v-if="manager || tab === 'overview'" type="button" class="!min-h-11" :aria-pressed="tab === 'overview'" @click="tab = 'overview'">Overview</button>
    </div></div>

    <!-- follow-ups -->
    <template v-if="tab === 'todo'">
      <div v-if="manager" class="mb-4 flex min-h-11 items-center">
        <label class="flex min-h-11 items-center gap-2 text-sm font-semibold text-gray-800"><input v-model="everyone" type="checkbox" class="size-5" /> Show everyone’s<span v-if="team" class="font-normal text-gray-600">({{ team }} more for your team)</span></label>
      </div>
      <div v-if="error" class="po-alert" role="alert">{{ error }} <button type="button" class="po-link min-h-11" @click="load">Try again</button></div>
      <p v-else-if="loading && !tasks.length" class="text-sm text-gray-500">Loading…</p>
      <div v-else-if="!tasks.length" class="po-empty">{{ everyone ? 'Nobody has anything' : 'You have nothing' }} to follow up. When you finish a meeting in the guide, what to do next appears here.</div>
      <section v-for="g in groups" :key="g.key" class="mb-6">
        <h2 class="po-section-title">{{ g.name }} <span class="text-gray-500">{{ g.rows.length }}</span></h2>
        <ul class="po-card divide-y divide-gray-100">
          <li v-for="t in g.rows" :key="t.name" class="p-4">
            <div class="flex items-start gap-3">
              <span class="po-todo-icon" :data-late="t.late > 0 || undefined"><span :class="ICON[t.kind]" class="size-5" aria-hidden="true" /></span>
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-baseline justify-between gap-x-3">
                  <h3 class="font-bold text-gray-900">{{ title(t) }}</h3>
                  <span class="text-sm font-semibold" :class="t.late > 0 ? 'text-red-700' : 'text-gray-600'">{{ due(t) }}</span>
                </div>
                <p class="text-sm text-gray-700"><strong>{{ t.buyer_name }}</strong><template v-if="t.project_name"> · {{ t.project_name }}</template><template v-if="!t.mine"> · {{ t.person }}</template>
                  <span v-if="t.temperature" class="po-pill ml-1" :class="toneOf(t.temperature)">{{ t.temperature }}</span></p>
                <p v-if="hint(t)" class="mt-1 whitespace-pre-line text-sm text-gray-600">{{ hint(t) }}</p>
                <div class="mt-3 flex flex-wrap gap-2">
                  <a v-if="t.mobile && (t.kind === 'Call' || t.kind === 'Next step')" :href="`tel:+${t.mobile}`" class="po-btn min-h-11" @click="open(t, 'done', 'Call')"><span class="lucide-phone size-4" aria-hidden="true" /> Call</a>
                  <a v-if="t.mobile" :href="whatsapp(t)" target="_blank" rel="noopener" class="po-btn min-h-11" @click="open(t, 'done', 'WhatsApp')"><span class="lucide-message-circle size-4" aria-hidden="true" /> WhatsApp</a>
                  <a v-if="t.email" :href="mail(t)" class="po-btn min-h-11" @click="open(t, 'done', 'Email')"><span class="lucide-mail size-4" aria-hidden="true" /> Email</a>
                  <button type="button" class="po-btn-primary min-h-11" :aria-expanded="doing.name === t.name && doing.what === 'done'" @click="open(t, 'done')"><span class="lucide-check size-4" aria-hidden="true" /> Done</button>
                  <button type="button" class="po-btn min-h-11" :aria-expanded="doing.name === t.name && doing.what === 'move'" @click="open(t, 'move')">Another day</button>
                </div>
                <p v-if="!t.mobile && !t.email" class="mt-2 text-xs text-gray-500">No number or email is on their lead. Add it in the CRM to write from here.</p>

                <form v-if="doing.name === t.name && doing.what === 'done'" class="po-todo-form" @submit.prevent="saveDone(t)">
                  <fieldset><legend class="po-label">How did you do it?</legend>
                    <div class="po-meet-chips"><button v-for="h in HOWS" :key="h" type="button" class="po-chip" :aria-pressed="doing.how === h" @click="doing.how = h">{{ h }}</button></div></fieldset>
                  <div><label class="po-label" :for="`note-${t.name}`">What they said (optional)</label><textarea :id="`note-${t.name}`" v-model="doing.note" class="po-input" rows="2" maxlength="1000" /></div>
                  <fieldset><legend class="po-label">Next step, if you agreed one</legend>
                    <div class="po-meet-chips"><button v-for="n in NEXT" :key="n" type="button" class="po-chip" :aria-pressed="doing.next === n" @click="doing.next = doing.next === n ? '' : n">{{ n }}</button></div>
                    <label class="po-label mt-3" :for="`on-${t.name}`">On</label><input :id="`on-${t.name}`" v-model="doing.on" class="po-input max-w-60" type="date" :min="today" :required="!!doing.next" /></fieldset>
                  <div class="flex flex-wrap gap-2">
                    <button type="submit" class="po-btn-primary min-h-11" :disabled="!doing.how || doing.busy">{{ doing.busy ? 'Saving…' : 'Save' }}</button>
                    <button type="button" class="po-btn min-h-11" @click="doing.what = ''">Cancel</button>
                  </div>
                </form>
                <form v-else-if="doing.name === t.name && doing.what === 'move'" class="po-todo-form" @submit.prevent="run('Moved', 'move', { name: t.name, due_on: doing.on })">
                  <div><label class="po-label" :for="`to-${t.name}`">Do it on</label><input :id="`to-${t.name}`" v-model="doing.on" class="po-input max-w-60" type="date" :min="today" required /></div>
                  <div class="flex flex-wrap gap-2">
                    <button type="submit" class="po-btn-primary min-h-11" :disabled="!doing.on || doing.busy">Move it</button>
                    <button type="button" class="po-btn min-h-11" :disabled="doing.busy" @click="run('Left out', 'not_needed', { name: t.name })">{{ t.kind === 'Weekly update' ? 'Stop the weekly updates' : 'Not needed' }}</button>
                    <button type="button" class="po-btn min-h-11" @click="doing.what = ''">Cancel</button>
                  </div>
                </form>
              </div>
            </div>
          </li>
        </ul>
      </section>
      <section v-if="begun.length" class="mb-6">
        <h2 class="po-section-title">Meetings not finished <span class="text-gray-500">{{ begun.length }}</span></h2>
        <p class="mb-2 text-sm text-gray-600">Finish one in the Studio, from Meeting guide, to get its follow-ups. Put it away if nothing will come of it.</p>
        <ul class="po-card divide-y divide-gray-100">
          <li v-for="m in begun" :key="m.name" class="flex flex-wrap items-center justify-between gap-3 p-4">
            <p class="min-w-0 text-sm text-gray-700"><strong>{{ m.buyer_name }}</strong><template v-if="m.project_name"> · {{ m.project_name }}</template><template v-if="!m.mine"> · {{ m.person }}</template><span class="block text-gray-600">{{ day(m.held_on) }}, stopped at {{ STAGE_NAMES[m.stage - 1] || 'the start' }}</span></p>
            <button type="button" class="po-btn min-h-11" @click="putAway(m.name)">Put away</button>
          </li>
        </ul>
      </section>
      <p v-if="more" class="text-sm text-gray-600">The first {{ tasks.length }} are shown.</p>
    </template>

    <!-- answers -->
    <template v-else-if="tab === 'answers'">
      <div v-if="projectsError" class="po-alert" role="alert">{{ projectsError }}</div>
      <div v-else-if="!projects.length" class="po-empty">No project has homes to sell yet.</div>
      <div v-else class="mx-auto max-w-2xl">
        <div v-if="projects.length > 1" class="mb-4"><label class="po-label" for="po-ans-project">Project</label>
          <select id="po-ans-project" v-model="project" class="po-input"><option v-for="p in projects" :key="p.name" :value="p.name">{{ p.project_name }}</option></select></div>
        <AnswerHelp v-if="project" ref="help" :project="project" shown editable @edit="(a) => (editing = { answer: a })" />
      </div>
    </template>

    <!-- for the manager -->
    <template v-else>
      <div class="mb-5"><div class="po-seg" role="group" aria-label="Period"><button v-for="p in PERIODS" :key="p.days" type="button" class="!min-h-11" :aria-pressed="days === p.days" @click="days = p.days">{{ p.name }}</button></div></div>
      <div v-if="seenError" class="po-alert" role="alert">{{ seenError }}</div>
      <p v-else-if="!seen" class="text-sm text-gray-500">Loading…</p>
      <div v-else-if="!seen.meetings" class="po-empty">No meetings in this time. They are counted here once the team uses the meeting guide in the Studio.</div>
      <div v-else :class="{ 'opacity-60': seeing }">
        <div class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
          <div class="po-kpi po-tone-violet"><span class="po-kpi-icon"><span class="lucide-messages-square" aria-hidden="true" /></span><div class="po-kpi-label">Meetings</div><div class="po-kpi-value">{{ seen.meetings }}</div><div class="po-kpi-hint">With {{ seen.buyers }} buyer{{ seen.buyers === 1 ? '' : 's' }}</div></div>
          <div class="po-kpi po-tone-emerald"><span class="po-kpi-icon"><span class="lucide-check" aria-hidden="true" /></span><div class="po-kpi-label">Finished</div><div class="po-kpi-value">{{ seen.finished }}</div><div class="po-kpi-hint">With a client sheet</div></div>
          <div class="po-kpi po-tone-indigo"><span class="po-kpi-icon"><span class="lucide-thermometer" aria-hidden="true" /></span><div class="po-kpi-label">Hot buyers</div><div class="po-kpi-value">{{ seen.temperature.Hot || 0 }}</div><div class="po-kpi-hint">{{ seen.temperature.Warm || 0 }} warm, {{ seen.temperature.Cold || 0 }} cold</div></div>
          <div class="po-kpi po-tone-amber"><span class="po-kpi-icon"><span class="lucide-circle-alert" aria-hidden="true" /></span><div class="po-kpi-label">Hot, no next step</div><div class="po-kpi-value">{{ seen.hot.total }}</div><div class="po-kpi-hint">Agree one with them today</div></div>
        </div>
        <div class="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <section v-if="seen.hot.rows.length" class="po-card p-4 lg:col-span-2">
            <h2 class="po-section-title">Hot buyers with no next step</h2>
            <ul class="divide-y divide-gray-100"><li v-for="h in seen.hot.rows" :key="h.lead" class="flex flex-wrap justify-between gap-x-4 py-2 text-sm"><strong class="text-gray-900">{{ h.buyer_name }}</strong><span class="text-gray-600">Met {{ day(h.held_on) }} by {{ h.person }}</span></li></ul>
          </section>
          <section class="po-card p-4 lg:col-span-2">
            <h2 class="po-section-title">What buyers are unsure about</h2>
            <p v-if="!seen.concerns.length" class="text-sm text-gray-600">No concern was written down.</p>
            <ul v-else class="space-y-3"><li v-for="c in seen.concerns" :key="c.what">
              <div class="po-bar-row"><span class="po-bar-name">{{ c.what }}</span><span class="po-bar"><i :style="{ width: share(c, seen.concerns) }" /></span><strong>{{ c.n }}</strong></div>
              <p v-for="u in c.unanswered" :key="u.project" class="mt-1 text-sm text-amber-900">No confirmed answer for {{ u.name }}. <button type="button" class="po-link min-h-11" @click="write(c.what, u.project)">Write it</button></p>
            </li></ul>
          </section>
          <section v-for="l in lists" :key="l.title" class="po-card p-4">
            <h2 class="po-section-title">{{ l.title }}</h2>
            <p v-if="!l.rows.length" class="text-sm text-gray-600">{{ l.none }}</p>
            <ul v-else class="space-y-3"><li v-for="r in l.rows" :key="r.label" class="po-bar-row"><span class="po-bar-name">{{ r.label }}</span><span class="po-bar"><i :style="{ width: share(r, l.rows) }" /></span><strong>{{ r.n }}</strong></li></ul>
          </section>
        </div>
        <h2 class="po-section-title mt-6">The team</h2>
        <div class="po-card overflow-x-auto">
          <table class="min-w-full text-sm">
            <thead><tr><th class="px-4 py-3 text-left">Salesperson</th><th class="px-4 py-3 text-right">Meetings</th><th class="px-4 py-3 text-right">Finished</th><th class="px-4 py-3 text-right">Follow-ups done</th><th class="px-4 py-3 text-right">Late now</th></tr></thead>
            <tbody><tr v-for="p in seen.people" :key="p.person"><td class="px-4 py-3 font-semibold">{{ p.person }}</td><td class="px-4 py-3 text-right tabular-nums">{{ p.meetings }}</td><td class="px-4 py-3 text-right tabular-nums">{{ p.finished }}</td><td class="px-4 py-3 text-right tabular-nums">{{ p.done }}</td><td class="px-4 py-3 text-right tabular-nums" :class="p.late ? 'font-bold text-red-700' : ''">{{ p.late }}</td></tr></tbody>
          </table>
        </div>
      </div>
    </template>

    <AnswerForm v-if="editing" :project="project" :project-name="projectName" :answer="editing.answer" @close="editing = null" @saved="answerSaved" />
  </AppShell>
</template>
