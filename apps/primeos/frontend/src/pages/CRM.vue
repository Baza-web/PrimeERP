<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { call, createResource, Dialog } from 'frappe-ui'
import ClientSheet from '../components/ClientSheet.vue'
import AppShell from '../components/AppShell.vue'
import DialogActions from '../components/DialogActions.vue'
import FilesDialog from '../components/FilesDialog.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import LinkField from '../components/LinkField.vue'
import { act } from '../docActions'
import { can, loadPermissions } from '../permissions'

loadPermissions(['Lead', 'Customer', 'Client Meeting'])

const activeTab = ref<'leads' | 'customers'>('leads')

const summary = createResource({
  url: 'primeos.prime_os.crm_report.summary',
  auto: true,
})

const leads = createResource({
  url: 'primeos.prime_os.crm_report.list_leads',
  auto: true,
})

const customers = createResource({
  url: 'primeos.prime_os.crm_report.list_customers',
  auto: true,
})

const selectedLead = ref<string | null>(null)
const selectedCustomer = ref<string | null>(null)

function reloadAll() {
  summary.reload()
  leads.reload()
  customers.reload()
}

// A lead's status is offered only where a person decides it. ERPNext sets "Converted" itself when
// a Customer is created from the lead, and rewrites "Opportunity" / "Quotation" / "Lost Quotation"
// to "Open" on save unless one of its own Opportunity or Quotation records backs them (PRIME OS
// uses Property Quotation instead), so offering those would only appear to save.
const leadFields: FieldDef[] = [
  { fieldname: 'first_name', label: 'First Name', type: 'text' },
  { fieldname: 'last_name', label: 'Last Name', type: 'text' },
  {
    fieldname: 'company_name',
    label: 'Organisation',
    type: 'text',
    help: 'For a lead that is a business. A lead needs a person\'s name or an organisation.',
  },
  { fieldname: 'mobile_no', label: 'Mobile', type: 'text' },
  { fieldname: 'email_id', label: 'Email', type: 'text' },
  {
    fieldname: 'lead_owner',
    label: 'Looked after by',
    type: 'link',
    doctype: 'User',
    filters: { enabled: 1, user_type: 'System User' },
    help: 'The person who follows this lead up. It is you unless you choose someone else.',
  },
  { fieldname: 'source', label: 'Source', type: 'link', doctype: 'Lead Source' },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true },
  {
    fieldname: 'prime_project',
    label: 'Project of Interest',
    type: 'link',
    doctype: 'Project',
    filters: (v) => (v.company ? { company: v.company } : {}),
    clearOn: ['company'],
  },
  {
    fieldname: 'status',
    label: 'Status',
    type: 'select',
    reqd: true,
    options: ['Lead', 'Open', 'Replied', 'Interested', 'Do Not Contact'],
  },
]

const customerFields: FieldDef[] = [
  { fieldname: 'customer_name', label: 'Customer Name', type: 'text', reqd: true },
  { fieldname: 'customer_type', label: 'Type', type: 'select', reqd: true, options: ['Individual', 'Company', 'Partnership'] },
  { fieldname: 'customer_group', label: 'Customer Group', type: 'link', doctype: 'Customer Group', reqd: true, filters: { is_group: 0 } },
  { fieldname: 'territory', label: 'Territory', type: 'link', doctype: 'Territory' },
]

const filesOpen = ref(false)
// opened from the search: the lead or customer it names, with its details in sight
const route = useRoute()
watch(
  () => route.query,
  ({ lead, customer }) => {
    if (!lead && !customer) return
    // entered since the list was read
    const list = lead ? leads : customers
    if (list.data && !list.data.some((r: any) => r.name === (lead || customer))) list.reload()
    activeTab.value = lead ? 'leads' : 'customers'
    if (lead) selectedLead.value = String(lead)
    else selectedCustomer.value = String(customer)
  },
  { immediate: true },
)
// once for each search: not again when the list is read anew after an edit
let sought: unknown = null
watch(
  () => [route.query, leads.data, customers.data] as const,
  async ([query]) => {
    const list = query.lead ? leads.data : query.customer ? customers.data : null
    if (sought === query || !list?.some((r: any) => r.name === (query.lead || query.customer))) return
    sought = query
    await nextTick()
    document.querySelector('.po-row-selected')?.scrollIntoView({ block: 'nearest' })
    document.querySelector('.po-crm-card')?.scrollIntoView({ block: window.innerWidth < 768 ? 'start' : 'nearest' })
  },
  { immediate: true },
)
const leadForm = ref<{ open: boolean; name: string | null }>({ open: false, name: null })
const customerForm = ref<{ open: boolean; name: string | null }>({ open: false, name: null })

