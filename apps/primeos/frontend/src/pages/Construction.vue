<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { createListResource, createResource, Dialog } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DialogActions from '../components/DialogActions.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import ProjectTimeline, { type Timeline } from '../components/ProjectTimeline.vue'
import { act, setValues } from '../docActions'
import { confirmAct } from '../confirm'
import { can, loadPermissions } from '../permissions'
import { activeCompany } from '../companyStore'

loadPermissions(['Construction Milestone', 'Site Progress Report'])

const activeTab = ref<'milestones' | 'progress'>('milestones')
// '' = every project; otherwise the project whose timeline is shown
const project = ref('')

const companyFilter = () => (activeCompany.value ? { company: activeCompany.value } : {})

const milestones = createListResource({
  doctype: 'Construction Milestone',
  fields: [
    'name',
    'project',
    'milestone_name',
    'sequence',
    'status',
    'percent_complete',
    'weight',
    'target_date',
    'actual_completion_date',
    'is_sample_data',
  ],
  filters: companyFilter(),
  orderBy: 'project asc, sequence asc',
  pageLength: 500,
  auto: true,
})

const reports = createListResource({
  doctype: 'Site Progress Report',
  fields: ['name', 'project', 'report_date', 'overall_percent_complete', 'submitted_by', 'narrative'],
  filters: companyFilter(),
  orderBy: 'report_date desc',
  pageLength: 100,
  auto: true,
})

const projectNames = createResource({ url: 'frappe.client.get_list' })
const timeline = createResource({ url: 'primeos.construction.timeline.project_timeline' })

// Projects named on the screen, with their readable names
const projects = computed(() => {
  const names = new Set<string>()
  for (const m of milestones.data || []) names.add(m.project)
  for (const r of reports.data || []) names.add(r.project)
  return [...names].sort((a, b) => label(a).localeCompare(label(b)))
})
const labels = computed<Record<string, string>>(() =>
  Object.fromEntries((projectNames.data || []).map((p: { name: string; project_name: string }) => [p.name, p.project_name])),
)
const label = (name: string) => labels.value[name] || name

watch(
  () => projects.value.join('|'),
  () => {
    if (!projects.value.length) return
    projectNames.fetch({
      doctype: 'Project',
      fields: ['name', 'project_name'],
      filters: { name: ['in', projects.value] },
      limit_page_length: 0,
    })
    if (project.value && !projects.value.includes(project.value)) project.value = ''
    // one project on screen: open its timeline straight away
    if (!project.value && projects.value.length === 1) project.value = projects.value[0]
  },
)

watch(project, (name) => {
  timeline.reset()
  if (name) timeline.fetch({ project: name })
})

// The chosen project stays if the new company still has it; the watcher above drops it if not.
watch(activeCompany, () => {
  for (const list of [milestones, reports]) {
    list.update({ filters: companyFilter() })
    list.reload()
  }
})

const shown = computed(() => (milestones.data || []).filter((m: any) => !project.value || m.project === project.value))
const shownReports = computed(() => (reports.data || []).filter((r: any) => !project.value || r.project === project.value))

// Today where the user is, not in UTC: in Sri Lanka the two differ until 05:30.
function today() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const totals = computed(() => {
  const rows = shown.value
  return {
    count: rows.length,
    completed: rows.filter((m: any) => m.status === 'Completed').length,
    late: rows.filter((m: any) => m.status === 'Delayed' || (m.status !== 'Completed' && m.target_date && m.target_date < today())).length,
  }
})

function reload() {
  milestones.reload()
  reports.reload()
  if (project.value) timeline.fetch({ project: project.value })
}

