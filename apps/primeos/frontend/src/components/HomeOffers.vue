<script setup lang="ts">
// The offers sent to buyers (DECISIONS D67): who opened theirs, who asks something, who said yes.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { call, Dialog, toast } from 'frappe-ui'
import DialogActions from './DialogActions.vue'
import { activeCompany } from '../companyStore'
import { act, errorMessage } from '../docActions'
import { draft, mailTo, whatsappTo } from '../salesMessages'
import { session } from '../session'
import { day, number } from './studio/buyerPage'
import { lastDay, type OfferState, type Said } from './studio/offer'

interface Row {
  name: string
  buyer: string
  property_unit: string
  code: string
  project: string
  project_name: string
  price: number
  currency: string
  plan: string
  offered_on: string
  valid_until: string
  days_left: number
  list_price_now: number | null
  state: OfferState
  until: string | null
  reply: string
  waiting: boolean
  talk: Said[]
  opens: number
  last_opened: string | null
  mobile: string
  email: string
  person: string
  contact: string
  path: string | null
}
const props = defineProps<{ shown: boolean }>()
const emit = defineEmits<{ waiting: [n: number] }>()
const data = ref<{ rows: Row[]; waiting: number } | null>(null)
const error = ref('')
let asked = 0
async function load() {
  const mine = ++asked
  error.value = ''
  try {
    const got: any = await call('primeos.property.offer.board', { company: activeCompany.value || undefined })
    if (mine !== asked) return
    data.value = got
    emit('waiting', got.waiting)
  } catch (e) {
    if (mine === asked) error.value = errorMessage(e)
  }
}
watch(activeCompany, () => {
  data.value = null
  load()
}, { immediate: true })
const again = () => document.visibilityState === 'visible' && !answer.open && !ending.open && load()
let clock = 0
onMounted(() => {
  document.addEventListener('visibilitychange', again)
  clock = window.setInterval(again, 60_000)
})
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', again)
  window.clearInterval(clock)
})
watch(() => props.shown, (now) => now && again())

const OVER: OfferState[] = ['Taken', 'Ended', 'Withdrawn', 'Signed']
const running = computed(() => data.value?.rows.filter((r) => r.waiting || !OVER.includes(r.state)) || [])
const over = computed(() => data.value?.rows.filter((r) => !r.waiting && OVER.includes(r.state)) || [])
const LOOK: Record<OfferState, string> = {
  Open: 'bg-sky-100 text-sky-800', Accepted: 'bg-emerald-100 text-emerald-800', Declined: 'bg-gray-100 text-gray-700', Held: 'bg-emerald-100 text-emerald-800',
  Signed: 'bg-emerald-100 text-emerald-800', Taken: 'bg-gray-100 text-gray-700', Ended: 'bg-gray-100 text-gray-700', Withdrawn: 'bg-gray-100 text-gray-700',
}
const said = (r: Row) =>
  ({ Open: lastDay(r.days_left), Accepted: 'Said yes', Declined: 'You said not possible', Held: r.until ? `Held until ${day(r.until)}` : 'Held for them', Signed: 'Agreement signed', Taken: 'Home no longer free', Ended: `Ended ${day(r.valid_until)}`, Withdrawn: 'Withdrawn' })[r.state]
const when = (v: string) => new Date(v.replace(' ', 'T').slice(0, 19)).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const opened = (r: Row) => (r.opens ? `Opened ${r.opens === 1 ? 'once' : r.opens === 2 ? 'twice' : `${r.opens} times`}, last ${when(r.last_opened!)}` : 'Not opened yet')
const address = (r: Row) => window.location.origin + r.path
const KIND: Partial<Record<OfferState, string>> = { Accepted: 'offer_yes', Signed: 'offer_signed', Declined: 'hold_no' }
const kind = (r: Row) => (r.waiting ? 'offer_asked' : r.path && r.state === 'Open' ? (r.opens ? 'offer_ending' : 'offer_sent') : r.state === 'Held' && r.until ? 'hold_yes' : KIND[r.state] || 'quiet')
const message = (r: Row) =>
  draft({ kind: kind(r), buyer: r.buyer, project: r.project_name, home: r.code, when: r.state === 'Held' ? r.until || undefined : r.valid_until, link: r.path ? address(r) : '' }, r.contact || session.fullName || '')
