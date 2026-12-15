<script setup lang="ts">
import { ref } from 'vue'
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const activeTab = ref<'leads' | 'customers'>('leads')

const summary = createResource({
  url: 'primeos.prime_os.crm_report.summary',
  auto: true,
})

const leads = createResource({
  url: 'primeos.prime_os.crm_report.list_leads',
  auto: true,
})

const customers = createResource({
  url: 'primeos.prime_os.crm_report.list_customers',
  auto: true,
})

const selectedLead = ref<string | null>(null)
const selectedCustomer = ref<string | null>(null)

const leadStatusColor: Record<string, string> = {
  Lead: 'bg-gray-100 text-gray-700',
  Open: 'bg-blue-100 text-blue-700',
  Replied: 'bg-blue-100 text-blue-700',
  Opportunity: 'bg-violet-100 text-violet-700',
  Quotation: 'bg-amber-100 text-amber-700',
  'Lost Quotation': 'bg-red-100 text-red-700',
  Interested: 'bg-violet-100 text-violet-700',
  Converted: 'bg-green-100 text-green-700',
  'Do Not Contact': 'bg-gray-100 text-gray-500',
}

const stageColor: Record<string, string> = {
  New: 'bg-gray-100 text-gray-700',
  'Site Visit': 'bg-blue-100 text-blue-700',
  Quotation: 'bg-amber-100 text-amber-700',
  Converted: 'bg-green-100 text-green-700',
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">CRM</h2>
    <p class="mb-4 text-sm text-gray-500">
      Leads and Customers, live from ERPNext's own CRM/Selling master — the single customer
      master per DATABASE_ARCHITECTURE.md §2, no parallel contact table. Each lead's pipeline
      stage is derived live from real Site Visit/Property Quotation records, the same data the
      Sales Pipeline and Reports screens already use — nothing scored, surveyed or timed, since
      no lead-scoring model, satisfaction survey or response-time tracking has ever been
      confirmed.
    </p>

    <div class="mb-4 grid grid-cols-4 gap-4">
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Total Leads</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ summary.data?.total_leads ?? '—' }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Open Leads</div>
        <div class="mt-1 text-xl font-semibold text-blue-700">{{ summary.data?.open_leads ?? '—' }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Converted</div>
        <div class="mt-1 text-xl font-semibold text-green-700">{{ summary.data?.converted ?? '—' }}</div>
      </div>
      <div class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="text-xs uppercase tracking-wide text-gray-500">Customers</div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ summary.data?.total_customers ?? '—' }}</div>
      </div>
    </div>

    <div class="mb-4 inline-flex rounded-lg border border-gray-200 bg-white p-1 text-sm">
      <button
        class="rounded-md px-3 py-1.5 font-medium"
        :class="activeTab === 'leads' ? 'bg-gray-900 text-white' : 'text-gray-600'"
        @click="activeTab = 'leads'"
      >
        Leads
      </button>
      <button
        class="rounded-md px-3 py-1.5 font-medium"
        :class="activeTab === 'customers' ? 'bg-gray-900 text-white' : 'text-gray-600'"
        @click="activeTab = 'customers'"
      >
        Customers
      </button>
    </div>

    <template v-if="activeTab === 'leads'">
      <div
        v-if="!leads.data || leads.data.length === 0"
        class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
      >
        No leads yet — new prospects will show here as they come in.
      </div>
      <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div class="rounded-lg border border-gray-200 bg-white md:col-span-2">
          <table class="w-full text-sm">
            <thead class="border-b border-gray-200 bg-gray-50 text-left text-xs text-gray-500">
              <tr>
                <th class="px-4 py-2 font-medium">Name</th>
                <th class="px-4 py-2 font-medium">Status</th>
                <th class="px-4 py-2 font-medium">Pipeline Stage</th>
                <th class="px-4 py-2 font-medium">Project of Interest</th>
                <th class="px-4 py-2 font-medium">Owner</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100">
              <tr
                v-for="row in leads.data"
                :key="row.name"
                class="cursor-pointer hover:bg-gray-50"
                :class="{ 'bg-blue-50': selectedLead === row.name }"
                @click="selectedLead = row.name"
              >
                <td class="px-4 py-2 text-gray-900">{{ row.lead_name || row.name }}</td>
                <td class="px-4 py-2">
                  <span
                    class="rounded-full px-2 py-0.5 text-xs font-medium"
                    :class="leadStatusColor[row.status] || 'bg-gray-100 text-gray-700'"
                  >
                    {{ row.status }}
                  </span>
                </td>
                <td class="px-4 py-2">
                  <span
                    class="rounded-full px-2 py-0.5 text-xs font-medium"
                    :class="stageColor[row.pipeline_stage] || 'bg-gray-100 text-gray-700'"
                  >
                    {{ row.pipeline_stage }}
                  </span>
                </td>
                <td class="px-4 py-2 text-gray-500">{{ row.prime_project || '—' }}</td>
                <td class="px-4 py-2 text-gray-500">{{ row.lead_owner || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="rounded-lg border border-gray-200 bg-white p-4 md:col-span-1">
          <div v-if="!selectedLead" class="text-sm text-gray-500">Select a lead to see its details.</div>
          <template v-else>
            <template v-for="row in leads.data" :key="row.name">
              <div v-if="row.name === selectedLead">
                <div class="mb-1 text-sm font-medium text-gray-900">{{ row.lead_name || row.name }}</div>
                <div class="mb-3 text-xs text-gray-500">Source: {{ row.source || 'Not recorded' }}</div>
                <div class="space-y-1.5 text-sm">
                  <div class="flex justify-between"><span class="text-gray-500">Email</span><span class="text-gray-900">{{ row.email_id || '—' }}</span></div>
                  <div class="flex justify-between"><span class="text-gray-500">Mobile</span><span class="text-gray-900">{{ row.mobile_no || '—' }}</span></div>
                  <div class="flex justify-between"><span class="text-gray-500">Territory</span><span class="text-gray-900">{{ row.territory || '—' }}</span></div>
                  <div class="flex justify-between"><span class="text-gray-500">Company</span><span class="text-gray-900">{{ row.company || '—' }}</span></div>
                </div>
              </div>
            </template>
          </template>
        </div>
      </div>
    </template>

    <template v-else>
      <div
        v-if="!customers.data || customers.data.length === 0"
        class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
      >
        No customers yet.
      </div>
      <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div class="rounded-lg border border-gray-200 bg-white md:col-span-2">
          <table class="w-full text-sm">
            <thead class="border-b border-gray-200 bg-gray-50 text-left text-xs text-gray-500">
              <tr>
                <th class="px-4 py-2 font-medium">Name</th>
                <th class="px-4 py-2 font-medium">Group</th>
                <th class="px-4 py-2 font-medium">Territory</th>
                <th class="px-4 py-2 font-medium">Linked Units</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100">
              <tr
                v-for="row in customers.data"
                :key="row.name"
                class="cursor-pointer hover:bg-gray-50"
                :class="{ 'bg-blue-50': selectedCustomer === row.name }"
                @click="selectedCustomer = row.name"
              >
                <td class="px-4 py-2 text-gray-900">{{ row.customer_name }}</td>
                <td class="px-4 py-2 text-gray-500">{{ row.customer_group || '—' }}</td>
                <td class="px-4 py-2 text-gray-500">{{ row.territory || '—' }}</td>
                <td class="px-4 py-2 text-gray-500">{{ row.linked_units.length || 0 }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="rounded-lg border border-gray-200 bg-white p-4 md:col-span-1">
          <div v-if="!selectedCustomer" class="text-sm text-gray-500">Select a customer to see its details.</div>
          <template v-else>
            <template v-for="row in customers.data" :key="row.name">
              <div v-if="row.name === selectedCustomer">
                <div class="mb-1 text-sm font-medium text-gray-900">{{ row.customer_name }}</div>
                <div class="mb-3 text-xs text-gray-500">{{ row.customer_type }}</div>
                <div class="space-y-1.5 text-sm mb-3">
                  <div class="flex justify-between"><span class="text-gray-500">Email</span><span class="text-gray-900">{{ row.email_id || '—' }}</span></div>
                  <div class="flex justify-between"><span class="text-gray-500">Mobile</span><span class="text-gray-900">{{ row.mobile_no || '—' }}</span></div>
                </div>
                <div class="mb-2 text-xs font-medium uppercase tracking-wide text-gray-500">Linked Units</div>
                <div v-if="row.linked_units.length === 0" class="text-sm text-gray-400">No reservations or signed agreements yet.</div>
                <ul v-else class="space-y-1 text-sm text-gray-900">
                  <li v-for="unit in row.linked_units" :key="unit">{{ unit }}</li>
                </ul>
              </div>
            </template>
          </template>
        </div>
      </div>
    </template>
  </AppShell>
</template>
