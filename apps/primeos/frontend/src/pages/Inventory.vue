<script setup lang="ts">
import { computed, ref } from 'vue'
import { createListResource, createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { projectName } from '../projectNames'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import ReceiveDelivery from '../components/ReceiveDelivery.vue'
import UseMaterial, { type Held } from '../components/UseMaterial.vue'
import { can, loadPermissions } from '../permissions'
import { activeCompany } from '../companyStore'
import { localToday } from '../salesMessages'

loadPermissions(['Item', 'Warehouse', 'Purchase Receipt', 'Stock Entry'])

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
    'total_incoming_value',
  ],
  filters: { docstatus: 1, company: ['not like', '_Test%'] },
  orderBy: 'posting_date desc',
  pageLength: 50,
  auto: true,
})

const inStore = createResource({ url: 'primeos.prime_os.stores.in_store', auto: true })
const held = computed<Held[]>(() => inStore.data || [])

// orders with goods still to come, the soonest first
const coming = createListResource({
  doctype: 'Purchase Order',
  fields: ['name', 'supplier_name', 'project', 'schedule_date', 'per_received'],
  filters: { docstatus: 1, status: ['in', ['To Receive and Bill', 'To Receive']], company: ['not like', '_Test%'] },
  orderBy: 'schedule_date asc',
  pageLength: 50,
  auto: true,
})
const deliveries = createListResource({
  doctype: 'Purchase Receipt',
  fields: ['name', 'supplier_name', 'posting_date', 'project', 'supplier_delivery_note', 'set_warehouse', 'base_net_total'],
  filters: { docstatus: 1, is_return: 0, company: ['not like', '_Test%'] },
  orderBy: 'posting_date desc',
  pageLength: 50,
  auto: true,
})
const receiving = ref<string | null>(null)
const using = ref(false)
function moved() {
  inStore.reload()
  coming.reload()
  deliveries.reload()
  stockEntries.reload()
}
const late = (day?: string) => !!day && day < localToday()

// deliveries and use in one list, the newest first
const movements = computed(() =>
  [
    ...(deliveries.data || []).map((r: any) => ({
      key: r.name, what: 'Delivery', day: r.posting_date, from: r.supplier_name, to: r.set_warehouse, project: r.project, value: r.base_net_total, note: r.supplier_delivery_note,
    })),
    ...(stockEntries.data || []).map((r: any) => ({
      key: r.name, what: r.stock_entry_type === 'Material Issue' ? 'Used on site' : r.stock_entry_type, day: r.posting_date, from: r.from_warehouse, to: r.to_warehouse, project: r.project,
      value: r.total_outgoing_value || r.total_incoming_value, note: '',
    })),
  ].sort((a, b) => (a.day < b.day ? 1 : a.day > b.day ? -1 : 0)),
)

