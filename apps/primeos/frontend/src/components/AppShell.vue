<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Dropdown } from 'frappe-ui'
import { session, logout } from '../session'
import { activeCompany, allCompaniesLabel, companies, loadCompanyContext } from '../companyStore'

const router = useRouter()
const route = useRoute()

// On narrow screens the sidebar is a drawer; it closes when a destination is chosen.
const drawerOpen = ref(false)

interface NavItem {
  label: string
  to: string
  icon: string
}

const navTop: NavItem[] = [
  { label: 'Executive Dashboard', to: '/prime-os', icon: 'lucide-layout-dashboard' },
  { label: 'My Workspace', to: '/prime-os/workspace', icon: 'lucide-briefcase-business' },
]

const navGroups: { title: string; items: NavItem[] }[] = [
  {
    title: 'Development',
    items: [
      { label: 'Land Bank', to: '/prime-os/land-parcels', icon: 'lucide-land-plot' },
      { label: 'Projects', to: '/prime-os/projects', icon: 'lucide-folder-kanban' },
      { label: 'Construction', to: '/prime-os/construction', icon: 'lucide-hammer' },
      { label: 'Engineering & QS', to: '/prime-os/engineering', icon: 'lucide-ruler' },
      { label: 'Procurement', to: '/prime-os/procurement', icon: 'lucide-truck' },
      { label: 'Inventory', to: '/prime-os/inventory', icon: 'lucide-warehouse' },
    ],
  },
  {
    title: 'Sales & Customers',
    items: [
      { label: 'Studio', to: '/prime-os/studio', icon: 'lucide-sparkles' },
      { label: 'CRM', to: '/prime-os/crm', icon: 'lucide-users' },
      { label: 'Sales Pipeline', to: '/prime-os/sales-pipeline', icon: 'lucide-square-kanban' },
      { label: 'Sales Agents', to: '/prime-os/sales-agents', icon: 'lucide-user-round' },
      { label: 'Properties', to: '/prime-os/properties', icon: 'lucide-house' },
      { label: 'Collections', to: '/prime-os/collections', icon: 'lucide-wallet' },
      { label: 'Payment Plans', to: '/prime-os/payment-plans', icon: 'lucide-calendar-range' },
      { label: 'Property Handover', to: '/prime-os/handover', icon: 'lucide-key-round' },
    ],
  },
  {
    title: 'Group Operations',
    items: [
      { label: 'Finance', to: '/prime-os/finance', icon: 'lucide-landmark' },
      { label: 'HR', to: '/prime-os/hr', icon: 'lucide-users-round' },
      { label: 'Legal', to: '/prime-os/legal', icon: 'lucide-scale' },
      { label: 'Documents', to: '/prime-os/documents', icon: 'lucide-file-text' },
      { label: 'Customer Service', to: '/prime-os/customer-service', icon: 'lucide-headset' },
    ],
  },
  {
    title: 'Intelligence',
    items: [
      { label: 'AI Command Centre', to: '/prime-os/ai-command-centre', icon: 'lucide-bot' },
      { label: 'Reports', to: '/prime-os/reports', icon: 'lucide-chart-column' },
    ],
  },
  {
    title: 'System',
    items: [
      { label: 'Admin Panel', to: '/prime-os/admin-panel', icon: 'lucide-shield-check' },
      { label: 'Currency Exchange', to: '/prime-os/currency-exchange', icon: 'lucide-coins' },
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

async function signOut() {
  await logout()
  router.replace('/prime-os/login')
}

const userMenuOptions = [{ label: 'Sign out', onClick: signOut }]

// Where the user is, for the top bar: the menu group and the page.
const currentNav = computed(() => {
  for (const item of navTop) if (item.to === route.path) return { group: 'Home', label: item.label }
  for (const group of navGroups) {
    for (const item of group.items) if (item.to === route.path) return { group: group.title, label: item.label }
  }
  return { group: 'PRIME OS', label: '' }
})

const displayName = computed(() => session.fullName || session.user || '')
</script>

<template>
  <div class="po-app flex h-screen overflow-hidden">
    <div
      v-if="drawerOpen"
      class="fixed inset-0 z-30 bg-black/40 lg:hidden"
      aria-hidden="true"
      @click="drawerOpen = false"
    />
    <aside
      class="po-sidebar fixed inset-y-0 left-0 z-40 flex w-64 shrink-0 flex-col transition-[transform,visibility] duration-200 lg:static lg:translate-x-0"
      :class="drawerOpen ? 'visible translate-x-0' : 'invisible -translate-x-full lg:visible'"
    >
      <div class="flex items-center gap-3 px-5 pb-4 pt-5">
        <span
          class="flex size-9 items-center justify-center rounded-xl text-base font-extrabold text-white"
          style="background: var(--po-grad); box-shadow: 0 10px 20px -10px rgba(124, 58, 237, 0.9)"
          >P</span
        >
        <div class="leading-tight">
          <div class="text-[15px] font-bold tracking-tight text-white">PRIME OS</div>
          <div class="text-[11px] font-medium text-indigo-200/70">Prime Group</div>
        </div>
      </div>

      <nav class="flex-1 space-y-5 overflow-y-auto px-3 pb-4" aria-label="Main">
        <div class="space-y-0.5">
          <router-link
            v-for="item in navTop"
            :key="item.to"
            :to="item.to"
            class="po-nav-item"
            active-class=""
            exact-active-class="po-nav-active"
            @click="drawerOpen = false"
          >
            <span :class="item.icon" aria-hidden="true" />
            {{ item.label }}
          </router-link>
        </div>

        <div v-for="group in navGroups" :key="group.title">
          <div class="po-nav-group">{{ group.title }}</div>
          <div class="space-y-0.5">
            <router-link
              v-for="item in group.items"
              :key="item.to"
              :to="item.to"
              class="po-nav-item"
              active-class="po-nav-active"
              @click="drawerOpen = false"
            >
              <span :class="item.icon" aria-hidden="true" />
              {{ item.label }}
            </router-link>
          </div>
        </div>
      </nav>

      <div class="m-3 flex items-center gap-3 rounded-xl bg-white/[0.07] p-3">
        <span
          class="flex size-9 shrink-0 items-center justify-center rounded-full text-xs font-bold uppercase text-white"
          style="background: var(--po-grad-warm)"
          >{{ initials || '?' }}</span
        >
        <div class="min-w-0 flex-1 leading-tight">
          <div class="truncate text-[13px] font-semibold text-white">{{ displayName }}</div>
          <div class="truncate text-[11px] text-indigo-200/70">{{ session.user }}</div>
        </div>
        <button
          type="button"
          class="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-lg text-indigo-100 hover:bg-white/10 hover:text-white"
          title="Sign out"
          aria-label="Sign out"
          @click="signOut"
        >
          <span class="lucide-log-out size-4" aria-hidden="true" />
        </button>
      </div>
    </aside>

    <div class="flex min-w-0 flex-1 flex-col">
      <header
        class="z-20 flex h-16 shrink-0 items-center justify-between gap-4 border-b px-4 backdrop-blur lg:px-8"
        style="border-color: var(--po-line); background: rgba(255, 255, 255, 0.82)"
      >
        <div class="flex min-w-0 flex-1 items-center gap-3">
          <button
            type="button"
            class="flex size-9 shrink-0 cursor-pointer items-center justify-center rounded-lg text-gray-600 hover:bg-gray-100 lg:hidden"
            aria-label="Open menu"
            @click="drawerOpen = true"
          >
            <span class="lucide-menu size-5" aria-hidden="true" />
          </button>
          <nav class="flex min-w-0 items-center gap-2 text-[13px]" aria-label="Breadcrumb">
            <span class="hidden font-medium sm:inline" style="color: var(--po-faint)">{{ currentNav.group }}</span>
            <span class="lucide-chevron-right hidden size-3.5 sm:block" style="color: var(--po-faint)" aria-hidden="true" />
            <span class="truncate font-semibold" style="color: var(--po-ink)">{{ currentNav.label }}</span>
          </nav>
        </div>

        <div class="flex items-center gap-2.5">
          <Dropdown :options="companyOptions">
            <template #default="{ open }">
              <button
                type="button"
                class="flex h-9 cursor-pointer items-center gap-2 rounded-full border bg-white px-3.5 text-[13px] font-semibold hover:bg-gray-50"
                style="border-color: var(--po-line); color: var(--po-ink-2)"
              >
                <span class="lucide-building-2 size-4" style="color: var(--po-brand)" aria-hidden="true" />
                <span class="max-w-[220px] truncate">{{ companySwitcherLabel }}</span>
                <span
                  class="lucide-chevron-down size-4 text-gray-400 transition-transform"
                  :class="{ 'rotate-180': open }"
                  aria-hidden="true"
                />
              </button>
            </template>
          </Dropdown>

          <Dropdown :options="userMenuOptions">
            <template #default>
              <button
                type="button"
                class="flex size-9 cursor-pointer items-center justify-center rounded-full text-xs font-bold uppercase text-white"
                style="background: var(--po-grad)"
                :aria-label="`Account: ${displayName}`"
              >
                {{ initials || '?' }}
              </button>
            </template>
          </Dropdown>
        </div>
      </header>

      <main class="flex-1 overflow-y-auto px-4 py-6 lg:px-8">
        <div class="mx-auto max-w-[1500px]">
          <slot />
        </div>
      </main>
    </div>
  </div>
</template>
