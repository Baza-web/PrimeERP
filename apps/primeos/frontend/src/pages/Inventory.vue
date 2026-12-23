<script setup lang="ts">
import { computed, ref } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { projectName } from '../projectNames'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import { can, loadPermissions } from '../permissions'
import { activeCompany } from '../companyStore'

loadPermissions(['Item', 'Warehouse'])

// The items that can be ordered and stocked. Shared by every company on this site.
const items = createListResource({
  doctype: 'Item',
  fields: ['name', 'item_name', 'item_group', 'stock_uom', 'is_stock_item', 'disabled'],
  orderBy: 'modified desc',
  pageLength: 50,
  auto: true,
})

const itemFields: FieldDef[] = [
  { fieldname: 'item_code', label: 'Item code', type: 'text', reqd: true, help: 'A short code of your own, such as CEM-50KG. It cannot be changed later.' },
  { fieldname: 'item_name', label: 'Item name', type: 'text', reqd: true },
  { fieldname: 'item_group', label: 'Group', type: 'link', doctype: 'Item Group', reqd: true, filters: { is_group: 0 } },
  { fieldname: 'stock_uom', label: 'Unit', type: 'link', doctype: 'UOM', reqd: true, help: 'The unit it is counted in: Nos, Kg, Bag, Cubic Meter.' },
  { fieldname: 'is_stock_item', label: 'Kept in stock (untick for a service)', type: 'check' },
  { fieldname: 'description', label: 'Description', type: 'textarea' },
]

const storeFields: FieldDef[] = [
  { fieldname: 'warehouse_name', label: 'Store name', type: 'text', reqd: true },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true },
  {
    fieldname: 'project',
    label: 'Project',
    type: 'link',
    doctype: 'Project',
    filters: (v) => (v.company ? { company: v.company } : {}),
    clearOn: ['company'],
    help: 'Pick the project when this is a site store.',
  },
  {
    fieldname: 'parent_warehouse',
    label: 'Under',
    type: 'link',
    doctype: 'Warehouse',
    filters: (v) => ({ is_group: 1, ...(v.company ? { company: v.company } : {}) }),
    clearOn: ['company'],
  },
]

const itemForm = ref(false)
const storeForm = ref(false)
const storeDefaults = computed(() => ({ company: activeCompany.value || '' }))

const warehouses = createListResource({
  doctype: 'Warehouse',
  fields: ['name', 'warehouse_name', 'company', 'project', 'parent_warehouse', 'disabled'],
  filters: { is_group: 0, company: ['not like', '_Test%'] },
  orderBy: 'warehouse_name asc',
  pageLength: 100,
  auto: true,
})

const stockEntries = createListResource({
  doctype: 'Stock Entry',
  fields: [
    'name',
    'stock_entry_type',
    'posting_date',
    'from_warehouse',
    'to_warehouse',
    'project',
    'total_outgoing_value',
  ],
  filters: { company: ['not like', '_Test%'] },
  orderBy: 'posting_date desc',
  pageLength: 50,
  auto: true,
})

