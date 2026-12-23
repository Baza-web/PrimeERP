<script setup lang="ts">
import { watch } from 'vue'
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { activeCompany, allCompaniesSubtitle, currencyOf } from '../companyStore'

const summary = createResource({
  url: 'primeos.prime_os.group_performance_report.summary',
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

function pct(value: number | null | undefined) {
  return value === null || value === undefined ? '—' : `${value}%`
}
</script>

<template>
  <AppShell>
    <h2 class="po-page-title">Group Performance Report</h2>
    <p class="po-page-sub">
      {{ activeCompany ? activeCompany : allCompaniesSubtitle }} · sales, collections, construction and workforce in one view. Nothing here is forecast.
    </p>

    <div v-if="summary.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="summary.error" class="po-alert">
      Could not load report: {{ (summary.error as any)?.messages?.[0] || (summary.error as any)?.message }}
    </div>
    <template v-else-if="summary.data">
      <div class="mb-6">
        <h3 class="po-section-title">Sales Pipeline Funnel</h3>
        <div class="grid grid-cols-2 gap-4 md:grid-cols-4">
          <div class="po-kpi po-tone-sky">
            <span class="po-kpi-icon"><span class="lucide-map-pin" aria-hidden="true" /></span>
            <div class="po-kpi-label">Site Visits</div>
            <div class="po-kpi-value">{{ summary.data.sales_funnel.site_visits }}</div>
          </div>
          <div class="po-kpi po-tone-indigo">
            <span class="po-kpi-icon"><span class="lucide-file-text" aria-hidden="true" /></span>
            <div class="po-kpi-label">Quotations</div>
            <div class="po-kpi-value">{{ summary.data.sales_funnel.quotations }}</div>
            <div class="text-xs text-gray-400">{{ pct(summary.data.sales_funnel.visit_to_quotation_percent) }} of visits</div>
          </div>
          <div class="po-kpi po-tone-amber">
            <span class="po-kpi-icon"><span class="lucide-bookmark-check" aria-hidden="true" /></span>
            <div class="po-kpi-label">Reservations</div>
            <div class="po-kpi-value">{{ summary.data.sales_funnel.reservations }}</div>
            <div class="text-xs text-gray-400">{{ pct(summary.data.sales_funnel.quotation_to_reservation_percent) }} of quotations</div>
          </div>
          <div class="po-kpi po-tone-emerald">
            <span class="po-kpi-icon"><span class="lucide-file-signature" aria-hidden="true" /></span>
            <div class="po-kpi-label">Signed Agreements</div>
            <div class="po-kpi-value">{{ summary.data.sales_funnel.signed_agreements }}</div>
            <div class="text-xs text-gray-400">{{ pct(summary.data.sales_funnel.reservation_to_agreement_percent) }} of reservations</div>
          </div>
        </div>
      </div>

      <div class="mb-6 grid grid-cols-1 gap-4 md:grid-cols-3">
        <div class="po-card p-4">
          <h3 class="po-section-title">Collections</h3>
          <div class="text-xs uppercase tracking-wide text-gray-500">Overdue Installments</div>
          <div class="mt-1 text-xl font-semibold text-red-700">{{ summary.data.collections.overdue_count }}</div>
          <div class="text-xs text-gray-400">{{ currencyOf(activeCompany) }} {{ money(summary.data.collections.overdue_amount) }} outstanding</div>
        </div>
        <div class="po-card p-4">
          <h3 class="po-section-title">Construction</h3>
          <div class="text-xs uppercase tracking-wide text-gray-500">Milestone Completion</div>
          <div class="mt-1 text-xl font-semibold text-gray-900">
            {{ pct(summary.data.construction.completion_percent) }}
          </div>
          <div class="text-xs text-gray-400">
            {{ summary.data.construction.completed_milestones }} / {{ summary.data.construction.total_milestones }} done ·
            <span :class="summary.data.construction.overdue_milestones > 0 ? 'text-red-600' : ''">
              {{ summary.data.construction.overdue_milestones }} overdue
            </span>
          </div>
        </div>
        <div class="po-card p-4">
          <h3 class="po-section-title">Workforce</h3>
          <div class="text-xs uppercase tracking-wide text-gray-500">Active Headcount</div>
          <div class="mt-1 text-xl font-semibold text-gray-900">{{ summary.data.headcount }}</div>
        </div>
      </div>
    </template>
  </AppShell>
</template>
