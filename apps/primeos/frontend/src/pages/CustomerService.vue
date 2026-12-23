<script setup lang="ts">
import { computed, ref } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import { can, loadPermissions } from '../permissions'
import { activeCompany } from '../companyStore'

loadPermissions(['Issue'])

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

const ticketFields: FieldDef[] = [
  { fieldname: 'subject', label: 'Subject', type: 'text', reqd: true },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true, readOnlyOnEdit: true },
  { fieldname: 'customer', label: 'Customer', type: 'link', doctype: 'Customer' },
  {
    fieldname: 'prime_property_unit',
    label: 'Home it concerns',
    type: 'link',
    doctype: 'Property Unit',
    filters: (v) => (v.company ? { company: v.company } : {}),
    clearOn: ['company'],
  },
  { fieldname: 'priority', label: 'Priority', type: 'link', doctype: 'Issue Priority' },
  { fieldname: 'issue_type', label: 'Type', type: 'link', doctype: 'Issue Type' },
  { fieldname: 'description', label: 'What the customer said', type: 'textarea' },
]
// A ticket that exists also carries how far it has got and how it was settled.
const editFields: FieldDef[] = [
  ...ticketFields,
  { fieldname: 'status', label: 'Status', type: 'select', options: ['Open', 'Replied', 'On Hold', 'Resolved', 'Closed'], reqd: true },
  { fieldname: 'resolution_details', label: 'How it was settled', type: 'textarea' },
]
const ticketForm = ref<{ open: boolean; name: string | null }>({ open: false, name: null })
const ticketDefaults = computed(() => ({ company: activeCompany.value || '' }))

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
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Customer Service</h2>
        <p class="po-page-sub">Customer tickets, linked to the unit they concern.</p>
      </div>
      <div class="po-page-actions">
        <button v-if="can('Issue', 'create')" class="po-btn-primary" @click="ticketForm = { open: true, name: null }">
          <span class="lucide-plus" aria-hidden="true" />New ticket
        </button>
      </div>
    </div>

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

    <div v-if="issues.list.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="issues.list.error" class="po-alert">
      Could not load tickets: {{ issues.list.error.messages?.[0] || issues.list.error.message }}
    </div>
    <div
      v-else-if="!issues.data || issues.data.length === 0"
      class="po-empty"
    >
      <p>No customer service tickets yet.</p>
      <button v-if="can('Issue', 'create')" class="po-btn-primary mt-3" @click="ticketForm = { open: true, name: null }">
        <span class="lucide-plus" aria-hidden="true" />New ticket
      </button>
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
          <th class="px-4 py-2 font-medium"><span class="sr-only">Actions</span></th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="row in issues.data" :key="row.name">
          <td class="whitespace-nowrap px-4 py-3 font-medium text-gray-900">{{ row.name }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.subject }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.customer_name || row.customer || '—' }}</td>
          <td class="whitespace-nowrap px-4 py-3 text-gray-600">{{ row.prime_property_unit || '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.priority || '—' }}</td>
          <td class="whitespace-nowrap px-4 py-3 text-gray-600">{{ row.opening_date || '—' }}</td>
          <td class="px-4 py-3">
            <span
              class="po-pill"
              :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'"
              >{{ row.status }}</span
            >
          </td>
          <td class="px-4 py-3">
            <div class="flex justify-end">
              <button
                v-if="can('Issue', 'write')"
                class="po-btn"
                :aria-label="`Update ticket ${row.name}`"
                @click="ticketForm = { open: true, name: row.name }"
              >
                Update
              </button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>

    <DocForm
      v-model="ticketForm.open"
      :title="ticketForm.name ? `Update ticket ${ticketForm.name}` : 'New ticket'"
      doctype="Issue"
      :name="ticketForm.name"
      :fields="ticketForm.name ? editFields : ticketFields"
      :defaults="ticketDefaults"
      @saved="issues.reload()"
    />
  </AppShell>
</template>
