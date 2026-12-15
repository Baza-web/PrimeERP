<script setup lang="ts">
import { ref, computed } from 'vue'
import { createResource, Dialog, Switch } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const users = createResource({
  url: 'primeos.prime_os.admin_panel.list_users',
  auto: true,
})

const setAccess = createResource({ url: 'primeos.prime_os.admin_panel.set_company_access' })
const toggleEnabled = createResource({ url: 'primeos.prime_os.admin_panel.toggle_user_enabled' })

const statusStyles: Record<string, string> = {
  Active: 'bg-green-100 text-green-700',
  Invited: 'bg-amber-100 text-amber-700',
  Suspended: 'bg-red-100 text-red-700',
}

const editing = ref<any>(null)
const editSuperAdmin = ref(false)
const editCompanies = ref<string[]>([])

function openEdit(row: any) {
  editing.value = row
  editSuperAdmin.value = row.is_super_admin
  editCompanies.value = [...row.access.companies]
}

function closeEdit() {
  editing.value = null
}

function toggleCompany(company: string) {
  if (editCompanies.value.includes(company)) {
    editCompanies.value = editCompanies.value.filter((c) => c !== company)
  } else {
    editCompanies.value = [...editCompanies.value, company]
  }
}

async function saveAccess() {
  await setAccess.submit({
    user: editing.value.name,
    is_super_admin: editSuperAdmin.value ? 1 : 0,
    companies: editCompanies.value,
  })
  closeEdit()
  users.reload()
}

async function toggleStatus(row: any) {
  await toggleEnabled.submit({ user: row.name, enabled: row.enabled ? 0 : 1 })
  users.reload()
}

function openNewUserForm() {
  window.open(`${window.location.origin}/app/user/new`, '_blank')
}

function initials(name: string) {
  return (name || '')
    .split(' ')
    .map((p) => p[0])
    .filter(Boolean)
    .slice(0, 2)
    .join('')
    .toUpperCase()
}

const summary = computed(() => users.data?.summary)
</script>

<template>
  <AppShell>
    <div class="mb-4 flex items-baseline justify-between">
      <div>
        <h2 class="mb-1 text-base font-medium text-gray-900">Admin Panel — Users &amp; Access</h2>
        <p class="text-sm text-gray-500">
          Who can log in, and which companies they can see — built on Frappe's own User Permission
          layer (BRD item 2). No invented seniority tiers: every user here holds a real role.
        </p>
      </div>
      <button
        class="rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700"
        @click="openNewUserForm"
      >
        Add User
      </button>
    </div>

    <div v-if="summary" class="mb-4 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Total Users</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ summary.total }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Super Admins</div>
        <div class="mt-1 text-xl font-semibold text-purple-700">{{ summary.super_admins }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Companies</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ summary.companies }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Invited (never logged in)</div>
        <div class="mt-1 text-xl font-semibold text-amber-700">{{ summary.invited }}</div>
      </div>
    </div>

    <div v-if="users.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="users.error" class="text-sm text-red-600">
      Could not load users: {{ (users.error as any)?.messages?.[0] || (users.error as any)?.message }}
    </div>
    <div
      v-else-if="!users.data || users.data.users.length === 0"
      class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
    >
      No users with a real role yet.
    </div>
    <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
      <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
        <tr>
          <th class="px-4 py-2 font-medium">User</th>
          <th class="px-4 py-2 font-medium">Department</th>
          <th class="px-4 py-2 font-medium">Company Access</th>
          <th class="px-4 py-2 font-medium">Status</th>
          <th class="px-4 py-2 font-medium">Last Login</th>
          <th class="px-4 py-2 font-medium"></th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="row in users.data.users" :key="row.name">
          <td class="px-4 py-3">
            <div class="flex items-center gap-3">
              <div class="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-gray-800 text-xs font-semibold text-white">
                {{ initials(row.full_name || row.name) }}
              </div>
              <div>
                <div class="font-medium text-gray-900">{{ row.full_name || row.name }}</div>
                <div class="text-xs text-gray-400">{{ row.name }}</div>
                <div v-if="row.designation" class="text-xs text-gray-400">{{ row.designation }}</div>
              </div>
            </div>
          </td>
          <td class="px-4 py-3 text-gray-700">{{ row.department || '—' }}</td>
          <td class="px-4 py-3">
            <span
              v-if="row.access.mode === 'all'"
              class="rounded-full bg-purple-100 px-2 py-0.5 text-xs font-medium text-purple-700"
            >
              All Companies
            </span>
            <span v-else-if="row.access.mode === 'scoped'" class="flex flex-wrap gap-1">
              <span
                v-for="c in row.access.companies"
                :key="c"
                class="rounded-full bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-700"
              >
                {{ c }}
              </span>
            </span>
            <span v-else class="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-500">
              Not yet restricted
            </span>
          </td>
          <td class="px-4 py-3">
            <span class="rounded-full px-2 py-0.5 text-xs font-medium" :class="statusStyles[row.status]">
              {{ row.status }}
            </span>
          </td>
          <td class="px-4 py-3 text-gray-500">{{ row.last_login || 'Never' }}</td>
          <td class="px-4 py-3">
            <div class="flex justify-end gap-2">
              <button
                class="rounded border border-gray-200 px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-50"
                @click="openEdit(row)"
              >
                Access
              </button>
              <button
                class="rounded border border-gray-200 px-2 py-1 text-xs font-medium hover:bg-gray-50"
                :class="row.enabled ? 'text-red-600' : 'text-green-700'"
                @click="toggleStatus(row)"
              >
                {{ row.enabled ? 'Disable' : 'Enable' }}
              </button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>

    <Dialog
      :model-value="!!editing"
      @update:model-value="(v: boolean) => !v && closeEdit()"
      title="Company Access"
      :actions="[
        { label: 'Cancel', onClick: () => closeEdit() },
        { label: 'Save', variant: 'solid', loading: setAccess.loading, onClick: saveAccess },
      ]"
    >
      <template #default v-if="editing">
        <p class="mb-3 text-sm text-gray-500">{{ editing.full_name || editing.name }}</p>

        <div class="mb-4 flex items-center justify-between rounded-lg border border-purple-200 bg-purple-50 p-3">
          <div>
            <div class="text-xs font-semibold text-purple-700">Super Admin</div>
            <div class="text-xs text-purple-500">Access to all companies in the group</div>
          </div>
          <Switch v-model="editSuperAdmin" />
        </div>

        <div class="space-y-2">
          <label
            v-for="company in users.data?.companies || []"
            :key="company"
            class="flex items-center gap-3 rounded-lg border border-gray-200 px-3 py-2 text-sm"
            :class="editSuperAdmin ? 'opacity-50' : ''"
          >
            <input
              type="checkbox"
              :disabled="editSuperAdmin"
              :checked="editSuperAdmin || editCompanies.includes(company)"
              @change="toggleCompany(company)"
            />
            {{ company }}
          </label>
        </div>
      </template>
    </Dialog>
  </AppShell>
</template>
