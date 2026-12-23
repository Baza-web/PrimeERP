<script setup lang="ts">
import { computed, ref } from 'vue'
import { company, ledgerLink, money, range, saveCsv, useReport } from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import StatementTable from '../../components/accounts/StatementTable.vue'

const by = ref('')
const report = useReport('reports.cash_flow', () => ({
  company: company.value,
  from_date: range.from,
  to_date: range.to,
  by: by.value,
}))
const d = computed(() => report.data)
function csv() {
  saveCsv(
    `Cash flow ${company.value} ${d.value.from} ${d.value.to}`,
    ['Line', ...d.value.periods.map((p: any) => `${p.label} (${d.value.currency})`)],
    d.value.rows.map((r: any) => [r.label, ...d.value.periods.map((p: any) => r.values[p.key])]),
  )
}
</script>

<template>
  <div>
    <SectionHead title="Cash flow" sub="How the profit became, or did not become, money in the bank." csv print :from="range.from" :to="range.to" :no-export="!d" @csv="csv">
      <router-link class="po-btn" :to="ledgerLink({ cash: 1 })">Every cash movement</router-link>
    </SectionHead>
    <FilterBar>
      <div>
        <label class="po-label" for="acc-by">Columns</label>
        <select id="acc-by" v-model="by" class="po-input">
          <option value="">One total</option>
          <option value="month">Each month</option>
          <option value="quarter">Each quarter</option>
        </select>
      </div>
    </FilterBar>
    <ReportState :report="report">
      <div class="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
        <div class="po-kpi po-tone-slate"><div class="po-kpi-label">Cash at the start</div><div class="po-kpi-value">{{ money(d.summary.opening) }}</div></div>
        <div class="po-kpi" :class="d.summary.change < 0 ? 'po-tone-rose' : 'po-tone-emerald'">
          <div class="po-kpi-label">Change</div>
          <div class="po-kpi-value" :class="{ 'acc-neg': d.summary.change < 0 }">{{ money(d.summary.change) }}</div>
        </div>
        <div class="po-kpi po-tone-indigo"><div class="po-kpi-label">Cash at the end</div><div class="po-kpi-value">{{ money(d.summary.closing) }}</div></div>
      </div>
      <StatementTable :data="d" :from="d.from" :to="d.to" />
    </ReportState>
  </div>
</template>
