<script setup lang="ts">
// The Management Panel: every department's dated work on one screen. What is coming up, what waits
// for somebody now, and what was missed. The rules behind it are in prime_os/watch.py; they also tell
// the person responsible, once, when work is missed. Nothing here is an AI's opinion: each line is a
// record with a date that has come.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { activeCompany } from '../companyStore'
import { act, errorMessage } from '../docActions'

type State = 'soon' | 'waiting' | 'missed'
interface Item {
  name: string
  title: string
  detail: string
  when: string
  late: number
  state: State
  kind: 'since' | 'due'
  mine: boolean
  sample: boolean
  route: string
  rule: string
  check: string
}
interface Rule {
  key: string
  title: string
  what: string
  route: string
  soon: number
  waiting: number
  missed: number
  items: Item[]
  more: boolean
  told: string
}
interface Department {
  key: string
  name: string
  icon: string
  soon: number
  waiting: number
  missed: number
  rules: Rule[]
}
interface Panel {
  departments: Department[]
  mine: Item[]
  mine_total: number
  totals: Record<State, number>
  checked: string
  last_run: string
  quiet: boolean
  escalate_after: number
  can_set: boolean
  off: { key: string; title: string }[]
  failed: string[]
}
interface Opened {
  key: string
  title: string
  what: string
  route: string
  days: number
  default_days: number
  off: boolean
  fixed: boolean
  kind: 'since' | 'due'
  told: string
  items: Item[]
  total: number
  more: boolean
}

