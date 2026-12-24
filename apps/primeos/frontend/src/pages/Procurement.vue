<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createListResource, createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { projectName } from '../projectNames'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import ReceiveDelivery from '../components/ReceiveDelivery.vue'
import { submitDoc } from '../docActions'
import { confirmAct } from '../confirm'
import { can, loadPermissions } from '../permissions'
import { activeCompany } from '../companyStore'

loadPermissions(['Purchase Order', 'Supplier', 'Purchase Receipt'])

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

const orderTotal = (rows: Record<string, any>[]) =>
  `Total ${money(rows.reduce((sum, row) => sum + Number(row.qty || 0) * Number(row.rate || 0), 0))} before tax`

const orderFields: FieldDef[] = [
  { fieldname: 'supplier', label: 'Supplier', type: 'link', doctype: 'Supplier', reqd: true },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true },
  { fieldname: 'schedule_date', label: 'Required by', type: 'date', reqd: true },
  {
    fieldname: 'project',
    label: 'Project',
    type: 'link',
    doctype: 'Project',
    filters: (v) => (v.company ? { company: v.company } : {}),
    clearOn: ['company'],
  },
  {
    fieldname: 'set_warehouse',
    label: 'Deliver to',
    type: 'link',
    doctype: 'Warehouse',
    filters: (v) => ({ is_group: 0, ...(v.company ? { company: v.company } : {}) }),
    clearOn: ['company'],
    help: 'The store the goods go to. Needed when an item is kept in stock.',
  },
  {
    fieldname: 'items',
    label: 'Items',
    type: 'table',
    reqd: true,
    addLabel: 'Add an item',
    summary: orderTotal,
    help: 'An item must be in the item list first (Inventory, "New item"). The order is saved as a draft; submit it to place it.',
    columns: [
      { fieldname: 'item_code', label: 'Item', type: 'link', doctype: 'Item', reqd: true, filters: { is_purchase_item: 1, disabled: 0 } },
      { fieldname: 'qty', label: 'Quantity', type: 'number', reqd: true },
      { fieldname: 'rate', label: 'Rate', type: 'number', reqd: true },
    ],
  },
]

const supplierFields: FieldDef[] = [
  { fieldname: 'supplier_name', label: 'Supplier name', type: 'text', reqd: true },
  { fieldname: 'supplier_type', label: 'Type', type: 'select', reqd: true, options: ['Company', 'Individual', 'Partnership'] },
  { fieldname: 'supplier_group', label: 'Group', type: 'link', doctype: 'Supplier Group' },
  { fieldname: 'is_contractor', label: 'This supplier is a contractor', type: 'check' },
  {
    fieldname: 'trade',
    label: 'Trade',
    type: 'select',
    options: ['Main Contractor', 'Civil', 'MEP', 'Electrical', 'Plumbing', 'Finishing', 'Other'],
    help: 'For contractors.',
  },
  { fieldname: 'license_no', label: 'Licence no.', type: 'text' },
]

const orderForm = ref(false)
const supplierForm = ref(false)
const orderDefaults = computed(() => ({ company: activeCompany.value || '' }))

// Each line is wanted by the order's own date, belongs to its project and goes to its store.
function completeOrder(doc: Record<string, any>) {
  return {
    ...doc,
    items: (doc.items || []).map((item: Record<string, any>) => ({
      ...item,
      schedule_date: doc.schedule_date,
      project: doc.project || undefined,
      warehouse: doc.set_warehouse || undefined,
    })),
  }
}

function reload() {
  orders.reload()
  contractorFlags.reload()
  if (selected.value) detail.fetch({ doctype: 'Purchase Order', name: selected.value })
}
function saved(doc: { name?: string }) {
  if (doc?.name) selected.value = doc.name
  reload()
}

function placeOrder() {
  const doc = detail.data
  if (!doc) return
  confirmAct({
    title: 'Submit this purchase order',
    message: `Place the order of ${money(doc.grand_total)} ${doc.currency || ''} with ${doc.supplier_name || doc.supplier}? A submitted order cannot be edited.`,
    confirmLabel: 'Submit order',
    done: 'Purchase order submitted',
    action: () => submitDoc('Purchase Order', doc.name),
    then: reload,
  })
}