const currentLead = computed(() => (leads.data || []).find((r: any) => r.name === selectedLead.value))

const convert = ref<{ open: boolean; group: string | null; type: string; busy: boolean }>({
  open: false,
  group: null,
  type: 'Individual',
  busy: false,
})

function openConvert(row: any) {
  // ERPNext's own mapping makes a lead with an organisation a Company customer.
  convert.value = { open: true, group: null, type: row.company_name ? 'Company' : 'Individual', busy: false }
}

async function convertLead() {
  if (!selectedLead.value || !convert.value.group || convert.value.busy) return
  convert.value.busy = true
  const ok = await act('Lead converted to customer', () =>
    call('primeos.prime_os.crm_report.convert_lead', {
      lead: selectedLead.value,
      customer_group: convert.value.group,
      customer_type: convert.value.type,
    }),
  )
  convert.value.busy = false
  if (ok) {
    convert.value.open = false
    reloadAll()
  }
}

const leadStatusColor: Record<string, string> = {
  Lead: 'bg-gray-100 text-gray-700',
  Open: 'bg-blue-100 text-blue-700',
  Replied: 'bg-blue-100 text-blue-700',
  Opportunity: 'bg-violet-100 text-violet-700',
  Quotation: 'bg-amber-100 text-amber-700',
  'Lost Quotation': 'bg-red-100 text-red-700',
  Interested: 'bg-violet-100 text-violet-700',
  Converted: 'bg-green-100 text-green-700',
  'Do Not Contact': 'bg-gray-100 text-gray-500',
}

const stageColor: Record<string, string> = {
  New: 'bg-gray-100 text-gray-700',
  'Site Visit': 'bg-blue-100 text-blue-700',
  Quotation: 'bg-amber-100 text-amber-700',
  Converted: 'bg-green-100 text-green-700',
}
</script>

