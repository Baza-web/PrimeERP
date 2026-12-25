<script setup lang="ts">
// Homes that buyers asked us to hold on their own page (DECISIONS D60). Whoever may reserve a home
// answers here; agreeing makes an ordinary reservation.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { call, Dialog, toast } from 'frappe-ui'
import DialogActions from './DialogActions.vue'
import LinkField from './LinkField.vue'
import { activeCompany } from '../companyStore'
import { act, errorMessage } from '../docActions'
import { session } from '../session'
import { draft, mailTo, whatsappTo } from '../salesMessages'

interface Row {
  name: string
  code: string
  project: string
  project_name: string
  property_unit: string
  buyer_name: string
  status: 'Waiting' | 'Held' | 'Declined'
  asked_on: string
  note: string
  is_sample_data: 0 | 1
  decided_on: string | null
  decided_by_name: string
  reply: string
  home_status: string
  mobile: string
  email: string
  person: string
  until: string | null
  held_status: string | null
  others: number
  needs_group: boolean
  /** whose number it is, where that is not the name on the page */
  on_record: string | null
  is_company: boolean
}
const props = defineProps<{ shown: boolean }>()
const emit = defineEmits<{ waiting: [n: number]; reserved: [] }>()
const data = ref<{ rows: Row[]; waiting: number; may_decide: boolean; first: string; last: string; usual: string } | null>(null)
const error = ref('')
let asked = 0
async function load() {
  const mine = ++asked
  error.value = ''
  try {
    const got: any = await call('primeos.sales_pipeline.hold.requests', { company: activeCompany.value || undefined })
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
// a request may come in while the page is open
const again = () => document.visibilityState === 'visible' && !answer.open && load()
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

const waiting = computed(() => data.value?.rows.filter((r) => r.status === 'Waiting') || [])
const answered = computed(() => data.value?.rows.filter((r) => r.status !== 'Waiting') || [])
const when = (v: string) => new Date(v.replace(' ', 'T').slice(0, 19)).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const day = (v: string) => new Date(`${v.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'long' })
const message = (r: Row) =>
  draft({ kind: r.status === 'Held' && r.held_status === 'Active' ? 'hold_yes' : r.status === 'Declined' ? 'hold_no' : 'hold_asked', buyer: r.buyer_name, project: r.project_name, home: r.code, when: r.until || '' }, session.fullName || '')

const answer = reactive({ open: false, yes: true, row: null as Row | null, until: '', reply: '', group: null as string | null, type: 'Individual', person: '' as '' | 'Known' | 'New', busy: false })
function ask(row: Row, yes: boolean) {
  Object.assign(answer, { open: true, yes, row, until: data.value!.usual, reply: '', group: null, type: row.is_company ? 'Company' : 'Individual', person: '', busy: false })
}
/** they become a customer with this hold: nobody is on record yet, or it is somebody else who is */
const newCustomer = computed(() => !!answer.row && (answer.row.on_record ? answer.person === 'New' || (answer.person === 'Known' && answer.row.needs_group) : answer.row.needs_group))
const ready = computed(() => !answer.yes || (!!answer.until && (!answer.row?.on_record || !!answer.person) && (!newCustomer.value || !!answer.group)))
async function send() {
  const r = answer.row
  if (!r || answer.busy || !ready.value) return
  answer.busy = true
  const ok = await act(answer.yes ? `${r.code} is held for ${r.buyer_name}` : `${r.buyer_name}’s page now says so`, () =>
    answer.yes
      ? call('primeos.sales_pipeline.hold.approve', { name: r.name, home: r.property_unit, until: answer.until, reply: answer.reply.trim(), customer_group: answer.group || undefined, customer_type: newCustomer.value ? answer.type : undefined, person: answer.person || undefined })
      : call('primeos.sales_pipeline.hold.decline', { name: r.name, home: r.property_unit, reply: answer.reply.trim() }),
  )
  answer.busy = false
  // refused: what is on the list may have changed meanwhile
  if (!ok) return void load()
  answer.open = false
  if (answer.yes) emit('reserved')
  load()
}
async function copy(r: Row) {
  try {
    await navigator.clipboard.writeText(message(r))
    toast.success('Copied')
  } catch {
    toast.error('Copying is blocked here.')
  }
}
</script>

<template>
  <div class="po-holds">
    <div v-if="error" class="po-alert" role="alert">{{ error }} <button type="button" class="po-link" @click="load">Try again</button></div>
    <p v-else-if="!data" class="po-card p-6 text-gray-600">Loading…</p>
    <div v-else-if="!data.rows.length" class="po-card po-empty">
      <p class="font-semibold text-gray-900">Nobody has asked for a home to be held</p>
      <p>Buyers ask on their own page, the one you send them from the Studio. You answer here.</p>
      <router-link to="/prime-os/studio" class="po-btn-primary mt-3">Open the Studio</router-link>
    </div>
    <template v-else>
      <p v-if="waiting.length && !data.may_decide" class="po-alert">A sales executive or the sales manager answers these.</p>
      <ul v-if="waiting.length" class="po-hold-list">
        <li v-for="r in waiting" :key="r.name" class="po-card">
          <div class="flex flex-wrap items-start justify-between gap-2">
            <div><h3 class="text-lg font-bold text-gray-900">{{ r.buyer_name }}</h3><p class="text-gray-700">asks for <router-link :to="{ path: '/prime-os/studio', query: { project: r.project, home: r.property_unit } }" class="po-link font-semibold">{{ r.code }}</router-link>, {{ r.project_name }}</p></div>
            <span class="po-pill bg-amber-100 text-amber-800">Since {{ when(r.asked_on) }}</span>
          </div>
          <p v-if="r.note" class="mt-2 break-words text-gray-800">“{{ r.note }}”</p>
          <p v-if="r.home_status !== 'Available'" class="mt-2 font-semibold text-red-700">This home is {{ r.home_status.toLowerCase() }} now. Tell the buyer, and offer another.</p>
          <p v-else-if="r.others" class="mt-2 font-semibold text-amber-800">{{ r.others }} more {{ r.others === 1 ? 'buyer asks' : 'buyers ask' }} for this home. Only one can have it.</p>
          <p v-if="r.on_record" class="mt-2 font-semibold text-amber-800">Their phone number is on record for {{ r.on_record }}. Ask who the home is for.</p>
          <p class="mt-2 text-sm text-gray-600">{{ r.person ? `Page sent by ${r.person}` : '' }}<span v-if="r.is_sample_data" class="po-demo ml-2">Sample data</span></p>
          <div class="mt-3 flex flex-wrap gap-2">
            <button v-if="data.may_decide && r.home_status === 'Available'" type="button" class="po-btn-primary min-h-11" @click="ask(r, true)">Hold it for them</button>
            <button v-if="data.may_decide" type="button" class="po-btn min-h-11" @click="ask(r, false)">Not possible</button>
            <a v-if="r.mobile" :href="whatsappTo(r.mobile, message(r))" target="_blank" rel="noopener" class="po-btn-whatsapp min-h-11">WhatsApp</a>
            <a v-if="r.mobile" :href="`tel:+${r.mobile}`" class="po-btn min-h-11">Call</a>
          </div>
        </li>
      </ul>
      <p v-else class="po-card p-5 text-gray-700">Every request is answered.</p>

      <template v-if="answered.length">
        <h2 class="po-section-title mt-6">Answered lately</h2>
        <ul class="po-hold-list">
          <li v-for="r in answered" :key="r.name" class="po-card">
            <div class="flex flex-wrap items-start justify-between gap-2">
              <p class="text-gray-800"><strong class="text-gray-900">{{ r.buyer_name }}</strong>, {{ r.code }}</p>
              <span class="po-pill" :class="r.status === 'Declined' ? 'bg-gray-100 text-gray-700' : r.held_status === 'Active' ? 'bg-emerald-100 text-emerald-800' : 'bg-sky-100 text-sky-800'">{{ r.status === 'Declined' ? 'Not possible' : r.held_status === 'Active' && r.until ? `Held until ${day(r.until)}` : r.held_status === 'Converted' ? 'Agreement signed' : 'Hold ended' }}</span>
            </div>
            <p v-if="r.reply" class="mt-1 break-words text-gray-700">“{{ r.reply }}”</p>
            <p class="mt-1 text-sm text-gray-600">{{ r.decided_by_name }}, {{ r.decided_on ? when(r.decided_on) : '' }}</p>
            <div class="mt-2 flex flex-wrap gap-2">
              <a v-if="r.mobile" :href="whatsappTo(r.mobile, message(r))" target="_blank" rel="noopener" class="po-btn-whatsapp min-h-11">Tell them on WhatsApp</a>
              <a v-else-if="r.email" :href="mailTo(r.email, `Home ${r.code}`, message(r))" class="po-btn min-h-11">Tell them by email</a>
              <button type="button" class="po-btn min-h-11" @click="copy(r)">Copy a message</button>
            </div>
          </li>
        </ul>
      </template>
    </template>

    <Dialog v-model="answer.open" :title="answer.yes ? `Hold ${answer.row?.code} for ${answer.row?.buyer_name}` : `Not possible: ${answer.row?.code}`">
      <template #default>
        <div class="po-todo-form grid gap-3">
          <template v-if="answer.yes">
            <p class="text-gray-700">This makes a reservation. Nobody else can take the home until the day you choose.</p>
            <div><label class="po-label" for="hold-until">Hold it until</label><input id="hold-until" v-model="answer.until" type="date" class="po-input" :min="data?.first" :max="data?.last" /></div>
            <fieldset v-if="answer.row?.on_record" class="grid gap-2">
              <legend class="po-label">Their number is on record for {{ answer.row.on_record }}. Who is the home for? <span class="text-red-600">*</span></legend>
              <label class="flex min-h-11 items-center gap-2"><input v-model="answer.person" type="radio" value="New" class="size-5" /> {{ answer.row.buyer_name }}, as a new customer</label>
              <label class="flex min-h-11 items-center gap-2"><input v-model="answer.person" type="radio" value="Known" class="size-5" /> {{ answer.row.on_record }}, already on record</label>
            </fieldset>
            <template v-if="newCustomer">
              <div><label class="po-label" for="hold-type">They buy as</label><select id="hold-type" v-model="answer.type" class="po-input"><option>Individual</option><option>Company</option><option>Partnership</option></select></div>
              <div><label class="po-label" for="hold-group">Customer group <span class="text-red-600">*</span></label><LinkField v-model="answer.group" doctype="Customer Group" :filters="{ is_group: 0 }" input-id="hold-group" />
                <p class="mt-1 text-sm text-gray-600">They become a customer with this reservation.</p></div>
            </template>
          </template>
          <p v-else class="text-gray-700">The home stays on sale, and their page says that it could not be held.</p>
          <div><label class="po-label" for="hold-reply">Words for the buyer’s page (optional)</label><textarea id="hold-reply" v-model="answer.reply" class="po-input" rows="3" maxlength="300" :placeholder="answer.yes ? 'With pleasure. Shall we meet on Thursday for the papers?' : 'It was just reserved. May I show you the home above it?'" /></div>
        </div>
      </template>
      <template #actions><DialogActions :confirm-label="answer.yes ? 'Hold the home' : 'Tell the buyer'" :busy="answer.busy" :disabled="!ready" @cancel="answer.open = false" @confirm="send" /></template>
    </Dialog>
  </div>
</template>
