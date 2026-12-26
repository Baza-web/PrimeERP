<script setup lang="ts">
import NotifyBell from './NotifyBell.vue'
import SearchBox from './SearchBox.vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Dropdown } from 'frappe-ui'
import { session, logout } from '../session'
import { activeCompany, allCompaniesLabel, companies, loadCompanyContext } from '../companyStore'
import { platform, planOpens } from '../platform'
import { accounts, loadAccounts } from '../accounts'
import { branding, loadBranding } from '../branding'

loadBranding()

const router = useRouter()
const route = useRoute()

// On narrow screens the sidebar is a drawer; it closes when a destination is chosen.
const drawerOpen = ref(false)

interface NavItem {
  label: string
  to: string
  icon: string
}

// The platform's own site shows the console and nothing else.
const onPlatform = computed(() => platform.platform)

const businessTop: NavItem[] = [
  { label: 'Executive Dashboard', to: '/prime-os', icon: 'lucide-layout-dashboard' },
  { label: 'Management Panel', to: '/prime-os/panel', icon: 'lucide-radar' },
  { label: 'My Workspace', to: '/prime-os/workspace', icon: 'lucide-briefcase-business' },
]
const platformTop: NavItem[] = [{ label: 'Businesses', to: '/prime-os/platform', icon: 'lucide-building-2' }]
const navTop = computed(() => (onPlatform.value ? platformTop : businessTop))

const businessGroups: { title: string; items: NavItem[] }[] = [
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
      { label: 'Meetings', to: '/prime-os/meetings', icon: 'lucide-messages-square' },
      { label: 'Interest Map', to: '/prime-os/interest', icon: 'lucide-grid-3x3' },
      { label: 'Marketing', to: '/prime-os/marketing', icon: 'lucide-megaphone' },
      { label: 'Practice Room', to: '/prime-os/practice', icon: 'lucide-mic' },
      { label: 'CRM', to: '/prime-os/crm', icon: 'lucide-users' },
      {
        label: 'Sales Pipeline',
        to: '/prime-os/sales-pipeline',
        icon: 'lucide-square-kanban',
      },
      { label: 'Sales Agents', to: '/prime-os/sales-agents', icon: 'lucide-user-round' },
      { label: 'Properties', to: '/prime-os/properties', icon: 'lucide-house' },
      { label: 'Collections', to: '/prime-os/collections', icon: 'lucide-wallet' },
      {
        label: 'Payment Plans',
        to: '/prime-os/payment-plans',
        icon: 'lucide-calendar-range',
      },
      { label: 'Property Handover', to: '/prime-os/handover', icon: 'lucide-key-round' },
    ],
  },
  {
    title: 'Group Operations',
    items: [
      { label: 'Finance', to: '/prime-os/finance', icon: 'lucide-landmark' },
      { label: 'HR', to: '/prime-os/hr', icon: 'lucide-users-round' },
      { label: 'Leave', to: '/prime-os/leave', icon: 'lucide-tree-palm' },
      { label: 'Legal', to: '/prime-os/legal', icon: 'lucide-scale' },
      { label: 'Documents', to: '/prime-os/documents', icon: 'lucide-file-text' },
      {
        label: 'Customer Service',
        to: '/prime-os/customer-service',
        icon: 'lucide-headset',
      },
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
      {
        label: 'Currency Exchange',
        to: '/prime-os/currency-exchange',
        icon: 'lucide-coins',
      },
    ],
  },
]

// Accounts is a department of its own, in the menu only where it is switched on for the business and
// the person was given access (accounts_desk/access.py decides).
const accountsGroup = { title: 'Accounts', items: [{ label: 'Accounts', to: '/prime-os/accounts', icon: 'lucide-calculator' }] }
if (!onPlatform.value) loadAccounts()
const findPlaces = ['/prime-os/studio', '/prime-os/properties']
const navGroups = computed(() => {
  if (onPlatform.value) return []
  // only what the subscription opens; a group with nothing left in it goes too
  const open = businessGroups
    .map((g) => ({ ...g, items: g.items.filter((i) => planOpens(i.to)) }))
    .filter((g) => g.items.length)
  // finding a home by budget, bedrooms and view: on the building where there is a Studio, in the list of homes else
  const sales = open.find((g) => g.items.some((i) => findPlaces.includes(i.to)))
  if (sales) sales.items.unshift({ label: 'Find my home', to: `${findPlaces.find((to) => sales.items.some((i) => i.to === to))}?find=1`, icon: 'lucide-search' })
  if (!accounts.on) return open
  const at = open.findIndex((g) => g.title === 'Group Operations')
  return [...open.slice(0, at), accountsGroup, ...open.slice(at)]
})

/** every screen of the menu, for the search */
const allScreens = computed(() => {
  const menu = [...navTop.value, ...navGroups.value.flatMap((g) => g.items)]
  const find = menu.find((s) => s.label === 'Find my home')
  return find ? [{ ...find, text: 'By budget, bedrooms and view', first: true }, ...menu.filter((s) => s !== find)] : menu
})

