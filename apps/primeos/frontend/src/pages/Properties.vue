<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createListResource, createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import PriceList from '../components/PriceList.vue'
import { can, loadPermissions } from '../permissions'
import { planHas } from '../platform'
import { activeCompany } from '../companyStore'

loadPermissions(['Project', 'Property Unit', 'Unit Type'])

const search = ref('')
function listFilters() {
  const filters: Record<string, any> = {}
  if (activeCompany.value) filters.company = activeCompany.value
  if (search.value.trim()) filters.unit_code = ['like', `%${search.value.trim()}%`]
  return filters
}

const units = createListResource({
  doctype: 'Property Unit',
  fields: ['name', 'unit_code', 'project', 'project.project_name as project_name', 'company', 'unit_type', 'unit_type.type_name as type_name', 'tower', 'floor_no', 'size_sqft', 'status', 'status_is_demo', 'list_price', 'price_is_demo'],
  filters: listFilters(),
  orderBy: 'unit_code asc',
  pageLength: 50,
  auto: true,
})

// The four figures count every home, not only the page of them on the screen.
// A home that has been handed over is still a home that was sold.
const STATUSES = ['Available', 'Reserved', ['in', ['Sold', 'Handed Over']]] as const
const totals = ref<Record<string, number | null>>({ total: null, Available: null, Reserved: null, Sold: null })
/** some homes are only shown as sold or reserved, for a demo */
const demoSales = ref(false)
let countSeq = 0
function count(filters: Record<string, any>) {
  return createResource({ url: 'frappe.client.get_count', params: { doctype: 'Property Unit', filters } }).fetch()
}
async function loadTotals() {
  const seq = ++countSeq
  const base = activeCompany.value ? { company: activeCompany.value } : {}
  try {
    const [total, ...each] = await Promise.all([count(base), ...STATUSES.map((status) => count({ ...base, status }))])
    const demo = await count({ ...base, status_is_demo: 1 })
    if (seq !== countSeq) return
    demoSales.value = !!demo
    totals.value = { total, Available: each[0], Reserved: each[1], Sold: each[2] }
  } catch {
    if (seq === countSeq) totals.value = { total: null, Available: null, Reserved: null, Sold: null }
  }
}
loadTotals()

function reload() {
  // an answer still on its way belongs to the earlier search or company: drop it
  units.list.abort()
  units.update({ filters: listFilters() })
  units.reload()
}
let typing: ReturnType<typeof setTimeout> | undefined
watch(search, () => {
  clearTimeout(typing)
  typing = setTimeout(reload, 300)
})
watch(activeCompany, () => {
  reload()
  loadTotals()
})

const unitFields: FieldDef[] = [
  {
    fieldname: 'unit_code',
    label: 'Home code',
    type: 'text',
    reqd: true,
    readOnlyOnEdit: true,
    help: 'Your own code for the home, such as A-1203. It cannot be changed later.',
  },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true, readOnlyOnEdit: true },
  {
    fieldname: 'project',
    label: 'Project',
    type: 'link',
    doctype: 'Project',
    reqd: true,
    readOnlyOnEdit: true,
    filters: (v) => (v.company ? { company: v.company } : {}),
    clearOn: ['company'],
  },
  {
    fieldname: 'unit_type',
    label: 'Home type',
    type: 'link',
    doctype: 'Unit Type',
    filters: (v) => (v.project ? { project: v.project } : {}),
    clearOn: ['project'],
    help: 'The type carries the plans and pictures shown in the Studio.',
  },
  { fieldname: 'tower', label: 'Wing or tower', type: 'text' },
  { fieldname: 'floor_no', label: 'Floor', type: 'text' },
  { fieldname: 'view', label: 'Looks out on', type: 'text' },
  { fieldname: 'size_sqft', label: 'Size (sqft)', type: 'number' },
  { fieldname: 'list_price', label: 'List price', type: 'number' },
]
const typeFields: FieldDef[] = [
  { fieldname: 'type_name', label: 'Type name', type: 'text', reqd: true },
  { fieldname: 'project', label: 'Project', type: 'link', doctype: 'Project', reqd: true },
  { fieldname: 'kind', label: 'Kind', type: 'select', options: ['Apartment', 'House'], reqd: true },
  { fieldname: 'size_sqft', label: 'Size (sqft)', type: 'number', reqd: true },
  { fieldname: 'bedrooms', label: 'Bedrooms', type: 'number' },
  { fieldname: 'residence_class', label: 'Class', type: 'select', options: ['Standard', 'Sky Residence', 'Duplex', 'Penthouse'] },
  { fieldname: 'unit_count', label: 'Homes of this type', type: 'number', reqd: true },
]
// Homes belong to a project. Where the subscription has no Projects screen, the building or street
// they stand in is added here.
const placeFields: FieldDef[] = [
  { fieldname: 'project_name', label: 'Name', type: 'text', reqd: true, help: 'The building, street or estate your homes are in.' },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true },
]
const placeForm = ref(false)
const unitForm = ref<{ open: boolean; name: string | null }>({ open: false, name: null })
const typeForm = ref(false)
const priceList = ref(false)
const unitDefaults = computed(() => ({ company: activeCompany.value || '' }))
function saved() {
  reload()
  loadTotals()
}

