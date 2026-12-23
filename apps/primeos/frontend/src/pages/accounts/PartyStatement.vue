<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { amount, company, currency, day, money, openEntry, range, saveCsv, useReport } from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import LinkField from '../../components/LinkField.vue'

const route = useRoute()
const router = useRouter()
const f = reactive({ party_type: 'Customer', party: null as string | null })
watch(
  () => route.query,
  (q) => {
    if (!route.path.endsWith('/statements')) return
    f.party_type = q.party_type === 'Supplier' ? 'Supplier' : 'Customer'
    f.party = (q.party as string) || null
  },
  { immediate: true },
)
const put = (party_type: string, party: string | null) => router.replace({ query: { party_type, ...(party ? { party } : {}) } })
const report = useReport('reports.party_statement', () =>
  f.party ? { company: company.value, party_type: f.party_type, party: f.party, from_date: range.from, to_date: range.to } : null,
)
const d = computed(() => report.data)
const customer = computed(() => f.party_type === 'Customer')
// what adds to the account is a bill; what takes off it is a payment or a credit
const billed = (r: any) => (customer.value ? r.debit : r.credit)
const paid = (r: any) => (customer.value ? r.credit : r.debit)
const WORDS: Record<string, string> = {
  'Sales Invoice': 'Invoice',
  'Purchase Invoice': 'Bill',
  'Payment Entry': 'Payment',
  'Journal Entry': 'Adjustment',
}
function csv() {
  saveCsv(
    `Statement ${d.value.name} ${d.value.from} ${d.value.to}`,
    ['Date', 'Kind', 'Number', 'Details', 'Billed', 'Paid', `Balance (${currency.value})`],
    [
      [d.value.from, 'Balance at the start', '', '', '', '', d.value.opening],
      ...d.value.rows.map((r: any) => [r.date, WORDS[r.voucher_type] || r.voucher_type, r.voucher_no, r.remarks, billed(r), paid(r), r.balance]),
      [d.value.to, 'Balance at the end', '', '', '', '', d.value.closing],
    ],
  )
}
</script>

<template>
  <div>
    <SectionHead
      :title="d ? `Statement: ${d.name}` : 'Statement of account'"
      sub="One customer’s or supplier’s account: each bill and payment, and what is left."
      csv print :from="range.from" :to="range.to" :no-export="!d" @csv="csv"
    />
    <FilterBar>
      <div>
        <label class="po-label" for="acc-st-side">For a</label>
        <select id="acc-st-side" class="po-input" :value="f.party_type" @change="put(($event.target as HTMLSelectElement).value, null)">
          <option value="Customer">Customer</option>
          <option value="Supplier">Supplier</option>
        </select>
      </div>
      <div>
        <label class="po-label" for="acc-st-party">{{ f.party_type }}</label>
        <LinkField input-id="acc-st-party" :model-value="f.party" :doctype="f.party_type" @update:model-value="put(f.party_type, $event)" />
      </div>
    </FilterBar>
    <div v-if="!f.party" class="po-empty"><p>Choose a {{ f.party_type.toLowerCase() }} to see their account.</p></div>
    <ReportState v-else :report="report">
      <div class="mb-4 acc-pair grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-3">
        <div class="po-kpi po-tone-slate"><div class="po-kpi-label">At the start</div><div class="po-kpi-value">{{ money(d.opening) }}</div></div>
        <div class="po-kpi po-tone-indigo">
          <div class="po-kpi-label">At the end</div>
          <div class="po-kpi-value">{{ money(d.closing) }}</div>
          <div class="po-kpi-hint">{{ d.closing > 0 ? (customer ? 'they owe us' : 'we owe them') : d.closing < 0 ? 'paid ahead' : 'settled' }}</div>
        </div>
        <div class="po-kpi col-span-2 lg:col-span-1" :class="d.ageing?.late ? 'po-tone-rose' : 'po-tone-emerald'">
          <div class="po-kpi-label">Of that, past due</div>
          <div class="po-kpi-value">{{ money(d.ageing?.late || 0) }}</div>
        </div>
      </div>
      <div v-if="!d.rows.length" class="po-empty"><p>No bills or payments in these dates.</p></div>
      <table v-else class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4">Entry</th>
            <th class="px-4">Date</th>
            <th class="px-4">Kind</th>
            <th class="px-4">Details</th>
            <th class="px-4 text-right">Billed</th>
            <th class="px-4 text-right">Paid</th>
            <th class="px-4 text-right">Balance</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, i) in d.rows" :key="i">
            <td class="whitespace-nowrap px-4 py-2"><button type="button" class="acc-open font-semibold" @click="openEntry(r.voucher_type, r.voucher_no)">{{ r.voucher_no }}</button></td>
            <td class="whitespace-nowrap px-4 py-2">{{ day(r.date) }}</td>
            <td class="px-4 py-2">{{ WORDS[r.voucher_type] || r.voucher_type }}</td>
            <td class="px-4 py-2" ><span v-if="r.remarks" class="line-clamp-2 max-w-md">{{ r.remarks }}</span></td>
            <td class="acc-num px-4 py-2" v-text="amount(billed(r))" />
            <td class="acc-num px-4 py-2" v-text="amount(paid(r))" />
            <td class="acc-num px-4 py-2 font-semibold">{{ money(r.balance) }}</td>
          </tr>
        </tbody>
      </table>
    </ReportState>
  </div>
</template>
