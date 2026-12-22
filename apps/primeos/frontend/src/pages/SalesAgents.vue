<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { activeCompany } from '../companyStore'

const agents = createResource({
  url: 'primeos.sales_pipeline.sales_agent_report.list_agents',
  params: { company: activeCompany.value },
  auto: true,
})

const selected = ref<string | null>(null)

const detail = createResource({
  url: 'primeos.sales_pipeline.sales_agent_report.agent_detail',
  params: { agent: selected.value },
  auto: false,
})

watch(selected, (agent) => {
  if (agent) detail.fetch({ agent })
})

watch(activeCompany, (company) => {
  agents.fetch({ company })
})

watch(
  () => agents.data,
  (rows) => {
    if (!selected.value && rows && rows.length > 0) {
      selected.value = rows[0].name
    }
  },
)

const totals = computed(() => {
  const rows = agents.data || []
  return {
    active: rows.filter((a: any) => a.is_active).length,
    salesValue: rows.reduce((sum: number, a: any) => sum + (a.sales_value || 0), 0),
    commissionPending: rows.reduce((sum: number, a: any) => sum + (a.commission_pending || 0), 0),
    topPerformer:
      rows.length > 0
        ? rows.reduce((top: any, a: any) => (a.sales_value > (top?.sales_value || 0) ? a : top), null)
        : null,
  }
})

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}
</script>

<template>
  <AppShell>
    <h2 class="po-page-title">Sales Agents</h2>
    <p class="po-page-sub">
      Agent profiles, commission rates and results from signed agreements.
    </p>

    <div v-if="agents.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="agents.error" class="po-alert">
      Could not load agents: {{ (agents.error as any)?.messages?.[0] || (agents.error as any)?.message }}
    </div>
    <template v-else>
      <div class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
        <div class="po-kpi po-tone-violet">
          <span class="po-kpi-icon"><span class="lucide-users" aria-hidden="true" /></span>
          <div class="po-kpi-label">Active Agents</div>
          <div class="po-kpi-value">{{ totals.active }}</div>
        </div>
        <div class="po-kpi po-tone-indigo">
          <span class="po-kpi-icon"><span class="lucide-banknote" aria-hidden="true" /></span>
          <div class="po-kpi-label">Total Sales Value</div>
          <div class="po-kpi-value">{{ money(totals.salesValue) }}</div>
        </div>
        <div class="po-kpi po-tone-amber">
          <span class="po-kpi-icon"><span class="lucide-clock" aria-hidden="true" /></span>
          <div class="po-kpi-label">Commission Pending</div>
          <div class="po-kpi-value">{{ money(totals.commissionPending) }}</div>
        </div>
        <div class="po-kpi po-tone-amber">
          <span class="po-kpi-icon"><span class="lucide-trophy" aria-hidden="true" /></span>
          <div class="po-kpi-label">Top Performer</div>
          <div class="po-kpi-value">{{ totals.topPerformer?.agent_name || '—' }}</div>
        </div>
      </div>

      <div
        v-if="!agents.data || agents.data.length === 0"
        class="po-empty"
      >
        No sales agents yet.
      </div>
      <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div class="po-card md:col-span-1">
          <ul class="divide-y divide-gray-200">
            <li
              v-for="row in agents.data"
              :key="row.name"
              class="cursor-pointer px-4 py-3 hover:bg-gray-50"
              :class="{ 'po-row-selected': selected === row.name }"
              @click="selected = row.name"
            >
              <div class="text-sm font-medium text-gray-900">{{ row.agent_name }}</div>
              <div class="text-xs text-gray-500">{{ row.company }} · {{ row.agent_type }}</div>
              <div class="mt-1 text-xs text-gray-600">{{ row.units_sold }} unit(s) sold</div>
            </li>
          </ul>
        </div>

        <div class="po-card p-4 md:col-span-2">
          <div v-if="detail.loading" class="text-sm text-gray-500">Loading…</div>
          <template v-else-if="detail.data">
            <div class="mb-4 flex items-start justify-between">
              <div>
                <div class="text-base font-medium text-gray-900">{{ detail.data.agent_name }}</div>
                <div class="text-xs text-gray-500">
                  {{ detail.data.agent_type }} · {{ detail.data.company }}
                  <span v-if="detail.data.project"> · {{ detail.data.project }}</span>
                </div>
              </div>
            </div>

            <div class="mb-4 grid grid-cols-3 gap-3 text-sm">
              <div>
                <div class="text-xs uppercase tracking-wide text-gray-500">Units Sold</div>
                <div class="font-medium text-gray-900">{{ detail.data.units_sold }}</div>
              </div>
              <div>
                <div class="text-xs uppercase tracking-wide text-gray-500">Sales Value</div>
                <div class="font-medium text-gray-900">{{ money(detail.data.sales_value) }}</div>
              </div>
              <div>
                <div class="text-xs uppercase tracking-wide text-gray-500">Commission Earned</div>
                <div class="font-medium text-gray-900">{{ money(detail.data.commission_earned) }}</div>
              </div>
            </div>

            <div class="po-section-title">
              Commission Structure
            </div>
            <table class="w-full text-sm">
              <thead class="text-left text-xs text-gray-500">
                <tr>
                  <th class="pb-1 font-medium">Tier</th>
                  <th class="pb-1 font-medium">Condition</th>
                  <th class="pb-1 font-medium">Rate</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-gray-100">
                <tr v-for="(row, i) in detail.data.commission_structure" :key="i">
                  <td class="py-1 text-gray-900">{{ row.tier }}</td>
                  <td class="py-1 text-gray-500">{{ row.condition || '—' }}</td>
                  <td class="py-1 text-blue-700">{{ row.rate_percent }}%</td>
                </tr>
              </tbody>
            </table>
          </template>
        </div>
      </div>
    </template>
  </AppShell>
</template>
