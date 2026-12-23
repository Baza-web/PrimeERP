<script setup lang="ts">
// Holding or quoting the home on show, without leaving the picture. It lies inside the Studio's own
// element (not a dialog on the page), so it also shows while presenting full screen.
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { call } from 'frappe-ui'
import LinkField from '../LinkField.vue'
import { errorMessage } from '../../docActions'

interface Row {
  label: string
  percent: number
  amount: number
  due: string | null
  on_stage: boolean
}
const props = defineProps<{
  unit: { name: string; unit_code: string; list_price: number | null; price_is_demo?: boolean }
  line: string
  buyer: string
  canHold: boolean
  canQuote: boolean
  canAddBuyer: boolean
  showPrices: boolean
  sample: boolean
  money: (value: number) => string
  /** said under the plan when prices are shown in another currency than the project's own */
  note: string | null
}>()
const emit = defineEmits<{ close: []; sold: [] }>()

const panel = ref<HTMLElement | null>(null)
const plans = ref<{ name: string; title: string; rows: Row[] }[]>([])
const picked = ref(0)
const loading = ref(true)
const plan = computed(() => plans.value[picked.value] || null)
const whole = ref(false)
const FEW = 5
const rows = computed(() => (whole.value ? plan.value?.rows : plan.value?.rows.slice(0, FEW)) || [])

const known = ref(!props.canAddBuyer)
const customer = ref<string | null>(null)
const name = ref(props.buyer)
const mobile = ref('')
const hold = ref(props.canHold)
// a home with no list price cannot be quoted
const quotable = props.canQuote && !!props.unit.list_price
const quote = ref(quotable)
const days = ref(7)
const busy = ref(false)
const error = ref('')
const done = ref<null | { customer: string; quotation: string | null; reservation: string | null; hold_until: string | null }>(null)

