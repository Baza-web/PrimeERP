<script setup lang="ts">
import { computed, ref } from 'vue'
import { company, money, range, saveCsv, useReport } from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import StatementTable from '../../components/accounts/StatementTable.vue'

const by = ref('')
const report = useReport('reports.profit_and_loss', () => ({
  company: company.value,
  from_date: range.from,
  to_date: range.to,
  by: by.value,
}))
const d = computed(() => report.data)
const s = computed(() => d.value?.summary || {})
function csv() {
  saveCsv(
    `Profit and loss ${company.value} ${d.value.from} ${d.value.to}`,
    ['Account', ...d.value.periods.map((p: any) => `${p.label} (${d.value.currency})`)],
    d.value.rows.map((r: any) => [r.label, ...d.value.periods.map((p: any) => r.values[p.key])]),
  )
}
</script>

<template>
  <div>
    <SectionHead title="Profit and loss" sub="What was earned, what it cost, and what is left." csv print :from="range.from" :to="range.to" :no-export="!d?.rows.length" @csv="csv" />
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
    <ReportState :report="report" :empty="!d?.rows.length" says="No income or expenses in these dates.">
      <div class="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
        <div class="po-kpi po-tone-emerald"><div class="po-kpi-label">Income</div><div class="po-kpi-value">{{ money(s.income) }}</div></div>
        <div class="po-kpi po-tone-amber"><div class="po-kpi-label">Expenses</div><div class="po-kpi-value">{{ money(s.expense) }}</div></div>
        <div class="po-kpi" :class="s.profit < 0 ? 'po-tone-rose' : 'po-tone-indigo'">
          <div class="po-kpi-label">{{ s.profit < 0 ? 'Loss' : 'Profit' }}</div>
          <div class="po-kpi-value" :class="{ 'acc-neg': s.profit < 0 }">{{ money(s.profit) }}</div>
        </div>
      </div>
      <StatementTable :data="d" :from="d.from" :to="d.to" />
    </ReportState>
  </div>
</template>