const initials = computed(() => {
  const name = session.fullName || session.user || ''
  const parts = name.trim().split(/\s+/)
  return (parts[0]?.[0] || '') + (parts[1]?.[0] || '')
})

if (!onPlatform.value) loadCompanyContext(session.user)

const companySwitcherLabel = computed(() => activeCompany.value || allCompaniesLabel.value)

const companyOptions = computed(() => {
  const opts: { label: string; onClick: () => void }[] = [
    { label: allCompaniesLabel.value, onClick: () => (activeCompany.value = null) },
  ]
  for (const c of companies.data || []) {
    // ERPNext's own test fixtures ("_Test Company…") are never a real company to pick.
    if (c.name.startsWith('_Test')) continue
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
// The path without a trailing slash, so /prime-os/ and /prime-os are the same page.
const path = computed(() => route.path.replace(/(.)\/+$/, '$1'))

const currentNav = computed(() => {
  for (const item of navTop.value) if (item.to === path.value) return { group: onPlatform.value ? 'Platform' : 'Home', label: item.label }
  for (const group of navGroups.value) {
    for (const item of group.items)
      if (item.to === path.value || path.value.startsWith(item.to + '/')) return { group: group.title, label: item.label }
  }
  return { group: branding.product, label: '' }
})

const displayName = computed(() => session.fullName || session.user || '')

// Phones and tablets: the four places people go most sit in a tab bar under the thumb; the
// rest of the menu opens from "Menu". The bar is a second way in, not a second menu: every
// destination is still in the drawer.
// Where the subscription has no Studio, the homes take its place.
const homes: NavItem = { label: 'Homes', to: '/prime-os/properties', icon: 'lucide-house' }
const tabs: NavItem[] = [
  { label: 'Home', to: '/prime-os', icon: 'lucide-layout-dashboard' },
  { label: 'Studio', to: '/prime-os/studio', icon: 'lucide-sparkles' },
  { label: 'CRM', to: '/prime-os/crm', icon: 'lucide-users' },
  { label: 'Sales', to: '/prime-os/sales-pipeline', icon: 'lucide-square-kanban' },
]
const tabBar = computed(() => (planOpens('/prime-os/studio') ? tabs : [tabs[0], homes, ...tabs.slice(2)]))
const onTabBar = computed(() => tabBar.value.some((t) => t.to === path.value))

// A new page starts closed, and Escape closes the menu.
watch(
  () => route.path,
  () => (drawerOpen.value = false),
)
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') drawerOpen.value = false
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div class="po-app po-shell flex overflow-hidden">
    <div
      v-if="drawerOpen"
      class="fixed inset-0 z-30 bg-black/40 lg:hidden"
      aria-hidden="true"
      @click="drawerOpen = false"
    />
    <aside
      id="po-drawer"
      class="po-sidebar fixed inset-y-0 left-0 z-40 flex w-[min(18rem,86vw)] shrink-0 lg:w-64 flex-col transition-[transform,visibility] duration-200 lg:static lg:translate-x-0"
      :class="drawerOpen ? 'visible translate-x-0' : 'invisible -translate-x-full lg:visible'"
    >
      <div class="po-sidebar-head flex items-center gap-3 px-5 pb-4 pt-5">
        <span
          class="flex size-9 items-center justify-center rounded-xl text-base font-extrabold text-white"
          style="background: var(--po-grad); box-shadow: 0 10px 20px -10px rgba(124, 58, 237, 0.9)"
          >{{ branding.product[0] }}</span
        >
        <div class="min-w-0 leading-tight">
          <div class="text-[15px] font-bold tracking-tight text-white">{{ branding.product }}</div>
          <div class="truncate text-[11px] font-medium text-indigo-200/70" :title="onPlatform ? undefined : branding.name">
            {{ onPlatform ? 'Platform' : branding.name }}
          </div>
        </div>
        <button
          type="button"
          class="ml-auto flex size-11 cursor-pointer items-center justify-center rounded-xl text-indigo-100 hover:bg-white/10 lg:hidden"
          aria-label="Close menu"
          @click="drawerOpen = false"
        >
          <span class="lucide-x size-5" aria-hidden="true" />
        </button>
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
              :active-class="item.label === 'Find my home' ? '' : 'po-nav-active'"
              :exact-active-class="item.label === 'Find my home' ? '' : 'po-nav-active'"
              @click="drawerOpen = false"
            >
              <span :class="item.icon" aria-hidden="true" />
              {{ item.label }}
            </router-link>
          </div>
        </div>
      </nav>

      <div class="po-sidebar-foot m-3 flex items-center gap-3 rounded-xl bg-white/[0.07] p-3">
        <span
          class="flex size-9 shrink-0 items-center justify-center rounded-full text-xs font-bold uppercase text-white"
          style="background: var(--po-grad-warm)"
          >{{ initials || '?' }}</span
        >
        <div class="min-w-0 flex-1 leading-tight">
          <div class="truncate text-[13px] font-semibold text-white">
            {{ displayName }}
          </div>
          <div class="truncate text-[11px] text-indigo-200/70">{{ session.user }}</div>
        </div>
        <button
          type="button"
          class="flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-lg text-indigo-100 hover:bg-white/10 hover:text-white"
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
        class="po-topbar z-20 flex shrink-0 items-center justify-between gap-3 border-b px-4 backdrop-blur lg:px-8"
        style="border-color: var(--po-line); background: rgba(255, 255, 255, 0.86)"
      >
        <div class="flex min-w-0 flex-1 items-center gap-3">
          <span
            class="flex size-9 shrink-0 items-center justify-center rounded-xl text-sm font-extrabold text-white sm:hidden"
            style="background: var(--po-grad)"
            aria-hidden="true"
            >{{ branding.product[0] }}</span
          >
          <button
            type="button"
            class="hidden size-10 shrink-0 cursor-pointer items-center justify-center rounded-lg text-gray-600 hover:bg-gray-100 sm:flex lg:hidden"
            aria-label="Open menu"
            @click="drawerOpen = true"
          >
            <span class="lucide-menu size-5" aria-hidden="true" />
          </button>
          <div class="min-w-0">
            <nav class="flex min-w-0 items-center gap-2 text-[13px]" aria-label="Breadcrumb">
              <span class="hidden font-medium sm:inline" style="color: var(--po-faint)">{{ currentNav.group }}</span>
              <span
                class="lucide-chevron-right hidden size-3.5 sm:block"
                style="color: var(--po-faint)"
                aria-hidden="true"
              />
              <span class="po-topbar-title truncate font-semibold" style="color: var(--po-ink)">{{
                currentNav.label
              }}</span>
              <span
                v-if="branding.sampleData && !route.path.startsWith('/prime-os/studio')"
                class="po-pill shrink-0 bg-amber-100 text-amber-900"
                title="Made-up records are loaded on this site so every screen has something to show. They can be taken away again."
                >Sample<span class="hidden sm:inline">&nbsp;data</span></span
              >
            </nav>
            <!-- On a phone the company in view sits under the page title, where there is room for its name. -->
            <div v-if="!onPlatform" class="sm:hidden">
              <Dropdown :options="companyOptions">
                <template #default="{ open }">
                  <button
                    type="button"
                    class="po-topbar-company flex max-w-full cursor-pointer items-center gap-1 text-[12.5px] font-semibold"
                    style="color: var(--po-brand)"
                    :aria-label="`Companies in view: ${companySwitcherLabel}`"
                  >
                    <span class="lucide-building-2 size-3.5 shrink-0" aria-hidden="true" />
                    <span class="truncate">{{ companySwitcherLabel }}</span>
                    <span
                      class="lucide-chevron-down size-3.5 shrink-0 transition-transform"
                      :class="{ 'rotate-180': open }"
                      aria-hidden="true"
                    />
                  </button>
                </template>
              </Dropdown>
            </div>
          </div>
        </div>

        <div class="flex shrink-0 items-center gap-2.5">
          <div v-if="!onPlatform" class="hidden sm:block">
            <Dropdown :options="companyOptions">
              <template #default="{ open }">
                <button
                  type="button"
                  class="flex h-10 cursor-pointer items-center gap-2 rounded-full border bg-white px-3.5 text-[13px] font-semibold hover:bg-gray-50"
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
          </div>

          <SearchBox v-if="!onPlatform" :screens="allScreens" />
          <NotifyBell v-if="!onPlatform" />
          <Dropdown :options="userMenuOptions">
            <template #default>
              <button
                type="button"
                class="flex size-10 cursor-pointer items-center justify-center rounded-full text-xs font-bold uppercase text-white"
                style="background: var(--po-grad)"
                :aria-label="`Account: ${displayName}`"
              >
                {{ initials || '?' }}
              </button>
            </template>
          </Dropdown>
        </div>
      </header>

      <main class="po-main flex-1 overflow-y-auto px-4 py-5 sm:py-6 lg:px-8">
        <div class="mx-auto max-w-[1500px]">
          <slot />
        </div>
      </main>
    </div>

    <nav v-if="!onPlatform" class="po-tabbar lg:hidden" aria-label="Quick">
      <router-link
        v-for="item in tabBar"
        :key="item.to"
        :to="item.to"
        class="po-tabbar-item"
        :class="{ 'po-tabbar-active': path === item.to && !drawerOpen }"
        :aria-current="path === item.to ? 'page' : undefined"
      >
        <span class="po-tabbar-icon"><span :class="item.icon" aria-hidden="true" /></span>
        {{ item.label }}
      </router-link>
      <button
        type="button"
        class="po-tabbar-item"
        :class="{ 'po-tabbar-active': drawerOpen || !onTabBar }"
        :aria-expanded="drawerOpen"
        aria-controls="po-drawer"
        aria-label="Menu: every screen"
        @click="drawerOpen = !drawerOpen"
      >
        <span class="po-tabbar-icon"><span class="lucide-layout-grid" aria-hidden="true" /></span>
        Menu
      </button>
    </nav>
  </div>
</template>
