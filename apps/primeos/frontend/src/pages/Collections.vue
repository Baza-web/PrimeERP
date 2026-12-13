<script setup lang="ts">
import { createResource } from 'frappe-ui'
import AppHeader from '../components/AppHeader.vue'

const commitments = createResource({
  url: 'primeos.prime_os.collections_report.monthly_commitments',
  auto: true,
})

const pending = createResource({
  url: 'primeos.prime_os.collections_report.pending',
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
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AppHeader />

    <main class="mx-auto max-w-4xl p-6">
      <h2 class="mb-1 text-base font-medium text-gray-900">Collections</h2>
      <p class="mb-4 text-sm text-gray-500">
        Customer Collections — Monthly Commitments and Pending/Overdue installments, read live
        across every Sale Payment Plan (DATABASE_ARCHITECTURE.md §4).
      </p>

      <section class="mb-8">
        <h3 class="mb-2 text-sm font-medium text-gray-700">This Month's Commitments</h3>
        <div v-if="commitments.loading" class="text-sm text-gray-500">Loading…</div>
        <div v-else-if="commitments.error" class="text-sm text-red-600">
          Could not load: {{ commitments.error.messages?.[0] || commitments.error.message }}
        </div>
        <div v-else-if="commitments.data" class="grid grid-cols-3 gap-4">
          <div class="rounded-lg border border-gray-200 bg-white p-4">
            <div class="text-xs uppercase tracking-wide text-gray-500">Total Due</div>
            <div class="mt-1 text-xl font-semibold text-gray-900">{{ money(commitments.data.total_due) }}</div>
          </div>
          <div class="rounded-lg border border-gray-200 bg-white p-4">
            <div class="text-xs uppercase tracking-wide text-gray-500">Collected</div>
            <div class="mt-1 text-xl font-semibold text-green-700">{{ money(commitments.data.total_collected) }}</div>
          </div>
          <div class="rounded-lg border border-gray-200 bg-white p-4">
            <div class="text-xs uppercase tracking-wide text-gray-500">Outstanding</div>
            <div class="mt-1 text-xl font-semibold text-red-700">{{ money(commitments.data.total_outstanding) }}</div>
          </div>
        </div>
        <p class="mt-2 text-xs text-gray-400">
          {{ commitments.data?.period_start }} to {{ commitments.data?.period_end }} —
          {{ commitments.data?.installment_count || 0 }} installment(s) due this period.
        </p>
      </section>

      <section>
        <h3 class="mb-2 text-sm font-medium text-gray-700">Pending &amp; Overdue</h3>
        <div v-if="pending.loading" class="text-sm text-gray-500">Loading…</div>
        <div v-else-if="pending.error" class="text-sm text-red-600">
          Could not load: {{ pending.error.messages?.[0] || pending.error.message }}
        </div>
        <div
          v-else-if="!pending.data || pending.data.length === 0"
          class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
        >
          Nothing pending — every installment across all payment plans is fully paid.
        </div>
        <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
          <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
            <tr>
              <th class="px-4 py-2 font-medium">Customer</th>
              <th class="px-4 py-2 font-medium">Unit</th>
              <th class="px-4 py-2 font-medium">Installment</th>
              <th class="px-4 py-2 font-medium">Due</th>
              <th class="px-4 py-2 font-medium">Outstanding</th>
              <th class="px-4 py-2 font-medium">Status</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-200">
            <tr v-for="row in pending.data" :key="row.row_name">
              <td class="px-4 py-3 font-medium text-gray-900">{{ row.customer }}</td>
              <td class="px-4 py-3 text-gray-600">{{ row.property_unit }}</td>
              <td class="px-4 py-3 text-gray-600">{{ row.period_label }}</td>
              <td class="px-4 py-3 text-gray-600">{{ row.due_date || '— (milestone-based)' }}</td>
              <td class="px-4 py-3 text-gray-600">{{ money(row.outstanding) }}</td>
              <td class="px-4 py-3">
                <span
                  class="rounded-full px-2 py-0.5 text-xs"
                  :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'"
                  >{{ row.status }}</span
                >
              </td>
            </tr>
          </tbody>
        </table>
      </section>
    </main>
  </div>
</template>
