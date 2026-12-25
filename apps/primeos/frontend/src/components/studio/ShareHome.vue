<script setup lang="ts">
// Sending a home to a buyer: a private page they open on their own phone, without signing in. It is
// made here, sent from the salesperson's own WhatsApp, and the list says who has opened theirs.
// With no home given it is the list for the whole project. The list names other buyers, so it is
// never shown while presenting.
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../../docActions'
import HeartMark from './HeartMark.vue'
import { day as dayOfHold, type HoldAsked } from './buyerPage'

interface Sent {
  name: string
  buyer_name: string
  unit_code: string
  expires_on: string
  switched_off: boolean
  live: boolean
  show_price: boolean
  contact_name: string | null
  mobile: string | null
  email: string | null
  homes: number
  /** the codes the buyer put a heart on */
  favourites?: string[] | null
  /** what their family said of the homes, and the homes they asked us to hold */
  family?: { person: string; code: string; opinion: string; note: string }[] | null
  holds?: HoldAsked[] | null
  visit: { scheduled_on: string; status: string } | null
  opens: number
  last_opened: string | null
  path: string | null
}
const props = defineProps<{
  /** the homes the buyer likes; none is the list of every link of the project */
  units: { name: string; unit_code: string; list_price: number | null; price_is_demo?: boolean; status: string }[]
  project: { name: string; project_name: string }
  line: string
  buyer: string
  showPrices: boolean
  presenting: boolean
}>()
const emit = defineEmits<{ close: [] }>()

const panel = ref<HTMLElement | null>(null)
const unit = computed(() => props.units[0] || null)
const codes = computed(() => props.units.map((u) => u.unit_code).join(', '))
const name = ref(props.buyer)
const mobile = ref('')
const email = ref('')
const price = ref(props.showPrices && !!unit.value?.list_price)
const days = ref(30)
// the payment plan on the page: the salesperson's choice, never one picked for them unseen
const plans = ref<{ name: string; title: string }[]>([])
const plan = ref('')
const me = ref({ name: '', phone: '' })
const busy = ref(false)
const error = ref('')
const made = ref<Sent | null>(null)
const sent = ref<Sent[]>([])
const loading = ref(true)
const listError = ref('')
const copied = ref('')
const asking = ref('')

const listed = computed(() => !props.presenting)
const address = (l: Sent) => window.location.origin + l.path
const words = (l: Sent) =>
  [`Hello ${l.buyer_name},`, `${l.homes > 1 ? `Here are the homes you liked at ${props.project.project_name}: ${l.unit_code}.` : `Here is ${l.unit_code} at ${props.project.project_name}.`} Walk through, see the building, keep the brochure and book a visit here:`, address(l), l.contact_name || ''].filter(Boolean).join('\n')
// with no number WhatsApp asks which chat to send it to
const whatsapp = (l: Sent) => `https://wa.me/${l.mobile || ''}?text=${encodeURIComponent(words(l))}`
// opens the salesperson's own mail with the message written; nothing is sent from the server
const mail = (l: Sent) =>
  `mailto:${encodeURIComponent(l.email || '')}?subject=${encodeURIComponent(`${l.homes > 1 ? `${l.homes} homes` : l.unit_code} at ${props.project.project_name}`)}&body=${encodeURIComponent(words(l).replace(/\n/g, '\r\n\r\n'))}`
