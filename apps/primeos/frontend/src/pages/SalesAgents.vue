<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { projectName } from '../projectNames'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import { can, loadPermissions } from '../permissions'
import { activeCompany } from '../companyStore'
import { confirmAct } from '../confirm'
import { runDocMethod } from '../docActions'

loadPermissions(['Sales Agent'])

const agentFields: FieldDef[] = [
  { fieldname: 'agent_name', label: 'Name', type: 'text', reqd: true },
  {
    fieldname: 'agent_type',
    label: 'Type',
    type: 'select',
    options: ['Internal Executive', 'Broker', 'Channel Partner'],
    reqd: true,
  },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true, readOnlyOnEdit: true },
  {
    fieldname: 'project',
    label: 'Project',
    type: 'link',
    doctype: 'Project',
    filters: (v) => (v.company ? { company: v.company } : {}),
    clearOn: ['company'],
    help: 'Leave empty for an agent who sells every project of the company.',
  },
  {
    fieldname: 'reports_to',
    label: 'Reports to',
    type: 'link',
    doctype: 'Sales Agent',
    filters: (v) => (v.company ? { company: v.company } : {}),
    clearOn: ['company'],
  },
  { fieldname: 'user', label: 'Their sign-in', type: 'link', doctype: 'User', filters: { enabled: 1 }, help: 'Only for staff who use PRIME OS.' },
  { fieldname: 'join_date', label: 'Joined on', type: 'date' },
  { fieldname: 'contact_phone', label: 'Phone', type: 'text' },
  { fieldname: 'contact_email', label: 'Email', type: 'text' },
  { fieldname: 'is_active', label: 'Active', type: 'check' },
  {
    fieldname: 'commission_structure',
    label: 'Commission',
    type: 'table',
    addLabel: 'Add a tier',
    columns: [
      { fieldname: 'tier', label: 'Tier', type: 'text', reqd: true },
      { fieldname: 'condition', label: 'When it applies', type: 'text' },
      { fieldname: 'rate_percent', label: 'Rate %', type: 'number', reqd: true },
    ],
  },
]
const agentForm = ref<{ open: boolean; name: string | null }>({ open: false, name: null })
const agentDefaults = computed(() => ({
  company: activeCompany.value || '',
  agent_type: 'Internal Executive',
  is_active: 1,
}))

const agents = createResource({
  url: 'primeos.sales_pipeline.sales_agent_report.list_agents',
  params: { company: activeCompany.value },
  auto: true,
})

const selected = ref<string | null>(null)

const detail = createResource({
  url: 'primeos.sales_pipeline.sales_agent_report.agent_detail',
  params: { agent: selected.value },
  auto: false,
})

watch(selected, (agent) => {
  if (agent) detail.fetch({ agent })
})

watch(activeCompany, (company) => {
  agents.fetch({ company })
})

watch(
  () => agents.data,
  (rows) => {
    if (!selected.value && rows && rows.length > 0) {
      selected.value = rows[0].name
    }
  },
)

function agentSaved(doc: any) {
  agents.fetch({ company: activeCompany.value })
  if (doc?.name) {
    if (selected.value === doc.name) detail.fetch({ agent: doc.name })
    else selected.value = doc.name
  }
}

const totals = computed(() => {
  const rows = agents.data || []
  return {
    active: rows.filter((a: any) => a.is_active).length,
    salesValue: rows.reduce((sum: number, a: any) => sum + (a.sales_value || 0), 0),
    commissionPending: rows.reduce((sum: number, a: any) => sum + (a.commission_pending || 0), 0),
    topPerformer:
      rows.length > 0
        ? rows.reduce((top: any, a: any) => (a.sales_value > (top?.sales_value || 0) ? a : top), null)
        : null,
  }
})

