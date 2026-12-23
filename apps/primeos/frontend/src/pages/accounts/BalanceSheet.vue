<script setup lang="ts">
import { computed, ref } from 'vue'
import { company, day, money, saveCsv, today, useReport } from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import StatementTable from '../../components/accounts/StatementTable.vue'

const on = ref(today())
const report = useReport('reports.balance_sheet', () => ({ company: company.value, on: on.value }))
const d = computed(() => report.data)
const s = computed(() => d.value?.summary || {})
function csv() {
  saveCsv(
    `Balance sheet ${company.value} ${d.value.on}`,
    ['Account', `${day(d.value.on)} (${d.value.currency})`],
    d.value.rows.map((r: any) => [r.label, r.values[d.value.key]]),
  )
}
</script>

<template>
  <div>
    <SectionHead title="Balance sheet" sub="What the business owns, what it owes, and what is left for its owners, on one day." csv print :on="on" :no-export="!d?.rows.length" @csv="csv" />
    <FilterBar v-model:day="on" dates="day" />
    <ReportState :report="report" :empty="!d?.rows.length" says="Nothing is in the ledger up to this day.">
      <div class="mb-4 acc-pair grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <div class="po-kpi po-tone-sky"><div class="po-kpi-label">Owns</div><div class="po-kpi-value">{{ money(s.assets) }}</div></div>
        <div class="po-kpi po-tone-rose"><div class="po-kpi-label">Owes</div><div class="po-kpi-value">{{ money(s.liabilities) }}</div></div>
        <div class="po-kpi po-tone-violet"><div class="po-kpi-label">Owners’ capital</div><div class="po-kpi-value">{{ money(s.equity) }}</div></div>
        <div class="po-kpi po-tone-emerald">
          <div class="po-kpi-label">Profit not yet closed</div>
          <div class="po-kpi-value" :class="{ 'acc-neg': s.profit < 0 }">{{ money(s.profit) }}</div>
        </div>
      </div>
      <p class="mb-3 flex items-center gap-2 text-sm font-semibold" :class="d.balanced ? 'text-green-700' : 'acc-neg'">
        <span :class="d.balanced ? 'lucide-circle-check' : 'lucide-triangle-alert'" class="size-5" aria-hidden="true" />
        {{ d.balanced ? 'It balances: what is owned equals what is owed plus the owners’ share.' : 'The two sides differ. The health check shows why.' }}
      </p>
      <p v-if="d.note" class="acc-note mb-3">{{ d.note }}</p>
      <StatementTable :data="d" :from="d.from" :to="d.on" />
    </ReportState>
  </div>
</template>
