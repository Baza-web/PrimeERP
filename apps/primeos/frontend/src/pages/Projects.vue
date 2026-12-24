<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { call, createListResource, createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import ProjectTimeline, { type Timeline } from '../components/ProjectTimeline.vue'
import { confirmAct } from '../confirm'
import { can, costApprover, loadCostApprover, loadPermissions } from '../permissions'
import { activeCompany } from '../companyStore'

loadPermissions(['Project'])
loadCostApprover()

const projects = createListResource({
  doctype: 'Project',
  fields: [
    'name',
    'project_name',
    'company',
    'status',
    'land_parcel',
    'total_budget',
    'budget_status',
    'expected_start_date',
    'expected_end_date',
    'percent_complete',
  ],
  filters: activeCompany.value ? { company: activeCompany.value } : {},
  orderBy: 'modified desc',
  pageLength: 50,
  auto: true,
  onSuccess: (rows: { name: string }[]) => progress.fetch({ projects: JSON.stringify(rows.map((r) => r.name)) }),
})

// overall construction progress of each listed project, from its milestones
const progress = createResource({ url: 'primeos.construction.timeline.progress' })
const built = (name: string) => {
  const p = (progress.data || {})[name] as { percent_complete: number | null } | undefined
  return p && p.percent_complete !== null ? Math.floor(p.percent_complete) : null
}
const timeline = createResource({ url: 'primeos.construction.timeline.project_timeline' })

watch(activeCompany, (company) => {
  projects.update({ filters: company ? { company } : {} })
  projects.reload()
})

const selected = ref<string | null>(null)

// projects put out of sight, for those who may bring them back
const hidden = createResource({
  url: 'primeos.property.hidden.listed',
  makeParams: () => ({ company: activeCompany.value || undefined }),
  auto: true,
})
watch(activeCompany, () => hidden.reload())
function setHidden(project: string, name: string, hide: boolean) {
  confirmAct({
    title: hide ? `Hide ${name}` : `Show ${name} again`,
    message: hide
      ? 'The project and its homes leave the Studio, Properties, the search, every list and the totals. Its buyers and papers stay. Nothing is deleted: you can show it again from this page.'
      : 'The project and its homes come back everywhere.',
    confirmLabel: hide ? 'Hide project' : 'Show again',
    done: hide ? `${name} is hidden` : `${name} is shown again`,
    action: () => call('primeos.property.hidden.set_hidden', { project, hidden: hide ? 1 : 0 }),
    then: () => {
      if (hide && selected.value === project) selected.value = null
      projects.reload()
      hidden.reload()
    },
  })
}

const detail = createResource({
  url: 'frappe.client.get',
  params: { doctype: 'Project', name: selected.value },
  auto: false,
})

watch(selected, (name) => {
  if (name) {
    detail.fetch({ doctype: 'Project', name })
    timeline.reset()
    timeline.fetch({ project: name })
  }
})

const totals = computed(() => {
  const rows = projects.data || []
  return {
    count: rows.length,
    approved: rows.filter((p: any) => p.budget_status === 'Approved').length,
    totalBudget: rows.reduce((sum: number, p: any) => sum + (p.total_budget || 0), 0),
  }
})

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}

const budgetTotal = (rows: Record<string, any>[]) =>
  `Total budget ${money(rows.reduce((sum, row) => sum + Number(row.budgeted_amount || 0), 0))}`

const projectFields: FieldDef[] = [
  { fieldname: 'project_name', label: 'Project name', type: 'text', reqd: true },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true, readOnlyOnEdit: true },
  { fieldname: 'status', label: 'Status', type: 'select', reqd: true, options: ['Open', 'Completed', 'Cancelled'] },
  {
    fieldname: 'land_parcel',
    label: 'Land parcel',
    type: 'link',
    doctype: 'Land Parcel',
    // only land that has been bought and is not already another project's
    filters: (v) => ({ status: 'Acquired', linked_project: ['is', 'not set'], ...(v.company ? { company: v.company } : {}) }),
    clearOn: ['company'],
    readOnlyOnEdit: true,
    help: 'The land this project is built on, if it is in the Land Bank and has been acquired.',
  },
  { fieldname: 'expected_start_date', label: 'Expected start', type: 'date' },
  { fieldname: 'expected_end_date', label: 'Expected finish', type: 'date' },
]
const budgetField: FieldDef = {
  fieldname: 'budget_lines',
  label: 'Budget lines',
  type: 'table',
  addLabel: 'Add a budget line',
  summary: budgetTotal,
  help: 'What the project is expected to cost, by category. Finance approves the budget; an approved budget is locked.',
  columns: [
    {
      fieldname: 'category',
      label: 'Category',
      type: 'select',
      reqd: true,
      options: ['Land', 'Construction', 'Marketing', 'Professional Fees', 'Contingency', 'Other'],
    },
    { fieldname: 'description', label: 'Description', type: 'text' },
    { fieldname: 'budgeted_amount', label: 'Amount', type: 'number', reqd: true },
  ],
}

