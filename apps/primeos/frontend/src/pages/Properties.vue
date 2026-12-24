<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { call, createListResource, createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import PriceList from '../components/PriceList.vue'
import { can, loadPermissions } from '../permissions'
import { planHas } from '../platform'
import { activeCompany } from '../companyStore'

loadPermissions(['Project', 'Property Unit', 'Unit Type'])

const route = useRoute()
// opened from the search: that home
const search = ref(String(route.query.home || ''))
watch(
  () => route.query,
  (query) => {
    if (query.home) {
      wish.value = noWish()
      search.value = String(query.home)
    } else if (query.find) wish.value.status = 'Available'
  },
)
// ---- find my home: what the buyer wants, over every project
const noWish = () => ({ project: '', bedrooms: 0, view: '', budget: '' as number | '', status: '' })
const wish = ref({ ...noWish(), status: route.query.find ? 'Available' : '' })
const wished = computed(() => !!(search.value.trim() || wish.value.project || wish.value.bedrooms || wish.value.view || wish.value.budget || wish.value.status))
function clearWish() {
  search.value = ''
  wish.value = noWish()
}
type TypeRow = { name: string; bedrooms: number; project: string }
const choices = ref<{ types: TypeRow[]; projects: { project: string; project_name: string }[]; views: { view: string; project: string }[] }>({ types: [], projects: [], views: [] })
let choicesSeq = 0
async function loadChoices() {
  const seq = ++choicesSeq
  const filters = activeCompany.value ? { company: activeCompany.value } : {}
  const list = (doctype: string, more: Record<string, any>) => call('frappe.client.get_list', { doctype, filters, limit_page_length: 0, ...more })
  try {
    const [types, projects, views] = await Promise.all([
      list('Unit Type', { fields: ['name', 'bedrooms', 'project'] }),
      list('Property Unit', { fields: ['project', 'project.project_name as project_name'], group_by: 'project', order_by: 'project asc' }),
      list('Property Unit', { fields: ['view', 'project'], filters: { ...filters, view: ['is', 'set'] }, group_by: 'view, project', order_by: 'view asc' }),
    ])
    if (seq === choicesSeq) choices.value = { types, projects: projects.filter((p: any) => p.project), views }
  } catch {
    // the list of homes itself says what is wrong; the choices stay empty
  }
}
const ofProject = (row: { project: string }) => !wish.value.project || row.project === wish.value.project
const bedroomChoices = computed(() => [...new Set(choices.value.types.filter(ofProject).map((t) => t.bedrooms).filter(Boolean))].sort((a, b) => a - b))
const viewChoices = computed(() => [...new Set(choices.value.views.filter(ofProject).map((v) => v.view))])
watch(
  () => wish.value.project,
  () => {
    // what the project chosen does not have is not asked for
    if (!bedroomChoices.value.includes(wish.value.bedrooms)) wish.value.bedrooms = 0
    if (!viewChoices.value.includes(wish.value.view)) wish.value.view = ''
  },
)
function listFilters() {
  const w = wish.value
  const filters: any[] = []
  if (activeCompany.value) filters.push(['company', '=', activeCompany.value])
  if (search.value.trim()) filters.push(['unit_code', 'like', `%${search.value.trim()}%`])
  if (w.project) filters.push(['project', '=', w.project])
  if (w.view) filters.push(['view', '=', w.view])
  if (w.status) filters.push(w.status === 'Sold' ? ['status', 'in', ['Sold', 'Handed Over']] : ['status', '=', w.status])
  // a home without a price is not within anybody's budget
  if (w.budget) filters.push(['list_price', '<=', w.budget], ['list_price', '>', 0])
  if (w.bedrooms) filters.push(['unit_type', 'in', [...choices.value.types.filter((t) => t.bedrooms === w.bedrooms).map((t) => t.name), '-']])
  return filters
}
const fit = ref<number | null>(null)
let fitSeq = 0
async function countFit() {
  const seq = ++fitSeq
  fit.value = null
  if (!wished.value) return
  try {
    const n = await count(listFilters())
    if (seq === fitSeq) fit.value = n
  } catch {
    // the list says it
  }
}
loadChoices()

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
function count(filters: Record<string, any> | any[]) {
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
countFit()

function reload() {
  // an answer still on its way belongs to the earlier search or company: drop it
  units.list.abort()
  units.update({ filters: listFilters() })
  units.reload()
  countFit()
}
let typing: ReturnType<typeof setTimeout> | undefined
watch([search, wish], () => {
  clearTimeout(typing)
  typing = setTimeout(reload, 300)
}, { deep: true })
watch(activeCompany, () => {
  // the projects and views of the company before
  wish.value = { ...noWish(), status: wish.value.status }
  loadChoices()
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

    <section class="po-card mb-5 p-4" aria-labelledby="unit-find">
      <div class="mb-3 flex min-h-11 flex-wrap items-center justify-between gap-2">
        <div>
          <h3 id="unit-find" class="text-lg font-extrabold text-gray-900">Find my home</h3>
          <p class="text-sm text-gray-600" role="status">{{ !wished ? 'Say what the buyer wants.' : fit === null ? 'Looking…' : `${shown(fit)} ${fit === 1 ? 'home fits' : 'homes fit'}` }}</p>
        </div>
        <button v-if="wished" type="button" class="po-btn min-h-11" @click="clearWish"><span class="lucide-x" aria-hidden="true" />Clear</button>
      </div>
      <div class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <div v-if="choices.projects.length > 1" class="col-span-2 md:col-span-1">
          <label class="po-label" for="unit-project">Project</label>
          <select id="unit-project" v-model="wish.project" class="po-input"><option value="">Every project</option><option v-for="p in choices.projects" :key="p.project" :value="p.project">{{ p.project_name || p.project }}</option></select>
        </div>
        <div>
          <label class="po-label" for="unit-beds">Bedrooms</label>
          <select id="unit-beds" v-model.number="wish.bedrooms" class="po-input"><option :value="0">Any</option><option v-for="b in bedroomChoices" :key="b" :value="b">{{ b }}</option></select>
        </div>
        <div>
          <label class="po-label" for="unit-view">Looks out on</label>
          <select id="unit-view" v-model="wish.view" class="po-input"><option value="">Any view</option><option v-for="v in viewChoices" :key="v" :value="v">{{ v }}</option></select>
        </div>
        <div>
          <label class="po-label" for="unit-budget">Highest price</label>
          <input id="unit-budget" v-model.number="wish.budget" type="number" min="0" step="any" inputmode="decimal" class="po-input" placeholder="Any" autocomplete="off" />
        </div>
        <div>
          <label class="po-label" for="unit-status">Status</label>
          <select id="unit-status" v-model="wish.status" class="po-input"><option value="">Any</option><option>Available</option><option>Reserved</option><option>Sold</option></select>
        </div>
        <div class="col-span-2 md:col-span-1">
          <label class="po-label" for="unit-search">Home code</label>
          <input id="unit-search" v-model="search" type="search" class="po-input" placeholder="Such as A-12" autocomplete="off" />
        </div>
      </div>
    </section>

    <div v-if="units.list.loading && !units.data" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="units.list.error" class="po-alert">
      Could not load units: {{ units.list.error.messages?.[0] || units.list.error.message }}
    </div>
    <div
      v-else-if="!units.data || units.data.length === 0"
      class="po-empty"
    >
      <p>{{ wished ? 'No home fits all of this. Try a higher price, or any view.' : 'No property units yet.' }}</p>
      <button
        v-if="!wished && can('Property Unit', 'create')"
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
            <div class="flex justify-end gap-2">
              <router-link v-if="planHas('studio')" :to="`/prime-os/studio?project=${encodeURIComponent(row.project)}&home=${encodeURIComponent(row.name)}`" class="po-btn" :aria-label="`See ${row.unit_code} in the Studio`">See it</router-link>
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