// the order whose delivery is being recorded
const receiving = ref<string | null>(null)
const toCome = computed(() => ['To Receive and Bill', 'To Receive'].includes(detail.data?.status))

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
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Procurement</h2>
        <p class="po-page-sub">Purchase orders for materials and contractors, by project.</p>
      </div>
      <div class="po-page-actions">
        <button v-if="can('Supplier', 'create')" class="po-btn" @click="supplierForm = true">
          <span class="lucide-user-plus" aria-hidden="true" />New supplier
        </button>
        <button v-if="can('Purchase Order', 'create')" class="po-btn-primary" @click="orderForm = true">
          <span class="lucide-plus" aria-hidden="true" />New order
        </button>
      </div>
    </div>

    <div class="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div class="po-kpi po-tone-sky">
        <span class="po-kpi-icon"><span class="lucide-shopping-cart" aria-hidden="true" /></span>
        <div class="po-kpi-label">Purchase Orders</div>
        <div class="po-kpi-value">{{ totals.count }}</div>
      </div>
      <div class="po-kpi po-tone-sky">
        <span class="po-kpi-icon"><span class="lucide-truck" aria-hidden="true" /></span>
        <div class="po-kpi-label">To Receive</div>
        <div class="po-kpi-value">{{ totals.toReceive }}</div>
      </div>
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-banknote" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Value</div>
        <div class="po-kpi-value">{{ money(totals.totalValue) }}</div>
      </div>
    </div>

    <div v-if="orders.list.error" class="po-alert">
      Could not load purchase orders: {{ (orders.list.error as any).messages?.[0] || (orders.list.error as any).message }}
    </div>
    <div v-else-if="orders.list.loading && !orders.data" class="text-sm text-gray-500">Loading…</div>
    <div
      v-else-if="!orders.data || orders.data.length === 0"
      class="po-empty"
    >
      <span>No purchase orders yet.</span>
      <button v-if="can('Purchase Order', 'create')" class="po-btn-primary" @click="orderForm = true">
        Add the first order
      </button>
    </div>
    <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
      <div class="po-card md:col-span-2">
        <table class="w-full text-sm">
          <thead class="po-thead">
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
              class="cursor-pointer"
              :class="{ 'po-row-selected': selected === row.name }"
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
              <td class="px-4 py-2 text-gray-500">{{ projectName(row.project) || '—' }}</td>
              <td class="px-4 py-2">
                <span
                  class="po-pill"
                  :class="statusColor[row.status] || 'bg-gray-100 text-gray-700'"
                >
                  {{ row.status }}
                </span>
              </td>
              <td class="whitespace-nowrap px-4 py-2 text-gray-500">{{ row.schedule_date || '—' }}</td>
              <td class="px-4 py-2 text-gray-900">{{ money(row.grand_total) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="po-card p-4 md:col-span-1">
        <div v-if="!selected" class="text-sm text-gray-500">Select an order to see its items.</div>
        <div v-else-if="detail.loading" class="text-sm text-gray-500">Loading…</div>
        <template v-else-if="detail.data">
          <div class="mb-1 text-sm font-medium text-gray-900">
            {{ detail.data.supplier_name || detail.data.supplier }}
          </div>
          <div class="text-xs text-gray-500">
            {{ detail.data.name }} · {{ detail.data.project ? `Project: ${projectName(detail.data.project)}` : 'No project linked' }}
          </div>
          <div v-if="detail.data.docstatus === 0 && can('Purchase Order', 'submit')" class="po-panel-actions">
            <button class="po-btn-primary" @click="placeOrder">Submit order</button>
          </div>
          <div v-else-if="toCome && can('Purchase Receipt', 'submit')" class="po-panel-actions">
            <button class="po-btn-primary" @click="receiving = detail.data.name">
              <span class="lucide-truck" aria-hidden="true" />Record a delivery
            </button>
          </div>
          <div v-else class="mb-3" />
          <div class="po-section-title">Items</div>
          <table class="w-full text-sm">
            <tbody class="divide-y divide-gray-100">
              <tr v-for="item in detail.data.items" :key="item.name">
                <td class="py-1 pr-2 text-gray-900">{{ item.item_name || item.item_code }}</td>
                <td class="py-1 pr-2 text-gray-500">
                  {{ item.qty }} {{ item.uom || '' }}
                  <span v-if="detail.data.docstatus === 1 && item.received_qty" class="block text-xs text-emerald-700">{{ item.received_qty }} received</span>
                </td>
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
    <DocForm
      v-model="orderForm"
      title="New purchase order"
      doctype="Purchase Order"
      :fields="orderFields"
      :defaults="orderDefaults"
      :before-insert="completeOrder"
      submit-label="Save draft"
      @saved="saved"
    />
    <ReceiveDelivery :order="receiving" @close="receiving = null" @saved="reload" />
    <DocForm
      v-model="supplierForm"
      title="New supplier"
      doctype="Supplier"
      :fields="supplierFields"
      :defaults="{ supplier_type: 'Company' }"
      @saved="reload"
    />
  </AppShell>
</template>