const form = ref<{ open: boolean; name: string | null; locked: boolean }>({ open: false, name: null, locked: false })
// An approved budget's lines cannot change, so the form does not offer them.
const formFields = computed(() => (form.value.locked ? projectFields : [...projectFields, budgetField]))
const formDefaults = computed(() => ({ company: activeCompany.value || '', status: 'Open' }))

function reload() {
  projects.reload()
  if (selected.value) {
    detail.fetch({ doctype: 'Project', name: selected.value })
    timeline.fetch({ project: selected.value })
  }
}
function saved(doc: { name?: string }) {
  if (doc?.name) selected.value = doc.name
  reload()
}

interface BudgetStep {
  to: string
  label: string
  title: string
  message: string
  primary?: boolean
  danger?: boolean
}
// What can be done with a budget from where it stands. The server decides who may: finance
// approves and rejects; whoever may edit the project does the rest.
const budgetSteps = computed<BudgetStep[]>(() => {
  const doc = detail.data
  if (!doc) return []
  const editor = can('Project', 'write')
  const lines = (doc.budget_lines || []).length
  const status = doc.budget_status || 'Draft'
  const steps: BudgetStep[] = []
  const submit: BudgetStep = {
    to: 'Submitted for Approval',
    label: 'Submit for approval',
    title: 'Submit the budget',
    message: `Send the budget of ${money(doc.total_budget)} to finance for approval?`,
    primary: true,
  }
  if (status === 'Draft' && editor && lines) steps.push(submit)
  if (status === 'Submitted for Approval' && costApprover.value) {
    steps.push({
      to: 'Approved',
      label: 'Approve budget',
      title: 'Approve the budget',
      message: `Approve a budget of ${money(doc.total_budget)} for ${doc.project_name}? Its lines are then locked.`,
      primary: true,
    })
    steps.push({ to: 'Rejected', label: 'Reject', title: 'Reject the budget', message: 'Send this budget back as rejected?', danger: true })
  }
  if (status === 'Approved' && costApprover.value) {
    steps.push({
      to: 'Rejected',
      label: 'Reopen budget',
      title: 'Reopen the approved budget',
      message: 'The approval is withdrawn so the budget can be changed. It must be approved again afterwards.',
      danger: true,
    })
  }
  if (status === 'Rejected' && editor) {
    steps.push({ to: 'Draft', label: 'Back to draft', title: 'Back to draft', message: 'Return this budget to draft so it can be edited?' })
    if (lines) steps.push(submit)
  }
  return steps
})

function moveBudget(step: BudgetStep) {
  const name = selected.value
  if (!name) return
  const shownTotal = Number(detail.data?.total_budget || 0)
  confirmAct({
    title: step.title,
    message: step.message,
    confirmLabel: step.label,
    danger: step.danger,
    done: `Budget: ${step.to}`,
    // finance approves the figure it was shown: a budget changed since then is refused
    action: () =>
      call('primeos.prime_os.project_budget.set_budget_status', {
        project: name,
        status: step.to,
        ...(step.to === 'Approved' ? { expected_total: shownTotal } : {}),
      }),
    then: reload,
  })
}

