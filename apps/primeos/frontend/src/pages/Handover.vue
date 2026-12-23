<script setup lang="ts">
import { computed, ref } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import FilesDialog from '../components/FilesDialog.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import { can, loadPermissions } from '../permissions'

loadPermissions(['Property Handover'])

const handovers = createListResource({
  doctype: 'Property Handover',
  fields: [
    'name',
    'sales_agreement',
    'property_unit',
    'customer',
    'company',
    'status',
    'scheduled_date',
    'handover_date',
    'keys_issued',
  ],
  orderBy: 'modified desc',
  pageLength: 50,
  auto: true,
})

// The home, the customer and the company come from the signed agreement, on the server.
const newFields: FieldDef[] = [
  {
    fieldname: 'sales_agreement',
    label: 'Signed sales agreement',
    type: 'link',
    doctype: 'Sales Agreement',
    reqd: true,
    filters: { docstatus: 1 },
    readOnlyOnEdit: true,
    help: 'One handover for each agreement. The home and the customer are taken from it.',
  },
  { fieldname: 'scheduled_date', label: 'Scheduled for', type: 'date' },
  { fieldname: 'remarks', label: 'Remarks', type: 'textarea' },
]
const openDefects = (rows: Record<string, any>[]) => {
  const open = rows.filter((r) => r.description && r.status !== 'Rectified').length
  return open ? `${open} still open — the home cannot be handed over yet` : rows.some((r) => r.description) ? 'All rectified' : ''
}
const editFields: FieldDef[] = [
  newFields[0],
  {
    fieldname: 'status',
    label: 'Status',
    type: 'select',
    options: ['Scheduled', 'Inspection Completed', 'Defects Pending', 'Ready for Handover', 'Handed Over', 'On Hold'],
    reqd: true,
    help: 'Handed Over needs every defect rectified and the keys issued.',
  },
  newFields[1],
  { fieldname: 'inspection_date', label: 'Inspected on', type: 'date' },
  {
    fieldname: 'defects',
    label: 'Snag list',
    type: 'table',
    addLabel: 'Add a defect',
    summary: openDefects,
    columns: [
      { fieldname: 'description', label: 'Defect', type: 'text', reqd: true },
      { fieldname: 'severity', label: 'Severity', type: 'select', options: ['Minor', 'Major'] },
      { fieldname: 'status', label: 'Status', type: 'select', options: ['Open', 'Rectified'] },
      { fieldname: 'rectified_date', label: 'Rectified on', type: 'date' },
    ],
  },
  { fieldname: 'keys_issued', label: 'Keys issued to the customer', type: 'check' },
  { fieldname: 'handover_date', label: 'Handed over on', type: 'date' },
  { fieldname: 'handover_certificate_number', label: 'Handover certificate number', type: 'text' },
  newFields[2],
]
const files = ref({ open: false, name: '' })
const handoverForm = ref<{ open: boolean; name: string | null }>({ open: false, name: null })

const statusStyles: Record<string, string> = {
  Scheduled: 'bg-blue-100 text-blue-700',
  'Inspection Completed': 'bg-indigo-100 text-indigo-700',
  'Defects Pending': 'bg-amber-100 text-amber-700',
  'Ready for Handover': 'bg-teal-100 text-teal-700',
  'Handed Over': 'bg-green-100 text-green-700',
  'On Hold': 'bg-gray-200 text-gray-700',
}

const counts = computed(() => {
  const rows = handovers.data || []
  return {
    total: rows.length,
    pending: rows.filter((r: any) => r.status !== 'Handed Over' && r.status !== 'On Hold').length,
    defectsPending: rows.filter((r: any) => r.status === 'Defects Pending').length,
    handedOver: rows.filter((r: any) => r.status === 'Handed Over').length,
  }
})
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Property Handover</h2>
        <p class="po-page-sub">
          Inspection, snag list, keys and certificates for sold units. A unit cannot be handed over while defects are open.
        </p>
      </div>
      <div class="po-page-actions">
        <button
          v-if="can('Property Handover', 'create')"
          class="po-btn-primary"
          @click="handoverForm = { open: true, name: null }"
        >
          <span class="lucide-plus" aria-hidden="true" />New handover
        </button>
      </div>
    </div>

    <div v-if="handovers.data" class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-key-round" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Handovers</div>
        <div class="po-kpi-value">{{ counts.total }}</div>
      </div>
      <div class="po-kpi po-tone-sky">
        <span class="po-kpi-icon"><span class="lucide-milestone" aria-hidden="true" /></span>
        <div class="po-kpi-label">In Progress</div>
        <div class="po-kpi-value">{{ counts.pending }}</div>
      </div>
      <div class="po-kpi po-tone-amber">
        <span class="po-kpi-icon"><span class="lucide-clock" aria-hidden="true" /></span>
        <div class="po-kpi-label">Defects Pending</div>
        <div class="po-kpi-value">{{ counts.defectsPending }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Handed Over</div>
        <div class="po-kpi-value">{{ counts.handedOver }}</div>
      </div>
    </div>

    <div v-if="handovers.list.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="handovers.list.error" class="po-alert">
      Could not load handovers: {{ handovers.list.error.messages?.[0] || handovers.list.error.message }}
    </div>
    <div
      v-else-if="!handovers.data || handovers.data.length === 0"
      class="po-empty"
    >
      <p>No handovers yet. A unit can be handed over once its sales agreement is signed.</p>
      <button
        v-if="can('Property Handover', 'create')"
        class="po-btn-primary mt-3"
        @click="handoverForm = { open: true, name: null }"
      >
        <span class="lucide-plus" aria-hidden="true" />New handover
      </button>
    </div>
    <table v-else class="po-table">
      <thead class="po-thead">
        <tr>
          <th class="px-4 py-2 font-medium">Handover</th>
          <th class="px-4 py-2 font-medium">Unit</th>
          <th class="px-4 py-2 font-medium">Customer</th>
          <th class="px-4 py-2 font-medium">Scheduled</th>
          <th class="px-4 py-2 font-medium">Handed Over On</th>
          <th class="px-4 py-2 font-medium">Keys</th>
          <th class="px-4 py-2 font-medium">Status</th>
          <th class="px-4 py-2 font-medium"><span class="sr-only">Actions</span></th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="row in handovers.data" :key="row.name">
          <td class="px-4 py-3 font-medium text-gray-900">{{ row.name }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.property_unit }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.customer }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.scheduled_date || '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.handover_date || '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.keys_issued ? 'Issued' : '—' }}</td>
          <td class="px-4 py-3">
            <span
              class="po-pill"
              :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'"
              >{{ row.status }}</span
            >
          </td>
          <td class="px-4 py-3">
            <div class="flex justify-end gap-2">
              <button class="po-btn" :aria-label="`Files of handover ${row.name}`" @click="files = { open: true, name: row.name }">Files</button>
              <button
                v-if="can('Property Handover', 'write')"
                class="po-btn"
                :aria-label="`Update handover ${row.name}`"
                @click="handoverForm = { open: true, name: row.name }"
              >
                Update
              </button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>

    <FilesDialog v-model="files.open" doctype="Property Handover" :name="files.name" :may-add="can('Property Handover', 'write')" />
    <DocForm
      v-model="handoverForm.open"
      :title="handoverForm.name ? `Update handover ${handoverForm.name}` : 'New handover'"
      doctype="Property Handover"
      :name="handoverForm.name"
      :fields="handoverForm.name ? editFields : newFields"
      @saved="handovers.reload()"
    />
  </AppShell>
</template>
