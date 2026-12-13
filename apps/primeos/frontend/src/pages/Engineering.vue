<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createListResource, createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const boqs = createListResource({
  doctype: 'BOQ',
  fields: ['name', 'project', 'company', 'status', 'total_amount', 'approved_by', 'approved_on'],
  orderBy: 'modified desc',
  pageLength: 50,
  auto: true,
})

const selected = ref<string | null>(null)

const detail = createResource({
  url: 'frappe.client.get',
  params: { doctype: 'BOQ', name: selected.value },
  auto: false,
})

watch(selected, (name) => {
  if (name) detail.fetch({ doctype: 'BOQ', name })
})

const totals = computed(() => {
  const rows = boqs.data || []
  return {
    count: rows.length,
    approved: rows.filter((b: any) => b.status === 'Approved').length,
    totalValue: rows.reduce((sum: number, b: any) => sum + (b.total_amount || 0), 0),
  }
})

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}

const statusColor: Record<string, string> = {
  Draft: 'bg-gray-100 text-gray-700',
  Approved: 'bg-green-100 text-green-700',
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Engineering &amp; QS</h2>
    <p class="mb-4 text-sm text-gray-500">
      Bills of Quantities, live from the backend — Phase 4. Approval is restricted to Finance
      Manager / Group CFO / System Manager, and items lock once Approved.
    </p>

    <div class="mb-4 grid grid-cols-3 gap-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">BOQs</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ totals.count }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Approved</div>
        <div class="mt-1 text-xl font-semibold text-green-700">{{ totals.approved }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Total Value</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ money(totals.totalValue) }}</div>
      </div>
    </div>

    <div
      v-if="!boqs.data || boqs.data.length === 0"
      class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
    >
      No BOQs yet — the Bill of Quantities workflow (auto-totals, approval gate, item lock on
      approval) is built and tested, waiting on real site estimates to be entered.
    </div>
    <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
      <div class="rounded-lg border border-gray-200 bg-white md:col-span-2">
        <table class="w-full text-sm">
          <thead class="border-b border-gray-200 bg-gray-50 text-left text-xs text-gray-500">
            <tr>
              <th class="px-4 py-2 font-medium">Project</th>
              <th class="px-4 py-2 font-medium">Company</th>
              <th class="px-4 py-2 font-medium">Status</th>
              <th class="px-4 py-2 font-medium">Total Amount</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr
              v-for="row in boqs.data"
              :key="row.name"
              class="cursor-pointer hover:bg-gray-50"
              :class="{ 'bg-blue-50': selected === row.name }"
              @click="selected = row.name"
            >
              <td class="px-4 py-2 text-gray-900">{{ row.project }}</td>
              <td class="px-4 py-2 text-gray-500">{{ row.company }}</td>
              <td class="px-4 py-2">
                <span
                  class="rounded-full px-2 py-0.5 text-xs font-medium"
                  :class="statusColor[row.status] || 'bg-gray-100 text-gray-700'"
                >
                  {{ row.status }}
                </span>
              </td>
              <td class="px-4 py-2 text-gray-900">{{ money(row.total_amount) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="rounded-lg border border-gray-200 bg-white p-4 md:col-span-1">
        <div v-if="!selected" class="text-sm text-gray-500">Select a BOQ to see its items.</div>
        <div v-else-if="detail.loading" class="text-sm text-gray-500">Loading…</div>
        <template v-else-if="detail.data">
          <div class="mb-1 text-sm font-medium text-gray-900">{{ detail.data.project }}</div>
          <div class="mb-3 text-xs text-gray-500">
            {{ detail.data.approved_by ? `Approved by ${detail.data.approved_by}` : 'Not yet approved' }}
          </div>
          <div class="mb-2 text-xs font-medium uppercase tracking-wide text-gray-500">Items</div>
          <table class="w-full text-sm">
            <tbody class="divide-y divide-gray-100">
              <tr v-for="(item, i) in detail.data.items" :key="i">
                <td class="py-1 pr-2 text-gray-900">{{ item.description }}</td>
                <td class="py-1 pr-2 text-gray-500">{{ item.quantity }} {{ item.uom || '' }}</td>
                <td class="py-1 text-right text-gray-700">{{ money(item.amount) }}</td>
              </tr>
              <tr v-if="!detail.data.items || detail.data.items.length === 0">
                <td class="py-1 text-gray-400">No items added yet.</td>
              </tr>
            </tbody>
          </table>
        </template>
      </div>
    </div>
  </AppShell>
</template>
