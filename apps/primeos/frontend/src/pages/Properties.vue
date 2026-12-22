<script setup lang="ts">
import { computed } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const units = createListResource({
  doctype: 'Property Unit',
  fields: ['name', 'unit_code', 'project', 'company', 'unit_type', 'size_sqft', 'status', 'list_price'],
  orderBy: 'modified desc',
  pageLength: 20,
  auto: true,
})

const statusStyles: Record<string, string> = {
  Available: 'bg-green-100 text-green-700',
  Reserved: 'bg-amber-100 text-amber-700',
  Sold: 'bg-gray-200 text-gray-700',
}

const counts = computed(() => {
  const rows = units.data || []
  return {
    total: rows.length,
    available: rows.filter((r: any) => r.status === 'Available').length,
    reserved: rows.filter((r: any) => r.status === 'Reserved').length,
    sold: rows.filter((r: any) => r.status === 'Sold').length,
  }
})
</script>

<template>
  <AppShell>
    <h2 class="po-page-title">Property Inventory</h2>
    <p class="po-page-sub">
      Every unit, its price and its availability. A unit can only be reserved or sold once.
    </p>

    <div v-if="units.data" class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-building-2" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Units</div>
        <div class="po-kpi-value">{{ counts.total }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-house" aria-hidden="true" /></span>
        <div class="po-kpi-label">Available</div>
        <div class="po-kpi-value">{{ counts.available }}</div>
      </div>
      <div class="po-kpi po-tone-amber">
        <span class="po-kpi-icon"><span class="lucide-bookmark-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Reserved</div>
        <div class="po-kpi-value">{{ counts.reserved }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Sold</div>
        <div class="po-kpi-value">{{ counts.sold }}</div>
      </div>
    </div>

    <div v-if="units.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="units.error" class="po-alert">
      Could not load units: {{ units.error.messages?.[0] || units.error.message }}
    </div>
    <div
      v-else-if="!units.data || units.data.length === 0"
      class="po-empty"
    >
      No property units yet.
    </div>
    <table v-else class="po-table">
      <thead class="po-thead">
        <tr>
          <th class="px-4 py-2 font-medium">Unit</th>
          <th class="px-4 py-2 font-medium">Project</th>
          <th class="px-4 py-2 font-medium">Type</th>
          <th class="px-4 py-2 font-medium">Size (sqft)</th>
          <th class="px-4 py-2 font-medium">List Price</th>
          <th class="px-4 py-2 font-medium">Status</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="row in units.data" :key="row.name">
          <td class="px-4 py-3 font-medium text-gray-900">{{ row.unit_code }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.project }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.unit_type || '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.size_sqft != null ? Number(row.size_sqft).toLocaleString() : '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.list_price != null ? Number(row.list_price).toLocaleString(undefined, { maximumFractionDigits: 0 }) : '—' }}</td>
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
