<script setup lang="ts">
import { createListResource } from 'frappe-ui'
import AppHeader from '../components/AppHeader.vue'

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
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AppHeader />

    <main class="mx-auto max-w-4xl p-6">
      <h2 class="mb-1 text-base font-medium text-gray-900">Properties</h2>
      <p class="mb-4 text-sm text-gray-500">
        Live from the real backend — the property inventory, with the atomic
        reserve/sell guarantee built in Phase 3.
      </p>

      <div v-if="units.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="units.error" class="text-sm text-red-600">
        Could not load units: {{ units.error.messages?.[0] || units.error.message }}
      </div>
      <div
        v-else-if="!units.data || units.data.length === 0"
        class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
      >
        No property units yet.
      </div>
      <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
        <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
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
            <td class="px-4 py-3 text-gray-600">{{ row.size_sqft ?? '—' }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.list_price ?? '—' }}</td>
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
    </main>
  </div>
</template>
