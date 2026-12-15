<script setup lang="ts">
import { computed } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const warehouses = createListResource({
  doctype: 'Warehouse',
  fields: ['name', 'warehouse_name', 'company', 'project', 'parent_warehouse', 'disabled'],
  filters: { is_group: 0, company: ['not like', '_Test%'] },
  orderBy: 'warehouse_name asc',
  pageLength: 100,
  auto: true,
})

const stockEntries = createListResource({
  doctype: 'Stock Entry',
  fields: [
    'name',
    'stock_entry_type',
    'posting_date',
    'from_warehouse',
    'to_warehouse',
    'project',
    'total_outgoing_value',
  ],
  filters: { company: ['not like', '_Test%'] },
  orderBy: 'posting_date desc',
  pageLength: 50,
  auto: true,
})

const totals = computed(() => {
  const rows = warehouses.data || []
  return {
    count: rows.length,
    projectStores: rows.filter((w: any) => w.project).length,
    movements: (stockEntries.data || []).length,
  }
})

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Inventory</h2>
    <p class="mb-4 text-sm text-gray-500">
      Site stores and stock movements, live from ERPNext's own Stock module — no new doctype. A
      project's site store is just a <code>Warehouse</code> with its <code>project</code> Custom
      Field set (DATABASE_ARCHITECTURE.md §4a); material receipts/issues are ERPNext's own
      <code>Stock Entry</code>.
    </p>

    <div class="mb-4 grid grid-cols-3 gap-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Warehouses</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ totals.count }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Project Site Stores</div>
        <div class="mt-1 text-xl font-semibold text-violet-700">{{ totals.projectStores }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Stock Movements</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ totals.movements }}</div>
      </div>
    </div>

    <div class="mb-2 text-xs font-medium uppercase tracking-wide text-gray-500">Warehouses</div>
    <div
      v-if="!warehouses.data || warehouses.data.length === 0"
      class="mb-4 rounded-lg border border-dashed border-gray-300 bg-white px-4 py-6 text-center text-sm text-gray-500"
    >
      No warehouses configured yet.
    </div>
    <div v-else class="mb-4 rounded-lg border border-gray-200 bg-white">
      <table class="w-full text-sm">
        <thead class="border-b border-gray-200 bg-gray-50 text-left text-xs text-gray-500">
          <tr>
            <th class="px-4 py-2 font-medium">Warehouse</th>
            <th class="px-4 py-2 font-medium">Company</th>
            <th class="px-4 py-2 font-medium">Project</th>
            <th class="px-4 py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-100">
          <tr v-for="row in warehouses.data" :key="row.name">
            <td class="px-4 py-2 text-gray-900">{{ row.warehouse_name }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.company || '—' }}</td>
            <td class="px-4 py-2 text-gray-500">
              <span
                v-if="row.project"
                class="rounded-full bg-violet-100 px-2 py-0.5 text-xs font-medium text-violet-700"
              >
                {{ row.project }}
              </span>
              <span v-else>—</span>
            </td>
            <td class="px-4 py-2">
              <span
                class="rounded-full px-2 py-0.5 text-xs font-medium"
                :class="row.disabled ? 'bg-gray-100 text-gray-700' : 'bg-green-100 text-green-700'"
              >
                {{ row.disabled ? 'Disabled' : 'Active' }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="mb-2 text-xs font-medium uppercase tracking-wide text-gray-500">Recent Stock Movements</div>
    <div
      v-if="!stockEntries.data || stockEntries.data.length === 0"
      class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
    >
      No stock entries yet — material receipts and issues against a project's site store will show
      here once recorded.
    </div>
    <div v-else class="rounded-lg border border-gray-200 bg-white">
      <table class="w-full text-sm">
        <thead class="border-b border-gray-200 bg-gray-50 text-left text-xs text-gray-500">
          <tr>
            <th class="px-4 py-2 font-medium">Type</th>
            <th class="px-4 py-2 font-medium">Date</th>
            <th class="px-4 py-2 font-medium">From</th>
            <th class="px-4 py-2 font-medium">To</th>
            <th class="px-4 py-2 font-medium">Project</th>
            <th class="px-4 py-2 font-medium">Value</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-100">
          <tr v-for="row in stockEntries.data" :key="row.name">
            <td class="px-4 py-2 text-gray-900">{{ row.stock_entry_type }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.posting_date }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.from_warehouse || '—' }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.to_warehouse || '—' }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.project || '—' }}</td>
            <td class="px-4 py-2 text-gray-900">{{ money(row.total_outgoing_value) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </AppShell>
</template>
