<script setup lang="ts">
import { watch } from 'vue'
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { activeCompany, allCompaniesSubtitle } from '../companyStore'

const summary = createResource({
  url: 'primeos.prime_os.finance_report.group_summary',
  params: { company: activeCompany.value },
  auto: true,
})

watch(activeCompany, (company) => {
  summary.fetch({ company })
})

function money(value: number | string | null | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}

const agingBuckets: Array<{ key: 'Current' | '1-30' | '31-60' | '61-90' | '90+'; label: string }> = [
  { key: 'Current', label: 'Current' },
  { key: '1-30', label: '1–30 days' },
  { key: '31-60', label: '31–60 days' },
  { key: '61-90', label: '61–90 days' },
  { key: '90+', label: '90+ days' },
]

function maxAging(aging: Record<string, number> | undefined) {
  if (!aging) return 1
  return Math.max(1, ...Object.values(aging))
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Finance</h2>
    <p class="mb-4 text-sm text-gray-500">
      {{ activeCompany ? activeCompany : allCompaniesSubtitle }} ·
      {{ summary.data?.fiscal_year ? `FY ${summary.data.fiscal_year}` : '' }} · live from the real
      General Ledger (DATABASE_ARCHITECTURE.md §10).
    </p>

    <div v-if="summary.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="summary.error" class="text-sm text-red-600">
      Could not load Finance: {{ (summary.error as any)?.messages?.[0] || (summary.error as any)?.message }}
    </div>
    <template v-else-if="summary.data">
      <div class="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Revenue YTD</div>
          <div class="mt-1 text-xl font-semibold text-gray-900">{{ money(summary.data.revenue_ytd) }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Expenses YTD</div>
          <div class="mt-1 text-xl font-semibold text-gray-700">{{ money(summary.data.expenses_ytd) }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Net Profit YTD</div>
          <div
            class="mt-1 text-xl font-semibold"
            :class="summary.data.net_profit_ytd >= 0 ? 'text-green-700' : 'text-red-700'"
          >
            {{ money(summary.data.net_profit_ytd) }}
          </div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Accounts Receivable</div>
          <div class="mt-1 text-xl font-semibold text-blue-700">{{ money(summary.data.accounts_receivable) }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Cash Position</div>
          <div class="mt-1 text-xl font-semibold text-gray-900">{{ money(summary.data.cash_position) }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Overdue Payables</div>
          <div class="mt-1 text-xl font-semibold text-red-700">{{ money(summary.data.overdue_payables) }}</div>
        </div>
      </div>

      <div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div v-if="summary.data.revenue_by_company" class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="mb-3 text-xs uppercase tracking-wide text-gray-500">Revenue by Company</div>
          <ul class="space-y-2">
            <li v-for="row in summary.data.revenue_by_company" :key="row.company" class="text-sm">
              <div class="mb-1 flex items-center justify-between">
                <span class="text-gray-700">{{ row.company }}</span>
                <span v-if="row.has_activity" class="font-medium text-gray-900">{{ money(row.revenue) }}</span>
                <span v-else class="text-xs text-gray-400">No activity yet</span>
              </div>
              <div v-if="row.has_activity" class="h-2 rounded bg-gray-100">
                <div
                  class="h-2 rounded bg-blue-600"
                  :style="{
                    width:
                      Math.max(
                        2,
                        (100 * row.revenue) /
                          Math.max(1, ...summary.data.revenue_by_company.filter((r: any) => r.has_activity).map((r: any) => r.revenue)),
                      ) + '%',
                  }"
                />
              </div>
            </li>
          </ul>
        </div>

        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="mb-3 text-xs uppercase tracking-wide text-gray-500">Accounts Receivable Aging</div>
          <ul class="space-y-2">
            <li v-for="bucket in agingBuckets" :key="bucket.key" class="text-sm">
              <div class="mb-1 flex items-center justify-between">
                <span class="text-gray-700">{{ bucket.label }}</span>
                <span class="font-medium text-gray-900">{{ money(summary.data.ar_aging[bucket.key]) }}</span>
              </div>
              <div class="h-2 rounded bg-gray-100">
                <div
                  class="h-2 rounded"
                  :class="bucket.key === 'Current' ? 'bg-green-600' : bucket.key === '90+' ? 'bg-red-600' : 'bg-amber-500'"
                  :style="{ width: Math.max(2, (100 * summary.data.ar_aging[bucket.key]) / maxAging(summary.data.ar_aging)) + '%' }"
                />
              </div>
            </li>
          </ul>
        </div>
      </div>

      <div class="mt-4 rounded-lg border border-gray-200 bg-white p-4">
        <div class="mb-3 text-xs uppercase tracking-wide text-gray-500">Recent Transactions</div>
        <div
          v-if="!summary.data.recent_transactions || summary.data.recent_transactions.length === 0"
          class="py-6 text-center text-sm text-gray-400"
        >
          No transactions recorded yet.
        </div>
        <table v-else class="w-full text-sm">
          <thead class="text-left text-xs uppercase tracking-wide text-gray-500">
            <tr>
              <th class="py-2 font-medium">Date</th>
              <th class="py-2 font-medium">Type</th>
              <th class="py-2 font-medium">Company</th>
              <th class="py-2 font-medium">Reference</th>
              <th class="py-2 text-right font-medium">Amount</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr v-for="row in summary.data.recent_transactions" :key="row.reference + row.type">
              <td class="py-2 text-gray-600">{{ row.date }}</td>
              <td class="py-2 text-gray-600">{{ row.type }}</td>
              <td class="py-2 text-gray-600">{{ row.company }}</td>
              <td class="py-2 font-medium text-gray-900">{{ row.reference }}</td>
              <td class="py-2 text-right text-gray-900">{{ money(row.amount) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </AppShell>
</template>
