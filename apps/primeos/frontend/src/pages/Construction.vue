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
    <h2 class="mb-1 text-base font-medium text-gray-900">Construction</h2>
    <p class="mb-4 text-sm text-gray-500">
      Milestone timelines and site progress reports, live from the backend — Phase 4. A
      Construction Milestone also drives the "Construction Milestone" due-date basis on Payment
      Plan installments (DATABASE_ARCHITECTURE.md §4/§5).
    </p>

    <div class="mb-4 grid grid-cols-3 gap-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Milestones</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ totals.count }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Completed</div>
        <div class="mt-1 text-xl font-semibold text-green-700">{{ totals.completed }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Delayed</div>
        <div class="mt-1 text-xl font-semibold text-red-700">{{ totals.delayed }}</div>
      </div>
    </div>

    <div class="mb-4 flex gap-1 border-b border-gray-200 text-sm">
      <button
        v-for="tab in [
          { key: 'milestones', label: 'Milestones' },
          { key: 'progress', label: 'Site Progress Reports' },
        ]"
        :key="tab.key"
        class="border-b-2 px-3 py-2"
        :class="activeTab === tab.key ? 'border-blue-600 font-medium text-blue-700' : 'border-transparent text-gray-500 hover:text-gray-700'"
        @click="activeTab = tab.key as typeof activeTab"
      >
        {{ tab.label }}
      </button>
    </div>

    <section v-if="activeTab === 'milestones'">
      <div v-if="milestones.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="milestones.error" class="text-sm text-red-600">
        Could not load milestones: {{ milestones.error.messages?.[0] || milestones.error.message }}
      </div>
      <div
        v-else-if="!milestones.data || milestones.data.length === 0"
        class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
      >
        No construction milestones yet — the milestone timeline and its wiring into Payment Plan
        due dates are built and tested, waiting on real project schedules to be entered.
      </div>
      <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
        <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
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
                class="rounded-full px-2 py-0.5 text-xs"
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
      <div v-else-if="reports.error" class="text-sm text-red-600">
        Could not load reports: {{ reports.error.messages?.[0] || reports.error.message }}
      </div>
      <div
        v-else-if="!reports.data || reports.data.length === 0"
        class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
      >
        No site progress reports yet.
      </div>
      <ul v-else class="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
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
