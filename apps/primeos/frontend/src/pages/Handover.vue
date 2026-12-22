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
    <h2 class="po-page-title">Property Handover</h2>
    <p class="po-page-sub">
      Inspection, snag list, keys and certificates for sold units. A unit cannot be handed over while defects are open.
    </p>

    <div v-if="handovers.data" class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-key-round" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Handovers</div>
        <div class="po-kpi-value">{{ counts.total }}</div>
      </div>
      <div class="po-kpi po-tone-sky">
        <span class="po-kpi-icon"><span class="lucide-milestone" aria-hidden="true" /></span>
        <div class="po-kpi-label">In Progress</div>
        <div class="po-kpi-value">{{ counts.pending }}</div>
      </div>
      <div class="po-kpi po-tone-amber">
        <span class="po-kpi-icon"><span class="lucide-clock" aria-hidden="true" /></span>
        <div class="po-kpi-label">Defects Pending</div>
        <div class="po-kpi-value">{{ counts.defectsPending }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Handed Over</div>
        <div class="po-kpi-value">{{ counts.handedOver }}</div>
      </div>
    </div>

    <div v-if="handovers.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="handovers.error" class="po-alert">
      Could not load handovers: {{ handovers.error.messages?.[0] || handovers.error.message }}
    </div>
    <div
      v-else-if="!handovers.data || handovers.data.length === 0"
      class="po-empty"
    >
      No handovers yet. A unit can be handed over once its sales agreement is signed.
    </div>
    <table v-else class="po-table">
      <thead class="po-thead">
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
              class="po-pill"
              :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'"
              >{{ row.status }}</span
            >
          </td>
        </tr>
      </tbody>
    </table>
  </AppShell>
</template>
