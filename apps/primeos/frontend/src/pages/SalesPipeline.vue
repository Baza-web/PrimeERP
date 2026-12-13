<script setup lang="ts">
import { computed } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const reservations = createListResource({
  doctype: 'Reservation',
  fields: ['name', 'property_unit', 'customer', 'sales_agent', 'reserved_on', 'expiry_date', 'status'],
  orderBy: 'modified desc',
  pageLength: 20,
  auto: true,
})

const agreements = createListResource({
  doctype: 'Sales Agreement',
  fields: ['name', 'property_unit', 'customer', 'sale_price', 'discount_amount', 'agreement_date', 'docstatus'],
  orderBy: 'modified desc',
  pageLength: 20,
  auto: true,
})

const reservationStatusStyles: Record<string, string> = {
  Active: 'bg-amber-100 text-amber-700',
  Converted: 'bg-green-100 text-green-700',
  Expired: 'bg-gray-200 text-gray-700',
  Cancelled: 'bg-red-100 text-red-700',
}

const agreementStatusLabel: Record<number, string> = {
  0: 'Draft',
  1: 'Signed',
  2: 'Cancelled',
}
const agreementStatusStyles: Record<number, string> = {
  0: 'bg-gray-100 text-gray-700',
  1: 'bg-green-100 text-green-700',
  2: 'bg-red-100 text-red-700',
}

const activeReservations = computed(
  () => (reservations.data || []).filter((r: any) => r.status === 'Active').length,
)
const signedAgreements = computed(
  () => (agreements.data || []).filter((a: any) => a.docstatus === 1).length,
)
const signedValue = computed(() =>
  (agreements.data || [])
    .filter((a: any) => a.docstatus === 1)
    .reduce((sum: number, a: any) => sum + (Number(a.sale_price) || 0) - (Number(a.discount_amount) || 0), 0),
)

function money(value: number) {
  return value.toLocaleString(undefined, { maximumFractionDigits: 0 })
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Sales Pipeline</h2>
    <p class="mb-4 text-sm text-gray-500">
      Live from the real backend — reservations and signed agreements, Phase 3.
    </p>

    <div class="mb-6 grid grid-cols-3 gap-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Active Reservations</div>
        <div class="mt-1 text-xl font-semibold text-amber-700">{{ activeReservations }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Signed Agreements</div>
        <div class="mt-1 text-xl font-semibold text-green-700">{{ signedAgreements }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Signed Value (Net)</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ money(signedValue) }}</div>
      </div>
    </div>

    <section class="mb-8">
      <h3 class="mb-2 text-sm font-medium text-gray-700">Reservations</h3>
      <div v-if="reservations.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="reservations.error" class="text-sm text-red-600">
        Could not load reservations: {{ reservations.error.messages?.[0] || reservations.error.message }}
      </div>
      <div
        v-else-if="!reservations.data || reservations.data.length === 0"
        class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
      >
        No reservations yet — the atomic reserve/release/convert flow is built and tested,
        waiting on a real booking.
      </div>
      <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
        <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
          <tr>
            <th class="px-4 py-2 font-medium">Unit</th>
            <th class="px-4 py-2 font-medium">Customer</th>
            <th class="px-4 py-2 font-medium">Agent</th>
            <th class="px-4 py-2 font-medium">Reserved</th>
            <th class="px-4 py-2 font-medium">Expires</th>
            <th class="px-4 py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in reservations.data" :key="row.name">
            <td class="px-4 py-3 font-medium text-gray-900">{{ row.property_unit }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.customer }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.sales_agent || '—' }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.reserved_on }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.expiry_date }}</td>
            <td class="px-4 py-3">
              <span
                class="rounded-full px-2 py-0.5 text-xs"
                :class="reservationStatusStyles[row.status] || 'bg-gray-100 text-gray-700'"
                >{{ row.status }}</span
              >
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <section>
      <h3 class="mb-2 text-sm font-medium text-gray-700">Sales Agreements</h3>
      <div v-if="agreements.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="agreements.error" class="text-sm text-red-600">
        Could not load agreements: {{ agreements.error.messages?.[0] || agreements.error.message }}
      </div>
      <div
        v-else-if="!agreements.data || agreements.data.length === 0"
        class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
      >
        No signed agreements yet — the sign/cancel flow (unit sold, commission created) is
        built and tested, waiting on a real sale.
      </div>
      <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
        <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
          <tr>
            <th class="px-4 py-2 font-medium">Unit</th>
            <th class="px-4 py-2 font-medium">Customer</th>
            <th class="px-4 py-2 font-medium">Sale Price</th>
            <th class="px-4 py-2 font-medium">Discount</th>
            <th class="px-4 py-2 font-medium">Date</th>
            <th class="px-4 py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in agreements.data" :key="row.name">
            <td class="px-4 py-3 font-medium text-gray-900">{{ row.property_unit }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.customer }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.sale_price }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.discount_amount || '—' }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.agreement_date }}</td>
            <td class="px-4 py-3">
              <span
                class="rounded-full px-2 py-0.5 text-xs"
                :class="agreementStatusStyles[row.docstatus] || 'bg-gray-100 text-gray-700'"
                >{{ agreementStatusLabel[row.docstatus] || row.docstatus }}</span
              >
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </AppShell>
</template>
