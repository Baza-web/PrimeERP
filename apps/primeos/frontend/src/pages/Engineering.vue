<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createListResource, createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { projectName } from '../projectNames'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import { runDocMethod } from '../docActions'
import { confirmAct } from '../confirm'
import { can, costApprover, loadCostApprover, loadPermissions } from '../permissions'
import { activeCompany } from '../companyStore'

loadPermissions(['BOQ'])
loadCostApprover()

const boqs = createListResource({
  doctype: 'BOQ',
  fields: ['name', 'project', 'company', 'status', 'total_amount', 'approved_by', 'approved_on'],
  filters: activeCompany.value ? { company: activeCompany.value } : {},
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

watch(activeCompany, (company) => {
  boqs.update({ filters: company ? { company } : {} })
  boqs.reload()
})

const billTotal = (rows: Record<string, any>[]) =>
  `Total ${money(rows.reduce((sum, row) => sum + Number(row.quantity || 0) * Number(row.rate || 0), 0))}`

const boqFields: FieldDef[] = [
  {
    fieldname: 'project',
    label: 'Project',
    type: 'link',
    doctype: 'Project',
    reqd: true,
    readOnlyOnEdit: true,
    filters: () => (activeCompany.value ? { company: activeCompany.value } : {}),
  },
  {
    fieldname: 'items',
    label: 'Items',
    type: 'table',
    reqd: true,
    addLabel: 'Add an item',
    summary: billTotal,
    help: 'Each item is quantity × rate. Finance approves the bill; an approved bill is locked.',
    columns: [
      { fieldname: 'category', label: 'Category', type: 'text' },
      { fieldname: 'description', label: 'Description', type: 'text', reqd: true },
      { fieldname: 'uom', label: 'Unit', type: 'text' },
      { fieldname: 'quantity', label: 'Quantity', type: 'number', reqd: true },
      { fieldname: 'rate', label: 'Rate', type: 'number', reqd: true },
    ],
  },
]

const form = ref<{ open: boolean; name: string | null }>({ open: false, name: null })

function reload() {
  boqs.reload()
  if (selected.value) detail.fetch({ doctype: 'BOQ', name: selected.value })
}
function saved(doc: { name?: string }) {
  if (doc?.name) selected.value = doc.name
  reload()
}

function approve() {
  const doc = detail.data
  if (!doc) return
  confirmAct({
    title: 'Approve this bill of quantities',
    message: `Approve ${money(doc.total_amount)} for ${projectName(doc.project)}? Its items are then locked.`,
    confirmLabel: 'Approve',
    done: 'Bill of quantities approved',
    action: () => runDocMethod('BOQ', doc.name, 'approve', { expected_total: doc.total_amount }),
    then: reload,
  })
}
function reopen() {
  const doc = detail.data
  if (!doc) return
  confirmAct({
    title: 'Reopen this bill of quantities',
    message: 'The approval is withdrawn so the items can be changed. It must be approved again afterwards.',
    confirmLabel: 'Reopen',
    danger: true,
    done: 'Bill of quantities reopened',
    action: () => runDocMethod('BOQ', doc.name, 'reopen'),
    then: reload,
  })
}

const statusColor: Record<string, string> = {
  Draft: 'bg-gray-100 text-gray-700',
  Approved: 'bg-green-100 text-green-700',
}
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Engineering &amp; QS</h2>
        <p class="po-page-sub">
          Bills of Quantities for each project. Only Finance Managers and the Group CFO can approve, and items lock once approved.
        </p>
      </div>
      <div class="po-page-actions">
        <button v-if="can('BOQ', 'create')" class="po-btn-primary" @click="form = { open: true, name: null }">
          <span class="lucide-plus" aria-hidden="true" />New BOQ
        </button>
      </div>
    </div>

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

    <div v-if="boqs.list.error" class="po-alert">
      Could not load bills of quantities: {{ (boqs.list.error as any).messages?.[0] || (boqs.list.error as any).message }}
    </div>
    <div v-else-if="boqs.list.loading && !boqs.data" class="text-sm text-gray-500">Loading…</div>
    <div
      v-else-if="!boqs.data || boqs.data.length === 0"
      class="po-empty"
    >
      <span>No Bills of Quantities yet.</span>
      <button v-if="can('BOQ', 'create')" class="po-btn-primary" @click="form = { open: true, name: null }">
        Add the first BOQ
      </button>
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
              <td class="px-4 py-2 text-gray-900">{{ projectName(row.project) }}</td>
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
          <div class="mb-1 text-sm font-medium text-gray-900">{{ projectName(detail.data.project) }}</div>
          <div class="text-xs text-gray-500">
            {{ detail.data.approved_by ? `Approved by ${detail.data.approved_by}` : 'Not yet approved' }}
          </div>
          <div class="po-panel-actions">
            <button
              v-if="detail.data.status !== 'Approved' && can('BOQ', 'write')"
              class="po-btn"
              @click="form = { open: true, name: detail.data.name }"
            >
              Edit
            </button>
            <button
              v-if="detail.data.status !== 'Approved' && costApprover && detail.data.items?.length"
              class="po-btn-primary"
              @click="approve"
            >
              Approve
            </button>
            <button
              v-if="detail.data.status === 'Approved' && (costApprover || can('BOQ', 'write'))"
              class="po-btn-danger"
              @click="reopen"
            >
              Reopen
            </button>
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
    <DocForm
      v-model="form.open"
      :title="form.name ? 'Edit bill of quantities' : 'New bill of quantities'"
      doctype="BOQ"
      :name="form.name"
      :fields="boqFields"
      @saved="saved"
    />
  </AppShell>
</template>