async function copy(r: Row) {
  try {
    await navigator.clipboard.writeText(address(r))
    toast.success('Copied')
  } catch {
    toast.error('Copying is blocked here.')
  }
}

const answer = reactive({ open: false, row: null as Row | null, words: '', busy: false })
function reply(row: Row) {
  Object.assign(answer, { open: true, row, words: '', busy: false })
}
async function send(words: string) {
  if (!answer.row || answer.busy) return
  answer.busy = true
  const ok = await act(words ? `${answer.row.buyer} sees your answer on their page` : 'Noted as answered', () => call('primeos.property.offer.answer', { name: answer.row!.name, words }))
  answer.busy = false
  if (ok) answer.open = false
  load()
}
const ending = reactive({ open: false, row: null as Row | null, busy: false })
async function withdraw() {
  if (!ending.row || ending.busy) return
  ending.busy = true
  const ok = await act('The offer no longer stands', () => call('primeos.property.offer.withdraw', { name: ending.row!.name }))
  ending.busy = false
  if (ok) ending.open = false
  load()
}
</script>

<template>
  <div class="po-holds">
    <div v-if="error" class="po-alert" role="alert">{{ error }} <button type="button" class="po-link" @click="load">Try again</button></div>
    <p v-else-if="!data" class="po-card p-6 text-gray-600">Loading…</p>
    <div v-else-if="!data.rows.length" class="po-card po-empty">
      <p class="font-semibold text-gray-900">No offers yet</p>
      <p>Open a home in the Studio and choose “Offer this home”. The buyer gets a page of their own with the price, the payments by date and the day it ends.</p>
      <router-link to="/prime-os/studio" class="po-btn-primary mt-3">Open the Studio</router-link>
    </div>
    <template v-else>
      <ul v-if="running.length" class="po-hold-list">
        <li v-for="r in running" :key="r.name" class="po-card">
          <div class="flex flex-wrap items-start justify-between gap-2">
            <div class="min-w-0"><h3 class="break-words text-lg font-bold text-gray-900">{{ r.buyer }}</h3><p class="text-gray-700"><router-link :to="{ path: '/prime-os/studio', query: { project: r.project, home: r.property_unit } }" class="po-link font-semibold">{{ r.code }}</router-link>, {{ r.project_name }}</p></div>
            <span class="po-pill" :class="r.state === 'Open' && r.days_left <= 2 ? 'bg-amber-100 text-amber-800' : LOOK[r.state]">{{ said(r) }}</span>
          </div>
          <p class="mt-2 text-xl font-extrabold tabular-nums text-gray-900">{{ r.currency }} {{ number(r.price) }}</p>
          <p class="text-sm text-gray-600">{{ [r.plan, `valid until ${day(r.valid_until)}`].filter(Boolean).join(' · ') }}</p>
          <p v-if="r.list_price_now && r.state === 'Open'" class="mt-2 text-sm font-semibold text-amber-800">The list price is now {{ r.currency }} {{ number(r.list_price_now) }}. This offer keeps its own price.</p>
          <p class="mt-2 text-sm text-gray-700">{{ opened(r) }}<template v-if="r.person"> · sent by {{ r.person }}</template></p>
          <p v-if="r.state === 'Accepted'" class="mt-2"><router-link to="/prime-os/sales-pipeline?tab=holds" class="po-link inline-flex min-h-11 items-center font-semibold">Answer under Hold requests</router-link></p>
          <ol v-if="r.talk.length" class="po-offer-talk mt-3">
            <li v-for="(t, i) in r.talk.slice(-3)" :key="i" :data-us="t.us || null"><p class="whitespace-pre-line break-words">{{ t.words }}</p><small>{{ t.name }}, {{ when(t.on) }}</small></li>
          </ol>
          <div class="mt-3 flex flex-wrap gap-2">
            <button v-if="r.waiting || r.talk.length" type="button" class="min-h-11" :class="r.waiting ? 'po-btn-primary' : 'po-btn'" @click="reply(r)">{{ r.waiting ? 'Answer' : 'Write again' }}</button>
            <a v-if="r.mobile" :href="whatsappTo(r.mobile, message(r))" target="_blank" rel="noopener" class="po-btn-whatsapp min-h-11">WhatsApp</a>
            <a v-if="r.mobile" :href="`tel:+${r.mobile}`" class="po-btn min-h-11">Call</a>
            <a v-if="r.email" :href="mailTo(r.email, `Home ${r.code}`, message(r))" class="po-btn min-h-11">Email</a>
            <template v-if="r.path">
              <button type="button" class="po-btn min-h-11" @click="copy(r)">Copy link</button>
              <a :href="address(r)" target="_blank" rel="noopener" class="po-btn min-h-11">See page</a>
            </template>
            <button v-if="r.state === 'Open' || r.state === 'Declined'" type="button" class="po-btn min-h-11 !text-red-700" @click="Object.assign(ending, { open: true, row: r, busy: false })">Withdraw</button>
          </div>
        </li>
      </ul>
      <p v-else class="po-card p-5 text-gray-700">No offer is open at the moment.</p>
      <template v-if="over.length">
        <h2 class="po-section-title mt-6">Closed</h2>
        <ul class="po-hold-list">
          <li v-for="r in over" :key="r.name" class="po-card">
            <div class="flex flex-wrap items-start justify-between gap-2">
              <p class="min-w-0 break-words text-gray-800"><strong class="text-gray-900">{{ r.buyer }}</strong>, {{ r.code }}</p>
              <span class="po-pill" :class="LOOK[r.state]">{{ said(r) }}</span>
            </div>
            <p class="mt-1 tabular-nums text-gray-700">{{ r.currency }} {{ number(r.price) }}</p>
            <p class="mt-1 text-sm text-gray-600">{{ opened(r) }}</p>
          </li>
        </ul>
      </template>
    </template>

    <Dialog v-model="answer.open" :title="`Answer ${answer.row?.buyer || ''}`">
      <template #default>
        <div class="grid gap-3">
          <blockquote v-if="answer.row?.talk.length" class="whitespace-pre-line break-words rounded-xl bg-gray-100 p-3 text-gray-800">{{ answer.row.talk[answer.row.talk.length - 1].words }}</blockquote>
          <div><label class="po-label" for="offer-answer">Your answer, on their page</label><textarea id="offer-answer" v-model="answer.words" class="po-input" rows="4" maxlength="1000" /></div>
          <p class="text-sm text-gray-600">They see it when they open the page. Nothing is sent: let them know on WhatsApp.</p>
          <button v-if="answer.row?.waiting" type="button" class="po-link min-h-11 justify-self-start" :disabled="answer.busy" @click="send('')">I answered them by phone or message</button>
        </div>
      </template>
      <template #actions><DialogActions confirm-label="Put it on their page" :busy="answer.busy" :disabled="!answer.words.trim()" @cancel="answer.open = false" @confirm="send(answer.words.trim())" /></template>
    </Dialog>
    <Dialog v-model="ending.open" :title="`Withdraw the offer of ${ending.row?.code || ''}?`">
      <template #default><p class="text-gray-700">{{ ending.row?.buyer }}’s page will say that the offer no longer stands, without the price. This cannot be undone; you can make a new offer.</p></template>
      <template #actions><DialogActions confirm-label="Withdraw it" :busy="ending.busy" @cancel="ending.open = false" @confirm="withdraw" /></template>
    </Dialog>
  </div>
</template>
