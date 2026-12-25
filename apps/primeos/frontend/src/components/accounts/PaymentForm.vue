<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Dialog } from 'frappe-ui'
import { ask, company, currency, day, money, paymentForm, posted, today } from '../../accounts'
import { errorMessage } from '../../docActions'
import DialogActions from '../DialogActions.vue'
import LinkField from '../LinkField.vue'
import PaperTray from './PaperTray.vue'

// Money received, paid, or moved between our own accounts: one ERPNext Payment Entry, posted.
const show = computed({ get: () => !!paymentForm.value, set: (v) => !v && !busy.value && (paymentForm.value = null) })
const busy = ref(false)
const error = ref('')
const choices = ref<{ accounts: any[]; modes: any[] }>({ accounts: [], modes: [] })
const bills = ref<any[]>([])
const plans = ref<string[]>([])
const refund = ref(false)
const papers = ref<File[]>([])
const looking = ref(false)
const f = reactive({
  kind: 'Receive',
  party_type: 'Customer',
  party: null as string | null,
  account: '',
  to_account: '',
  amount: '' as string | number,
  date: today(),
  mode: '',
  reference: '',
  remarks: '',
})

const TITLES: Record<string, string> = { Receive: 'Money received', Pay: 'Money paid', 'Internal Transfer': 'Move money' }

watch(paymentForm, async (open) => {
  if (!open) return
  error.value = ''
  papers.value = []
  bills.value = []
  plans.value = []
  Object.assign(f, {
    kind: open.kind,
    party_type: open.party_type || (open.kind === 'Pay' ? 'Supplier' : 'Customer'),
    party: open.party || null,
    account: open.account || '',
    to_account: '',
    amount: '',
    date: today(),
    mode: '',
    reference: '',
    remarks: '',
  })
  try {
    choices.value = await ask('entries.payment_choices', { company: company.value })
    if (!f.account && choices.value.accounts.length === 1) f.account = choices.value.accounts[0].name
  } catch (e) {
    error.value = errorMessage(e)
  }
  if (f.party) look()
})

let seq = 0
async function look() {
  const mine = ++seq
  bills.value = []
  plans.value = []
  if (!f.party || f.kind === 'Internal Transfer') return
  looking.value = true
  try {
    const got = await ask('entries.party_open', { company: company.value, party_type: f.party_type, party: f.party, kind: f.kind })
    if (mine !== seq) return
    bills.value = got.rows.map((r: any) => ({ ...r, amount: '' }))
    plans.value = got.plans
    refund.value = !!got.refund
    spread()
  } catch (e) {
    if (mine === seq) error.value = errorMessage(e)
  } finally {
    if (mine === seq) looking.value = false
  }
}
watch(() => f.party, () => paymentForm.value && look())

function turn(kind: string) {
  f.kind = kind
  const side = kind === 'Pay' ? 'Supplier' : 'Customer'
  if (kind !== 'Internal Transfer' && f.party_type !== side) {
    f.party_type = side
    f.party = null
  }
  look()
}

// The money goes against the oldest bill first; each amount can be changed.
function spread() {
  let left = Number(f.amount || 0)
  for (const b of bills.value) {
    const part = Math.min(left, b.outstanding)
    b.amount = part > 0 ? Math.round(part * 100) / 100 : ''
    left = Math.round((left - part) * 100) / 100
  }
}
const settled = computed(() => bills.value.reduce((s, b) => s + Number(b.amount || 0), 0))
const left = computed(() => Math.round((Number(f.amount || 0) - settled.value) * 100) / 100)
const kindOf = (name: string) => choices.value.accounts.find((a) => a.name === name)?.account_type
const needsReference = computed(
  () => kindOf(f.account) === 'Bank' || (f.kind === 'Internal Transfer' && kindOf(f.to_account) === 'Bank'),
)
const problem = computed(() => {
  if (f.kind !== 'Internal Transfer' && !f.party) return `Choose the ${f.party_type.toLowerCase()}.`
  if (!(Number(f.amount) > 0)) return 'Enter the amount.'
  if (!f.account) return 'Choose the cash or bank account.'
  if (f.kind === 'Internal Transfer' && (!f.to_account || f.to_account === f.account)) return 'Choose two different accounts.'
  if (!f.date || f.date > today()) return 'Give the day it happened (not in the future).'
  if (needsReference.value && !f.reference.trim()) return 'Give the transfer, cheque or deposit slip number.'
  if (left.value < 0) return 'The bills below add up to more than the payment.'
  const over = bills.value.find((b) => Number(b.amount || 0) > b.outstanding + 0.005)
  if (over) return `${over.voucher_no} has only ${money(over.outstanding)} left to pay.`
  return ''
})

