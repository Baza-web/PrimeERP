<script setup lang="ts">
import { computed } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const issues = createListResource({
  doctype: 'Issue',
  fields: [
    'name',
    'subject',
    'customer',
    'customer_name',
    'prime_property_unit',
    'status',
    'priority',
    'issue_type',
    'company',
    'opening_date',
  ],
  orderBy: 'modified desc',
  pageLength: 50,
  auto: true,
})

const statusStyles: Record<string, string> = {
  Open: 'bg-red-100 text-red-700',
  Replied: 'bg-blue-100 text-blue-700',
  'On Hold': 'bg-amber-100 text-amber-700',
  Resolved: 'bg-green-100 text-green-700',
  Closed: 'bg-gray-200 text-gray-700',
}

const counts = computed(() => {
  const rows = issues.data || []
  return {
    total: rows.length,
    open: rows.filter((r: any) => r.status === 'Open').length,
    inProgress: rows.filter((r: any) => r.status === 'Replied' || r.status === 'On Hold').length,
    closed: rows.filter((r: any) => r.status === 'Resolved' || r.status === 'Closed').length,
  }
})
</script>

<template>
  <AppShell>
    <h2 class="po-page-title">Customer Service</h2>
    <p class="po-page-sub">
      Customer tickets, linked to the unit they concern.
    </p>

    <div v-if="issues.data" class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="po-kpi po-tone-rose">
        <span class="po-kpi-icon"><span class="lucide-life-buoy" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Tickets</div>
        <div class="po-kpi-value">{{ counts.total }}</div>
      </div>
      <div class="po-kpi po-tone-rose">
        <span class="po-kpi-icon"><span class="lucide-clock" aria-hidden="true" /></span>
        <div class="po-kpi-label">Open</div>
        <div class="po-kpi-value">{{ counts.open }}</div>
      </div>
      <div class="po-kpi po-tone-sky">
        <span class="po-kpi-icon"><span class="lucide-milestone" aria-hidden="true" /></span>
        <div class="po-kpi-label">In Progress</div>
        <div class="po-kpi-value">{{ counts.inProgress }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Resolved / Closed</div>
        <div class="po-kpi-value">{{ counts.closed }}</div>
      </div>
    </div>

    <div v-if="issues.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="issues.error" class="po-alert">
      Could not load tickets: {{ issues.error.messages?.[0] || issues.error.message }}
    </div>
    <div
      v-else-if="!issues.data || issues.data.length === 0"
      class="po-empty"
    >
      No customer service tickets yet.
    </div>
    <table v-else class="po-table">
      <thead class="po-thead">
        <tr>
          <th class="px-4 py-2 font-medium">Ticket</th>
          <th class="px-4 py-2 font-medium">Subject</th>
          <th class="px-4 py-2 font-medium">Customer</th>
          <th class="px-4 py-2 font-medium">Unit</th>
          <th class="px-4 py-2 font-medium">Priority</th>
          <th class="px-4 py-2 font-medium">Opened</th>
          <th class="px-4 py-2 font-medium">Status</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="row in issues.data" :key="row.name">
          <td class="px-4 py-3 font-medium text-gray-900">{{ row.name }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.subject }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.customer_name || row.customer || '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.prime_property_unit || '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.priority || '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.opening_date || '—' }}</td>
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
