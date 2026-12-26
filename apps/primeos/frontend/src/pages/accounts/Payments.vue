<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import {
  KINDS,
  STATUS_STYLE,
  accounts,
  company,
  currency,
  day,
  money,
  openEntry,
  paymentForm,
  range,
  saveCsv,
  short,
  useReport,
} from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'

const route = useRoute()
const kind = ref('')
const status = ref(String(route.query.status || 'Current'))
const report = useReport('entries.payments', () => ({
  company: company.value,
  from_date: range.from,
  to_date: range.to,
  kind: kind.value,
  status: status.value,
}))
const d = computed(() => report.data)
const ours = (r: any) => (r.payment_type === 'Receive' ? r.paid_to : r.paid_from)
const who = (r: any) => (r.payment_type === 'Internal Transfer' ? `To ${short(r.paid_to)}` : r.party_name || r.party)
const TONE: Record<string, string> = {
  Receive: 'bg-green-100 text-green-700',
  Pay: 'bg-red-100 text-red-700',
  'Internal Transfer': 'bg-blue-100 text-blue-700',
}
function csv() {
  saveCsv(
    `Payments ${company.value} ${d.value.from} ${d.value.to}`,
    ['Number', 'Date', 'Kind', 'Customer or supplier', 'Account', 'Paid by', 'Reference', `Amount (${currency.value})`, 'Status', 'From Collections'],
    d.value.rows.map((r: any) => [
      r.name, r.posting_date, KINDS[r.payment_type], who(r), ours(r), r.mode_of_payment, r.reference_no, r.amount, r.status, r.plan ? 'Yes' : '',
    ]),
  )
}
</script>

<template>
  <div>
    <SectionHead
      title="Payments"
      sub="Money received, paid and moved. Instalments received in Collections are here too, marked, and count once."
      csv
      print
      :from="range.from"
      :to="range.to"
      :no-export="!d?.rows.length"
      @csv="csv"
    >
      <button v-if="accounts.can.pay" type="button" class="po-btn-primary" @click="paymentForm = { kind: 'Receive' }">
        <span class="lucide-plus size-4" aria-hidden="true" />Record a payment
      </button>
    </SectionHead>
    <FilterBar>
      <div>
        <label class="po-label" for="acc-kind">Kind</label>
        <select id="acc-kind" v-model="kind" class="po-input">
          <option value="">All</option>
          <option v-for="(label, k) in KINDS" :key="k" :value="k">{{ label }}</option>
        </select>
      </div>
      <div>
        <label class="po-label" for="acc-status">Status</label>
        <select id="acc-status" v-model="status" class="po-input">
          <option value="Current">Posted and drafts</option>
          <option value="Posted">Posted</option>
          <option value="Draft">Drafts</option>
          <option value="Cancelled">Cancelled</option>
        </select>
      </div>
    </FilterBar>
    <ReportState :report="report">
      <div class="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
        <div class="po-kpi po-tone-emerald">
          <span class="po-kpi-icon"><span class="lucide-arrow-down-left" aria-hidden="true" /></span>
          <div class="po-kpi-label">Received</div>
          <div class="po-kpi-value">{{ money(d.received) }}</div>
        </div>
        <div class="po-kpi po-tone-rose">
          <span class="po-kpi-icon"><span class="lucide-arrow-up-right" aria-hidden="true" /></span>
          <div class="po-kpi-label">Paid</div>
          <div class="po-kpi-value">{{ money(d.paid) }}</div>
        </div>
        <div class="po-kpi po-tone-sky">
          <span class="po-kpi-icon"><span class="lucide-arrow-left-right" aria-hidden="true" /></span>
          <div class="po-kpi-label">Moved between accounts</div>
          <div class="po-kpi-value">{{ money(d.moved) }}</div>
        </div>
      </div>
      <p v-if="d.limited" class="acc-note mb-3">Only the latest {{ d.rows.length }} are listed and added up. Choose fewer days to see the rest.</p>
      <div v-if="!d.rows.length" class="po-empty"><p>No payments in these dates.</p></div>
      <table v-else class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4">Payment</th>
            <th class="px-4">Date</th>
            <th class="px-4">Kind</th>
            <th class="px-4">Customer or supplier</th>
            <th class="px-4">Account</th>
            <th class="px-4">Paid by</th>
            <th class="px-4 text-right">Amount</th>
            <th class="px-4">Status</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in d.rows" :key="r.name">
            <td class="whitespace-nowrap px-4 py-2">
              <button type="button" class="acc-open font-semibold" @click="openEntry('Payment Entry', r.name)">{{ r.name }}</button><span v-if="r.files" class="acc-clip" :title="r.files === 1 ? '1 paper kept with it' : `${r.files} papers kept with it`"><span class="lucide-paperclip size-3.5" aria-hidden="true" /><span class="sr-only">Has papers</span></span>
            </td>
            <td class="whitespace-nowrap px-4 py-2">{{ day(r.posting_date) }}</td>
            <td class="px-4 py-2"><span class="po-pill" :class="TONE[r.payment_type]">{{ KINDS[r.payment_type] }}</span></td>
            <td class="px-4 py-2">
              <span>{{ who(r) }}<span v-if="r.plan" class="block text-xs" style="color: var(--po-muted)">From Collections</span></span>
            </td>
            <td class="px-4 py-2">{{ short(ours(r)) }}</td>
            <td class="px-4 py-2">{{ [r.mode_of_payment, r.reference_no].filter(Boolean).join(' · ') }}</td>
            <td class="acc-num px-4 py-2 font-semibold"><span>{{ money(r.amount) }}<span v-if="r.foreign" class="block text-xs font-normal" style="color: var(--po-muted)">{{ money(r.foreign.amount) }} {{ r.foreign.currency }}</span></span></td>
            <td class="px-4 py-2"><span class="po-pill" :class="STATUS_STYLE[r.status]">{{ r.status }}</span></td>
          </tr>
        </tbody>
      </table>
    </ReportState>
  </div>
</template>
