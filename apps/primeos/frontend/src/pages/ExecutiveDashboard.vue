<script setup lang="ts">
import { watch } from 'vue'
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { activeCompany, allCompaniesSubtitle } from '../companyStore'

const summary = createResource({
  url: 'primeos.prime_os.dashboard.executive_summary',
  params: { company: activeCompany.value },
  auto: true,
})

watch(activeCompany, (company) => {
  summary.fetch({ company })
})

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Executive Dashboard</h2>
    <p class="mb-4 text-sm text-gray-500">
      {{ activeCompany ? activeCompany : allCompaniesSubtitle }} · live from the
      real backend.
    </p>

    <div v-if="summary.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="summary.error" class="text-sm text-red-600">
      Could not load dashboard: {{ (summary.error as any)?.messages?.[0] || (summary.error as any)?.message }}
    </div>
    <template v-else-if="summary.data">
      <div class="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-5">
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Projects</div>
          <div class="mt-1 text-xl font-semibold text-gray-900">{{ summary.data.total_projects }}</div>
          <div class="text-xs text-gray-400">{{ summary.data.active_projects }} active</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Available Units</div>
          <div class="mt-1 text-xl font-semibold text-green-700">{{ summary.data.units_available }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Reserved Units</div>
          <div class="mt-1 text-xl font-semibold text-amber-700">{{ summary.data.units_reserved }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Sold Units</div>
          <div class="mt-1 text-xl font-semibold text-gray-700">{{ summary.data.units_sold }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Unsold Inventory Value</div>
          <div class="mt-1 text-xl font-semibold text-gray-900">{{ money(summary.data.unsold_inventory_value) }}</div>
        </div>
      </div>

      <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Open Sales Pipeline Value</div>
          <div class="mt-1 text-xl font-semibold text-blue-700">{{ money(summary.data.sales_pipeline_value) }}</div>
          <p class="mt-1 text-xs text-gray-400">
            Sum of active Property Quotations (not yet rejected or expired).
          </p>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Signed Sales Value (Net)</div>
          <div class="mt-1 text-xl font-semibold text-green-700">{{ money(summary.data.signed_sales_value) }}</div>
          <p class="mt-1 text-xs text-gray-400">
            Sum of submitted Sales Agreements, net of discount.
          </p>
        </div>
      </div>
    </template>
  </AppShell>
</template>
