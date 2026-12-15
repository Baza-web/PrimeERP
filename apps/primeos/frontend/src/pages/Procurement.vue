<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createListResource, createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const orders = createListResource({
  doctype: 'Purchase Order',
  fields: [
    'name',
    'supplier',
    'supplier_name',
    'project',
    'company',
    'transaction_date',
    'schedule_date',
    'status',
    'per_received',
    'grand_total',
    'currency',
  ],
  filters: { company: ['not like', '_Test%'] },
  orderBy: 'transaction_date desc',
  pageLength: 50,
  auto: true,
})

const contractorFlags = createResource({
  url: 'frappe.client.get_list',
  params: {
    doctype: 'Supplier',
    filters: { is_contractor: 1 },
    fields: ['name', 'trade'],
    limit_page_length: 0,
  },
  auto: true,
})

const contractorTrade = computed(() => {
  const map: Record<string, string> = {}
  for (const row of contractorFlags.data || []) {
    map[row.name] = row.trade || 'Contractor'
  }
  return map
})

const selected = ref<string | null>(null)
const detail = createResource({
  url: 'frappe.client.get',
  params: { doctype: 'Purchase Order', name: selected.value },
  auto: false,
})
watch(selected, (name) => {
  if (name) detail.fetch({ doctype: 'Purchase Order', name })
})

const totals = computed(() => {
  const rows = orders.data || []
  return {
    count: rows.length,
    toReceive: rows.filter((r: any) => r.status === 'To Receive and Bill' || r.status === 'To Receive').length,
    totalValue: rows.reduce((sum: number, r: any) => sum + (r.grand_total || 0), 0),
  }
})

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}

const statusColor: Record<string, string> = {
  Draft: 'bg-gray-100 text-gray-700',
  'To Receive and Bill': 'bg-amber-100 text-amber-700',
  'To Receive': 'bg-amber-100 text-amber-700',
  'To Bill': 'bg-blue-100 text-blue-700',
  Completed: 'bg-green-100 text-green-700',
  Cancelled: 'bg-red-100 text-red-700',
  Closed: 'bg-gray-100 text-gray-700',
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Procurement</h2>
    <p class="mb-4 text-sm text-gray-500">
      Purchase Orders, live from ERPNext's own Buying module — no new doctype, since a
      construction material/contractor purchase is already a standard Purchase Order, scoped to
      its project via the native <code>project</code> field. A contractor-flagged Supplier shows
      its trade alongside its name (DATABASE_ARCHITECTURE.md §4a).
    </p>

    <div class="mb-4 grid grid-cols-3 gap-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Purchase Orders</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ totals.count }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">To Receive</div>
        <div class="mt-1 text-xl font-semibold text-amber-700">{{ totals.toReceive }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Total Value</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ money(totals.totalValue) }}</div>
      </div>
    </div>

    <div
      v-if="!orders.data || orders.data.length === 0"
      class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
    >
      No Purchase Orders yet — site material and contractor purchases will show here, scoped to
      their project, once the first order is raised.
    </div>
    <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
      <div class="rounded-lg border border-gray-200 bg-white md:col-span-2">
        <table class="w-full text-sm">
          <thead class="border-b border-gray-200 bg-gray-50 text-left text-xs text-gray-500">
            <tr>
              <th class="px-4 py-2 font-medium">Supplier</th>
              <th class="px-4 py-2 font-medium">Project</th>
              <th class="px-4 py-2 font-medium">Status</th>
              <th class="px-4 py-2 font-medium">Schedule Date</th>
              <th class="px-4 py-2 font-medium">Amount</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr
              v-for="row in orders.data"
              :key="row.name"
              class="cursor-pointer hover:bg-gray-50"
              :class="{ 'bg-blue-50': selected === row.name }"
              @click="selected = row.name"
            >
              <td class="px-4 py-2 text-gray-900">
                {{ row.supplier_name || row.supplier }}
                <span
                  v-if="contractorTrade[row.supplier]"
                  class="ml-1 rounded-full bg-violet-100 px-2 py-0.5 text-xs font-medium text-violet-700"
                >
                  {{ contractorTrade[row.supplier] }}
                </span>
              </td>
              <td class="px-4 py-2 text-gray-500">{{ row.project || '—' }}</td>
              <td class="px-4 py-2">
                <span
                  class="rounded-full px-2 py-0.5 text-xs font-medium"
                  :class="statusColor[row.status] || 'bg-gray-100 text-gray-700'"
                >
                  {{ row.status }}
                </span>
              </td>
              <td class="px-4 py-2 text-gray-500">{{ row.schedule_date || '—' }}</td>
              <td class="px-4 py-2 text-gray-900">{{ money(row.grand_total) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="rounded-lg border border-gray-200 bg-white p-4 md:col-span-1">
        <div v-if="!selected" class="text-sm text-gray-500">Select an order to see its items.</div>
        <div v-else-if="detail.loading" class="text-sm text-gray-500">Loading…</div>
        <template v-else-if="detail.data">
          <div class="mb-1 text-sm font-medium text-gray-900">
            {{ detail.data.supplier_name || detail.data.supplier }}
          </div>
          <div class="mb-3 text-xs text-gray-500">
            {{ detail.data.project ? `Project: ${detail.data.project}` : 'No project linked' }}
          </div>
          <div class="mb-2 text-xs font-medium uppercase tracking-wide text-gray-500">Items</div>
          <table class="w-full text-sm">
            <tbody class="divide-y divide-gray-100">
              <tr v-for="item in detail.data.items" :key="item.name">
                <td class="py-1 pr-2 text-gray-900">{{ item.item_name || item.item_code }}</td>
                <td class="py-1 pr-2 text-gray-500">{{ item.qty }} {{ item.uom || '' }}</td>
                <td class="py-1 text-right text-gray-700">{{ money(item.amount) }}</td>
              </tr>
              <tr v-if="!detail.data.items || detail.data.items.length === 0">
                <td class="py-1 text-gray-400">No items on this order.</td>
              </tr>
            </tbody>
          </table>
        </template>
      </div>
    </div>
  </AppShell>
</template>