const ready = computed(() => (hold.value || quote.value) && (known.value ? !!customer.value : !!name.value.trim()))
const action = computed(() => (hold.value ? `Hold ${props.unit.unit_code} for ${days.value} days` : 'Write the quotation'))
const day = (value: string | null) =>
  value ? new Date(`${value}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '—'

async function send() {
  if (!ready.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    done.value = await call('primeos.property.studio.sell_home', {
      property_unit: props.unit.name,
      customer: known.value ? customer.value : undefined,
      buyer_name: known.value ? undefined : name.value.trim(),
      mobile: known.value ? undefined : mobile.value.trim(),
      hold_days: hold.value ? days.value : 0,
      quote: quote.value ? 1 : 0,
    })
    emit('sold')
    nextTick(() => panel.value?.focus())
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = false
}

const before = document.activeElement as HTMLElement | null
function keys(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.stopPropagation()
    return emit('close')
  }
  if (e.key !== 'Tab' || !panel.value) return
  // the keyboard stays in the panel while it is open
  const all = [...panel.value.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), a[href]')]
  if (!all.length) return
  const first = all[0]
  const last = all[all.length - 1]
  if (e.shiftKey && (document.activeElement === first || document.activeElement === panel.value)) {
    e.preventDefault()
    last.focus()
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault()
    first.focus()
  }
}
onMounted(async () => {
  panel.value?.focus()
  try {
    const terms = await call('primeos.property.studio.sale_terms', { property_unit: props.unit.name })
    plans.value = terms.plans || []
  } catch {
    // the plan is extra: holding and quoting work without it
    plans.value = []
  }
  loading.value = false
})
onBeforeUnmount(() => before?.focus?.())
</script>

<template>
  <div class="po-sell" @click.self="emit('close')">
    <div ref="panel" class="po-sell-panel" role="dialog" aria-modal="true" :aria-label="`Hold or quote ${unit.unit_code}`" tabindex="-1" @keydown="keys">
      <header class="po-sell-head">
        <div class="min-w-0">
          <div class="text-2xl font-extrabold tracking-tight">{{ unit.unit_code }}</div>
          <div class="text-sm opacity-85">{{ line }}</div>
          <div v-if="showPrices && unit.list_price" class="mt-1 text-lg font-bold tabular-nums">{{ money(unit.list_price) }} <span v-if="unit.price_is_demo" class="po-demo">Demo price</span></div>
        </div>
        <button type="button" class="po-btn-glass !px-3" aria-label="Close" @click="emit('close')"><span class="lucide-x size-5" aria-hidden="true" /></button>
      </header>

      <div v-if="done" class="po-sell-done" role="status">
        <span class="po-sell-tick"><span class="lucide-check size-9" aria-hidden="true" /></span>
        <div class="mt-5 text-2xl font-extrabold text-gray-900">{{ done.reservation ? `${unit.unit_code} is held` : 'Quotation written' }}</div>
        <p class="mt-1 text-gray-600">
          For {{ known ? done.customer : name.trim() }}<template v-if="done.hold_until">, until {{ day(done.hold_until) }}</template>.
        </p>
        <p v-if="done.quotation || done.reservation" class="mt-3 text-sm text-gray-500">{{ [done.quotation, done.reservation].filter(Boolean).join(' · ') }}</p>
        <button type="button" class="po-btn-primary mt-6 min-h-11 justify-center" @click="emit('close')">Back to the home</button>
      </div>

      <form v-else class="po-sell-body" @submit.prevent="send">
        <section v-if="showPrices && (loading || plans.length)">
          <h3 class="po-sell-title">How it is paid</h3>
          <div v-if="loading" class="text-sm text-gray-500">Loading the payment plans…</div>
          <template v-else-if="plan">
            <div v-if="plans.length > 1" class="mb-3 flex flex-wrap gap-2" role="group" aria-label="Payment plan">
              <button v-for="(p, i) in plans" :key="p.name" type="button" class="po-chip min-h-11" :aria-pressed="i === picked" @click="picked = i; whole = false">{{ p.title }}</button>
            </div>
            <ol class="po-sell-plan">
              <li v-for="(r, i) in rows" :key="i">
                <span class="min-w-0">
                  <span class="block font-semibold text-gray-900">{{ r.label }}</span>
                  <span class="text-xs text-gray-500">{{ r.on_stage ? `When the stage is done${r.due ? `, planned ${day(r.due)}` : ''}` : day(r.due) }} · {{ r.percent }}%</span>
                </span>
                <span class="flex-none font-bold tabular-nums text-gray-900">{{ money(r.amount) }}</span>
              </li>
            </ol>
            <button v-if="plan.rows.length > FEW" type="button" class="po-link mt-2 min-h-11" @click="whole = !whole">
              {{ whole ? 'Show fewer' : `Show all ${plan.rows.length} payments` }}
            </button>
            <p class="mt-1 text-xs text-gray-500">At the list price, as if signed today. {{ note }}</p>
          </template>
        </section>

        <section>
          <h3 class="po-sell-title">Who is it for?</h3>
          <div v-if="canAddBuyer" class="po-seg mb-3" role="group" aria-label="Buyer">
            <button type="button" :aria-pressed="!known" @click="known = false">New buyer</button>
            <button type="button" :aria-pressed="known" @click="known = true">Existing customer</button>
          </div>
          <LinkField v-if="known" v-model="customer" doctype="Customer" placeholder="Search customers" input-id="po-sell-customer" />
          <div v-else class="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label for="po-sell-name" class="po-label">Name</label>
              <input id="po-sell-name" v-model="name" class="po-input" autocomplete="off" maxlength="140" placeholder="Name on the quotation" />
            </div>
            <div>
              <label for="po-sell-mobile" class="po-label">Mobile (optional)</label>
              <input id="po-sell-mobile" v-model="mobile" class="po-input" type="tel" autocomplete="off" maxlength="30" />
            </div>
          </div>
        </section>

        <section>
          <h3 class="po-sell-title">What to do now</h3>
          <label v-if="canHold" class="po-sell-choice"><input v-model="hold" type="checkbox" /> <span><strong>Hold the home</strong><br /><span class="text-sm text-gray-600">Nobody else can take it. It goes back on sale by itself when the hold ends.</span></span></label>
          <div v-if="canHold && hold" class="mb-3 ml-8 flex flex-wrap gap-2" role="group" aria-label="Days to hold">
            <button v-for="d in [3, 7, 14, 30]" :key="d" type="button" class="po-chip min-h-11" :aria-pressed="days === d" @click="days = d">{{ d }} days</button>
          </div>
          <label v-if="quotable" class="po-sell-choice"><input v-model="quote" type="checkbox" /> <span><strong>Write a quotation</strong><br /><span class="text-sm text-gray-600">At the list price. A discount is asked for under Sales Pipeline.<template v-if="unit.price_is_demo"> This is a demo price: set the real one before the agreement.</template></span></span></label>
        </section>

        <p v-if="sample" class="text-xs text-gray-500">This home is sample data. The hold and the quotation are saved as real records.</p>
        <div v-if="error" class="po-alert" role="alert">{{ error }}</div>
        <button type="submit" class="po-btn-gold w-full justify-center" :disabled="!ready || busy">
          <span class="lucide-lock size-4" aria-hidden="true" /> {{ busy ? 'Saving…' : action }}
        </button>
      </form>
    </div>
  </div>
</template>
