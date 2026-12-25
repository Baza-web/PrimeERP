<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { call, createResource, createListResource, Dialog, toast } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DialogActions from '../components/DialogActions.vue'
import PaymentReminders from '../components/PaymentReminders.vue'
import { errorMessage } from '../docActions'

type Tab = 'commitments' | 'reminders' | 'overdue' | 'builder'
const tabs: { key: Tab; label: string }[] = [
  { key: 'commitments', label: 'Commitments' },
  { key: 'reminders', label: 'Reminders' },
  { key: 'overdue', label: 'Pending / Overdue' },
  { key: 'builder', label: 'Builder' },
]
const route = useRoute()
const router = useRouter()
const asked = () => tabs.find((t) => t.key === route.query.tab)?.key
const activeTab = ref<Tab>(asked() || 'commitments')
// a link to one of the tabs works from this page too (the bell, the panel)
watch(() => route.query.tab, () => asked() && (activeTab.value = asked()!))
function show(key: Tab) {
  activeTab.value = key
  router.replace({ query: { ...route.query, tab: key } })
}
const reminders = ref<InstanceType<typeof PaymentReminders> | null>(null)

const commitments = createResource({
  url: 'primeos.prime_os.collections_report.monthly_commitments',
  auto: true,
})

const pending = createResource({
  url: 'primeos.prime_os.collections_report.pending',
  auto: true,
})

const templates = createListResource({
  doctype: 'Payment Plan Template',
  fields: ['name', 'template_name', 'project', 'is_default'],
  orderBy: 'modified desc',
  pageLength: 20,
  auto: true,
})

const statusStyles: Record<string, string> = {
  Pending: 'bg-gray-100 text-gray-700',
  Overdue: 'bg-red-100 text-red-700',
  'Partially Paid': 'bg-amber-100 text-amber-700',
  Paid: 'bg-green-100 text-green-700',
}

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}

// Receiving money: who may, and the ways of paying, come from the server. The button shows only
// for a user who may record receipts; the server checks again on every receipt.
interface Mode {
  name: string
  type: string
}
const context = createResource({ url: 'primeos.prime_os.collections.receive_context', auto: true })
const canReceive = computed(() => !!context.data?.can_receive)
const modes = computed<Mode[]>(() => context.data?.modes || [])

// In the receipt dialog cents matter: "1,001 left" must not hide 1,000.50.
function exact(value: number | string | undefined) {
  return Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}

function today() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

const receive = reactive({
  open: false,
  busy: false,
  error: '',
  row: null as any,
  amount: 0 as number | string,
  mode: '',
  date: today(),
  reference: '',
  referenceDate: today(),
})
const receiveMode = computed(() => modes.value.find((m) => m.name === receive.mode))
// A bank transfer or cheque is traced by its number. Cash usually has none, but a number may
// still be given (and the server asks for one when the cash is banked straight away).
const needsReference = computed(() => !!receiveMode.value && receiveMode.value.type !== 'Cash')
const receiveProblem = computed(() => {
  const amount = Number(receive.amount)
  if (!receive.row) return ''
  if (!(amount > 0)) return 'Enter the amount received.'
  if (amount > Number(receive.row.outstanding) + 0.005)
    return `That is more than this instalment has left to pay (${exact(receive.row.outstanding)}).`
  if (!receive.mode) return 'Choose how it was paid.'
  if (!receive.date || receive.date > today()) return 'Give the day it was received (not in the future).'
  if (needsReference.value && !receive.reference.trim()) return 'Give the transfer or cheque number.'
  return ''
})

function openReceive(row: any) {
  if (receive.busy) return
  Object.assign(receive, {
    open: true,
    busy: false,
    error: '',
    row,
    amount: Math.round(Number(row.outstanding) * 100) / 100,
    mode: modes.value.length === 1 ? modes.value[0].name : '',
    date: today(),
    reference: '',
    referenceDate: today(),
  })
}