async function save() {
  if (busy.value || problem.value) return
  busy.value = true
  error.value = ''
  try {
    const got = await ask('entries.record_payment', {
      company: company.value,
      kind: f.kind,
      amount: Number(f.amount),
      account: f.account,
      party_type: f.kind === 'Internal Transfer' ? null : f.party_type,
      party: f.kind === 'Internal Transfer' ? null : f.party,
      to_account: f.kind === 'Internal Transfer' ? f.to_account : null,
      posting_date: f.date,
      mode_of_payment: f.mode || null,
      reference_no: f.reference.trim() || null,
      remarks: f.remarks.trim() || null,
      settles: bills.value
        .filter((b) => Number(b.amount) > 0)
        .map((b) => ({ voucher_type: b.voucher_type, voucher_no: b.voucher_no, payment_term: b.payment_term, amount: Number(b.amount) })),
    })
    paymentForm.value = null
    await posted(got, papers.value)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Dialog v-model="show" :title="TITLES[f.kind]" size="2xl">
    <template #default>
      <div class="space-y-4">
        <div class="po-tabs w-full" role="group" aria-label="Kind of payment">
          <button
            v-for="(label, kind) in { Receive: 'Received', Pay: 'Paid', 'Internal Transfer': 'Moved' }"
            :key="kind"
            type="button"
            class="po-tab flex-1"
            :class="{ 'po-tab-active': f.kind === kind }"
            :aria-pressed="f.kind === kind"
            @click="turn(kind)"
          >
            {{ label }}
          </button>
        </div>
        <p class="text-[13px]" style="color: var(--po-muted)">{{ company }}, in {{ currency }}</p>

        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <template v-if="f.kind !== 'Internal Transfer'">
            <div>
              <label class="po-label" for="acc-pay-who">{{ f.kind === 'Pay' ? 'Paid to' : 'Received from' }}</label>
              <select id="acc-pay-who" v-model="f.party_type" class="po-input" @change="f.party = null">
                <option value="Customer">A customer</option>
                <option value="Supplier">A supplier</option>
              </select>
            </div>
            <div>
              <label class="po-label" for="acc-pay-party">{{ f.party_type }}</label>
              <LinkField v-model="f.party" input-id="acc-pay-party" :doctype="f.party_type" />
            </div>
          </template>
          <div>
            <label class="po-label" for="acc-pay-amount">Amount</label>
            <input
              id="acc-pay-amount"
              v-model="f.amount"
              type="number"
              min="0"
              step="0.01"
              inputmode="decimal"
              class="po-input"
              @input="spread"
            />
          </div>
          <div>
            <label class="po-label" for="acc-pay-date">Date</label>
            <input id="acc-pay-date" v-model="f.date" type="date" :max="today()" class="po-input" />
          </div>
          <div>
            <label class="po-label" for="acc-pay-account">{{ f.kind === 'Receive' ? 'Received into' : 'Paid from' }}</label>
            <select id="acc-pay-account" v-model="f.account" class="po-input">
              <option value="">Choose…</option>
              <option v-for="a in choices.accounts" :key="a.name" :value="a.name">{{ a.account_name }} ({{ a.account_type }})</option>
            </select>
          </div>
          <div v-if="f.kind === 'Internal Transfer'">
            <label class="po-label" for="acc-pay-to">Moved to</label>
            <select id="acc-pay-to" v-model="f.to_account" class="po-input">
              <option value="">Choose…</option>
              <option v-for="a in choices.accounts" :key="a.name" :value="a.name">{{ a.account_name }} ({{ a.account_type }})</option>
            </select>
          </div>
          <div v-else>
            <label class="po-label" for="acc-pay-mode">Paid by</label>
            <select id="acc-pay-mode" v-model="f.mode" class="po-input">
              <option value="">Not given</option>
              <option v-for="m in choices.modes" :key="m.name" :value="m.name">{{ m.name }}</option>
            </select>
          </div>
          <div>
            <label class="po-label" for="acc-pay-ref">Slip, transfer or cheque number</label>
            <input id="acc-pay-ref" v-model="f.reference" class="po-input" maxlength="140" />
          </div>
          <div>
            <label class="po-label" for="acc-pay-note">Note</label>
            <input id="acc-pay-note" v-model="f.remarks" class="po-input" maxlength="500" />
          </div>
          <PaperTray id="acc-pay-paper" v-model="papers" class="sm:col-span-2" label="Photo of the slip, cheque or bill" :busy="busy" />
        </div>

        <div v-if="plans.length" class="acc-note">
          {{ f.party }} is paying for a home by instalments. An instalment is received in
          <router-link class="po-link" to="/prime-os/collections" @click="paymentForm = null">Collections</router-link>, so that it comes
          off the plan. It then shows here by itself.
        </div>

        <div v-if="f.party && f.kind !== 'Internal Transfer'">
          <div class="po-section-title !mb-1">What it settles</div>
          <p v-if="looking" class="text-sm" style="color: var(--po-muted)" role="status">Looking for open bills…</p>
          <p v-else-if="!bills.length" class="text-sm" style="color: var(--po-muted)">
            {{
              refund
                ? 'Money going back settles no bill. It goes on their account.'
                : 'No open bills. The payment is kept on their account and can be set against a bill later.'
            }}
          </p>
          <template v-else>
            <div v-for="b in bills" :key="b.voucher_no + (b.payment_term || '')" class="acc-alloc">
              <div class="min-w-0 text-sm">
                <div class="truncate font-semibold" style="color: var(--po-ink)">{{ b.voucher_no }}</div>
                <div class="text-xs" style="color: var(--po-muted)">
                  {{ money(b.outstanding) }} open · due {{ day(b.due || b.date) }}
                </div>
              </div>
              <input
                v-model="b.amount"
                type="number"
                min="0"
                step="0.01"
                inputmode="decimal"
                class="po-input text-right"
                :aria-label="`Amount against ${b.voucher_no}`"
              />
            </div>
            <p class="text-[13px]" :class="left < 0 ? 'acc-neg' : ''" style="color: var(--po-muted)">
              {{ left < 0 ? `${money(-left)} more than the payment` : left > 0 ? `${money(left)} stays on their account` : 'All of it is set against bills' }}
            </p>
          </template>
        </div>
        <div v-if="error" class="acc-error" role="alert">{{ error }}</div>
        <p v-else-if="problem" class="text-[13px]" style="color: var(--po-muted)">{{ problem }}</p>
      </div>
    </template>
    <template #actions>
      <DialogActions confirm-label="Post payment" :busy="busy" :disabled="!!problem" @cancel="show = false" @confirm="save" />
    </template>
  </Dialog>
</template>
