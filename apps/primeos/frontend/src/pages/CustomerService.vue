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
    <h2 class="mb-1 text-base font-medium text-gray-900">Customer Service</h2>
    <p class="mb-4 text-sm text-gray-500">
      ERPNext's own Issue tracker, extended with a Property Unit link — no separate ticketing
      system invented. Create and work tickets in the Desk (Issue list); this is a live summary.
    </p>

    <div v-if="issues.data" class="mb-4 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Total Tickets</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ counts.total }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Open</div>
        <div class="mt-1 text-xl font-semibold text-red-700">{{ counts.open }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">In Progress</div>
        <div class="mt-1 text-xl font-semibold text-blue-700">{{ counts.inProgress }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Resolved / Closed</div>
        <div class="mt-1 text-xl font-semibold text-gray-700">{{ counts.closed }}</div>
      </div>
    </div>

    <div v-if="issues.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="issues.error" class="text-sm text-red-600">
      Could not load tickets: {{ issues.error.messages?.[0] || issues.error.message }}
    </div>
    <div
      v-else-if="!issues.data || issues.data.length === 0"
      class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
    >
      No customer service tickets yet.
    </div>
    <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
      <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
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
              class="rounded-full px-2 py-0.5 text-xs"
              :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'"
              >{{ row.status }}</span
            >
          </td>
        </tr>
      </tbody>
    </table>
  </AppShell>
</template>