const statusStyles: Record<string, string> = {
  Pending: 'bg-gray-100 text-gray-700',
  'In Progress': 'bg-blue-100 text-blue-700',
  Completed: 'bg-green-100 text-green-700',
  Delayed: 'bg-red-100 text-red-700',
}
function date(value: string | null) {
  if (!value) return '—'
  return new Date(`${value}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

// ---- milestone form --------------------------------------------------------------------
const milestoneFields: FieldDef[] = [
  { fieldname: 'project', label: 'Project', type: 'link', doctype: 'Project', reqd: true, readOnlyOnEdit: true },
  { fieldname: 'milestone_name', label: 'Stage', type: 'text', reqd: true, help: 'For example "Tower structure, levels 15 to 28".' },
  { fieldname: 'sequence', label: 'Order', type: 'number', reqd: true, help: '1 for the first stage, 2 for the next…' },
  { fieldname: 'status', label: 'Status', type: 'select', options: ['Pending', 'In Progress', 'Delayed', 'Completed'] },
  { fieldname: 'percent_complete', label: '% complete', type: 'number' },
  {
    fieldname: 'weight',
    label: 'Share of the project (%)',
    type: 'number',
    help: 'How much of the whole project this stage is. Leave every stage empty to count them equally.',
  },
  { fieldname: 'target_date', label: 'Target date', type: 'date' },
  { fieldname: 'actual_completion_date', label: 'Completed on', type: 'date', help: 'Needed when the status is Completed.' },
  { fieldname: 'notes', label: 'Notes', type: 'textarea' },
]
const milestoneForm = reactive({ open: false, name: null as string | null, defaults: {} as Record<string, any> })
function nextSequence(forProject: string | null) {
  const rows = (milestones.data || []).filter((m: any) => m.project === forProject)
  return rows.reduce((max: number, m: any) => Math.max(max, m.sequence || 0), 0) + 1
}
function newMilestone() {
  milestoneForm.defaults = {
    status: 'Pending',
    percent_complete: 0,
    ...(project.value ? { project: project.value, sequence: nextSequence(project.value) } : {}),
  }
  milestoneForm.name = null
  milestoneForm.open = true
}
function editMilestone(name: string) {
  milestoneForm.defaults = {}
  milestoneForm.name = name
  milestoneForm.open = true
}
function onMilestoneChange(field: string, values: Record<string, any>) {
  // A new stage goes after the chosen project's last one.
  if (field === 'project' && !milestoneForm.name && values.project) values.sequence = nextSequence(values.project)
  if (field === 'status' && values.status === 'Completed') {
    values.percent_complete = 100
    if (!values.actual_completion_date) values.actual_completion_date = today()
  }
}

// ---- quick progress update (the site engineer's everyday action) -------------------------
const update = reactive({ open: false, busy: false, row: null as any, percent: 0 as number | string })
const updateValid = computed(() => {
  const n = Number(update.percent)
  return update.percent !== '' && update.percent !== null && Number.isFinite(n) && n >= 0 && n <= 100
})
function openUpdate(row: any) {
  Object.assign(update, { open: true, busy: false, row, percent: row.percent_complete || 0 })
}
async function saveUpdate() {
  if (!updateValid.value) return
  const row = update.row
  const percent = Math.round(Number(update.percent) * 10) / 10
  const values: Record<string, any> = { percent_complete: percent }
  if (percent > 0 && row.status === 'Pending') values.status = 'In Progress'
  update.busy = true
  const ok = await act(`${row.milestone_name}: ${percent}%`, () => setValues('Construction Milestone', row.name, values))
  update.busy = false
  if (ok) {
    update.open = false
    reload()
  }
}
function complete(row: any) {
  confirmAct({
    title: 'Mark this stage complete?',
    message: `"${row.milestone_name}" will be recorded as completed today, at 100%. A completed stage cannot be reopened; a later correction goes in its notes.`,
    confirmLabel: 'Mark complete',
    done: `${row.milestone_name} completed`,
    action: () => setValues('Construction Milestone', row.name, { status: 'Completed', percent_complete: 100, actual_completion_date: today() }),
    then: reload,
  })
}

// ---- site progress report form ---------------------------------------------------------
const reportFields: FieldDef[] = [
  { fieldname: 'project', label: 'Project', type: 'link', doctype: 'Project', reqd: true, readOnlyOnEdit: true },
  { fieldname: 'report_date', label: 'Report date', type: 'date', reqd: true },
  { fieldname: 'overall_percent_complete', label: 'Overall % complete', type: 'number', help: 'As seen on site.' },
  { fieldname: 'narrative', label: 'What happened on site', type: 'textarea' },
]
const reportForm = reactive({ open: false, name: null as string | null, defaults: {} as Record<string, any> })
function newReport() {
  const built = timeline.data && project.value ? (timeline.data as Timeline).percent_complete : null
  reportForm.defaults = {
    report_date: today(),
    ...(project.value ? { project: project.value } : {}),
    ...(built !== null && built !== undefined ? { overall_percent_complete: Math.floor(built) } : {}),
  }
  reportForm.name = null
  reportForm.open = true
}
</script>

<template>
  <AppShell>
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 class="po-page-title">Construction</h2>
        <p class="po-page-sub">
          Each project's stages, how far each has got and when it is due. Updates here show at once on the Projects screen and in the Studio.
        </p>
      </div>
      <div class="flex flex-wrap gap-2">
        <button v-if="activeTab === 'milestones' && can('Construction Milestone', 'create')" class="po-btn-primary" @click="newMilestone">
          <span class="lucide-plus size-4" aria-hidden="true" /> New stage
        </button>
        <button v-if="activeTab === 'progress' && can('Site Progress Report', 'create')" class="po-btn-primary" @click="newReport">
          <span class="lucide-plus size-4" aria-hidden="true" /> New site report
        </button>
      </div>
    </div>

    <div v-if="projects.length > 1" class="mb-4 flex flex-wrap gap-2" role="group" aria-label="Project">
      <button type="button" class="po-chip" :aria-pressed="project === ''" @click="project = ''">All projects</button>
      <button v-for="p in projects" :key="p" type="button" class="po-chip" :aria-pressed="project === p" @click="project = p">
        {{ label(p) }}
      </button>
    </div>

    <div class="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div class="po-kpi po-tone-violet">
        <span class="po-kpi-icon"><span class="lucide-milestone" aria-hidden="true" /></span>
        <div class="po-kpi-label">Stages</div>
        <div class="po-kpi-value">{{ totals.count }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Completed</div>
        <div class="po-kpi-value">{{ totals.completed }}</div>
      </div>
      <div class="po-kpi po-tone-rose">
        <span class="po-kpi-icon"><span class="lucide-triangle-alert" aria-hidden="true" /></span>
        <div class="po-kpi-label">Delayed or past target</div>
        <div class="po-kpi-value">{{ totals.late }}</div>
      </div>
    </div>

    <div v-if="project && timeline.data && timeline.params?.project === project" class="po-card mb-5 p-5">
      <ProjectTimeline :timeline="(timeline.data as Timeline)" compact />
    </div>

    <div class="po-tabs mb-5" role="tablist" aria-label="Stages or site progress reports">
      <button
        v-for="tab in [
          { key: 'milestones', label: 'Stages' },
          { key: 'progress', label: 'Site progress reports' },
        ]"
        :key="tab.key"
        type="button"
        role="tab"
        class="po-tab"
        :class="activeTab === tab.key ? 'po-tab-active' : ''"
        :aria-selected="activeTab === tab.key"
        @click="activeTab = tab.key as typeof activeTab"
      >
        {{ tab.label }}
      </button>
    </div>

    <section v-if="activeTab === 'milestones'">
      <div v-if="milestones.list.loading && !milestones.data" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="milestones.list.error" class="po-alert">
        Could not load the stages: {{ milestones.list.error.messages?.[0] || milestones.list.error.message }}
      </div>
      <div v-else-if="!shown.length" class="po-empty">
        No construction stages yet.<template v-if="can('Construction Milestone', 'create')"> Add the first with "New stage".</template>
      </div>
      <table v-else class="po-table">
        <thead class="po-thead">
          <tr>
            <th v-if="!project" class="px-4 py-2 font-medium">Project</th>
            <th class="px-4 py-2 font-medium">Stage</th>
            <th class="px-4 py-2 font-medium">Status</th>
            <th class="px-4 py-2 font-medium">Progress</th>
            <th class="px-4 py-2 font-medium">Share</th>
            <th class="px-4 py-2 font-medium">Target</th>
            <th class="px-4 py-2 font-medium">Completed</th>
            <th class="px-4 py-2 font-medium"><span class="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in shown" :key="row.name">
            <td v-if="!project" class="px-4 py-3 text-gray-600">{{ label(row.project) }}</td>
            <td class="px-4 py-3 font-medium text-gray-900">
              <span class="po-seq"><span class="sr-only">Stage </span>{{ row.sequence }}</span>
              {{ row.milestone_name }}
              <span v-if="row.is_sample_data" class="po-sample-tag ml-1 align-middle">Sample data</span>
            </td>
            <td class="px-4 py-3">
              <span class="po-pill" :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'">{{ row.status }}</span>
            </td>
            <td class="px-4 py-3">
              <span class="po-mini-progress text-gray-800">
                <span aria-hidden="true"><span :style="{ width: `${row.status === 'Completed' ? 100 : row.percent_complete || 0}%` }" /></span>
                {{ row.status === 'Completed' ? 100 : Math.floor(row.percent_complete || 0) }}%
              </span>
            </td>
            <td class="px-4 py-3 text-gray-600">{{ row.weight ? `${Math.round(row.weight)}%` : '—' }}</td>
            <td
              class="px-4 py-3"
              :class="row.status !== 'Completed' && row.target_date && row.target_date < today() ? 'font-semibold text-rose-700' : 'text-gray-600'"
            >
              {{ date(row.target_date) }}
            </td>
            <td class="px-4 py-3 text-gray-600">{{ date(row.actual_completion_date) }}</td>
            <td class="px-4 py-3">
              <div v-if="can('Construction Milestone', 'write')" class="flex flex-nowrap justify-end gap-2 whitespace-nowrap">
                <template v-if="row.status !== 'Completed'">
                  <button type="button" class="po-btn" :aria-label="`Update progress of ${row.milestone_name}`" @click="openUpdate(row)">
                    Update %
                  </button>
                  <button
                    type="button"
                    class="po-btn po-btn-square po-btn-text-success"
                    :aria-label="`Mark ${row.milestone_name} complete`"
                    title="Mark complete"
                    @click="complete(row)"
                  >
                    <span class="lucide-check size-4" aria-hidden="true" />
                  </button>
                </template>
                <button
                  type="button"
                  class="po-btn po-btn-square"
                  :aria-label="`Edit ${row.milestone_name}`"
                  title="Edit"
                  @click="editMilestone(row.name)"
                >
                  <span class="lucide-pencil size-4" aria-hidden="true" />
                </button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-else>
      <div v-if="reports.list.loading && !reports.data" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="reports.list.error" class="po-alert">
        Could not load reports: {{ reports.list.error.messages?.[0] || reports.list.error.message }}
      </div>
      <div v-else-if="!shownReports.length" class="po-empty">No site progress reports yet.</div>
      <ul v-else class="po-card divide-y divide-gray-200">
        <li v-for="row in shownReports" :key="row.name" class="px-4 py-3">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="text-sm font-medium text-gray-900">{{ label(row.project) }} · {{ date(row.report_date) }}</div>
            <div class="flex items-center gap-3">
              <span class="text-sm text-gray-600">{{ row.overall_percent_complete ?? '—' }}% complete</span>
              <button
                v-if="can('Site Progress Report', 'write')"
                type="button"
                class="po-btn"
                :aria-label="`Edit the site report of ${date(row.report_date)}`"
                @click="Object.assign(reportForm, { open: true, name: row.name, defaults: {} })"
              >
                Edit
              </button>
            </div>
          </div>
          <div v-if="row.submitted_by" class="mt-1 text-xs text-gray-500">Submitted by {{ row.submitted_by }}</div>
          <p v-if="row.narrative" class="mt-1 whitespace-pre-line text-sm text-gray-600">{{ row.narrative }}</p>
        </li>
      </ul>
    </section>

    <DocForm
      v-model="milestoneForm.open"
      :title="milestoneForm.name ? 'Edit stage' : 'New construction stage'"
      doctype="Construction Milestone"
      :name="milestoneForm.name"
      :fields="milestoneFields"
      :defaults="milestoneForm.defaults"
      :on-change="onMilestoneChange"
      @saved="reload"
    />
    <DocForm
      v-model="reportForm.open"
      :title="reportForm.name ? 'Edit site report' : 'New site progress report'"
      doctype="Site Progress Report"
      :name="reportForm.name"
      :fields="reportFields"
      :defaults="reportForm.defaults"
      @saved="reload"
    />

    <Dialog v-model="update.open" :title="update.row ? `Progress: ${update.row.milestone_name}` : 'Progress'">
      <template #default>
        <label for="po-update-pct" class="mb-2 block text-sm font-medium text-gray-700">How far has this stage got?</label>
        <div class="flex items-center gap-4">
          <input id="po-update-pct" v-model.number="update.percent" type="range" min="0" max="100" step="5" class="po-range flex-1" />
          <input
            v-model.number="update.percent"
            type="number"
            min="0"
            max="100"
            class="po-input !w-24 flex-none"
            aria-label="Percent complete"
            :aria-invalid="!updateValid"
          />
          <span class="text-sm text-gray-500">%</span>
        </div>
        <p v-if="!updateValid" class="mt-3 text-xs font-medium text-rose-700" role="alert">Give a number from 0 to 100.</p>
        <p class="mt-3 text-xs text-gray-500">To finish the stage, use Complete: it records today's date.</p>
      </template>
      <template #actions>
        <DialogActions confirm-label="Save" :busy="update.busy" :disabled="!updateValid" @cancel="update.open = false" @confirm="saveUpdate" />
      </template>
    </Dialog>
  </AppShell>
</template>