const totals = computed(() => {
  const rows = warehouses.data || []
  return {
    count: rows.length,
    projectStores: rows.filter((w: any) => w.project).length,
    movements: movements.value.length,
    coming: (coming.data || []).length,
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
        <button v-if="can('Item', 'create')" class="po-btn" @click="itemForm = true">
          <span class="lucide-plus" aria-hidden="true" />New item
        </button>
        <button v-if="can('Stock Entry', 'submit') && held.some((h) => h.qty > 0)" class="po-btn-primary" @click="using = true">
          <span class="lucide-hard-hat" aria-hidden="true" />Use material
        </button>
      </div>
    </div>

    <div class="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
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
      <div class="po-kpi po-tone-sky">
        <span class="po-kpi-icon"><span class="lucide-truck" aria-hidden="true" /></span>
        <div class="po-kpi-label">Deliveries to come</div>
        <div class="po-kpi-value">{{ totals.coming }}</div>
      </div>
      <div class="po-kpi po-tone-teal">
        <span class="po-kpi-icon"><span class="lucide-package" aria-hidden="true" /></span>
        <div class="po-kpi-label">Stock Movements</div>
        <div class="po-kpi-value">{{ totals.movements }}</div>
      </div>
    </div>

    <template v-if="coming.data?.length">
      <div class="po-section-title">Deliveries to come</div>
      <div class="mb-4 po-card">
        <table class="w-full text-sm">
          <thead class="po-thead">
            <tr>
              <th class="px-4 py-2 font-medium">Supplier</th>
              <th class="px-4 py-2 font-medium">Project</th>
              <th class="px-4 py-2 font-medium">Due</th>
              <th class="px-4 py-2 font-medium">Received</th>
              <th v-if="can('Purchase Receipt', 'submit')" class="px-4 py-2 font-medium"><span class="sr-only">Record</span></th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr v-for="row in coming.data" :key="row.name">
              <td class="px-4 py-2 text-gray-900">{{ row.supplier_name }} <span class="text-xs text-gray-500">{{ row.name }}</span></td>
              <td class="px-4 py-2 text-gray-500">{{ projectName(row.project) || '—' }}</td>
              <td class="whitespace-nowrap px-4 py-2 text-gray-500">
                {{ row.schedule_date || '—' }} <span v-if="late(row.schedule_date)" class="po-pill bg-red-100 text-red-700">Late</span>
              </td>
              <td class="px-4 py-2 text-gray-500">{{ Math.round(row.per_received || 0) }}%</td>
              <td v-if="can('Purchase Receipt', 'submit')" class="px-4 py-2 text-right">
                <button class="po-btn" :aria-label="`Record a delivery from ${row.supplier_name}, order ${row.name}`" @click="receiving = row.name">Record delivery</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <div class="po-section-title">In store now</div>
    <div v-if="inStore.error" class="po-alert">
      Could not load what is in store: {{ (inStore.error as any).messages?.[0] || (inStore.error as any).message }}
    </div>
    <div v-else-if="inStore.loading && !inStore.data" class="mb-4 text-sm text-gray-500">Loading…</div>
    <div v-else-if="!held.length" class="po-empty mb-4">Nothing in store yet. A recorded delivery shows here.</div>
    <div v-else class="mb-4 po-card">
      <table class="w-full text-sm">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Item</th>
            <th class="px-4 py-2 font-medium">Store</th>
            <th class="px-4 py-2 font-medium">Project</th>
            <th class="px-4 py-2 font-medium">Quantity</th>
            <th class="px-4 py-2 font-medium">Value</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-100">
          <tr v-for="row in held" :key="row.item + row.store">
            <td class="px-4 py-2 text-gray-900">{{ row.item_name }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.store }}</td>
            <td class="px-4 py-2 text-gray-500">{{ projectName(row.project) || '—' }}</td>
            <td class="whitespace-nowrap px-4 py-2" :class="row.qty < 0 ? 'text-red-700' : 'text-gray-900'">{{ row.qty.toLocaleString() }} {{ row.unit }}</td>
            <td class="px-4 py-2 text-gray-900">{{ money(row.value) }}</td>
          </tr>
        </tbody>
      </table>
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
      v-if="!movements.length"
      class="po-empty"
    >
      No stock movements yet. Deliveries and material used on site will show here.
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
          <tr v-for="row in movements" :key="row.key">
            <td class="px-4 py-2 text-gray-900">{{ row.what }} <span v-if="row.note" class="text-xs text-gray-500">note {{ row.note }}</span></td>
            <td class="whitespace-nowrap px-4 py-2 text-gray-500">{{ row.day }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.from || '—' }}</td>
            <td class="px-4 py-2 text-gray-500">{{ row.to || '—' }}</td>
            <td class="px-4 py-2 text-gray-500">{{ projectName(row.project) || '—' }}</td>
            <td class="px-4 py-2 text-gray-900">{{ money(row.value) }}</td>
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
    <ReceiveDelivery :order="receiving" @close="receiving = null" @saved="moved" />
    <UseMaterial :open="using" :held="held" @close="using = false" @saved="moved" />
  </AppShell>
</template>
