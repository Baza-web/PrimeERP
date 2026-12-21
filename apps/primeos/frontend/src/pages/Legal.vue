<script setup lang="ts">
import { computed } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const contracts = createListResource({
  doctype: 'Contract',
  fields: [
    'name', 'party_type', 'party_name', 'company', 'status', 'fulfilment_status',
    'start_date', 'end_date', 'fulfilment_deadline', 'document_type', 'document_name',
  ],
  orderBy: 'modified desc',
  pageLength: 20,
  auto: true,
})

const statusStyles: Record<string, string> = {
  Unsigned: 'bg-gray-100 text-gray-700',
  Active: 'bg-green-100 text-green-700',
  Inactive: 'bg-gray-200 text-gray-600',
}

const fulfilmentStyles: Record<string, string> = {
  'N/A': 'text-gray-400',
  Unfulfilled: 'text-amber-700',
  'Partially Fulfilled': 'text-amber-700',
  Fulfilled: 'text-green-700',
  Lapsed: 'text-red-700',
}

const counts = computed(() => {
  const rows = contracts.data || []
  return {
    total: rows.length,
    active: rows.filter((r: any) => r.status === 'Active').length,
    unsigned: rows.filter((r: any) => r.status === 'Unsigned').length,
    lapsed: rows.filter((r: any) => r.fulfilment_status === 'Lapsed').length,
  }
})
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Legal</h2>
    <p class="mb-4 text-sm text-gray-500">
      Contracts and agreements — built on ERPNext's own Contract doctype, extended with
      Legal Officer access. Litigation and a standalone compliance calendar have no
      confirmed requirements yet and are not built here.
    </p>

    <div v-if="contracts.data" class="mb-4 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Total Contracts</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ counts.total }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Active</div>
        <div class="mt-1 text-xl font-semibold text-green-700">{{ counts.active }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Unsigned</div>
        <div class="mt-1 text-xl font-semibold text-gray-700">{{ counts.unsigned }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Lapsed</div>
        <div class="mt-1 text-xl font-semibold text-red-700">{{ counts.lapsed }}</div>
      </div>
    </div>

    <div v-if="contracts.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="contracts.error" class="text-sm text-red-600">
      Could not load contracts: {{ contracts.error.messages?.[0] || contracts.error.message }}
    </div>
    <div
      v-else-if="!contracts.data || contracts.data.length === 0"
      class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
    >
      No contracts yet.
    </div>
    <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
      <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
        <tr>
          <th class="px-4 py-2 font-medium">Party</th>
          <th class="px-4 py-2 font-medium">Company</th>
          <th class="px-4 py-2 font-medium">Linked To</th>
          <th class="px-4 py-2 font-medium">Status</th>
          <th class="px-4 py-2 font-medium">Fulfilment</th>
          <th class="px-4 py-2 font-medium">Start</th>
          <th class="px-4 py-2 font-medium">End / Deadline</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="row in contracts.data" :key="row.name">
          <td class="px-4 py-3 font-medium text-gray-900">
            {{ row.party_name }}
            <span class="block text-xs font-normal text-gray-400">{{ row.party_type }}</span>
          </td>
          <td class="px-4 py-3 text-gray-700">{{ row.company || '—' }}</td>
          <td class="px-4 py-3 text-gray-700">
            <span v-if="row.document_name">{{ row.document_type }}: {{ row.document_name }}</span>
            <span v-else class="text-gray-400">—</span>
          </td>
          <td class="px-4 py-3">
            <span class="rounded-full px-2 py-0.5 text-xs font-medium" :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'">
              {{ row.status }}
            </span>
          </td>
          <td class="px-4 py-3 text-xs font-medium" :class="fulfilmentStyles[row.fulfilment_status] || 'text-gray-500'">
            {{ row.fulfilment_status || 'N/A' }}
          </td>
          <td class="px-4 py-3 text-gray-700">{{ row.start_date || '—' }}</td>
          <td class="px-4 py-3 text-gray-700">{{ row.end_date || row.fulfilment_deadline || '—' }}</td>
        </tr>
      </tbody>
    </table>
  </AppShell>
</template>
