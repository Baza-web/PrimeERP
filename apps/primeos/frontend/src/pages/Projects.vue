<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createListResource, createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import ProjectTimeline, { type Timeline } from '../components/ProjectTimeline.vue'
import { activeCompany } from '../companyStore'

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

const statusColor: Record<string, string> = {
  Draft: 'bg-gray-100 text-gray-700',
  'Submitted for Approval': 'bg-amber-100 text-amber-700',
  Approved: 'bg-green-100 text-green-700',
  Rejected: 'bg-red-100 text-red-700',
}
</script>

<template>
  <AppShell>
    <h2 class="po-page-title">Projects</h2>
    <p class="po-page-sub">
      Development projects, how far each is built, and their budget approvals.
    </p>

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

    <div
      v-if="!projects.data || projects.data.length === 0"
      class="po-empty"
    >
      No projects yet.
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
          <div class="mb-3 text-sm font-medium text-gray-900">{{ detail.data.project_name }}</div>
          <div v-if="detail.data.expected_start_date || detail.data.expected_end_date" class="mb-3 text-xs text-gray-500">
            {{ detail.data.expected_start_date || '—' }} → {{ detail.data.expected_end_date || '—' }}
          </div>
          <ProjectTimeline v-if="timeline.data && timeline.params?.project === selected" :timeline="(timeline.data as Timeline)" compact class="mb-5" />
          <div v-else-if="timeline.loading" class="mb-5 text-sm text-gray-500">Loading the timeline…</div>
          <div class="po-section-title">Budget Lines</div>
          <table class="w-full text-sm">
            <tbody class="divide-y divide-gray-100">
              <tr v-for="(line, i) in detail.data.budget_lines" :key="i">
                <td class="py-1 pr-2 text-gray-900">{{ line.category }}</td>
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
  </AppShell>
</template>
