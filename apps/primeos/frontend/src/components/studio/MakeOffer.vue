<script setup lang="ts">
// Offering a home to one buyer on a page of their own (DECISIONS D67). The price is the list price, or that
// of a quotation whose discount is settled: it is not typed here. With a demo price only the example opens.
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { call, toast } from 'frappe-ui'
import { errorMessage } from '../../docActions'
import { draft, mailTo, whatsappTo } from '../../salesMessages'
import { day, number, type Instalment } from './buyerPage'
import { EXAMPLE_KEY } from './offer'

interface Terms {
  property_unit: string
  code: string
  price: number | null
  list_price: number | null
  currency: string
  why: string
  demo: boolean
  plans: { name: string; title: string; rows: Instalment[] }[]
  buyer: { name: string; mobile: string; email: string } | null
  last: string | null
  others: number
}
interface Made {
  name: string
  buyer: string
  code: string
  project_name: string
  valid_until: string
  mobile: string
  email: string
  contact: string
  path: string
}
const props = defineProps<{ unit?: string; quotation?: string; buyer?: string; /** a buyer may be looking at this screen */ presenting?: boolean }>()
const emit = defineEmits<{ close: []; made: [] }>()
const from = { property_unit: props.unit, quotation: props.quotation }

const panel = ref<HTMLElement | null>(null)
const terms = ref<Terms | null>(null)
const name = ref(props.buyer || '')
const mobile = ref('')
const email = ref('')
const plan = ref('')
const days = ref(14)
const words = ref('')
const me = ref({ name: '', phone: '' })
const busy = ref(false)
const error = ref('')
const made = ref<Made | null>(null)
const copied = ref(false)

const money = (v: number) => `${terms.value?.currency || ''} ${number(v)}`.trim()
/** no longer than the quotation it comes from */
const most = computed(() => (terms.value?.last ? Math.round((Date.parse(terms.value.last) - Date.parse(new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10))) / 86400000) : 60))
const spans = computed(() => {
  const all = [7, 14, 30].filter((d) => d <= most.value)
  return all.length ? all : [Math.max(0, most.value)]
})
const ready = computed(() => !!name.value.trim() && !!mobile.value.trim() && !busy.value)
const body = () => ({
  ...from, buyer_name: name.value.trim(), days: days.value, payment_plan: plan.value, words: words.value.trim(), contact_name: me.value.name.trim(), contact_phone: me.value.phone.trim(),
})
function look() {
  localStorage.setItem(EXAMPLE_KEY, JSON.stringify(body()))
  window.open('/prime-os/offer/example', '_blank')
}
async function make() {
  if (!ready.value) return
  busy.value = true
  error.value = ''
  try {
    const got: any = await call('primeos.property.offer.make', { ...body(), mobile: mobile.value.trim(), email: email.value.trim() })
    made.value = got
    emit('made')
    nextTick(() => panel.value?.focus())
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = false
}
const address = computed(() => window.location.origin + (made.value?.path || ''))
const message = computed(() => (made.value ? draft({ kind: 'offer_sent', buyer: made.value.buyer, project: made.value.project_name, home: made.value.code, when: made.value.valid_until, link: address.value }, made.value.contact) : ''))
async function copy() {
  try {
    await navigator.clipboard.writeText(address.value)
    copied.value = true
    window.setTimeout(() => (copied.value = false), 2500)
  } catch {
    toast.error('Copying is blocked here.')
  }
}

const before = document.activeElement as HTMLElement | null
function keys(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.stopPropagation()
    return emit('close')
  }
  if (e.key !== 'Tab' || !panel.value) return
  const all = [...panel.value.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select, textarea, a[href]')]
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
  try {
    const got: any = await call('primeos.property.offer.terms', from)
    terms.value = got
    plan.value = got.plans[0]?.name || ''
    if (!spans.value.includes(days.value)) days.value = spans.value[spans.value.length - 1]
    if (got.buyer) {
      name.value = got.buyer.name
      mobile.value = got.buyer.mobile
      email.value = got.buyer.email
    }
    const mine: any = await call('primeos.property.buyer_link.my_contact', { property_unit: got.property_unit })
    me.value = { name: me.value.name || mine.name || '', phone: me.value.phone || mine.phone || '' }
  } catch (e) {
    if (!terms.value) error.value = errorMessage(e)
  }
})
onBeforeUnmount(() => before?.focus?.())
</script>