async function saveReceive() {
  if (receive.busy || receiveProblem.value) return
  receive.busy = true
  receive.error = ''
  try {
    const got = await call('primeos.prime_os.collections.receive_payment', {
      plan: receive.row.plan,
      installment_row: receive.row.row_name,
      amount: Number(receive.amount),
      mode_of_payment: receive.mode,
      posting_date: receive.date,
      reference_no: receive.reference.trim() || null,
      reference_date: receive.reference.trim() ? receive.referenceDate : null,
    })
    toast.success(
      got.outstanding > 0.005
        ? `Receipt ${got.payment_entry} recorded. ${exact(got.outstanding)} still to pay on this instalment.`
        : `Receipt ${got.payment_entry} recorded. This instalment is paid.`,
    )
    receive.open = false
    pending.reload()
    commitments.reload()
    reminders.value?.load()
  } catch (e) {
    receive.error = errorMessage(e)
  } finally {
    receive.busy = false
  }
}
</script>

<template>
  <AppShell>
    <h2 class="po-page-title">Payment Plans &amp; Collections</h2>
    <p class="po-page-sub">
      What customers owe this period, what has been collected, and what is overdue.
    </p>

    <div class="po-tabs mb-5">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        class="po-tab"
        :class="activeTab === tab.key ? 'po-tab-active' : ''"
        @click="show(tab.key)"
      >
        {{ tab.label }}
      </button>
    </div>

    <section v-if="activeTab === 'commitments'">
      <div v-if="commitments.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="commitments.error" class="po-alert">
        Could not load: {{ (commitments.error as any)?.messages?.[0] || (commitments.error as any)?.message }}
      </div>
      <div v-else-if="commitments.data" class="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div class="po-kpi po-tone-indigo">
          <span class="po-kpi-icon"><span class="lucide-banknote" aria-hidden="true" /></span>
          <div class="po-kpi-label">Total Due</div>
          <div class="po-kpi-value">{{ money(commitments.data.total_due) }}</div>
        </div>
        <div class="po-kpi po-tone-emerald">
          <span class="po-kpi-icon"><span class="lucide-hand-coins" aria-hidden="true" /></span>
          <div class="po-kpi-label">Collected</div>
          <div class="po-kpi-value">{{ money(commitments.data.total_collected) }}</div>
        </div>
        <div class="po-kpi po-tone-rose">
          <span class="po-kpi-icon"><span class="lucide-hourglass" aria-hidden="true" /></span>
          <div class="po-kpi-label">Outstanding</div>
          <div class="po-kpi-value">{{ money(commitments.data.total_outstanding) }}</div>
        </div>
      </div>
      <p class="mt-2 text-xs text-gray-400">
        {{ commitments.data?.period_start }} to {{ commitments.data?.period_end }} —
        {{ commitments.data?.installment_count || 0 }} installment(s) due this period.
      </p>
    </section>

    <PaymentReminders v-else-if="activeTab === 'reminders'" ref="reminders" :can-receive="canReceive" @receive="openReceive" />

    <section v-else-if="activeTab === 'overdue'">
      <div v-if="pending.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="pending.error" class="po-alert">
        Could not load: {{ (pending.error as any)?.messages?.[0] || (pending.error as any)?.message }}
      </div>
      <div
        v-else-if="!pending.data || pending.data.length === 0"
        class="po-empty"
      >
        Nothing pending. Every installment is fully paid.
      </div>
      <table v-else class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Customer</th>
            <th class="px-4 py-2 font-medium">Unit</th>
            <th class="px-4 py-2 font-medium">Installment</th>
            <th class="px-4 py-2 font-medium">Due</th>
            <th class="px-4 py-2 font-medium">Outstanding</th>
            <th class="px-4 py-2 font-medium">Status</th>
            <th v-if="canReceive" class="px-4 py-2 font-medium"><span class="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in pending.data" :key="row.row_name">
            <td class="px-4 py-3 font-medium text-gray-900">{{ row.customer }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.property_unit }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.period_label }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.due_date || '— (not yet resolved)' }}</td>
            <td class="px-4 py-3 text-gray-600">{{ money(row.outstanding) }}</td>
            <td class="px-4 py-3">
              <span
                class="po-pill"
                :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'"
                >{{ row.status }}</span
              >
              <span v-if="row.late && row.status !== 'Overdue'" class="po-pill ml-1 bg-red-100 text-red-700">Late</span>
            </td>
            <td v-if="canReceive" class="px-4 py-3 text-right" data-label="">
              <button v-if="Number(row.outstanding) > 0.005" type="button" class="po-btn-primary" @click="openReceive(row)">
                <span class="lucide-hand-coins" aria-hidden="true" /> Receive payment
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-else>
      <p class="mb-3 text-xs text-gray-500">
        Reusable installment templates — a Sale Payment Plan is created per sale by copying one
        of these, then freely edited for that customer (never changes the template itself).
      </p>
      <div v-if="templates.list.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="templates.list.error" class="po-alert">
        Could not load templates: {{ templates.list.error.messages?.[0] || templates.list.error.message }}
      </div>
      <div
        v-else-if="!templates.data || templates.data.length === 0"
        class="text-sm text-gray-500"
      >
        No templates yet.
      </div>
      <ul v-else class="divide-y divide-gray-200 po-card">
        <li
          v-for="row in templates.data"
          :key="row.name"
          class="flex items-center justify-between px-4 py-3"
        >
          <div>
            <div class="text-sm font-medium text-gray-900">{{ row.template_name }}</div>
            <div class="text-xs text-gray-500">{{ row.project || 'Group-wide default' }}</div>
          </div>
          <span
            v-if="row.is_default"
            class="po-pill bg-violet-100 text-violet-700"
            >Default</span
          >
        </li>
      </ul>
    </section>

    <Dialog v-model="receive.open" title="Receive payment">
      <template #default>
        <div v-if="receive.row" class="space-y-4">
          <div class="rounded-lg bg-gray-50 px-3 py-2 text-sm text-gray-700">
            <div class="font-medium text-gray-900">{{ receive.row.customer }}</div>
            <div>
              {{ receive.row.property_unit }} · {{ receive.row.period_label || `Instalment ${receive.row.installment_no}` }}
            </div>
            <div class="mt-1 text-xs text-gray-500">
              {{ exact(receive.row.amount) }} due<span v-if="receive.row.due_date"> on {{ receive.row.due_date }}</span
              >, {{ exact(receive.row.paid_amount) }} paid, {{ exact(receive.row.outstanding) }} left.
            </div>
          </div>
          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label for="po-rc-amount" class="po-label">Amount received</label>
              <input id="po-rc-amount" v-model="receive.amount" type="number" min="0" step="0.01" inputmode="decimal" class="po-input" />
              <p class="mt-1 text-xs text-gray-500">Less than what is left is fine: the rest stays pending.</p>
            </div>
            <div>
              <label for="po-rc-date" class="po-label">Received on</label>
              <input id="po-rc-date" v-model="receive.date" type="date" :max="today()" class="po-input" />
            </div>
            <div>
              <label for="po-rc-mode" class="po-label">Paid by</label>
              <select id="po-rc-mode" v-model="receive.mode" class="po-input">
                <option value="" disabled>Choose…</option>
                <option v-for="m in modes" :key="m.name" :value="m.name">{{ m.name }}</option>
              </select>
              <p v-if="!modes.length" class="mt-1 text-xs font-medium text-amber-700">
                No ways of paying are set up yet. Ask the accounts team to add them (Mode of Payment).
              </p>
            </div>
            <template v-if="receive.mode">
              <div>
                <label for="po-rc-ref" class="po-label">{{
                  needsReference ? 'Transfer or cheque number' : 'Receipt number (if any)'
                }}</label>
                <input id="po-rc-ref" v-model="receive.reference" type="text" class="po-input" autocomplete="off" />
              </div>
              <div v-if="needsReference || receive.reference.trim()">
                <label for="po-rc-refdate" class="po-label">Dated</label>
                <input id="po-rc-refdate" v-model="receive.referenceDate" type="date" class="po-input" />
              </div>
            </template>
          </div>
          <p class="text-xs text-gray-500">
            This posts a receipt to the accounts straight away. To undo one, the accounts team cancels the receipt.
          </p>
          <p v-if="receive.error" class="po-alert" role="alert">{{ receive.error }}</p>
          <p v-else-if="receiveProblem" class="text-xs font-medium text-red-700" role="alert">{{ receiveProblem }}</p>
        </div>
      </template>
      <template #actions>
        <DialogActions
          confirm-label="Record receipt"
          :busy="receive.busy"
          :disabled="!!receiveProblem"
          @cancel="receive.open = false"
          @confirm="saveReceive"
        />
      </template>
    </Dialog>
  </AppShell>
</template>
