<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import LeaveDays from '../components/staff/LeaveDays.vue'
import StaffSignIn from '../components/staff/StaffSignIn.vue'
import WorkingWeek from '../components/staff/WorkingWeek.vue'
import { can, loadPermissions } from '../permissions'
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

watch(activeCompany, (company) => {
  headcount.fetch({ company })
  directory.fetch({ company })
})

loadPermissions(['Employee', 'Holiday List'])

const TABS = [
  { key: 'people', label: 'People' },
  { key: 'days', label: 'Leave days' },
  { key: 'holidays', label: 'Holidays' },
]
const route = useRoute()
const router = useRouter()
const tab = computed(() => TABS.find((t) => t.key === route.query.tab)?.key || 'people')
const show = (key: string) => router.replace({ query: { ...route.query, tab: key } })
const signIn = ref<string | null>(null)

const companyOf = (values: Record<string, any>) => (values.company ? { company: values.company } : {})
const personFields: FieldDef[] = [
  { fieldname: 'first_name', label: 'First name', type: 'text', reqd: true },
  { fieldname: 'last_name', label: 'Last name', type: 'text' },
  { fieldname: 'gender', label: 'Gender', type: 'link', doctype: 'Gender', reqd: true },
  { fieldname: 'date_of_birth', label: 'Date of birth', type: 'date', reqd: true },
  { fieldname: 'date_of_joining', label: 'Joined on', type: 'date', reqd: true },
  { fieldname: 'company', label: 'Company', type: 'link', doctype: 'Company', reqd: true, readOnlyOnEdit: true },
  { fieldname: 'department', label: 'Department', type: 'link', doctype: 'Department', filters: companyOf, clearOn: ['company'] },
  { fieldname: 'designation', label: 'Job title', type: 'link', doctype: 'Designation' },
  { fieldname: 'cell_number', label: 'Mobile number', type: 'text' },
]
const editFields: FieldDef[] = [
  ...personFields,
  { fieldname: 'status', label: 'Status', type: 'select', reqd: true, options: ['Active', 'Inactive', 'Suspended', 'Left'] },
  {
    fieldname: 'relieving_date',
    label: 'Last working day',
    type: 'date',
    help: 'Needed when the status is Left. Someone who has left is no longer listed here.',
  },
]

const newForm = ref(false)
const editing = ref<string | null>(null)
const editOpen = computed({
  get: () => !!editing.value,
  set: (open: boolean) => {
    if (!open) editing.value = null
  },
})
const newDefaults = computed(() => ({ company: activeCompany.value || '', status: 'Active' }))

