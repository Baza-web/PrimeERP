<script setup lang="ts">
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const parcels = createListResource({
  doctype: 'Land Parcel',
  fields: ['name', 'parcel_name', 'company', 'status', 'extent_perches', 'asking_price'],
  orderBy: 'modified desc',
  pageLength: 20,
  auto: true,
})

const statusStyles: Record<string, string> = {
  Prospecting: 'bg-gray-100 text-gray-700',
  'Due Diligence': 'bg-blue-100 text-blue-700',
  Negotiation: 'bg-amber-100 text-amber-700',
  'Agreement Signed': 'bg-violet-100 text-violet-700',
  Acquired: 'bg-green-100 text-green-700',
  Rejected: 'bg-red-100 text-red-700',
}
</script>

<template>
  <AppShell>
      <h2 class="po-page-title">Land Bank</h2>
      <p class="po-page-sub">
      Land being acquired, from first identification to title transfer.
    </p>

      <div v-if="parcels.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="parcels.error" class="po-alert">
        Could not load parcels: {{ parcels.error.messages?.[0] || parcels.error.message }}
      </div>
      <div
        v-else-if="!parcels.data || parcels.data.length === 0"
        class="po-empty"
      >
        No land parcels yet.
      </div>
      <table v-else class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Parcel</th>
            <th class="px-4 py-2 font-medium">Company</th>
            <th class="px-4 py-2 font-medium">Extent (Perches)</th>
            <th class="px-4 py-2 font-medium">Asking Price</th>
            <th class="px-4 py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in parcels.data" :key="row.name">
            <td class="px-4 py-3 font-medium text-gray-900">{{ row.parcel_name }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.company }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.extent_perches ?? '—' }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.asking_price ?? '—' }}</td>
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
