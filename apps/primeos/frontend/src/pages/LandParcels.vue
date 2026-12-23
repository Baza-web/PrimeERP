<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { projectName } from '../projectNames'
import FilesDialog from '../components/FilesDialog.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import { runDocMethod } from '../docActions'
import { confirmAct } from '../confirm'
import { can, loadPermissions } from '../permissions'
import { activeCompany } from '../companyStore'

loadPermissions(['Land Parcel', 'Landowner', 'Project'])

const parcels = createListResource({
  doctype: 'Land Parcel',
  fields: ['name', 'parcel_name', 'company', 'status', 'location', 'extent_perches', 'asking_price', 'linked_project'],
  filters: activeCompany.value ? { company: activeCompany.value } : {},
  orderBy: 'modified desc',
  pageLength: 50,
  auto: true,
})

watch(activeCompany, (company) => {
  parcels.update({ filters: company ? { company } : {} })
  parcels.reload()
})

// A parcel needs its owners picked, so the button is for those who can also see landowners.
const canAddParcel = computed(() => can('Land Parcel', 'create') && can('Landowner', 'read'))

const statusStyles: Record<string, string> = {
  Prospecting: 'bg-gray-100 text-gray-700',
  'Due Diligence': 'bg-blue-100 text-blue-700',
  Negotiation: 'bg-amber-100 text-amber-700',
  'Agreement Signed': 'bg-violet-100 text-violet-700',
  Acquired: 'bg-green-100 text-green-700',
  Rejected: 'bg-red-100 text-red-700',
}

function money(value: number | string | undefined | null) {
  if (value === null || value === undefined || value === '') return '—'
  return Number(value).toLocaleString(undefined, { maximumFractionDigits: 0 })
}

const share = (rows: Record<string, any>[]) => {
  const total = rows.reduce((sum, row) => sum + Number(row.share_percent || 0), 0)
  return `Shares add up to ${Number(total.toFixed(2))}% of 100%`
}

const parcelFields: FieldDef[] = [
  { fieldname: 'parcel_name', label: 'Parcel name', type: 'text', reqd: true },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true, readOnlyOnEdit: true },
  {
    fieldname: 'status',
    label: 'Status',
    type: 'select',
    reqd: true,
    options: ['Prospecting', 'Due Diligence', 'Negotiation', 'Agreement Signed', 'Acquired', 'Rejected'],
    help: 'Acquired and Rejected are final: a parcel cannot leave them.',
  },
  { fieldname: 'location', label: 'Location', type: 'text' },
  { fieldname: 'extent_perches', label: 'Extent (perches)', type: 'number' },
  { fieldname: 'asking_price', label: 'Asking price', type: 'number' },
  {
    fieldname: 'owners',
    label: 'Landowners',
    type: 'table',
    reqd: true,
    addLabel: 'Add an owner',
    summary: share,
    help: 'Every owner of the land and their share. A new owner is added first with "New landowner".',
    columns: [
      {
        fieldname: 'landowner',
        label: 'Landowner',
        type: 'link',
        doctype: 'Landowner',
        reqd: true,
        filters: (v) => (v.company ? { company: v.company } : {}),
      },
      { fieldname: 'share_percent', label: 'Share %', type: 'number', reqd: true },
    ],
  },
  { fieldname: 'remarks', label: 'Remarks', type: 'textarea' },
]

// The checks made before land is bought: title, survey, zoning. Asked for once the parcel exists.
const checkFields: FieldDef[] = [
  {
    fieldname: 'due_diligence',
    label: 'Checks before buying',
    type: 'table',
    addLabel: 'Add a check',
    help: 'Title search, survey plan, zoning, access road: whatever has to be cleared first.',
    summary: (rows) => {
      const issues = rows.filter((r) => r.status === 'Issue Found').length
      return `${rows.filter((r) => r.status === 'Cleared').length} of ${rows.length} cleared${issues ? ` · ${issues} with an issue` : ''}`
    },
    columns: [
      { fieldname: 'item', label: 'Check', type: 'text', reqd: true },
      { fieldname: 'status', label: 'Status', type: 'select', reqd: true, options: ['Pending', 'In Progress', 'Cleared', 'Issue Found'] },
      { fieldname: 'target_date', label: 'Due by', type: 'date' },
      { fieldname: 'remarks', label: 'Notes', type: 'text' },
    ],
  },
]

// Needed only once the land is bought, so they are asked for when a parcel is edited.
const acquisitionFields: FieldDef[] = [
  { fieldname: 'acquisition_price', label: 'Acquisition price', type: 'number', help: 'Required when the status is Acquired.' },
  { fieldname: 'acquisition_date', label: 'Acquisition date', type: 'date' },
  { fieldname: 'deed_reference', label: 'Deed reference', type: 'text' },
]