const totals = computed(() => {
  const rows = warehouses.data || []
  return {
    count: rows.length,
    projectStores: rows.filter((w: any) => w.project).length,
    movements: (stockEntries.data || []).length,
  }
})

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Inventory</h2>
        <p class="po-page-sub">Items, site stores and stock movements for each project.</p>
      </div>
      <div class="po-page-actions">
        <button v-if="can('Warehouse', 'create')" class="po-btn" @click="storeForm = true">
          <span class="lucide-warehouse" aria-hidden="true" />New store
        </button>
        <button v-if="can('Item', 'create')" class="po-btn-primary" @click="itemForm = true">
          <span class="lucide-plus" aria-hidden="true" />New item
        </button>
      </div>
    </div>

    <div class="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div class="po-kpi po-tone-teal">
        <span class="po-kpi-icon"><span class="lucide-package" aria-hidden="true" /></span>
        <div class="po-kpi-label">Warehouses</div>
        <div class="po-kpi-value">{{ totals.count }}</div>
      </div>
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-folder-kanban" aria-hidden="true" /></span>
        <div class="po-kpi-label">Project Site Stores</div>
        <div class="po-kpi-value">{{ totals.projectStores }}</div>
      </div>
      <div class="po-kpi po-tone-teal">
        <span class="po-kpi-icon"><span class="lucide-package" aria-hidden="true" /></span>
        <div class="po-kpi-label">Stock Movements</div>
        <div class="po-kpi-value">{{ totals.movements }}</div>
      </div>
    </div>

    <div class="po-section-title">Warehouses</div>
    <div
      v-if="!warehouses.data || warehouses.data.length === 0"
      class="mb-4 rounded-lg border border-dashed border-gray-300 bg-white px-4 py-6 text-center text-sm text-gray-500"
    >
      No warehouses configured yet.
    </div>
    <div v-else class="mb-4 po-card">
      <table class="w-full text-sm">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Warehouse</th>
            <th class="px-4 py-2 font-medium">Company</th>
            <th class="px-4 py-2 font-medium">Project</th>
            <th class="px-4 py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-100">
          <tr v-for="row in warehouses.data" :key="row.name">
            <td class="px-4 py-2 text-gray-900">{{ row.warehouse_name }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.company || '—' }}</td>
            <td class="px-4 py-2 text-gray-500">
              <span
                v-if="row.project"
                class="rounded-full bg-violet-100 px-2 py-0.5 text-xs font-medium text-violet-700"
              >
                {{ projectName(row.project) }}
              </span>
              <span v-else>—</span>
            </td>
            <td class="px-4 py-2">
              <span
                class="po-pill"
                :class="row.disabled ? 'bg-gray-100 text-gray-700' : 'bg-green-100 text-green-700'"
              >
                {{ row.disabled ? 'Disabled' : 'Active' }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="po-section-title">Items</div>
    <div v-if="items.list.error" class="po-alert">
      Could not load items: {{ (items.list.error as any).messages?.[0] || (items.list.error as any).message }}
    </div>
    <div v-else-if="items.list.loading && !items.data" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="!items.data || items.data.length === 0" class="po-empty mb-4">
      <span>No items yet. Add what you buy and stock, then order it in Procurement.</span>
      <button v-if="can('Item', 'create')" class="po-btn-primary" @click="itemForm = true">Add the first item</button>
    </div>
    <div v-else class="mb-4 po-card">
      <table class="w-full text-sm">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Item</th>
            <th class="px-4 py-2 font-medium">Group</th>
            <th class="px-4 py-2 font-medium">Unit</th>
            <th class="px-4 py-2 font-medium">Kind</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-100">
          <tr v-for="row in items.data" :key="row.name">
            <td class="px-4 py-2 text-gray-900">
              {{ row.item_name }}
              <span class="text-xs text-gray-500">{{ row.name }}</span>
            </td>
            <td class="px-4 py-2 text-gray-500">{{ row.item_group }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.stock_uom }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.is_stock_item ? 'Stock' : 'Service' }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="po-section-title">Recent Stock Movements</div>
    <div
      v-if="!stockEntries.data || stockEntries.data.length === 0"
      class="po-empty"
    >
      No stock movements yet. Receipts and issues at a site store will show here.
    </div>
    <div v-else class="po-card">
      <table class="w-full text-sm">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Type</th>
            <th class="px-4 py-2 font-medium">Date</th>
            <th class="px-4 py-2 font-medium">From</th>
            <th class="px-4 py-2 font-medium">To</th>
            <th class="px-4 py-2 font-medium">Project</th>
            <th class="px-4 py-2 font-medium">Value</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-100">
          <tr v-for="row in stockEntries.data" :key="row.name">
            <td class="px-4 py-2 text-gray-900">{{ row.stock_entry_type }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.posting_date }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.from_warehouse || '—' }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.to_warehouse || '—' }}</td>
            <td class="px-4 py-2 text-gray-500">{{ projectName(row.project) || '—' }}</td>
            <td class="px-4 py-2 text-gray-900">{{ money(row.total_outgoing_value) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <DocForm
      v-model="itemForm"
      title="New item"
      doctype="Item"
      :fields="itemFields"
      :defaults="{ is_stock_item: 1, stock_uom: 'Nos' }"
      @saved="items.reload()"
    />
    <DocForm
      v-model="storeForm"
      title="New store"
      doctype="Warehouse"
      :fields="storeFields"
      :defaults="storeDefaults"
      @saved="warehouses.reload()"
    />
  </AppShell>
</template>
