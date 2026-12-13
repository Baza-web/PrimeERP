<script setup lang="ts">
import { computed } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const handovers = createListResource({
  doctype: 'Property Handover',
  fields: [
    'name',
    'sales_agreement',
    'property_unit',
    'customer',
    'company',
    'status',
    'scheduled_date',
    'handover_date',
    'keys_issued',
  ],
  orderBy: 'modified desc',
  pageLength: 50,
  auto: true,
})

const statusStyles: Record<string, string> = {
  Scheduled: 'bg-blue-100 text-blue-700',
  'Inspection Completed': 'bg-indigo-100 text-indigo-700',
  'Defects Pending': 'bg-amber-100 text-amber-700',
  'Ready for Handover': 'bg-teal-100 text-teal-700',
  'Handed Over': 'bg-green-100 text-green-700',
  'On Hold': 'bg-gray-200 text-gray-700',
}

const counts = computed(() => {
  const rows = handovers.data || []
  return {
    total: rows.length,
    pending: rows.filter((r: any) => r.status !== 'Handed Over' && r.status !== 'On Hold').length,
    defectsPending: rows.filter((r: any) => r.status === 'Defects Pending').length,
    handedOver: rows.filter((r: any) => r.status === 'Handed Over').length,
  }
})
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Property Handover</h2>
    <p class="mb-4 text-sm text-gray-500">
      Inspection, snag list and keys/certificate issuance for sold units — anchored on a signed
      Sales Agreement. A unit cannot be marked Handed Over while defects are still open.
    </p>

    <div v-if="handovers.data" class="mb-4 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Total Handovers</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ counts.total }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">In Progress</div>
        <div class="mt-1 text-xl font-semibold text-blue-700">{{ counts.pending }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Defects Pending</div>
        <div class="mt-1 text-xl font-semibold text-amber-700">{{ counts.defectsPending }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Handed Over</div>
        <div class="mt-1 text-xl font-semibold text-green-700">{{ counts.handedOver }}</div>
      </div>
    </div>

    <div v-if="handovers.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="handovers.error" class="text-sm text-red-600">
      Could not load handovers: {{ handovers.error.messages?.[0] || handovers.error.message }}
    </div>
    <div
      v-else-if="!handovers.data || handovers.data.length === 0"
      class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
    >
      No property handovers yet — units become eligible once their Sales Agreement is signed.
    </div>
    <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
      <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
        <tr>
          <th class="px-4 py-2 font-medium">Handover</th>
          <th class="px-4 py-2 font-medium">Unit</th>
          <th class="px-4 py-2 font-medium">Customer</th>
          <th class="px-4 py-2 font-medium">Scheduled</th>
          <th class="px-4 py-2 font-medium">Handed Over On</th>
          <th class="px-4 py-2 font-medium">Keys</th>
          <th class="px-4 py-2 font-medium">Status</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="row in handovers.data" :key="row.name">
          <td class="px-4 py-3 font-medium text-gray-900">{{ row.name }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.property_unit }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.customer }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.scheduled_date || '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.handover_date || '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.keys_issued ? 'Issued' : '—' }}</td>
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
  </AppShell>
</template>