const data = ref<Panel | null>(null)
const loading = ref(true)
const error = ref('')
let asking = 0
async function load() {
  const mine = ++asking
  loading.value = true
  error.value = ''
  try {
    const answer = await call('primeos.prime_os.watch.panel', { company: activeCompany.value || undefined })
    if (mine !== asking) return
    data.value = answer
  } catch (e) {
    if (mine !== asking) return
    error.value = errorMessage(e)
  }
  loading.value = false
}
onMounted(load)
watch(activeCompany, load)
// a panel left open on a wall keeps itself fresh
const timer = window.setInterval(() => document.visibilityState === 'visible' && !opened.value && load(), 300_000)
onBeforeUnmount(() => window.clearInterval(timer))

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`
function lateness(i: Item) {
  if (i.state === 'soon') return i.late === 0 ? 'Today' : i.late === -1 ? 'Tomorrow' : `In ${-i.late} days`
  if (i.kind === 'since') return i.late <= 0 ? 'Since today' : `Waiting ${plural(i.late, 'day')}`
  return `${plural(i.late, 'day')} late`
}
/** with the state said in words, for where colour alone would say it */
function standing(i: Item) {
  const how = lateness(i)
  if (i.state === 'soon') return `Coming up · ${how.toLowerCase()}`
  if (i.kind !== 'since') return `${STATE[i.state].label} · ${how}`
  return i.state === 'missed' ? `Missed · ${how.toLowerCase()}` : how
}
const STATE: Record<State, { label: string; icon: string }> = {
  missed: { label: 'Missed', icon: 'lucide-circle-alert' },
  waiting: { label: 'Waiting', icon: 'lucide-hourglass' },
  soon: { label: 'Coming up', icon: 'lucide-calendar-clock' },
}
const worst = (d: { missed: number; waiting: number; soon: number }) => (d.missed ? 'missed' : d.waiting ? 'waiting' : d.soon ? 'soon' : 'clear')
const clock = (v: string) => (v ? new Date(v.replace(' ', 'T').slice(0, 19)).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }) : '')
const dayTime = (v: string) => {
  if (!v) return ''
  const d = new Date(v.replace(' ', 'T').slice(0, 19))
  return `${d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })} at ${clock(v)}`
}
const SCREEN: Record<string, string> = {
  'sales-pipeline': 'Sales Pipeline', meetings: 'Meetings', studio: 'the Studio', crm: 'CRM', collections: 'Collections', construction: 'Construction', procurement: 'Procurement',
  accounts: 'Accounts', finance: 'Finance', legal: 'Legal', 'customer-service': 'Customer Service', handover: 'Property Handover', hr: 'HR',
}

// ---- the ring: each department around the number that matters most
const nodes = computed(() => {
  const all = data.value?.departments || []
  return all.map((d, i) => {
    const angle = (-90 + (360 / all.length) * i) * (Math.PI / 180)
    return { ...d, x: 50 + 39 * Math.cos(angle), y: 50 + 39 * Math.sin(angle), state: worst(d), count: d.missed || d.waiting || d.soon }
  })
})
const cards = ref<HTMLElement | null>(null)
function toDepartment(key: string) {
  const card = cards.value?.querySelector<HTMLElement>(`[data-dept="${key}"]`)
  card?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' })
  card?.focus({ preventScroll: true })
}

// ---- one check, opened
const opened = ref<Opened | null>(null)
const opening = ref('')
const panel = ref<HTMLElement | null>(null)
const form = ref({ days: 0, off: false })
let from: HTMLElement | null = null
async function open(rule: string) {
  from = document.activeElement as HTMLElement | null
  opening.value = rule
  try {
    const answer: Opened = await call('primeos.prime_os.watch.items', { rule, company: activeCompany.value || undefined })
    opened.value = answer
    form.value = { days: answer.days, off: answer.off }
    nextTick(() => panel.value?.focus())
  } catch (e) {
    error.value = errorMessage(e)
  }
  opening.value = ''
}
function close() {
  opened.value = null
  nextTick(() => from?.focus?.())
}
function keys(e: KeyboardEvent) {
  if (e.key === 'Escape') return close()
  if (e.key !== 'Tab' || !panel.value) return
  const all = [...panel.value.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], input')]
  const [a, z] = [all[0], all[all.length - 1]]
  if (e.shiftKey ? document.activeElement === a || document.activeElement === panel.value : document.activeElement === z) {
    e.preventDefault()
    ;(e.shiftKey ? z : a).focus()
  }
}
async function saveRule() {
  const rule = opened.value
  if (!rule) return
  const ok = await act('Check changed', () => call('primeos.prime_os.watch.set_rule', { rule: rule.key, days: form.value.days, off: form.value.off ? 1 : 0 }))
  if (!ok) return
  load()
  if (form.value.off) close()
  else open(rule.key)
}

// ---- telling people
const telling = ref({ quiet: false, escalate_after: 2 })
watch(data, (d) => d && (telling.value = { quiet: d.quiet, escalate_after: d.escalate_after }))
async function saveTelling() {
  if (await act('Saved', () => call('primeos.prime_os.watch.set_telling', { quiet: telling.value.quiet ? 1 : 0, escalate_after: telling.value.escalate_after }))) load()
}
</script>

<template>
  <AppShell>
    <div class="po-mp">
      <header class="po-mp-head">
        <div>
          <h1>Management Panel</h1>
          <p>Every department on one screen: what is coming up, what waits, and what was missed.</p>
        </div>
        <div class="po-mp-actions">
          <span v-if="data" class="text-sm opacity-80">Read at {{ clock(data.checked) }}</span>
          <button type="button" class="po-btn-glass" :disabled="loading" @click="load">
            <span class="lucide-refresh-cw size-4" :class="{ 'animate-spin': loading }" aria-hidden="true" /> Refresh
          </button>
        </div>
      </header>

      <p v-if="error" class="po-mp-error" role="alert">{{ error }}</p>
      <p v-if="!data && loading" class="po-mp-empty">Reading every department…</p>

      <template v-if="data">
        <p v-if="data.failed.length" class="po-mp-error" role="alert">This could not be read just now, and is not counted below: {{ data.failed.join(', ') }}.</p>
        <p v-if="!data.departments.length && !data.off.length" class="po-mp-empty">Nothing you may read is watched here. Ask an administrator for access to a department.</p>
        <template v-if="data.departments.length">
          <section class="po-mp-top">
            <div class="po-mp-hub" :data-state="worst(data.totals)">
              <svg viewBox="0 0 100 100" aria-hidden="true">
                <circle cx="50" cy="50" r="39" class="po-mp-orbit" />
                <line v-for="n in nodes" :key="n.key" x1="50" y1="50" :x2="n.x" :y2="n.y" :data-state="n.state" />
              </svg>
              <div class="po-mp-core">
                <template v-if="data.totals.missed">
                  <strong>{{ data.totals.missed }}</strong>
                  <span>missed</span>
                </template>
                <template v-else>
                  <span class="lucide-check size-9" aria-hidden="true" />
                  <span>Nothing missed</span>
                </template>
              </div>
              <button
                v-for="n in nodes"
                :key="n.key"
                type="button"
                class="po-mp-node"
                :data-state="n.state"
                :style="{ left: `${n.x}%`, top: `${n.y}%` }"
                :aria-label="`${n.name}: ${n.missed} missed, ${n.waiting} waiting, ${n.soon} coming up`"
                @click="toDepartment(n.key)"
              >
                <span :class="n.icon" aria-hidden="true" />
                <b v-if="n.count" aria-hidden="true">{{ n.count }}</b>
                <i aria-hidden="true">{{ n.name }}</i>
              </button>
            </div>

            <div class="po-mp-side">
              <dl class="po-mp-totals">
                <div v-for="s in (['missed', 'waiting', 'soon'] as State[])" :key="s" :data-state="data.totals[s] ? s : 'clear'">
                  <dt><span :class="STATE[s].icon" aria-hidden="true" /> {{ STATE[s].label }}</dt>
                  <dd>{{ data.totals[s] }}</dd>
                </div>
              </dl>
              <section class="po-mp-mine" aria-labelledby="po-mp-mine">
                <h2 id="po-mp-mine">Waits for you <span v-if="data.mine_total">{{ data.mine_total }}</span></h2>
                <ul v-if="data.mine.length">
                  <li v-for="i in data.mine" :key="i.rule + i.name">
                    <router-link :to="`/prime-os/${i.route}`" :data-state="i.state">
                      <span class="po-mp-dot" aria-hidden="true" />
                      <span class="min-w-0 flex-1">
                        <strong>{{ i.title }}</strong>
                        <small>{{ i.check }}<template v-if="i.detail"> · {{ i.detail }}</template></small>
                      </span>
                      <em>{{ standing(i) }}<template v-if="i.sample"> · Sample</template></em>
                    </router-link>
                  </li>
                </ul>
                <p v-else>Nothing waits for you. <span class="lucide-check inline-block size-4 align-[-2px]" aria-hidden="true" /></p>
                <p v-if="data.mine_total > data.mine.length" class="mt-2 text-sm opacity-80">And {{ data.mine_total - data.mine.length }} more, in the departments below.</p>
              </section>
            </div>
          </section>

          <section ref="cards" class="po-mp-grid" aria-label="Departments">
            <article v-for="d in data.departments" :key="d.key" class="po-mp-card" :data-dept="d.key" :data-state="worst(d)" tabindex="-1">
              <header>
                <span class="po-mp-icon"><span :class="d.icon" aria-hidden="true" /></span>
                <h2>{{ d.name }}</h2>
                <span class="po-mp-chip" :data-state="worst(d)">
                  {{ d.missed ? `${d.missed} missed` : d.waiting ? `${d.waiting} waiting` : d.soon ? `${d.soon} coming up` : 'All clear' }}
                </span>
              </header>
              <div v-for="r in d.rules" :key="r.key" class="po-mp-rule">
                <button type="button" :aria-label="`${r.title}: ${r.missed} missed, ${r.waiting} waiting, ${r.soon} coming up. Open the list.`" :disabled="opening === r.key" @click="open(r.key)">
                  <span class="min-w-0 flex-1 text-left">{{ r.title }}</span>
                  <span v-if="r.missed" class="po-mp-n" data-state="missed">{{ r.missed }} missed</span>
                  <span v-if="r.waiting" class="po-mp-n" data-state="waiting">{{ r.waiting }} waiting</span>
                  <span v-if="r.soon" class="po-mp-n" data-state="soon">{{ r.soon }} coming up</span>
                  <span v-if="!r.missed && !r.waiting && !r.soon" class="po-mp-n" data-state="clear"><span class="lucide-check size-3.5" aria-hidden="true" /> Clear</span>
                  <span class="lucide-chevron-right size-4 flex-none opacity-60" aria-hidden="true" />
                </button>
                <ul v-if="r.items.some((i) => i.state !== 'soon')">
                  <li v-for="i in r.items.filter((x) => x.state !== 'soon').slice(0, 3)" :key="i.name" :data-state="i.state">
                    <span class="po-mp-dot" aria-hidden="true" />
                    <span class="min-w-0 flex-1 truncate">{{ i.title }}<template v-if="i.detail"> · {{ i.detail }}</template></span>
                    <em>{{ lateness(i) }}<template v-if="i.sample"> · Sample</template></em>
                  </li>
                </ul>
              </div>
            </article>
          </section>
        </template>

        <template v-if="data.departments.length || data.off.length">
          <section class="po-mp-how">
            <h2>How the panel works</h2>
            <p>
              Each line is a record with a date that has come, read from the screens you already use. The check for missed work runs every hour<template v-if="data.last_run">; the last was on {{ dayTime(data.last_run) }}</template>.
              {{ data.quiet ? 'Telling is switched off here. Only overdue instalments and construction stages are still told, by their own daily check.' : 'When work is missed, the person responsible is told once in the bell at the top of the screen. If it is still missed later, their manager is told too.' }}
              Nobody is told about sample records. Open a check to see when it counts work as missed.
            </p>
            <div v-if="data.off.length" class="mt-4">
              <h3 class="font-bold">Switched off</h3>
              <div class="mt-2 flex flex-wrap gap-2">
                <button v-for="r in data.off" :key="r.key" type="button" class="po-btn-glass" :disabled="opening === r.key" @click="open(r.key)">{{ r.title }} · Set</button>
              </div>
            </div>
            <form v-if="data.can_set" class="po-mp-set" @submit.prevent="saveTelling">
              <label class="flex min-h-11 items-center gap-2"><input v-model="telling.quiet" type="checkbox" class="size-5" /> Tell nobody from this panel (it still shows everything)</label>
              <label class="flex min-h-11 items-center gap-2">Days before a manager is told <input v-model.number="telling.escalate_after" type="number" min="0" max="365" inputmode="numeric" /></label>
              <button type="submit" class="po-btn-glass">Save</button>
            </form>
          </section>
        </template>
      </template>
    </div>

    <div v-if="opened" class="po-sell" @click.self="close">
      <div ref="panel" class="po-sell-panel" role="dialog" aria-modal="true" :aria-label="opened.title" tabindex="-1" @keydown="keys">
        <header class="po-sell-head">
          <div class="min-w-0">
            <div class="text-xl font-extrabold tracking-tight">{{ opened.title }}</div>
            <div class="text-sm opacity-85">{{ opened.what }}</div>
          </div>
          <button type="button" class="po-btn-glass !px-3" aria-label="Close" @click="close"><span class="lucide-x size-5" aria-hidden="true" /></button>
        </header>
        <div class="po-sell-body">
          <section>
            <p class="text-sm text-gray-600">{{ opened.told }}</p>
            <router-link :to="`/prime-os/${opened.items[0]?.route || opened.route}`" class="po-btn mt-3 min-h-11 justify-center">Open {{ SCREEN[opened.route.split(/[/?]/)[0]] || 'the screen' }} to deal with them</router-link>
          </section>
          <section>
            <h3 class="po-label">{{ opened.off ? 'Switched off' : opened.total ? `${plural(opened.total, 'record')}${opened.more ? ' or more' : ''}` : 'Nothing here' }}</h3>
            <p v-if="!opened.total" class="text-sm text-gray-600">{{ opened.off ? 'This check is not read while it is off.' : 'Nothing is coming up, waiting or missed.' }}</p>
            <ul class="po-mp-list">
              <li v-for="i in opened.items" :key="i.name">
                <span class="po-pill" :class="i.state === 'missed' ? 'bg-red-100 text-red-800' : i.state === 'waiting' ? 'bg-amber-100 text-amber-900' : 'bg-sky-100 text-sky-900'">{{ STATE[i.state].label }}</span>
                <div class="min-w-0 flex-1">
                  <router-link :to="`/prime-os/${i.route}`" class="font-semibold text-gray-900 underline-offset-2 hover:underline">{{ i.title }}</router-link>
                  <div class="text-sm text-gray-600">{{ i.detail }}</div>
                  <div class="text-xs text-gray-600">{{ lateness(i) }}<template v-if="i.mine"> · Yours</template><template v-if="i.sample"> · Sample data</template></div>
                </div>
              </li>
            </ul>
            <p v-if="opened.total > opened.items.length" class="mt-2 text-sm text-gray-600">The first {{ opened.items.length }} are shown.</p>
          </section>
          <section v-if="data?.can_set">
            <h3 class="po-label">How this check is set</h3>
            <form class="grid gap-3" @submit.prevent="saveRule">
              <label v-if="!opened.fixed" class="grid gap-1 text-sm">
                {{ opened.kind === 'since' ? 'Days it may wait before it counts as missed' : 'Days after its date before it counts as missed' }}
                <input v-model.number="form.days" class="po-input" type="number" min="0" max="365" inputmode="numeric" required />
                <span class="text-xs text-gray-600">To start with: {{ opened.default_days }}. Set it to how your team works.</span>
              </label>
              <p v-else class="text-sm text-gray-600">Counted the same way as on its own screen, so its days are not changed here.</p>
              <label class="flex min-h-11 items-center gap-2 text-sm"><input v-model="form.off" type="checkbox" class="size-5" /> Switch this check off</label>
              <button type="submit" class="po-btn-primary min-h-11 justify-center">Save</button>
            </form>
          </section>
        </div>
      </div>
    </div>
  </AppShell>
</template>