<template>
  <div class="po-sell" @click.self="emit('close')">
    <div ref="panel" class="po-sell-panel" role="dialog" aria-modal="true" :aria-label="`Offer ${terms?.code || 'this home'} to a buyer`" tabindex="-1" @keydown="keys">
      <header class="po-sell-head">
        <div class="min-w-0">
          <div class="text-2xl font-extrabold tracking-tight">Offer {{ terms?.code || 'this home' }}</div>
          <div class="text-sm opacity-85">A page of their own: the home, the price, the payments and the day it ends</div>
        </div>
        <button type="button" class="po-btn-glass !px-3" aria-label="Close" @click="emit('close')"><span class="lucide-x size-5" aria-hidden="true" /></button>
      </header>
      <div class="po-sell-body">
        <section v-if="made" class="po-share-made" role="status">
          <span class="po-sell-tick !size-14"><span class="lucide-check size-7" aria-hidden="true" /></span>
          <div class="mt-3 text-xl font-extrabold text-gray-900">The offer for {{ made.buyer }} is ready</div>
          <p class="mt-1 text-sm text-gray-600">It stands until {{ day(made.valid_until) }}. Nothing has been sent yet: send it yourself.</p>
          <a :href="whatsappTo(made.mobile, message)" target="_blank" rel="noopener" class="po-btn-whatsapp mt-5 w-full"><span class="lucide-send size-4" aria-hidden="true" /> Send to +{{ made.mobile }} on WhatsApp</a>
          <a :href="mailTo(made.email, `Your offer for ${made.code}`, message)" class="po-btn mt-2 min-h-12 w-full justify-center"><span class="lucide-mail size-4" aria-hidden="true" /> {{ made.email ? `Email it to ${made.email}` : 'Send by email' }}</a>
          <div class="mt-2 grid w-full grid-cols-2 gap-2">
            <button type="button" class="po-btn min-h-11 justify-center" @click="copy">{{ copied ? 'Copied' : 'Copy the link' }}</button>
            <a :href="address" target="_blank" rel="noopener" class="po-btn min-h-11 justify-center">See their page</a>
          </div>
          <router-link to="/prime-os/sales-pipeline?tab=offers" class="po-link mt-3 inline-flex min-h-11 items-center">All offers</router-link>
        </section>

        <p v-else-if="!terms && !error" class="text-sm text-gray-600">Looking up the price…</p>
        <div v-else-if="!terms" class="po-alert" role="alert">{{ error }}</div>

        <form v-else class="contents" @submit.prevent="make">
          <div v-if="terms.why" class="po-alert" role="status">
            {{ terms.why }}
            <template v-if="terms.price"><br />You can still look at an example of the page. It is kept nowhere and sent to nobody.</template>
          </div>
          <section v-if="terms.price">
            <h3 class="po-sell-title">{{ quotation ? 'The price of the quotation' : 'The list price' }}</h3>
            <p class="text-3xl font-extrabold tabular-nums tracking-tight text-gray-900">{{ money(terms.price) }} <span v-if="terms.demo" class="po-demo align-middle">Demo price</span></p>
            <p v-if="quotation && terms.list_price && terms.list_price !== terms.price" class="mt-1 text-sm text-gray-600">List price {{ money(terms.list_price) }}</p>
            <p v-else-if="!quotation" class="mt-1 text-sm text-gray-600">For a lower price write a quotation, have its discount approved, and offer from there.</p>
            <p v-if="terms.others && !presenting" class="mt-2 font-semibold text-amber-800">{{ terms.others }} other offer{{ terms.others > 1 ? 's stand' : ' stands' }} for this home. Only one buyer can have it.</p>
          </section>
          <template v-if="terms.price">
            <section>
              <h3 class="po-sell-title">Who is it for?</h3>
              <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div><label for="po-offer-name" class="po-label">Buyer’s name</label><input id="po-offer-name" v-model="name" class="po-input" autocomplete="off" maxlength="100" placeholder="Mr and Mrs …" /></div>
                <div v-if="!terms.why"><label for="po-offer-mobile" class="po-label">Their WhatsApp</label><input id="po-offer-mobile" v-model="mobile" class="po-input" type="tel" autocomplete="off" maxlength="30" placeholder="077 123 4567" /></div>
                <div v-if="!terms.why" class="sm:col-span-2"><label for="po-offer-email" class="po-label">Their email (optional)</label><input id="po-offer-email" v-model="email" class="po-input" type="email" autocomplete="off" maxlength="140" /></div>
              </div>
            </section>
            <section>
              <h3 class="po-sell-title">What they see</h3>
              <div v-if="terms.plans.length" class="mb-4">
                <label for="po-offer-plan" class="po-label">Payments by date</label>
                <select id="po-offer-plan" v-model="plan" class="po-input"><option v-for="p in terms.plans" :key="p.name" :value="p.name">{{ p.title }}, {{ p.rows.length }} payments</option><option value="">None, only the price</option></select>
              </div>
              <p v-else class="mb-4 text-sm text-gray-600">This project has no payment plan yet, so the page shows the price alone.</p>
              <div class="mb-4 flex flex-wrap items-center gap-2" role="group" aria-label="How long the offer stands">
                <span class="mr-1 text-sm font-semibold text-gray-700">Stands for</span>
                <button v-for="d in spans" :key="d" type="button" class="po-chip min-h-11" :aria-pressed="days === d" @click="days = d">{{ d ? `${d} day${d > 1 ? 's' : ''}` : 'Today only' }}</button>
              </div>
              <p v-if="terms.last" class="mb-4 text-sm text-gray-600">The quotation is valid until {{ day(terms.last) }}.</p>
              <label for="po-offer-words" class="po-label">A few words from you (optional)</label>
              <textarea id="po-offer-words" v-model="words" class="po-input" rows="3" maxlength="600" placeholder="It was a pleasure to show you the home. This is the one with the evening light you liked." />
            </section>
            <section>
              <h3 class="po-sell-title">Who they answer to</h3>
              <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div><label for="po-offer-me" class="po-label">Your name</label><input id="po-offer-me" v-model="me.name" class="po-input" autocomplete="off" maxlength="100" /></div>
                <div><label for="po-offer-phone" class="po-label">Your WhatsApp</label><input id="po-offer-phone" v-model="me.phone" class="po-input" type="tel" autocomplete="off" maxlength="30" placeholder="077 123 4567" /></div>
              </div>
            </section>
            <p class="text-sm text-gray-600">A yes holds nothing by itself. It comes to Hold requests, where you agree to it or not.</p>
            <div v-if="error" class="po-alert" role="alert">{{ error }}</div>
            <button type="button" class="po-btn min-h-12 w-full justify-center" @click="look"><span class="lucide-eye size-4" aria-hidden="true" /> See an example first</button>
            <button v-if="!terms.why" type="submit" class="po-btn-gold w-full justify-center" :disabled="!ready"><span class="lucide-file-heart size-4" aria-hidden="true" /> {{ busy ? 'Making the page…' : 'Make the offer' }}</button>
          </template>
        </form>
      </div>
    </div>
  </div>
</template>