const statusStyles: Record<string, string> = {
  Available: 'bg-green-100 text-green-700',
  Reserved: 'bg-amber-100 text-amber-700',
  Sold: 'bg-gray-200 text-gray-700',
  'Handed Over': 'bg-teal-100 text-teal-700',
}
const shown = (n: number | null) => (n === null ? '—' : n.toLocaleString())
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Property Inventory</h2>
        <p class="po-page-sub">Every unit, its price and its availability. A unit can only be reserved or sold once.</p>
      </div>
      <div class="po-page-actions">
        <button v-if="!planHas('projects') && can('Project', 'create')" class="po-btn" @click="placeForm = true">
          <span class="lucide-building-2" aria-hidden="true" />New building
        </button>
        <button v-if="can('Unit Type', 'create')" class="po-btn" @click="typeForm = true">
          <span class="lucide-layout-grid" aria-hidden="true" />New home type
        </button>
        <button v-if="can('Property Unit', 'write') && totals.total" class="po-btn" @click="priceList = true">
          <span class="lucide-table-2" aria-hidden="true" />Price list
        </button>
        <button v-if="can('Property Unit', 'create')" class="po-btn-primary" @click="unitForm = { open: true, name: null }">
          <span class="lucide-plus" aria-hidden="true" />New home
        </button>
      </div>
    </div>

    <div class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-building-2" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Units</div>
        <div class="po-kpi-value">{{ shown(totals.total) }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-house" aria-hidden="true" /></span>
        <div class="po-kpi-label">Available</div>
        <div class="po-kpi-value">{{ shown(totals.Available) }}</div>
      </div>
      <div class="po-kpi po-tone-amber">
        <span class="po-kpi-icon"><span class="lucide-bookmark-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Reserved</div>
        <div class="po-kpi-value">{{ shown(totals.Reserved) }}</div>
        <div v-if="demoSales" class="po-kpi-hint">Includes demo sales</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Sold</div>
        <div class="po-kpi-value">{{ shown(totals.Sold) }}</div>
        <div v-if="demoSales" class="po-kpi-hint">Includes demo sales</div>
      </div>
    </div>

    <div class="mb-4 max-w-sm">
      <label class="po-label" for="unit-search">Find a home</label>
      <input id="unit-search" v-model="search" type="search" class="po-input" placeholder="Home code, such as A-12" autocomplete="off" />
    </div>

    <div v-if="units.list.loading && !units.data" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="units.list.error" class="po-alert">
      Could not load units: {{ units.list.error.messages?.[0] || units.list.error.message }}
    </div>
    <div
      v-else-if="!units.data || units.data.length === 0"
      class="po-empty"
    >
      <p>{{ search.trim() ? 'No home matches that code.' : 'No property units yet.' }}</p>
      <button
        v-if="!search.trim() && can('Property Unit', 'create')"
        class="po-btn-primary mt-3"
        @click="unitForm = { open: true, name: null }"
      >
        <span class="lucide-plus" aria-hidden="true" />New home
      </button>
    </div>
    <table v-else class="po-table">
      <thead class="po-thead">
        <tr>
          <th class="px-4 py-2 font-medium">Unit</th>
          <th class="px-4 py-2 font-medium">Project</th>
          <th class="px-4 py-2 font-medium">Type</th>
          <th class="px-4 py-2 font-medium">Size (sqft)</th>
          <th class="px-4 py-2 font-medium">List Price</th>
          <th class="px-4 py-2 font-medium">Status</th>
          <th class="px-4 py-2 font-medium"><span class="sr-only">Actions</span></th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="row in units.data" :key="row.name">
          <td class="px-4 py-3 font-medium text-gray-900">
            {{ row.unit_code }}
            <div v-if="row.tower || row.floor_no" class="text-xs font-normal text-gray-500">
              {{ [row.tower, row.floor_no ? `Floor ${row.floor_no}` : ''].filter(Boolean).join(' · ') }}
            </div>
          </td>
          <td class="px-4 py-3 text-gray-600">{{ row.project_name || row.project }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.type_name || row.unit_type || '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.size_sqft != null ? Number(row.size_sqft).toLocaleString() : '—' }}</td>
          <td class="px-4 py-3 text-gray-600">{{ row.list_price != null ? Number(row.list_price).toLocaleString(undefined, { maximumFractionDigits: 0 }) : '—' }}<div v-if="row.price_is_demo" class="po-demo mt-1">Demo price</div></td>
          <td class="px-4 py-3">
            <span
              class="po-pill"
              :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'"
              >{{ row.status }}</span
            >
            <span v-if="row.status_is_demo" class="po-demo ml-1">Demo</span>
          </td>
          <td class="px-4 py-3">
            <div class="flex justify-end">
              <button
                v-if="can('Property Unit', 'write')"
                class="po-btn"
                :aria-label="`Edit ${row.unit_code}`"
                @click="unitForm = { open: true, name: row.name }"
              >
                Edit
              </button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="units.data?.length && units.hasNextPage" class="mt-4 text-center">
      <button class="po-btn" :disabled="units.list.loading" @click="units.next()">
        {{ units.list.loading ? 'Loading…' : 'Show more homes' }}
      </button>
    </div>

    <DocForm
      v-model="unitForm.open"
      :title="unitForm.name ? `Edit ${unitForm.name}` : 'New home'"
      doctype="Property Unit"
      :name="unitForm.name"
      :fields="unitFields"
      :defaults="unitDefaults"
      @saved="saved"
    />
    <PriceList v-model="priceList" @saved="saved" />
    <DocForm v-model="placeForm" title="New building" doctype="Project" :fields="placeFields" :defaults="unitDefaults" />
    <DocForm v-model="typeForm" title="New home type" doctype="Unit Type" :fields="typeFields" />
  </AppShell>
</template>
