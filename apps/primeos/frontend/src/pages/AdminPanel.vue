<script setup lang="ts">
import { ref, computed } from 'vue'
import { createResource, Dialog, Switch, toast } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { loadAccounts } from '../accounts'
import { errorMessage } from '../docActions'

const users = createResource({
  url: 'primeos.prime_os.admin_panel.list_users',
  auto: true,
})

const setAccess = createResource({ url: 'primeos.prime_os.admin_panel.set_company_access' })
const toggleEnabled = createResource({ url: 'primeos.prime_os.admin_panel.toggle_user_enabled' })

// The Accounts department, where the business has it: nobody sees it until they are given access here.
const accountsAccess = createResource({ url: 'primeos.accounts_desk.people.access_list', auto: true })
const setAccounts = createResource({ url: 'primeos.accounts_desk.people.set_access' })
const ACCOUNTS_LEVELS: Record<string, string> = {
  none: 'No access',
  user: 'Works on accounts',
  manager: 'Runs accounts',
}
const accountsLevel = (user: string) => accountsAccess.data?.levels?.[user] || 'none'
const editAccounts = ref('none')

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
  editAccounts.value = accountsLevel(row.name)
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
  const user = editing.value.name
  try {
    await setAccess.submit({
      user,
      is_super_admin: editSuperAdmin.value ? 1 : 0,
      companies: editCompanies.value,
    })
    if (accountsAccess.data?.on && editAccounts.value !== accountsLevel(user)) {
      await setAccounts.submit({ user, level: editAccounts.value })
      accountsAccess.reload()
      loadAccounts(true) // it may be their own
    }
    closeEdit()
  } catch (e) {
    toast.error(errorMessage(e))
  }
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
    <div class="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 class="po-page-title">Users &amp; Access</h2>
        <p class="po-page-sub !mb-0">Who can sign in, and which companies each person can see.</p>
      </div>
      <button
        class="po-btn-primary"
        @click="openNewUserForm"
      >
        Add User
      </button>
    </div>

    <div v-if="summary" class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-shield-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Users</div>
        <div class="po-kpi-value">{{ summary.total }}</div>
      </div>
      <div class="po-kpi po-tone-violet">
        <span class="po-kpi-icon"><span class="lucide-crown" aria-hidden="true" /></span>
        <div class="po-kpi-label">Super Admins</div>
        <div class="po-kpi-value">{{ summary.super_admins }}</div>
      </div>
      <div class="po-kpi po-tone-sky">
        <span class="po-kpi-icon"><span class="lucide-building-2" aria-hidden="true" /></span>
        <div class="po-kpi-label">Companies</div>
        <div class="po-kpi-value">{{ summary.companies }}</div>
      </div>
      <div class="po-kpi po-tone-amber">
        <span class="po-kpi-icon"><span class="lucide-mail" aria-hidden="true" /></span>
        <div class="po-kpi-label">Invited (never logged in)</div>
        <div class="po-kpi-value">{{ summary.invited }}</div>
      </div>
    </div>

    <div v-if="users.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="users.error" class="po-alert">
      Could not load users: {{ (users.error as any)?.messages?.[0] || (users.error as any)?.message }}
    </div>
    <div
      v-else-if="!users.data || users.data.users.length === 0"
      class="po-empty"
    >
      No users with a real role yet.
    </div>
    <table v-else class="po-table">
      <thead class="po-thead">
        <tr>
          <th class="px-4 py-2 font-medium">User</th>
          <th class="px-4 py-2 font-medium">Department</th>
          <th class="px-4 py-2 font-medium">Company Access</th>
          <th v-if="accountsAccess.data?.on" class="px-4 py-2 font-medium">Accounts</th>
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
          <td v-if="accountsAccess.data?.on" class="px-4 py-3 text-gray-700">{{ ACCOUNTS_LEVELS[accountsLevel(row.name)] }}</td>
          <td class="px-4 py-3">
            <span class="po-pill" :class="statusStyles[row.status]">
              {{ row.status }}
            </span>
          </td>
          <td class="px-4 py-3 text-gray-500">{{ row.last_login ? String(row.last_login).slice(0, 16) : 'Never' }}</td>
          <td class="px-4 py-3">
            <div class="flex justify-end gap-2">
              <button
                class="po-btn"
                @click="openEdit(row)"
              >
                Access
              </button>
              <button
                class="po-btn"
                :class="row.enabled ? 'po-btn-text-danger' : 'po-btn-text-success'"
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
        { label: 'Save', variant: 'solid', loading: setAccess.loading || setAccounts.loading, onClick: saveAccess },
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

        <div v-if="accountsAccess.data?.on" class="mt-4 border-t border-gray-200 pt-4">
          <label class="po-label" for="po-accounts-level">Accounts department</label>
          <select id="po-accounts-level" v-model="editAccounts" class="po-input">
            <option v-for="(label, level) in ACCOUNTS_LEVELS" :key="level" :value="level">{{ label }}</option>
          </select>
          <p class="po-help">
            {{
              editAccounts === 'manager'
                ? 'Everything in Accounts, with tax rates and the asset register.'
                : editAccounts === 'user'
                  ? 'Payments, entries, bank and every report, for the companies above.'
                  : 'They do not see the Accounts department.'
            }}
          </p>
        </div>
      </template>
    </Dialog>
  </AppShell>
</template>