const day = (v: string) => new Date(`${v.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
const when = (v: string) => new Date(v.replace(' ', 'T').slice(0, 19)).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const holdWord = (h: HoldAsked) => (h.status === 'Held' ? h.until ? `held until ${dayOfHold(h.until)}` : 'held for them' : h.status === 'Signed' ? 'agreement signed' : h.status === 'Declined' ? 'hold not possible' : 'the hold has ended')
const times = (n: number) => (n === 1 ? 'Opened once' : n === 2 ? 'Opened twice' : `Opened ${n} times`)

async function load() {
  if (!listed.value) return (loading.value = false)
  try {
    sent.value = await call('primeos.property.buyer_link.links', unit.value ? { property_unit: unit.value.name } : { project: props.project.name })
    listError.value = ''
  } catch (e) {
    listError.value = errorMessage(e)
  }
  loading.value = false
}
async function make() {
  if (!unit.value || !name.value.trim() || busy.value) return
  busy.value = true
  error.value = ''
  try {
    made.value = await call('primeos.property.buyer_link.create', {
      property_unit: unit.value.name,
      buyer_name: name.value.trim(),
      mobile: mobile.value.trim(),
      email: email.value.trim(),
      more_homes: JSON.stringify(props.units.slice(1).map((u) => u.name)),
      days: days.value,
      show_price: price.value ? 1 : 0,
      payment_plan: price.value ? plan.value : '',
      contact_name: me.value.name.trim(),
      contact_phone: me.value.phone.trim(),
    })
    load()
    nextTick(() => panel.value?.focus())
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = false
}
async function copy(l: Sent) {
  try {
    await navigator.clipboard.writeText(address(l))
    copied.value = l.name
    window.setTimeout(() => (copied.value = ''), 2500)
  } catch {
    window.prompt('Copy this link', address(l))
  }
}
async function switchOff(l: Sent) {
  if (asking.value !== l.name) return (asking.value = l.name)
  try {
    await call('primeos.property.buyer_link.switch_off', { name: l.name })
    if (made.value?.name === l.name) made.value = null
    await load()
  } catch (e) {
    listError.value = errorMessage(e)
  }
  asking.value = ''
}

const before = document.activeElement as HTMLElement | null
function keys(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.stopPropagation()
    return emit('close')
  }
  if (e.key !== 'Tab' || !panel.value) return
  const all = [...panel.value.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select, a[href]')]
  if (!all.length) return
  if (e.shiftKey && (document.activeElement === all[0] || document.activeElement === panel.value)) {
    e.preventDefault()
    all[all.length - 1].focus()
  } else if (!e.shiftKey && document.activeElement === all[all.length - 1]) {
    e.preventDefault()
    all[0].focus()
  }
}
onMounted(async () => {
  panel.value?.focus()
  load()
  if (!unit.value) return
  call('primeos.property.studio.sale_terms', { property_unit: unit.value.name })
    .then((t: { plans?: { name: string; title: string }[] }) => {
      plans.value = t.plans || []
      plan.value = plans.value[0]?.name || ''
    })
    .catch(() => undefined)
  try {
    const mine = await call('primeos.property.buyer_link.my_contact', { property_unit: unit.value.name })
    // what has been typed meanwhile stays
    me.value = { name: me.value.name || mine.name || '', phone: me.value.phone || mine.phone || '' }
  } catch {
    // it can be typed
  }
})
onBeforeUnmount(() => before?.focus?.())
</script>

<template>
  <div class="po-sell" @click.self="emit('close')">
    <div ref="panel" class="po-sell-panel" role="dialog" aria-modal="true" :aria-label="unit ? `Send ${codes} to a buyer` : 'Links sent to buyers'" tabindex="-1" @keydown="keys">
      <header class="po-sell-head">
        <div class="min-w-0">
          <div class="text-2xl font-extrabold tracking-tight">{{ unit ? (units.length > 1 ? `Send ${units.length} homes` : `Send ${unit.unit_code}`) : 'Links sent to buyers' }}</div>
          <div class="text-sm opacity-85">{{ units.length > 1 ? codes : unit ? line : project.project_name }}</div>
        </div>
        <button type="button" class="po-btn-glass !px-3" aria-label="Close" @click="emit('close')"><span class="lucide-x size-5" aria-hidden="true" /></button>
      </header>

      <div class="po-sell-body">
        <section v-if="made" class="po-share-made" role="status">
          <span class="po-sell-tick !size-14"><span class="lucide-check size-7" aria-hidden="true" /></span>
          <div class="mt-3 text-xl font-extrabold text-gray-900">Ready for {{ made.buyer_name }}</div>
          <p class="mt-1 text-sm text-gray-600">{{ made.homes > 1 ? `One private page with ${made.unit_code}` : `A private page of ${made.unit_code} only` }}, with the building, the brochure and a visit to book. It works until {{ day(made.expires_on) }}.</p>
          <a :href="whatsapp(made)" target="_blank" rel="noopener" class="po-btn-whatsapp mt-5 w-full">
            <span class="lucide-send size-4" aria-hidden="true" /> {{ made.mobile ? `Send to +${made.mobile} on WhatsApp` : 'Send on WhatsApp' }}
          </a>
          <a :href="mail(made)" class="po-btn mt-2 min-h-12 w-full justify-center"><span class="lucide-mail size-4" aria-hidden="true" /> {{ made.email ? `Email it to ${made.email}` : 'Send by email' }}</a>
          <div class="mt-2 grid w-full grid-cols-2 gap-2">
            <button type="button" class="po-btn min-h-11 justify-center" @click="copy(made)">{{ copied === made.name ? 'Copied' : 'Copy the link' }}</button>
            <a :href="address(made)" target="_blank" rel="noopener" class="po-btn min-h-11 justify-center">See their page</a>
            <a :href="`${address(made)}/brochure`" target="_blank" rel="noopener" class="po-btn col-span-2 min-h-11 justify-center"><span class="lucide-book-open size-4" aria-hidden="true" /> Their brochure, to print or keep</a>
          </div>
          <button type="button" class="po-link mt-3 min-h-11" @click="made = null; name = ''; mobile = ''; email = ''">Send to someone else</button>
        </section>

        <form v-else-if="unit" class="contents" @submit.prevent="make">
          <section>
            <p class="mb-4 text-sm text-gray-600">They open it on their own phone, with nothing to install and no sign-in. You will see here when they do.</p>
            <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label for="po-share-name" class="po-label">Buyer's name</label>
                <input id="po-share-name" v-model="name" class="po-input" autocomplete="off" maxlength="100" placeholder="Mr and Mrs …" />
              </div>
              <div>
                <label for="po-share-mobile" class="po-label">Their WhatsApp (optional)</label>
                <input id="po-share-mobile" v-model="mobile" class="po-input" type="tel" autocomplete="off" maxlength="30" placeholder="077 123 4567" />
              </div>
              <div class="sm:col-span-2">
                <label for="po-share-email" class="po-label">Their email (optional)</label>
                <input id="po-share-email" v-model="email" class="po-input" type="email" autocomplete="off" maxlength="140" />
              </div>
            </div>
          </section>
          <section>
            <h3 class="po-sell-title">What they see</h3>
            <label v-if="unit.list_price" class="po-sell-choice"><input v-model="price" type="checkbox" /> <span><strong>The price</strong><br /><span class="text-sm text-gray-600">Without this, the page shows no figures.<template v-if="units.some((u) => u.price_is_demo)"> It is a demo price, and the page says so.</template></span></span></label>
            <div v-if="price && plans.length" class="mb-4 ml-8">
              <label for="po-share-plan" class="po-label">Payment plan on the page</label>
              <select id="po-share-plan" v-model="plan" class="po-input">
                <option v-for="p in plans" :key="p.name" :value="p.name">{{ p.title }}</option>
                <option value="">None, only the price</option>
              </select>
            </div>
            <div class="flex flex-wrap items-center gap-2" role="group" aria-label="How long the link works">
              <span class="mr-1 text-sm font-semibold text-gray-700">Works for</span>
              <button v-for="d in [7, 30, 90]" :key="d" type="button" class="po-chip min-h-11" :aria-pressed="days === d" @click="days = d">{{ d }} days</button>
            </div>
          </section>
          <section>
            <h3 class="po-sell-title">Who they answer to</h3>
            <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label for="po-share-me" class="po-label">Your name</label>
                <input id="po-share-me" v-model="me.name" class="po-input" autocomplete="off" maxlength="100" />
              </div>
              <div>
                <label for="po-share-phone" class="po-label">Your WhatsApp</label>
                <input id="po-share-phone" v-model="me.phone" class="po-input" type="tel" autocomplete="off" maxlength="30" placeholder="077 123 4567" />
              </div>
            </div>
            <p v-if="!me.phone.trim()" class="mt-2 text-xs text-gray-600">Without your number the page has no button to answer you.</p>
          </section>
          <div v-if="error" class="po-alert" role="alert">{{ error }}</div>
          <button type="submit" class="po-btn-gold w-full justify-center" :disabled="!name.trim() || busy">
            <span class="lucide-link size-4" aria-hidden="true" /> {{ busy ? 'Making the link…' : 'Make the private link' }}
          </button>
        </form>

        <section v-if="listed && (!unit || sent.length || listError)">
          <h3 v-if="unit" class="po-sell-title">Sent for this home</h3>
          <div v-if="loading" class="text-sm text-gray-500">Loading…</div>
          <div v-if="listError" class="po-alert mb-3" role="alert">{{ listError }}</div>
          <p v-if="!loading && !sent.length && !listError" class="text-sm text-gray-600">None yet. Open a home and choose “Send this home to a buyer”.</p>
          <ul class="po-share-list">
            <li v-for="l in sent" :key="l.name">
              <div class="flex items-start justify-between gap-3">
                <div class="min-w-0">
                  <div class="font-bold text-gray-900">{{ l.buyer_name }}</div>
                  <div class="text-xs text-gray-600">
                    <template v-if="!unit || l.homes > 1">{{ l.unit_code }} · </template>{{ l.live ? `works until ${day(l.expires_on)}` : l.switched_off ? 'switched off' : `ended ${day(l.expires_on)}` }}<template v-if="l.show_price"> · with price</template>
                  </div>
                </div>
                <span class="po-pill flex-none" :class="l.opens ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-700'">{{ l.opens ? times(l.opens) : 'Not opened yet' }}</span>
              </div>
              <router-link v-if="l.visit" to="/prime-os/sales-pipeline" class="po-link mt-1 inline-flex min-h-11 items-center gap-1.5 text-sm"><span class="lucide-calendar-check size-4" aria-hidden="true" /> {{ l.visit.status === 'Requested' ? 'Asks to visit' : 'Visit booked' }} {{ when(l.visit.scheduled_on) }}</router-link>
              <div v-if="l.favourites?.length" class="mt-1 flex items-center gap-1.5 text-sm font-semibold text-gray-900"><HeartMark on /> Loves {{ l.favourites.join(', ') }}</div>
              <div v-for="h in l.holds" :key="h.code" class="mt-1 flex items-center gap-1.5 text-sm font-semibold text-gray-900"><span class="lucide-key-round size-4" aria-hidden="true" />
                <router-link v-if="h.status === 'Waiting'" to="/prime-os/sales-pipeline?tab=holds" class="po-link min-h-11 inline-flex items-center">Asks to hold {{ h.code }}</router-link><template v-else>{{ h.code }}: {{ holdWord(h) }}</template></div>
              <details v-if="l.family?.length" class="mt-1 text-sm"><summary class="flex min-h-11 cursor-pointer items-center gap-1.5 font-semibold text-gray-900"><span class="lucide-users size-4" aria-hidden="true" /> Their family gave {{ l.family.length }} opinion{{ l.family.length > 1 ? 's' : '' }}</summary>
                <ul class="space-y-1 pb-1"><li v-for="(o, i) in l.family" :key="i" class="break-words text-gray-700"><strong>{{ o.person }}</strong> on {{ o.code }}: {{ o.opinion }}<template v-if="o.note">. “{{ o.note }}”</template></li></ul></details>
              <div v-if="l.last_opened" class="mt-1 text-xs text-gray-600">Last opened {{ when(l.last_opened) }}</div>
              <div v-if="l.live" class="mt-2 flex flex-wrap gap-2">
                <a :href="whatsapp(l)" target="_blank" rel="noopener" class="po-btn min-h-11">WhatsApp</a>
                <a :href="mail(l)" class="po-btn min-h-11">Email</a>
                <button type="button" class="po-btn min-h-11" @click="copy(l)">{{ copied === l.name ? 'Copied' : 'Copy link' }}</button>
                <a :href="`${address(l)}/brochure`" target="_blank" rel="noopener" class="po-btn min-h-11">Brochure</a>
                <button type="button" class="po-btn min-h-11 !text-red-700" @click="switchOff(l)">{{ asking === l.name ? 'Yes, switch it off' : 'Switch off' }}</button>
              </div>
            </li>
          </ul>
        </section>
      </div>
    </div>
  </div>
</template>
