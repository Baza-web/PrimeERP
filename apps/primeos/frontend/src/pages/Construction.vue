<script setup lang="ts">
import { computed, ref } from 'vue'
import { createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const activeTab = ref<'milestones' | 'progress'>('milestones')

const milestones = createListResource({
  doctype: 'Construction Milestone',
  fields: [
    'name',
    'project',
    'milestone_name',
    'sequence',
    'status',
    'percent_complete',
    'target_date',
    'actual_completion_date',
  ],
  orderBy: 'project asc, sequence asc',
  pageLength: 50,
  auto: true,
})

const reports = createListResource({
  doctype: 'Site Progress Report',
  fields: ['name', 'project', 'report_date', 'overall_percent_complete', 'submitted_by', 'narrative'],
  orderBy: 'report_date desc',
  pageLength: 50,
  auto: true,
})

const totals = computed(() => {
  const rows = milestones.data || []
  return {
    count: rows.length,
    completed: rows.filter((m: any) => m.status === 'Completed').length,
    delayed: rows.filter((m: any) => m.status === 'Delayed').length,
  }
})

const statusStyles: Record<string, string> = {
  Pending: 'bg-gray-100 text-gray-700',
  'In Progress': 'bg-blue-100 text-blue-700',
  Completed: 'bg-green-100 text-green-700',
  Delayed: 'bg-red-100 text-red-700',
}
</script>

<template>
  <AppShell>
    <h2 class="po-page-title">Construction</h2>
    <p class="po-page-sub">
      Milestone timelines and site progress for each project. Completing a milestone can set the due date of a customer's installment.
    </p>

    <div class="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div class="po-kpi po-tone-violet">
        <span class="po-kpi-icon"><span class="lucide-milestone" aria-hidden="true" /></span>
        <div class="po-kpi-label">Milestones</div>
        <div class="po-kpi-value">{{ totals.count }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Completed</div>
        <div class="po-kpi-value">{{ totals.completed }}</div>
      </div>
      <div class="po-kpi po-tone-rose">
        <span class="po-kpi-icon"><span class="lucide-triangle-alert" aria-hidden="true" /></span>
        <div class="po-kpi-label">Delayed</div>
        <div class="po-kpi-value">{{ totals.delayed }}</div>
      </div>
    </div>

    <div class="po-tabs mb-5">
      <button
        v-for="tab in [
          { key: 'milestones', label: 'Milestones' },
          { key: 'progress', label: 'Site Progress Reports' },
        ]"
        :key="tab.key"
        class="po-tab"
        :class="activeTab === tab.key ? 'po-tab-active' : ''"
        @click="activeTab = tab.key as typeof activeTab"
      >
        {{ tab.label }}
      </button>
    </div>

    <section v-if="activeTab === 'milestones'">
      <div v-if="milestones.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="milestones.error" class="po-alert">
        Could not load milestones: {{ milestones.error.messages?.[0] || milestones.error.message }}
      </div>
      <div
        v-else-if="!milestones.data || milestones.data.length === 0"
        class="po-empty"
      >
        No construction milestones yet.
      </div>
      <table v-else class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Project</th>
            <th class="px-4 py-2 font-medium">Milestone</th>
            <th class="px-4 py-2 font-medium">#</th>
            <th class="px-4 py-2 font-medium">Status</th>
            <th class="px-4 py-2 font-medium">% Complete</th>
            <th class="px-4 py-2 font-medium">Target Date</th>
            <th class="px-4 py-2 font-medium">Actual Completion</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in milestones.data" :key="row.name">
            <td class="px-4 py-3 text-gray-600">{{ row.project }}</td>
            <td class="px-4 py-3 font-medium text-gray-900">{{ row.milestone_name }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.sequence }}</td>
            <td class="px-4 py-3">
              <span
                class="po-pill"
                :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'"
                >{{ row.status }}</span
              >
            </td>
            <td class="px-4 py-3 text-gray-600">{{ row.percent_complete ?? '—' }}%</td>
            <td class="px-4 py-3 text-gray-600">{{ row.target_date || '—' }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.actual_completion_date || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-else>
      <div v-if="reports.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="reports.error" class="po-alert">
        Could not load reports: {{ reports.error.messages?.[0] || reports.error.message }}
      </div>
      <div
        v-else-if="!reports.data || reports.data.length === 0"
        class="po-empty"
      >
        No site progress reports yet.
      </div>
      <ul v-else class="divide-y divide-gray-200 po-card">
        <li v-for="row in reports.data" :key="row.name" class="px-4 py-3">
          <div class="flex items-center justify-between">
            <div class="text-sm font-medium text-gray-900">{{ row.project }} — {{ row.report_date }}</div>
            <div class="text-sm text-gray-600">{{ row.overall_percent_complete ?? '—' }}% complete</div>
          </div>
          <div class="mt-1 text-xs text-gray-500">Submitted by {{ row.submitted_by }}</div>
          <p v-if="row.narrative" class="mt-1 text-sm text-gray-600">{{ row.narrative }}</p>
        </li>
      </ul>
    </section>
  </AppShell>
</template>