function reload() {
  const company = activeCompany.value
  headcount.fetch({ company })
  directory.fetch({ company })
}
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">HR</h2>
        <p class="po-page-sub">
          {{ activeCompany ? activeCompany : allCompaniesSubtitle }} · employees, leave and attendance.
        </p>
      </div>
      <div class="po-page-actions">
        <button v-if="can('Employee', 'create')" class="po-btn-primary" @click="newForm = true">
          <span class="lucide-plus" aria-hidden="true" /> New employee
        </button>
      </div>
    </div>

    <div v-if="headcount.loading && !headcount.data" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="headcount.error" class="po-alert">
      Could not load HR: {{ (headcount.error as any)?.messages?.[0] || (headcount.error as any)?.message }}
    </div>
    <template v-else-if="headcount.data">
      <div class="po-tabs mb-5" role="group" aria-label="HR">
        <button v-for="t in TABS" :key="t.key" type="button" class="po-tab" :class="{ 'po-tab-active': tab === t.key }" :aria-pressed="tab === t.key" @click="show(t.key)">{{ t.label }}</button>
      </div>
      <LeaveDays v-if="tab === 'days'" />
      <WorkingWeek v-else-if="tab === 'holidays'" />
      <template v-else>
      <div class="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
        <div class="po-kpi po-tone-violet">
          <span class="po-kpi-icon"><span class="lucide-users" aria-hidden="true" /></span>
          <div class="po-kpi-label">Active Employees</div>
          <div class="po-kpi-value">{{ headcount.data.active_employees }}</div>
        </div>
        <div class="po-kpi po-tone-emerald">
          <span class="po-kpi-icon"><span class="lucide-user-check" aria-hidden="true" /></span>
          <div class="po-kpi-label">Present Today</div>
          <div class="po-kpi-value">{{ headcount.data.present_today }}</div>
        </div>
        <div class="po-kpi po-tone-amber">
          <span class="po-kpi-icon"><span class="lucide-calendar-days" aria-hidden="true" /></span>
          <div class="po-kpi-label">On Leave Today</div>
          <div class="po-kpi-value">{{ headcount.data.on_leave_today }}</div>
        </div>
        <div class="po-kpi po-tone-sky">
          <span class="po-kpi-icon"><span class="lucide-clock" aria-hidden="true" /></span>
          <div class="po-kpi-label">Pending Leave Requests</div>
          <div class="po-kpi-value">{{ headcount.data.pending_leave_applications }}</div>
        </div>
      </div>

      <div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div v-if="headcount.data.headcount_by_company" class="po-card p-4">
          <div class="po-section-title">Headcount by Company</div>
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

        <div class="po-card p-4">
          <div class="po-section-title">By Department</div>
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

      <RouterLink to="/prime-os/leave?tab=answer" class="po-card mt-4 flex min-h-11 items-center justify-between gap-3 p-4 text-gray-800">
        <span v-if="headcount.data.pending_leave_applications"><strong>{{ headcount.data.pending_leave_applications }}</strong> leave {{ headcount.data.pending_leave_applications === 1 ? 'request waits' : 'requests wait' }} for an answer</span>
        <span v-else>No leave requests wait. See who is away, and mark attendance.</span>
        <span class="lucide-chevron-right size-5" aria-hidden="true" />
      </RouterLink>

      <div class="mt-4 po-card p-4">
        <div class="po-section-title">Employee Directory</div>
        <div
          v-if="!directory.data || directory.data.length === 0"
          class="po-empty"
        >
          <span>No employees yet.</span>
          <button v-if="can('Employee', 'create')" class="po-btn-primary" @click="newForm = true">
            Add the first employee
          </button>
        </div>
        <table v-else class="w-full text-sm">
          <thead class="text-left text-xs uppercase tracking-wide text-gray-500">
            <tr>
              <th class="py-2 font-medium">Name</th>
              <th class="py-2 font-medium">Designation</th>
              <th class="py-2 font-medium">Department</th>
              <th class="py-2 font-medium">Company</th>
              <th class="py-2 font-medium">Joined</th>
              <th v-if="can('Employee', 'write')" class="py-2 font-medium"><span class="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr v-for="row in directory.data" :key="row.name">
              <td class="py-2 font-medium text-gray-900">
                {{ row.employee_name }}
                <span v-if="row.status && row.status !== 'Active'" class="po-pill ml-1 bg-gray-100 text-gray-700">
                  {{ row.status }}
                </span>
              </td>
              <td class="py-2 text-gray-600">{{ row.designation || '—' }}</td>
              <td class="py-2 text-gray-600">{{ row.department_name || row.department || '—' }}</td>
              <td class="py-2 text-gray-600">{{ row.company }}</td>
              <td class="py-2 text-gray-600">{{ row.date_of_joining }}</td>
              <td v-if="can('Employee', 'write')" class="py-2 text-right">
                <button v-if="can('Holiday List', 'create')" class="po-btn mr-2" :aria-label="`Sign-in of ${row.employee_name}`" @click="signIn = row.name">Sign-in</button>
                <button class="po-btn" :aria-label="`Edit ${row.employee_name}`" @click="editing = row.name">Edit</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      </template>
    </template>

    <StaffSignIn v-model="signIn" @saved="reload" />
    <DocForm
      v-model="newForm"
      title="New employee"
      doctype="Employee"
      :fields="personFields"
      :defaults="newDefaults"
      submit-label="Add employee"
      @saved="reload"
    />
    <DocForm
      v-model="editOpen"
      title="Edit employee"
      doctype="Employee"
      :name="editing"
      :fields="editFields"
      @saved="reload"
    />
  </AppShell>
</template>
