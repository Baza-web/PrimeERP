<script setup lang="ts">
import { watch } from 'vue'
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { activeCompany, allCompaniesSubtitle } from '../companyStore'

const headcount = createResource({
  url: 'primeos.prime_os.hr_report.headcount',
  params: { company: activeCompany.value },
  auto: true,
})

const directory = createResource({
  url: 'primeos.prime_os.hr_report.employee_directory',
  params: { company: activeCompany.value },
  auto: true,
})

const pendingLeave = createResource({
  url: 'primeos.prime_os.hr_report.pending_leave_applications',
  params: { company: activeCompany.value },
  auto: true,
})

watch(activeCompany, (company) => {
  headcount.fetch({ company })
  directory.fetch({ company })
  pendingLeave.fetch({ company })
})
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">HR</h2>
    <p class="mb-4 text-sm text-gray-500">
      {{ activeCompany ? activeCompany : allCompaniesSubtitle }} · live from the
      real Employee / Leave Application / Attendance data (Frappe HR).
    </p>

    <div v-if="headcount.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="headcount.error" class="text-sm text-red-600">
      Could not load HR: {{ (headcount.error as any)?.messages?.[0] || (headcount.error as any)?.message }}
    </div>
    <template v-else-if="headcount.data">
      <div class="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Active Employees</div>
          <div class="mt-1 text-xl font-semibold text-gray-900">{{ headcount.data.active_employees }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Present Today</div>
          <div class="mt-1 text-xl font-semibold text-green-700">{{ headcount.data.present_today }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">On Leave Today</div>
          <div class="mt-1 text-xl font-semibold text-amber-700">{{ headcount.data.on_leave_today }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Pending Leave Requests</div>
          <div class="mt-1 text-xl font-semibold text-blue-700">{{ headcount.data.pending_leave_applications }}</div>
        </div>
      </div>

      <div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div v-if="headcount.data.headcount_by_company" class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="mb-3 text-xs uppercase tracking-wide text-gray-500">Headcount by Company</div>
          <ul class="divide-y divide-gray-100">
            <li
              v-for="row in headcount.data.headcount_by_company"
              :key="row.company"
              class="flex items-center justify-between py-2 text-sm"
            >
              <span class="text-gray-700">{{ row.company }}</span>
              <span class="font-medium text-gray-900">{{ row.active_employees }}</span>
            </li>
          </ul>
        </div>

        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="mb-3 text-xs uppercase tracking-wide text-gray-500">By Department</div>
          <div
            v-if="!headcount.data.by_department || headcount.data.by_department.length === 0"
            class="py-6 text-center text-sm text-gray-400"
          >
            No active employees yet.
          </div>
          <ul v-else class="divide-y divide-gray-100">
            <li
              v-for="row in headcount.data.by_department"
              :key="row.department"
              class="flex items-center justify-between py-2 text-sm"
            >
              <span class="text-gray-700">{{ row.department }}</span>
              <span class="font-medium text-gray-900">{{ row.headcount }}</span>
            </li>
          </ul>
        </div>
      </div>

      <div class="mt-4 rounded-lg border border-gray-200 bg-white p-4">
        <div class="mb-3 text-xs uppercase tracking-wide text-gray-500">Pending Leave Requests</div>
        <div
          v-if="!pendingLeave.data || pendingLeave.data.length === 0"
          class="py-6 text-center text-sm text-gray-400"
        >
          No pending leave requests.
        </div>
        <table v-else class="w-full text-sm">
          <thead class="text-left text-xs uppercase tracking-wide text-gray-500">
            <tr>
              <th class="py-2 font-medium">Employee</th>
              <th class="py-2 font-medium">Leave Type</th>
              <th class="py-2 font-medium">From</th>
              <th class="py-2 font-medium">To</th>
              <th class="py-2 text-right font-medium">Days</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr v-for="row in pendingLeave.data" :key="row.name">
              <td class="py-2 font-medium text-gray-900">{{ row.employee_name }}</td>
              <td class="py-2 text-gray-600">{{ row.leave_type }}</td>
              <td class="py-2 text-gray-600">{{ row.from_date }}</td>
              <td class="py-2 text-gray-600">{{ row.to_date }}</td>
              <td class="py-2 text-right text-gray-900">{{ row.total_leave_days }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="mt-4 rounded-lg border border-gray-200 bg-white p-4">
        <div class="mb-3 text-xs uppercase tracking-wide text-gray-500">Employee Directory</div>
        <div
          v-if="!directory.data || directory.data.length === 0"
          class="rounded-lg border border-dashed border-gray-300 px-4 py-8 text-center text-sm text-gray-500"
        >
          No employees yet — headcount, attendance and leave tracking are built and tested,
          waiting on real employees to be added.
        </div>
        <table v-else class="w-full text-sm">
          <thead class="text-left text-xs uppercase tracking-wide text-gray-500">
            <tr>
              <th class="py-2 font-medium">Name</th>
              <th class="py-2 font-medium">Designation</th>
              <th class="py-2 font-medium">Department</th>
              <th class="py-2 font-medium">Company</th>
              <th class="py-2 font-medium">Joined</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr v-for="row in directory.data" :key="row.name">
              <td class="py-2 font-medium text-gray-900">{{ row.employee_name }}</td>
              <td class="py-2 text-gray-600">{{ row.designation || '—' }}</td>
              <td class="py-2 text-gray-600">{{ row.department || '—' }}</td>
              <td class="py-2 text-gray-600">{{ row.company }}</td>
              <td class="py-2 text-gray-600">{{ row.date_of_joining }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </AppShell>
</template>