function setPaid(row: { name: string; commission_amount: number; sales_agreement: string }, paid: boolean) {
  const reload = () => {
    agents.fetch({ company: activeCompany.value })
    if (selected.value) detail.fetch({ agent: selected.value })
  }
  confirmAct({
    title: paid ? 'Mark commission as paid' : 'Mark commission as not paid',
    message: paid
      ? `${money(row.commission_amount)} to ${detail.data.agent_name} for ${row.sales_agreement}. This only notes that it was paid; enter the payment itself in the accounts.`
      : `${money(row.commission_amount)} for ${row.sales_agreement} goes back to pending.`,
    confirmLabel: paid ? 'Mark as paid' : 'Mark as not paid',
    danger: !paid,
    done: paid ? 'Marked as paid' : 'Marked as not paid',
    action: () => runDocMethod('Commission Entry', row.name, paid ? 'mark_paid' : 'mark_unpaid'),
    then: reload,
  })
}

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Sales Agents</h2>
        <p class="po-page-sub">Agent profiles, commission rates and results from signed agreements.</p>
      </div>
      <div class="po-page-actions">
        <button v-if="can('Sales Agent', 'create')" class="po-btn-primary" @click="agentForm = { open: true, name: null }">
          <span class="lucide-plus" aria-hidden="true" />New agent
        </button>
      </div>
    </div>

    <div v-if="agents.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="agents.error" class="po-alert">
      Could not load agents: {{ (agents.error as any)?.messages?.[0] || (agents.error as any)?.message }}
    </div>
    <template v-else>
      <div class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
        <div class="po-kpi po-tone-violet">
          <span class="po-kpi-icon"><span class="lucide-users" aria-hidden="true" /></span>
          <div class="po-kpi-label">Active Agents</div>
          <div class="po-kpi-value">{{ totals.active }}</div>
        </div>
        <div class="po-kpi po-tone-indigo">
          <span class="po-kpi-icon"><span class="lucide-banknote" aria-hidden="true" /></span>
          <div class="po-kpi-label">Total Sales Value</div>
          <div class="po-kpi-value po-kpi-money">{{ money(totals.salesValue) }}</div>
        </div>
        <div class="po-kpi po-tone-amber">
          <span class="po-kpi-icon"><span class="lucide-clock" aria-hidden="true" /></span>
          <div class="po-kpi-label">Commission Pending</div>
          <div class="po-kpi-value po-kpi-money">{{ money(totals.commissionPending) }}</div>
        </div>
        <div class="po-kpi po-tone-amber">
          <span class="po-kpi-icon"><span class="lucide-trophy" aria-hidden="true" /></span>
          <div class="po-kpi-label">Top Performer</div>
          <div class="po-kpi-value">{{ totals.topPerformer?.agent_name || '—' }}</div>
        </div>
      </div>

      <div
        v-if="!agents.data || agents.data.length === 0"
        class="po-empty"
      >
        No sales agents yet.
      </div>
      <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div class="po-card md:col-span-1">
          <ul class="divide-y divide-gray-200">
            <li
              v-for="row in agents.data"
              :key="row.name"
              class="cursor-pointer px-4 py-3 hover:bg-gray-50"
              :class="{ 'po-row-selected': selected === row.name }"
              @click="selected = row.name"
            >
              <div class="text-sm font-medium text-gray-900">{{ row.agent_name }}</div>
              <div class="text-xs text-gray-500">{{ row.company }} · {{ row.agent_type }}</div>
              <div class="mt-1 text-xs text-gray-600">{{ row.units_sold }} unit(s) sold</div>
            </li>
          </ul>
        </div>

        <div class="po-card p-4 md:col-span-2">
          <div v-if="detail.loading" class="text-sm text-gray-500">Loading…</div>
          <template v-else-if="detail.data">
            <div class="mb-4 flex items-start justify-between">
              <div>
                <div class="text-base font-medium text-gray-900">{{ detail.data.agent_name }}</div>
                <div class="text-xs text-gray-500">
                  {{ detail.data.agent_type }} · {{ detail.data.company }}
                  <span v-if="detail.data.project"> · {{ projectName(detail.data.project) }}</span>
                </div>
              </div>
              <button
                v-if="can('Sales Agent', 'write')"
                class="po-btn"
                :aria-label="`Edit ${detail.data.agent_name}`"
                @click="agentForm = { open: true, name: detail.data.name }"
              >
                Edit
              </button>
            </div>

            <div class="mb-4 grid grid-cols-3 gap-3 text-sm">
              <div>
                <div class="text-xs uppercase tracking-wide text-gray-500">Units Sold</div>
                <div class="font-medium text-gray-900">{{ detail.data.units_sold }}</div>
              </div>
              <div>
                <div class="text-xs uppercase tracking-wide text-gray-500">Sales Value</div>
                <div class="font-medium text-gray-900">{{ money(detail.data.sales_value) }}</div>
              </div>
              <div>
                <div class="text-xs uppercase tracking-wide text-gray-500">Commission Earned</div>
                <div class="font-medium text-gray-900">{{ money(detail.data.commission_earned) }}</div>
              </div>
            </div>

            <div class="po-section-title">
              Commission Structure
            </div>
            <table class="w-full text-sm">
              <thead class="text-left text-xs text-gray-500">
                <tr>
                  <th class="pb-1 font-medium">Tier</th>
                  <th class="pb-1 font-medium">Condition</th>
                  <th class="pb-1 font-medium">Rate</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-gray-100">
                <tr v-for="(row, i) in detail.data.commission_structure" :key="i">
                  <td class="py-1 text-gray-900">{{ row.tier }}</td>
                  <td class="py-1 text-gray-500">{{ row.condition || '—' }}</td>
                  <td class="py-1 text-blue-700">{{ row.rate_percent }}%</td>
                </tr>
              </tbody>
            </table>

            <div class="po-section-title mt-5">Commissions</div>
            <p v-if="!detail.data.commissions?.length" class="text-sm text-gray-500">None yet. One is recorded when an agreement of this agent is signed.</p>
            <ul v-else class="divide-y divide-gray-100 text-sm">
              <li v-for="c in detail.data.commissions" :key="c.name" class="flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1 py-2">
                <span class="min-w-0 flex-1">
                  <span class="block font-medium tabular-nums text-gray-900">{{ money(c.commission_amount) }}</span>
                  <span class="block text-xs text-gray-500">{{ c.sales_agreement }} · {{ c.commission_rate_percent }}%</span>
                </span>
                <span class="po-pill" :class="c.paid_status === 'Paid' ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-700'">
                  {{ c.paid_status === 'Paid' ? `Paid ${c.paid_on || ''}` : 'Pending' }}
                </span>
                <template v-if="detail.data.may_pay_commission">
                  <button v-if="c.paid_status !== 'Paid'" type="button" class="po-link-success" @click="setPaid(c, true)">Mark as paid</button>
                  <button v-else type="button" class="po-link" @click="setPaid(c, false)">Not paid</button>
                </template>
              </li>
            </ul>
          </template>
        </div>
      </div>
    </template>

    <DocForm
      v-model="agentForm.open"
      :title="agentForm.name ? 'Edit agent' : 'New agent'"
      doctype="Sales Agent"
      :name="agentForm.name"
      :fields="agentFields"
      :defaults="agentDefaults"
      @saved="agentSaved"
    />
  </AppShell>
</template>