<template>
  <AppShell>
    <h2 class="po-page-title">CRM</h2>
    <p class="po-page-sub">
      Every lead and customer in one place. A lead's stage follows its real site visits and quotations.
    </p>

    <div class="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
      <div class="po-kpi po-tone-sky">
        <span class="po-kpi-icon"><span class="lucide-user-plus" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Leads</div>
        <div class="po-kpi-value">{{ summary.data?.total_leads ?? '—' }}</div>
      </div>
      <div class="po-kpi po-tone-sky">
        <span class="po-kpi-icon"><span class="lucide-clock" aria-hidden="true" /></span>
        <div class="po-kpi-label">Open Leads</div>
        <div class="po-kpi-value">{{ summary.data?.open_leads ?? '—' }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Converted</div>
        <div class="po-kpi-value">{{ summary.data?.converted ?? '—' }}</div>
      </div>
      <div class="po-kpi po-tone-violet">
        <span class="po-kpi-icon"><span class="lucide-users" aria-hidden="true" /></span>
        <div class="po-kpi-label">Customers</div>
        <div class="po-kpi-value">{{ summary.data?.total_customers ?? '—' }}</div>
      </div>
    </div>

    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <div class="po-tabs">
        <button
          class="po-tab"
          :class="activeTab === 'leads' ? 'po-tab-active' : ''"
          @click="activeTab = 'leads'"
        >
          Leads
        </button>
        <button
          class="po-tab"
          :class="activeTab === 'customers' ? 'po-tab-active' : ''"
          @click="activeTab = 'customers'"
        >
          Customers
        </button>
      </div>
      <button
        v-if="activeTab === 'leads' && can('Lead', 'create')"
        class="po-btn-primary"
        @click="leadForm = { open: true, name: null }"
      >
        New Lead
      </button>
      <button
        v-else-if="activeTab === 'customers' && can('Customer', 'create')"
        class="po-btn-primary"
        @click="customerForm = { open: true, name: null }"
      >
        New Customer
      </button>
    </div>

    <template v-if="activeTab === 'leads'">
      <div
        v-if="!leads.data || leads.data.length === 0"
        class="po-empty"
      >
        No leads yet.
      </div>
      <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div class="po-card md:col-span-2">
          <table class="w-full text-sm">
            <thead class="po-thead">
              <tr>
                <th class="px-4 py-2 font-medium">Name</th>
                <th class="px-4 py-2 font-medium">Status</th>
                <th class="px-4 py-2 font-medium">Pipeline Stage</th>
                <th class="px-4 py-2 font-medium">Project of Interest</th>
                <th class="px-4 py-2 font-medium">Owner</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100">
              <tr
                v-for="row in leads.data"
                :key="row.name"
                class="cursor-pointer"
                :class="{ 'po-row-selected': selectedLead === row.name }"
                @click="selectedLead = row.name"
              >
                <td class="px-4 py-2 text-gray-900">
                  <!-- a real button, so a lead can be selected (and then edited) from the keyboard -->
                  <button
                    type="button"
                    class="po-row-button"
                    :aria-pressed="selectedLead === row.name"
                    @click.stop="selectedLead = row.name"
                  >
                    {{ row.lead_name || row.name }}
                  </button>
                </td>
                <td class="px-4 py-2">
                  <span
                    class="po-pill"
                    :class="leadStatusColor[row.status] || 'bg-gray-100 text-gray-700'"
                  >
                    {{ row.status }}
                  </span>
                </td>
                <td class="px-4 py-2">
                  <span
                    class="po-pill"
                    :class="stageColor[row.pipeline_stage] || 'bg-gray-100 text-gray-700'"
                  >
                    {{ row.pipeline_stage }}
                  </span>
                </td>
                <td class="px-4 py-2 text-gray-500">{{ row.project_name || row.prime_project || '—' }}</td>
                <td class="px-4 py-2 text-gray-500 [overflow-wrap:anywhere]">{{ row.owner_name || row.lead_owner || 'Nobody yet' }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="po-card po-crm-card p-4 md:col-span-1">
          <div v-if="!selectedLead" class="text-sm text-gray-500">Select a lead to see its details.</div>
          <template v-else>
            <template v-for="row in leads.data" :key="row.name">
              <div v-if="row.name === selectedLead">
                <div class="mb-1 text-sm font-medium text-gray-900">{{ row.lead_name || row.name }}</div>
                <div class="mb-3 text-xs text-gray-500">Source: {{ row.came_from || row.source || 'Not recorded' }}</div>
                <p v-if="row.prime_enquiry" class="po-crm-asked mb-3 rounded-lg bg-gray-50 p-3 text-sm text-gray-800">{{ row.prime_enquiry }}</p>
                <div class="space-y-1.5 text-sm">
                  <div class="flex justify-between"><span class="text-gray-500">Email</span><span class="text-gray-900">{{ row.email_id || '—' }}</span></div>
                  <div class="flex justify-between"><span class="text-gray-500">Mobile</span><span class="text-gray-900">{{ row.mobile_no || '—' }}</span></div>
                  <div class="flex justify-between"><span class="text-gray-500">Territory</span><span class="text-gray-900">{{ row.territory || '—' }}</span></div>
                  <div class="flex justify-between"><span class="text-gray-500">Company</span><span class="text-gray-900">{{ row.company || '—' }}</span></div>
                </div>
                <div class="mt-4 flex gap-2">
                  <button
                    v-if="can('Lead', 'write')"
                    class="rounded-md border border-gray-300 px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50"
                    @click="leadForm = { open: true, name: row.name }"
                  >
                    Edit
                  </button>
                  <button
                    v-if="row.status !== 'Converted' && can('Lead', 'write') && can('Customer', 'create')"
                    class="po-btn-success"
                    @click="openConvert(row)"
                  >
                    Convert to Customer
                  </button>
                </div>
                <ClientSheet v-if="can('Client Meeting', 'read')" :lead="row.name" />
              </div>
            </template>
          </template>
        </div>
      </div>
    </template>

    <template v-else>
      <div
        v-if="!customers.data || customers.data.length === 0"
        class="po-empty"
      >
        No customers yet.
      </div>
      <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div class="po-card md:col-span-2">
          <table class="w-full text-sm">
            <thead class="po-thead">
              <tr>
                <th class="px-4 py-2 font-medium">Name</th>
                <th class="px-4 py-2 font-medium">Group</th>
                <th class="px-4 py-2 font-medium">Territory</th>
                <th class="px-4 py-2 font-medium">Linked Units</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100">
              <tr
                v-for="row in customers.data"
                :key="row.name"
                class="cursor-pointer"
                :class="{ 'po-row-selected': selectedCustomer === row.name }"
                @click="selectedCustomer = row.name"
              >
                <td class="px-4 py-2 text-gray-900">
                  <button
                    type="button"
                    class="po-row-button"
                    :aria-pressed="selectedCustomer === row.name"
                    @click.stop="selectedCustomer = row.name"
                  >
                    {{ row.customer_name }}
                  </button>
                </td>
                <td class="px-4 py-2 text-gray-500">{{ row.customer_group || '—' }}</td>
                <td class="px-4 py-2 text-gray-500">{{ row.territory || '—' }}</td>
                <td class="px-4 py-2 text-gray-500">{{ row.linked_units.length || 0 }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="po-card po-crm-card p-4 md:col-span-1">
          <div v-if="!selectedCustomer" class="text-sm text-gray-500">Select a customer to see its details.</div>
          <template v-else>
            <template v-for="row in customers.data" :key="row.name">
              <div v-if="row.name === selectedCustomer">
                <div class="mb-1 text-sm font-medium text-gray-900">{{ row.customer_name }}</div>
                <div class="mb-3 text-xs text-gray-500">{{ row.customer_type }}</div>
                <div class="space-y-1.5 text-sm mb-3">
                  <div class="flex justify-between"><span class="text-gray-500">Email</span><span class="text-gray-900">{{ row.email_id || '—' }}</span></div>
                  <div class="flex justify-between"><span class="text-gray-500">Mobile</span><span class="text-gray-900">{{ row.mobile_no || '—' }}</span></div>
                </div>
                <div class="po-section-title">Linked Units</div>
                <div v-if="row.linked_units.length === 0" class="text-sm text-gray-400">No reservations or signed agreements yet.</div>
                <ul v-else class="space-y-1 text-sm text-gray-900">
                  <li v-for="unit in row.linked_units" :key="unit">{{ unit }}</li>
                </ul>
                <div class="mt-4 flex gap-2">
                  <button v-if="can('Customer', 'write')" class="po-btn" @click="customerForm = { open: true, name: row.name }">Edit</button>
                  <button class="po-btn" @click="filesOpen = true"><span class="lucide-paperclip" aria-hidden="true" />Files</button>
                </div>
              </div>
            </template>
          </template>
        </div>
      </div>
    </template>

    <FilesDialog v-if="selectedCustomer" v-model="filesOpen" doctype="Customer" :name="selectedCustomer" :may-add="can('Customer', 'write')" />
    <DocForm
      v-model="leadForm.open"
      :title="leadForm.name ? 'Edit Lead' : 'New Lead'"
      doctype="Lead"
      :name="leadForm.name"
      :fields="leadFields"
      :defaults="{ status: 'Lead' }"
      @saved="reloadAll"
    />
    <DocForm
      v-model="customerForm.open"
      :title="customerForm.name ? 'Edit Customer' : 'New Customer'"
      doctype="Customer"
      :name="customerForm.name"
      :fields="customerFields"
      :defaults="{ customer_type: 'Individual' }"
      @saved="reloadAll"
    />
    <Dialog v-model="convert.open" title="Convert Lead to Customer">
      <template #actions>
        <DialogActions
          confirm-label="Convert"
          :busy="convert.busy"
          :disabled="!convert.group"
          @cancel="convert.open = false"
          @confirm="convertLead"
        />
      </template>
      <template #default>
        <p class="mb-3 text-sm text-gray-500">
          Creates a Customer from {{ currentLead?.lead_name || selectedLead }} and marks the lead Converted.
        </p>
        <label class="po-label" for="convert-type">Customer Type</label>
        <select id="convert-type" v-model="convert.type" class="po-input mb-3">
          <option>Individual</option>
          <option>Company</option>
          <option>Partnership</option>
        </select>
        <label class="po-label" for="convert-group">Customer Group <span class="text-red-600">*</span></label>
        <LinkField v-model="convert.group" doctype="Customer Group" :filters="{ is_group: 0 }" input-id="convert-group" />
      </template>
    </Dialog>
  </AppShell>
</template>
