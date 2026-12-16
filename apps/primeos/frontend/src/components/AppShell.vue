<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { Dropdown } from 'frappe-ui'
import { session, logout } from '../session'
import { activeCompany, allCompaniesLabel, companies, loadCompanyContext } from '../companyStore'

const router = useRouter()

interface NavItem {
  label: string
  to: string
  icon: string
}

const navTop: NavItem[] = [
  { label: 'Executive Dashboard', to: '/prime-os', icon: 'layout-dashboard' },
  { label: 'My Workspace', to: '/prime-os/workspace', icon: 'layout-grid' },
]

const navGroups: { title: string; items: NavItem[] }[] = [
  {
    title: 'Development',
    items: [
      { label: 'Land Bank', to: '/prime-os/land-parcels', icon: 'land-plot' },
      { label: 'Projects', to: '/prime-os/projects', icon: 'folder-kanban' },
      { label: 'Construction', to: '/prime-os/construction', icon: 'hammer' },
      { label: 'Engineering & QS', to: '/prime-os/engineering', icon: 'ruler' },
      { label: 'Procurement', to: '/prime-os/procurement', icon: 'truck' },
      { label: 'Inventory', to: '/prime-os/inventory', icon: 'warehouse' },
    ],
  },
  {
    title: 'Sales & Customers',
    items: [
      { label: 'CRM', to: '/prime-os/crm', icon: 'users' },
      { label: 'Sales Pipeline', to: '/prime-os/sales-pipeline', icon: 'square-kanban' },
      { label: 'Sales Agents', to: '/prime-os/sales-agents', icon: 'user-round' },
      { label: 'Properties', to: '/prime-os/properties', icon: 'home' },
      { label: 'Collections', to: '/prime-os/collections', icon: 'wallet' },
      { label: 'Payment Plans', to: '/prime-os/payment-plans', icon: 'calendar-range' },
      { label: 'Property Handover', to: '/prime-os/handover', icon: 'key' },
    ],
  },
  {
    title: 'Group Operations',
    items: [
      { label: 'Finance', to: '/prime-os/finance', icon: 'landmark' },
      { label: 'HR', to: '/prime-os/hr', icon: 'users-round' },
      { label: 'Legal', to: '/prime-os/legal', icon: 'scale' },
      { label: 'Documents', to: '/prime-os/documents', icon: 'file-text' },
      { label: 'Customer Service', to: '/prime-os/customer-service', icon: 'headset' },
    ],
  },
  {
    title: 'Intelligence',
    items: [
      { label: 'AI Command Centre', to: '/prime-os/ai-command-centre', icon: 'bot' },
      { label: 'Reports', to: '/prime-os/reports', icon: 'bar-chart-3' },
    ],
  },
  {
    title: 'System',
    items: [
      { label: 'Admin Panel', to: '/prime-os/admin-panel', icon: 'shield' },
      { label: 'Currency Exchange', to: '/prime-os/currency-exchange', icon: 'coins' },
    ],
  },
]

const initials = computed(() => {
  const name = session.fullName || session.user || ''
  const parts = name.trim().split(/\s+/)
  return (parts[0]?.[0] || '') + (parts[1]?.[0] || '')
})

loadCompanyContext(session.user)

const companySwitcherLabel = computed(() => activeCompany.value || allCompaniesLabel.value)

const companyOptions = computed(() => {
  const opts: { label: string; onClick: () => void }[] = [
    { label: allCompaniesLabel.value, onClick: () => (activeCompany.value = null) },
  ]
  for (const c of companies.data || []) {
    opts.push({ label: c.name, onClick: () => (activeCompany.value = c.name) })
  }
  return opts
})

const userMenuOptions = [
  {
    label: 'Sign out',
    onClick: async () => {
      await logout()
      router.replace('/prime-os/login')
    },
  },
]
</script>

<template>
  <div class="flex min-h-screen bg-gray-50">
    <aside class="flex w-60 shrink-0 flex-col bg-gray-900 text-gray-300">
      <div class="flex items-center gap-2 px-4 py-4">
        <span class="flex size-7 items-center justify-center rounded-md bg-blue-600 text-sm font-bold text-white">P</span>
        <span class="text-sm font-semibold text-white">Prime OS</span>
      </div>

      <nav class="flex-1 space-y-5 overflow-y-auto px-3 pb-6 text-sm">
        <div class="space-y-0.5">
          <router-link
            v-for="item in navTop"
            :key="item.to"
            :to="item.to"
            class="flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-gray-300 hover:bg-gray-800 hover:text-white"
            active-class="bg-blue-600 text-white hover:bg-blue-600"
            exact-active-class="bg-blue-600 text-white hover:bg-blue-600"
          >
            <span :class="`lucide-${item.icon}`" class="size-4 shrink-0" />
            {{ item.label }}
          </router-link>
        </div>

        <div v-for="group in navGroups" :key="group.title">
          <div class="px-2.5 pb-1 text-[11px] font-medium uppercase tracking-wide text-gray-500">
            {{ group.title }}
          </div>
          <div class="space-y-0.5">
            <router-link
              v-for="item in group.items"
              :key="item.to"
              :to="item.to"
              class="flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-gray-300 hover:bg-gray-800 hover:text-white"
              active-class="bg-blue-600 text-white hover:bg-blue-600"
            >
              <span :class="`lucide-${item.icon}`" class="size-4 shrink-0" />
              {{ item.label }}
            </router-link>
          </div>
        </div>
      </nav>
    </aside>

    <div class="flex min-w-0 flex-1 flex-col">
      <header class="flex h-14 shrink-0 items-center justify-between border-b border-gray-200 bg-white px-6">
        <div class="flex min-w-0 flex-1 items-center gap-2 text-gray-400">
          <span class="lucide-search size-4 shrink-0" />
          <input
            type="text"
            placeholder="Search projects, customers, properties, agreements…"
            class="w-full max-w-md border-none bg-transparent text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:ring-0"
          />
        </div>

        <div class="flex items-center gap-3">
          <Dropdown :options="companyOptions">
            <template #default="{ open }">
              <button
                type="button"
                class="flex items-center gap-1.5 rounded-md border border-gray-200 px-2.5 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50"
              >
                <span class="lucide-building-2 size-3.5 text-gray-400" />
                {{ companySwitcherLabel }}
                <span class="lucide-chevron-down size-3.5 text-gray-400" :class="{ 'rotate-180': open }" />
              </button>
            </template>
          </Dropdown>

          <span class="lucide-bell size-4 text-gray-400" />

          <Dropdown :options="userMenuOptions">
            <template #default>
              <button
                type="button"
                class="flex size-7 items-center justify-center rounded-full bg-blue-600 text-xs font-semibold uppercase text-white"
              >
                {{ initials || '?' }}
              </button>
            </template>
          </Dropdown>
        </div>
      </header>

      <main class="flex-1 overflow-y-auto p-6">
        <slot />
      </main>
    </div>
  </div>
</template>
