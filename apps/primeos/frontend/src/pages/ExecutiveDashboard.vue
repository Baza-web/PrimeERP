<script setup lang="ts">
import { computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { activeCompany, allCompaniesSubtitle } from '../companyStore'
import { planHas, planOpens } from '../platform'
import { session } from '../session'

const summary = createResource({
  url: 'primeos.prime_os.dashboard.executive_summary',
  params: { company: activeCompany.value },
  auto: true,
})

watch(activeCompany, (company) => {
  summary.fetch({ company })
})

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}

const notForMe = computed(() => (summary.error as any)?.exc_type === 'PermissionError')
// the group's figures are not for everybody: the others begin with their own day
const router = useRouter()
watch(notForMe, (no) => no && router.replace('/prime-os/workspace'))

const greeting = computed(() => {
  const hour = new Date().getHours()
  const part = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
  const first = (session.fullName || '').trim().split(/\s+/)[0]
  return first ? `${part}, ${first}` : part
})
const todayLabel = new Date().toLocaleDateString(undefined, {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
})

// The unit mix, as shares of all units counted on this dashboard.
const unitMix = computed(() => {
  const d = summary.data
  if (!d) return []
  const parts = [
    { label: 'Available', count: Number(d.units_available) || 0, color: '#10b981' },
    { label: 'Reserved', count: Number(d.units_reserved) || 0, color: '#f59e0b' },
    { label: 'Sold', count: Number(d.units_sold) || 0, color: '#6366f1' },
  ]
  const total = parts.reduce((sum, p) => sum + p.count, 0)
  return parts.map((p) => ({ ...p, share: total ? (p.count / total) * 100 : 0, total }))
})
const unitTotal = computed(() => unitMix.value[0]?.total || 0)

const shortcuts = [
  { label: 'CRM', text: 'Leads and customers', to: '/prime-os/crm', icon: 'lucide-users', tone: 'po-tone-sky' },
  { label: 'Sales Pipeline', text: 'Visits, quotes, reservations', to: '/prime-os/sales-pipeline', icon: 'lucide-square-kanban', tone: 'po-tone-indigo' },
  { label: 'Properties', text: 'Units and availability', to: '/prime-os/properties', icon: 'lucide-house', tone: 'po-tone-emerald' },
  { label: 'Collections', text: 'Installments due and overdue', to: '/prime-os/collections', icon: 'lucide-wallet', tone: 'po-tone-amber' },
  { label: 'Construction', text: 'Milestones and site progress', to: '/prime-os/construction', icon: 'lucide-hammer', tone: 'po-tone-rose' },
  { label: 'Reports', text: 'Group performance', to: '/prime-os/reports', icon: 'lucide-chart-column', tone: 'po-tone-violet' },
].filter((s) => planOpens(s.to))
if (!planHas('sales')) shortcuts[1].text = 'Viewings: dates, homes, people'
</script>