const statusColor: Record<string, string> = {
  Draft: 'bg-gray-100 text-gray-700',
  'Submitted for Approval': 'bg-amber-100 text-amber-700',
  Approved: 'bg-green-100 text-green-700',
  Rejected: 'bg-red-100 text-red-700',
}
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Projects</h2>
        <p class="po-page-sub">Development projects, how far each is built, and their budget approvals.</p>
      </div>
      <div class="po-page-actions">
        <button v-if="can('Project', 'create')" class="po-btn-primary" @click="form = { open: true, name: null, locked: false }">
          <span class="lucide-plus" aria-hidden="true" />New project
        </button>
      </div>
    </div>

    <div class="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-folder-kanban" aria-hidden="true" /></span>
        <div class="po-kpi-label">Projects</div>
        <div class="po-kpi-value">{{ totals.count }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Budgets Approved</div>
        <div class="po-kpi-value">{{ totals.approved }}</div>
      </div>
      <div class="po-kpi po-tone-amber">
        <span class="po-kpi-icon"><span class="lucide-receipt" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Budget</div>
        <div class="po-kpi-value">{{ money(totals.totalBudget) }}</div>
      </div>
    </div>

    <div v-if="projects.list.error" class="po-alert">
      Could not load projects: {{ (projects.list.error as any).messages?.[0] || (projects.list.error as any).message }}
    </div>
    <div v-else-if="projects.list.loading && !projects.data" class="text-sm text-gray-500">Loading…</div>
    <div
      v-else-if="!projects.data || projects.data.length === 0"
      class="po-empty"
    >
      <span>No projects yet.</span>
      <button v-if="can('Project', 'create')" class="po-btn-primary" @click="form = { open: true, name: null, locked: false }">
        Add the first project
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
              <th class="px-4 py-2 font-medium">Built</th>
              <th class="px-4 py-2 font-medium">Budget</th>
              <th class="px-4 py-2 font-medium">Budget Status</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr
              v-for="row in projects.data"
              :key="row.name"
              class="cursor-pointer"
              :class="{ 'po-row-selected': selected === row.name }"
              @click="selected = row.name"
            >
              <td class="px-4 py-2 text-gray-900">{{ row.project_name }}</td>
              <td class="px-4 py-2 text-gray-500">{{ row.company }}</td>
              <td class="px-4 py-2 text-gray-500">{{ row.status }}</td>
              <td class="px-4 py-2">
                <span v-if="built(row.name) !== null" class="po-mini-progress text-gray-800">
                  <span aria-hidden="true"><span :style="{ width: `${built(row.name)}%` }" /></span>{{ built(row.name) }}%
                </span>
                <span v-else-if="progress.loading || !progress.data" class="text-gray-400">…</span>
                <span v-else class="text-gray-400">No milestones</span>
              </td>
              <td class="px-4 py-2 text-gray-900">{{ money(row.total_budget) }}</td>
              <td class="px-4 py-2">
                <span
                  class="po-pill"
                  :class="statusColor[row.budget_status] || 'bg-gray-100 text-gray-700'"
                >
                  {{ row.budget_status }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="po-card p-4 md:col-span-1">
        <div v-if="!selected" class="text-sm text-gray-500">Select a project to see its construction timeline and budget lines.</div>
        <div v-else-if="detail.loading" class="text-sm text-gray-500">Loading…</div>
        <template v-else-if="detail.data">
          <div class="text-sm font-medium text-gray-900">{{ detail.data.project_name }}</div>
          <div v-if="can('Project', 'write') || budgetSteps.length" class="po-panel-actions">
            <button
              v-if="can('Project', 'write')"
              class="po-btn"
              @click="form = { open: true, name: detail.data.name, locked: detail.data.budget_status === 'Approved' }"
            >
              Edit
            </button>
            <button v-if="can('Project', 'write')" class="po-btn" @click="setHidden(detail.data.name, detail.data.project_name, true)">
              <span class="lucide-eye-off" aria-hidden="true" />Hide
            </button>
            <button
              v-for="step in budgetSteps"
              :key="step.to + step.label"
              :class="step.primary ? 'po-btn-primary' : step.danger ? 'po-btn-danger' : 'po-btn'"
              @click="moveBudget(step)"
            >
              {{ step.label }}
            </button>
          </div>
          <div v-else class="mb-3" />
          <div v-if="detail.data.expected_start_date || detail.data.expected_end_date" class="mb-3 text-xs text-gray-500">
            {{ detail.data.expected_start_date || '—' }} → {{ detail.data.expected_end_date || '—' }}
          </div>
          <ProjectTimeline v-if="timeline.data && timeline.params?.project === selected" :timeline="(timeline.data as Timeline)" compact class="mb-5" />
          <div v-else-if="timeline.loading" class="mb-5 text-sm text-gray-500">Loading the timeline…</div>
          <div class="po-section-title">
            Budget Lines
            <span class="po-pill ml-1" :class="statusColor[detail.data.budget_status] || 'bg-gray-100 text-gray-700'">
              {{ detail.data.budget_status || 'Draft' }}
            </span>
          </div>
          <table class="w-full text-sm">
            <tbody class="divide-y divide-gray-100">
              <tr v-for="(line, i) in detail.data.budget_lines" :key="i">
                <td class="py-1 pr-2 text-gray-900">
                  {{ line.category }}
                  <span v-if="line.description" class="text-gray-500">· {{ line.description }}</span>
                </td>
                <td class="py-1 text-right text-gray-700">{{ money(line.budgeted_amount) }}</td>
              </tr>
              <tr v-if="!detail.data.budget_lines || detail.data.budget_lines.length === 0">
                <td class="py-1 text-gray-400">No budget lines added yet.</td>
              </tr>
            </tbody>
          </table>
        </template>
      </div>
    </div>
    <details v-if="hidden.data?.length" class="po-card mt-5 p-4">
      <summary class="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-semibold text-gray-800"><span class="lucide-eye-off size-4" aria-hidden="true" />Hidden projects ({{ hidden.data.length }})</summary>
      <ul class="mt-2 divide-y divide-gray-100">
        <li v-for="p in hidden.data" :key="p.name" class="flex flex-wrap items-center justify-between gap-2 py-2">
          <span class="min-w-0"><strong class="block text-gray-900">{{ p.project_name }}</strong><span class="text-sm text-gray-600">{{ p.company }}</span></span>
          <button type="button" class="po-btn min-h-11" :aria-label="`Show ${p.project_name} again`" @click="setHidden(p.name, p.project_name, false)">Show again</button>
        </li>
      </ul>
    </details>

    <DocForm
      v-model="form.open"
      :title="form.name ? 'Edit project' : 'New project'"
      doctype="Project"
      :name="form.name"
      :fields="formFields"
      :defaults="formDefaults"
      @saved="saved"
    />
  </AppShell>
</template>
