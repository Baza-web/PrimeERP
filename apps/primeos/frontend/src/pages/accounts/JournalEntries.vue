<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { STATUS_STYLE, accounts, company, currency, day, journalForm, money, openEntry, range, saveCsv, short, useReport } from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'

const route = useRoute()
const status = ref(String(route.query.status || 'Current'))
const report = useReport('entries.journals', () => ({
  company: company.value,
  from_date: range.from,
  to_date: range.to,
  status: status.value,
}))
const d = computed(() => report.data)
const list = (names: string[]) => names.map(short).join(', ')
function csv() {
  saveCsv(
    `Journal entries ${company.value} ${d.value.from} ${d.value.to}`,
    ['Number', 'Date', 'Kind', 'Debited', 'Credited', 'What for', `Amount (${currency.value})`, 'Status'],
    d.value.rows.map((r: any) => [r.name, r.posting_date, r.voucher_type, list(r.debits), list(r.credits), r.remarks, r.amount, r.status]),
  )
}
</script>

<template>
  <div>
    <SectionHead
      title="Journal entries"
      sub="Entries made by hand, with both sides shown. A draft counts in no figure until it is posted."
      csv
      print
      :from="range.from"
      :to="range.to"
      :no-export="!d?.rows.length"
      @csv="csv"
    >
      <button v-if="accounts.can.journal" type="button" class="po-btn" @click="journalForm = { kind: 'Opening Entry' }">Opening balances</button>
      <button v-if="accounts.can.journal" type="button" class="po-btn-primary" @click="journalForm = {}">
        <span class="lucide-plus size-4" aria-hidden="true" />New entry
      </button>
    </SectionHead>
    <FilterBar>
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
    <ReportState :report="report" :empty="!d?.rows.length" says="No journal entries in these dates.">
      <p v-if="d.limited" class="acc-note mb-3">Only the latest {{ d.rows.length }} are listed. Choose fewer days to see the rest.</p>
      <table class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4">Entry</th>
            <th class="px-4">Date</th>
            <th class="px-4">Debited</th>
            <th class="px-4">Credited</th>
            <th class="px-4">What for</th>
            <th class="px-4 text-right">Amount</th>
            <th class="px-4">Status</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in d.rows" :key="r.name">
            <td class="whitespace-nowrap px-4 py-2">
              <button type="button" class="acc-open font-semibold" @click="openEntry('Journal Entry', r.name)">{{ r.name }}</button><span v-if="r.files" class="acc-clip" :title="r.files === 1 ? '1 paper kept with it' : `${r.files} papers kept with it`"><span class="lucide-paperclip size-3.5" aria-hidden="true" /><span class="sr-only">Has papers</span></span>
            </td>
            <td class="whitespace-nowrap px-4 py-2">{{ day(r.posting_date) }}</td>
            <td class="px-4 py-2">{{ list(r.debits) }}</td>
            <td class="px-4 py-2">{{ list(r.credits) }}</td>
            <td class="px-4 py-2"><span class="line-clamp-2">{{ r.remarks }}</span></td>
            <td class="acc-num px-4 py-2 font-semibold">{{ money(r.amount) }}</td>
            <td class="px-4 py-2"><span class="po-pill" :class="STATUS_STYLE[r.status]">{{ r.status }}</span></td>
          </tr>
        </tbody>
      </table>
    </ReportState>
  </div>
</template>
