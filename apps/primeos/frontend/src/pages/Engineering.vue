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
    <h2 class="po-page-title">Engineering &amp; QS</h2>
    <p class="po-page-sub">
      Bills of Quantities for each project. Only Finance Managers and the Group CFO can approve, and items lock once approved.
    </p>

    <div class="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-clipboard-list" aria-hidden="true" /></span>
        <div class="po-kpi-label">BOQs</div>
        <div class="po-kpi-value">{{ totals.count }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Approved</div>
        <div class="po-kpi-value">{{ totals.approved }}</div>
      </div>
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-banknote" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Value</div>
        <div class="po-kpi-value">{{ money(totals.totalValue) }}</div>
      </div>
    </div>

    <div
      v-if="!boqs.data || boqs.data.length === 0"
      class="po-empty"
    >
      No Bills of Quantities yet.
    </div>
    <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
      <div class="po-card md:col-span-2">
        <table class="w-full text-sm">
          <thead class="po-thead">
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
              class="cursor-pointer"
              :class="{ 'po-row-selected': selected === row.name }"
              @click="selected = row.name"
            >
              <td class="px-4 py-2 text-gray-900">{{ row.project }}</td>
              <td class="px-4 py-2 text-gray-500">{{ row.company }}</td>
              <td class="px-4 py-2">
                <span
                  class="po-pill"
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

      <div class="po-card p-4 md:col-span-1">
        <div v-if="!selected" class="text-sm text-gray-500">Select a BOQ to see its items.</div>
        <div v-else-if="detail.loading" class="text-sm text-gray-500">Loading…</div>
        <template v-else-if="detail.data">
          <div class="mb-1 text-sm font-medium text-gray-900">{{ detail.data.project }}</div>
          <div class="mb-3 text-xs text-gray-500">
            {{ detail.data.approved_by ? `Approved by ${detail.data.approved_by}` : 'Not yet approved' }}
          </div>
          <div class="po-section-title">Items</div>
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