const ownerFields: FieldDef[] = [
  { fieldname: 'owner_name', label: 'Name', type: 'text', reqd: true, readOnlyOnEdit: true },
  { fieldname: 'owner_type', label: 'Type', type: 'select', reqd: true, options: ['Individual', 'Company'] },
  { fieldname: 'nic_or_reg_no', label: 'NIC or registration no.', type: 'text' },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true, help: 'The group company dealing with this owner.' },
  { fieldname: 'phone', label: 'Phone', type: 'text' },
  { fieldname: 'email', label: 'Email', type: 'text' },
  { fieldname: 'address', label: 'Address', type: 'textarea' },
]

const files = ref({ open: false, name: '', title: '' })
const parcelForm = ref<{ open: boolean; name: string | null }>({ open: false, name: null })
const ownerForm = ref(false)
const fieldsForParcel = computed(() =>
  parcelForm.value.name ? [...parcelFields.slice(0, 6), ...checkFields, ...acquisitionFields, ...parcelFields.slice(6)] : parcelFields,
)
const parcelDefaults = computed(() => ({ company: activeCompany.value || '', status: 'Prospecting' }))
const ownerDefaults = computed(() => ({ company: activeCompany.value || '', owner_type: 'Individual' }))

function registerProject(row: { name: string; parcel_name: string }) {
  confirmAct({
    title: 'Register as a project',
    message: `"${row.parcel_name}" becomes a project of its company. A parcel can be registered once.`,
    confirmLabel: 'Register project',
    done: 'Project registered',
    action: () => runDocMethod('Land Parcel', row.name, 'create_project'),
    then: () => parcels.reload(),
  })
}
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Land Bank</h2>
        <p class="po-page-sub">Land being acquired, from first identification to title transfer.</p>
      </div>
      <div class="po-page-actions">
        <button v-if="can('Landowner', 'create')" class="po-btn" @click="ownerForm = true">
          <span class="lucide-user-plus" aria-hidden="true" />New landowner
        </button>
        <button v-if="canAddParcel" class="po-btn-primary" @click="parcelForm = { open: true, name: null }">
          <span class="lucide-plus" aria-hidden="true" />New parcel
        </button>
      </div>
    </div>

    <div v-if="parcels.list.loading && !parcels.data" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="parcels.list.error" class="po-alert">
      Could not load parcels: {{ parcels.list.error.messages?.[0] || parcels.list.error.message }}
    </div>
    <div v-else-if="!parcels.data || parcels.data.length === 0" class="po-empty">
      <span>No land parcels yet.</span>
      <button v-if="canAddParcel" class="po-btn-primary" @click="parcelForm = { open: true, name: null }">
        Add the first parcel
      </button>
    </div>
    <table v-else class="po-table">
      <thead class="po-thead">
        <tr>
          <th class="px-4 py-2 font-medium">Parcel</th>
          <th class="px-4 py-2 font-medium">Company</th>
          <th class="px-4 py-2 font-medium">Extent (perches)</th>
          <th class="px-4 py-2 font-medium">Asking price</th>
          <th class="px-4 py-2 font-medium">Status</th>
          <th class="px-4 py-2 font-medium"><span class="sr-only">Actions</span></th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="row in parcels.data" :key="row.name">
          <td class="px-4 py-3 font-medium text-gray-900">
            {{ row.parcel_name }}
            <div v-if="row.location" class="text-xs font-normal text-gray-500">{{ row.location }}</div>
          </td>
          <td class="px-4 py-3 text-gray-600">{{ row.company }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.extent_perches ?? '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ money(row.asking_price) }}</td>
          <td class="px-4 py-3">
            <span class="po-pill" :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'">{{ row.status }}</span>
          </td>
          <td class="px-4 py-3">
            <div class="flex justify-end gap-2">
              <span v-if="row.linked_project" class="self-center text-xs text-gray-500">Project: {{ projectName(row.linked_project) }}</span>
              <button
                v-else-if="row.status === 'Acquired' && can('Project', 'create')"
                class="po-btn"
                @click="registerProject(row)"
              >
                Register as project
              </button>
              <button class="po-btn" :aria-label="`Files of ${row.parcel_name}`" @click="files = { open: true, name: row.name, title: `Files of ${row.parcel_name}` }">Files</button>
              <button
                v-if="can('Land Parcel', 'write')"
                class="po-btn"
                :aria-label="`Edit ${row.parcel_name}`"
                @click="parcelForm = { open: true, name: row.name }"
              >
                Edit
              </button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>

    <FilesDialog v-model="files.open" doctype="Land Parcel" :name="files.name" :title="files.title" :may-add="can('Land Parcel', 'write')" />
    <DocForm
      v-model="parcelForm.open"
      :title="parcelForm.name ? 'Edit parcel' : 'New land parcel'"
      doctype="Land Parcel"
      :name="parcelForm.name"
      :fields="fieldsForParcel"
      :defaults="parcelDefaults"
      @saved="parcels.reload()"
    />
    <DocForm
      v-model="ownerForm"
      title="New landowner"
      doctype="Landowner"
      :fields="ownerFields"
      :defaults="ownerDefaults"
    />
  </AppShell>
</template>