<template>
  <AppShell>
    <section class="po-hero mb-6">
      <div class="relative z-10 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div class="mb-1 text-xs font-semibold uppercase tracking-[0.14em] text-indigo-100/90">Executive Dashboard</div>
          <h2 class="text-[28px] font-extrabold leading-tight tracking-tight">{{ greeting }}</h2>
          <p class="mt-1 text-sm text-indigo-100">
            {{ activeCompany ? activeCompany : allCompaniesSubtitle }}
          </p>
        </div>
        <div class="flex items-center gap-2 rounded-full bg-white/15 px-4 py-2 text-[13px] font-medium backdrop-blur">
          <span class="lucide-calendar-days size-4" aria-hidden="true" />
          {{ todayLabel }}
        </div>
      </div>
    </section>

    <div v-if="summary.loading && !summary.data" class="text-sm text-gray-500">Loading…</div>
    <!-- a salesperson's own work is below: the group's figures are for those who may see every project -->
    <p v-else-if="notForMe" class="mb-6 text-sm text-gray-500">The group's figures are shown to managers. Choose where to go.</p>
    <div v-else-if="summary.error" class="po-alert mb-6">
      Could not load dashboard: {{ (summary.error as any)?.messages?.[0] || (summary.error as any)?.message }}
    </div>
    <template v-else-if="summary.data">
      <div class="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
        <div class="po-kpi po-tone-indigo">
          <span class="po-kpi-icon"><span class="lucide-folder-kanban" aria-hidden="true" /></span>
          <div class="po-kpi-label">Projects</div>
          <div class="po-kpi-value">{{ summary.data.total_projects }}</div>
          <div class="po-kpi-hint">{{ summary.data.active_projects }} active</div>
        </div>
        <div class="po-kpi po-tone-emerald">
          <span class="po-kpi-icon"><span class="lucide-house" aria-hidden="true" /></span>
          <div class="po-kpi-label">Available Units</div>
          <div class="po-kpi-value">{{ summary.data.units_available }}</div>
          <div v-if="summary.data.demo_sales" class="po-kpi-hint">Without the demo sales</div>
        </div>
        <div class="po-kpi po-tone-amber">
          <span class="po-kpi-icon"><span class="lucide-bookmark-check" aria-hidden="true" /></span>
          <div class="po-kpi-label">Reserved Units</div>
          <div class="po-kpi-value">{{ summary.data.units_reserved }}</div>
          <div v-if="summary.data.demo_sales" class="po-kpi-hint">Includes demo sales</div>
        </div>
        <div class="po-kpi po-tone-violet">
          <span class="po-kpi-icon"><span class="lucide-badge-check" aria-hidden="true" /></span>
          <div class="po-kpi-label">Sold Units</div>
          <div class="po-kpi-value">{{ summary.data.units_sold }}</div>
          <div v-if="summary.data.demo_sales" class="po-kpi-hint">Includes demo sales</div>
        </div>
        <div class="po-kpi po-tone-sky col-span-2 md:col-span-1">
          <span class="po-kpi-icon"><span class="lucide-building-2" aria-hidden="true" /></span>
          <div class="po-kpi-label">Unsold Inventory Value</div>
          <div class="po-kpi-value po-kpi-money">{{ money(summary.data.unsold_inventory_value) }}</div>
          <div v-if="summary.data.demo_prices" class="po-kpi-hint">Includes demo prices</div>
        </div>
      </div>

      <div class="mb-6 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div class="po-card p-5 lg:col-span-1">
          <div class="po-section-title">Unit mix</div>
          <template v-if="unitTotal">
            <div class="mb-4 flex h-3 w-full overflow-hidden rounded-full bg-gray-100" role="img" :aria-label="unitMix.map((p) => `${p.label} ${p.count}`).join(', ')">
              <div v-for="p in unitMix" :key="p.label" :style="{ width: p.share + '%', background: p.color }" />
            </div>
            <ul class="space-y-2.5">
              <li v-for="p in unitMix" :key="p.label" class="flex items-center justify-between text-sm">
                <span class="flex items-center gap-2" style="color: var(--po-ink-2)">
                  <span class="size-2.5 rounded-full" :style="{ background: p.color }" />
                  {{ p.label }}
                </span>
                <span class="tabular-nums" style="color: var(--po-ink)">
                  <span class="font-semibold">{{ p.count }}</span>
                  <span class="ml-1.5 text-xs" style="color: var(--po-muted)">{{ p.share.toFixed(0) }}%</span>
                </span>
              </li>
            </ul>
          </template>
          <p v-else class="text-sm" style="color: var(--po-muted)">No units recorded yet.</p>
        </div>

        <div
          v-if="planHas('sales')"
          class="relative overflow-hidden rounded-[14px] p-5 text-white"
          style="background: linear-gradient(135deg, #3730a3, #4338ca 55%, #4f46e5); box-shadow: 0 18px 36px -20px rgba(79, 70, 229, 0.8)"
        >
          <span class="mb-4 flex size-10 items-center justify-center rounded-xl bg-white/15">
            <span class="lucide-trending-up size-5" aria-hidden="true" />
          </span>
          <div class="text-xs font-semibold uppercase tracking-[0.08em] text-indigo-100">Open Sales Pipeline Value</div>
          <div class="mt-1 text-[30px] font-extrabold leading-tight tracking-tight tabular-nums">
            {{ money(summary.data.sales_pipeline_value) }}
          </div>
          <p class="mt-2 text-xs text-indigo-100/90">Active quotations that are not rejected or expired.</p>
        </div>

        <div
          v-if="planHas('sales')"
          class="relative overflow-hidden rounded-[14px] p-5 text-white"
          style="background: linear-gradient(135deg, #065f46, #047857 55%, #05805e); box-shadow: 0 18px 36px -20px rgba(5, 150, 105, 0.8)"
        >
          <span class="mb-4 flex size-10 items-center justify-center rounded-xl bg-white/15">
            <span class="lucide-file-signature size-5" aria-hidden="true" />
          </span>
          <div class="text-xs font-semibold uppercase tracking-[0.08em] text-emerald-50">Signed Sales Value (Net)</div>
          <div class="mt-1 text-[30px] font-extrabold leading-tight tracking-tight tabular-nums">
            {{ money(summary.data.signed_sales_value) }}
          </div>
          <p class="mt-2 text-xs text-emerald-50/90">Signed sales agreements, net of discount.</p>
        </div>
      </div>

    </template>

    <template v-if="summary.data || summary.error">
      <div class="po-section-title">Go to</div>
      <div class="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <router-link
          v-for="s in shortcuts"
          :key="s.to"
          :to="s.to"
          class="po-card group flex cursor-pointer flex-col gap-3 p-4 transition-transform duration-200 hover:-translate-y-0.5"
          :class="s.tone"
        >
          <span
            class="flex size-10 items-center justify-center rounded-xl text-white"
            style="background: linear-gradient(135deg, var(--tone), var(--tone-2))"
          >
            <span :class="s.icon" class="size-5" aria-hidden="true" />
          </span>
          <span>
            <span class="block text-sm font-semibold" style="color: var(--po-ink)">{{ s.label }}</span>
            <span class="block text-xs" style="color: var(--po-muted)">{{ s.text }}</span>
          </span>
        </router-link>
      </div>
    </template>
  </AppShell>
</template>
