<script setup lang="ts">
import { ref } from 'vue'
import { createResource, createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const activeTab = ref<'commitments' | 'overdue' | 'builder'>('commitments')

const commitments = createResource({
  url: 'primeos.prime_os.collections_report.monthly_commitments',
  auto: true,
})

const pending = createResource({
  url: 'primeos.prime_os.collections_report.pending',
  auto: true,
})

const templates = createListResource({
  doctype: 'Payment Plan Template',
  fields: ['name', 'template_name', 'project', 'is_default'],
  orderBy: 'modified desc',
  pageLength: 20,
  auto: true,
})

const statusStyles: Record<string, string> = {
  Pending: 'bg-gray-100 text-gray-700',
  Overdue: 'bg-red-100 text-red-700',
  'Partially Paid': 'bg-amber-100 text-amber-700',
  Paid: 'bg-green-100 text-green-700',
}

function money(value: number | string | undefined) {
  const n = Number(value || 0)
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Payment Plans &amp; Collections</h2>
    <p class="mb-4 text-sm text-gray-500">
      Installment schedules, Monthly Commitments and Pending/Overdue — read live across every
      Sale Payment Plan (DATABASE_ARCHITECTURE.md §4).
    </p>

    <div class="mb-4 flex gap-1 border-b border-gray-200 text-sm">
      <button
        v-for="tab in [
          { key: 'commitments', label: 'Commitments' },
          { key: 'overdue', label: 'Pending / Overdue' },
          { key: 'builder', label: 'Builder' },
        ]"
        :key="tab.key"
        class="border-b-2 px-3 py-2"
        :class="activeTab === tab.key ? 'border-blue-600 font-medium text-blue-700' : 'border-transparent text-gray-500 hover:text-gray-700'"
        @click="activeTab = tab.key as typeof activeTab"
      >
        {{ tab.label }}
      </button>
    </div>

    <section v-if="activeTab === 'commitments'">
      <div v-if="commitments.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="commitments.error" class="text-sm text-red-600">
        Could not load: {{ (commitments.error as any)?.messages?.[0] || (commitments.error as any)?.message }}
      </div>
      <div v-else-if="commitments.data" class="grid grid-cols-3 gap-4">
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Total Due</div>
          <div class="mt-1 text-xl font-semibold text-gray-900">{{ money(commitments.data.total_due) }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Collected</div>
          <div class="mt-1 text-xl font-semibold text-green-700">{{ money(commitments.data.total_collected) }}</div>
        </div>
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="text-xs uppercase tracking-wide text-gray-500">Outstanding</div>
          <div class="mt-1 text-xl font-semibold text-red-700">{{ money(commitments.data.total_outstanding) }}</div>
        </div>
      </div>
      <p class="mt-2 text-xs text-gray-400">
        {{ commitments.data?.period_start }} to {{ commitments.data?.period_end }} —
        {{ commitments.data?.installment_count || 0 }} installment(s) due this period.
      </p>
    </section>

    <section v-else-if="activeTab === 'overdue'">
      <div v-if="pending.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="pending.error" class="text-sm text-red-600">
        Could not load: {{ (pending.error as any)?.messages?.[0] || (pending.error as any)?.message }}
      </div>
      <div
        v-else-if="!pending.data || pending.data.length === 0"
        class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
      >
        Nothing pending — every installment across all payment plans is fully paid.
      </div>
      <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
        <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
          <tr>
            <th class="px-4 py-2 font-medium">Customer</th>
            <th class="px-4 py-2 font-medium">Unit</th>
            <th class="px-4 py-2 font-medium">Installment</th>
            <th class="px-4 py-2 font-medium">Due</th>
            <th class="px-4 py-2 font-medium">Outstanding</th>
            <th class="px-4 py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in pending.data" :key="row.row_name">
            <td class="px-4 py-3 font-medium text-gray-900">{{ row.customer }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.property_unit }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.period_label }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.due_date || '— (not yet resolved)' }}</td>
            <td class="px-4 py-3 text-gray-600">{{ money(row.outstanding) }}</td>
            <td class="px-4 py-3">
              <span
                class="rounded-full px-2 py-0.5 text-xs"
                :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'"
                >{{ row.status }}</span
              >
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-else>
      <p class="mb-3 text-xs text-gray-500">
        Reusable installment templates — a Sale Payment Plan is created per sale by copying one
        of these, then freely edited for that customer (never changes the template itself).
      </p>
      <div v-if="templates.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="templates.error" class="text-sm text-red-600">
        Could not load templates: {{ templates.error.messages?.[0] || templates.error.message }}
      </div>
      <div
        v-else-if="!templates.data || templates.data.length === 0"
        class="text-sm text-gray-500"
      >
        No templates yet.
      </div>
      <ul v-else class="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
        <li
          v-for="row in templates.data"
          :key="row.name"
          class="flex items-center justify-between px-4 py-3"
        >
          <div>
            <div class="text-sm font-medium text-gray-900">{{ row.template_name }}</div>
            <div class="text-xs text-gray-500">{{ row.project || 'Group-wide default' }}</div>
          </div>
          <span
            v-if="row.is_default"
            class="rounded-full bg-gray-900 px-2 py-0.5 text-xs text-white"
            >Default</span
          >
        </li>
      </ul>
    </section>
  </AppShell>
</template>
