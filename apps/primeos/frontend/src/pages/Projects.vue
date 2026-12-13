<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createListResource, createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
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
})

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
  if (name) detail.fetch({ doctype: 'Project', name })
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
    <h2 class="mb-1 text-base font-medium text-gray-900">Projects</h2>
    <p class="mb-4 text-sm text-gray-500">
      Development projects and their budget approval workflow — live from ERPNext Project,
      extended with Prime OS budget lines.
    </p>

    <div class="mb-4 grid grid-cols-3 gap-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Projects</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ totals.count }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Budgets Approved</div>
        <div class="mt-1 text-xl font-semibold text-green-700">{{ totals.approved }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Total Budget</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ money(totals.totalBudget) }}</div>
      </div>
    </div>

    <div
      v-if="!projects.data || projects.data.length === 0"
      class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
    >
      No projects yet — the budget approval workflow (Project Budget Line, Finance Manager
      sign-off) is built and tested, waiting on real projects to be created.
    </div>
    <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
      <div class="rounded-lg border border-gray-200 bg-white md:col-span-2">
        <table class="w-full text-sm">
          <thead class="border-b border-gray-200 bg-gray-50 text-left text-xs text-gray-500">
            <tr>
              <th class="px-4 py-2 font-medium">Project</th>
              <th class="px-4 py-2 font-medium">Company</th>
              <th class="px-4 py-2 font-medium">Status</th>
              <th class="px-4 py-2 font-medium">Budget</th>
              <th class="px-4 py-2 font-medium">Budget Status</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr
              v-for="row in projects.data"
              :key="row.name"
              class="cursor-pointer hover:bg-gray-50"
              :class="{ 'bg-blue-50': selected === row.name }"
              @click="selected = row.name"
            >
              <td class="px-4 py-2 text-gray-900">{{ row.project_name }}</td>
              <td class="px-4 py-2 text-gray-500">{{ row.company }}</td>
              <td class="px-4 py-2 text-gray-500">{{ row.status }}</td>
              <td class="px-4 py-2 text-gray-900">{{ money(row.total_budget) }}</td>
              <td class="px-4 py-2">
                <span
                  class="rounded-full px-2 py-0.5 text-xs font-medium"
                  :class="statusColor[row.budget_status] || 'bg-gray-100 text-gray-700'"
                >
                  {{ row.budget_status }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="rounded-lg border border-gray-200 bg-white p-4 md:col-span-1">
        <div v-if="!selected" class="text-sm text-gray-500">Select a project to see its budget lines.</div>
        <div v-else-if="detail.loading" class="text-sm text-gray-500">Loading…</div>
        <template v-else-if="detail.data">
          <div class="mb-3 text-sm font-medium text-gray-900">{{ detail.data.project_name }}</div>
          <div class="mb-3 text-xs text-gray-500">
            {{ detail.data.expected_start_date || '—' }} → {{ detail.data.expected_end_date || '—' }}
          </div>
          <div class="mb-2 text-xs font-medium uppercase tracking-wide text-gray-500">Budget Lines</div>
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
