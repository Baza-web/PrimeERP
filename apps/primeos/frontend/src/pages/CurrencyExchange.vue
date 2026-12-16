<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createResource, createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

interface RateRow {
  currency: string
  rate: number | null
  inverse: number | null
  date: string | null
  updated_at: string | null
  previous_date: string | null
  change_pct: number | null
}

const FEATURED = ['USD', 'EUR', 'GBP', 'AUD', 'AED']

const overview = createResource({
  url: 'primeos.prime_os.currency_report.rates_overview',
  auto: true,
})

const sync = createResource({
  url: 'primeos.currency_sync.sync_exchange_rates_now',
  onSuccess: () => overview.reload(),
})

const units = createListResource({
  doctype: 'Property Unit',
  fields: ['name', 'project', 'list_price'],
  filters: { company: ['not like', '_Test%'], list_price: ['>', 0] },
  orderBy: 'name asc',
  pageLength: 500,
  auto: true,
})

const rates = computed<RateRow[]>(() => overview.data?.rates || [])
const featured = computed(() =>
  FEATURED.map((code) => rates.value.find((row) => row.currency === code)).filter(
    (row): row is RateRow => !!row,
  ),
)
const base = computed(() => overview.data?.base_currency || 'LKR')

const selectedUnit = ref<string | null>(null)
watch(
  () => units.data,
  (data) => {
    if (!selectedUnit.value && data?.length) selectedUnit.value = data[0].name
  },
)
const unit = computed(() => units.data?.find((row: any) => row.name === selectedUnit.value))

function fmt(value: number | null | undefined, digits = 2) {
  if (value === null || value === undefined) return '—'
  return value.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

function fmtDateTime(value: string | null | undefined) {
  if (!value) return '—'
  return new Date(value.replace(' ', 'T')).toLocaleString('en-GB', {
    day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}

function fmtDate(value: string | null | undefined) {
  if (!value) return '—'
  return new Date(value).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

function changeLabel(row: RateRow) {
  if (row.change_pct === null) return '—'
  const arrow = row.change_pct > 0 ? '▲' : row.change_pct < 0 ? '▼' : ''
  return `${arrow} ${Math.abs(row.change_pct).toFixed(2)}%`.trim()
}

function changeClass(row: RateRow) {
  if (row.change_pct === null || row.change_pct === 0) return 'text-gray-400'
  return row.change_pct > 0 ? 'text-green-700' : 'text-red-600'
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Currency Exchange</h2>
    <p class="mb-4 text-sm text-gray-500">
      Multi-currency rates against base currency {{ base }}, read straight from the Currency
      Exchange records the daily sync writes (DATABASE_ARCHITECTURE.md §5) — the same rates
      ERPNext itself converts with. A rate's change is measured against the previous date it was
      actually synced, and shows "—" until a second date exists.
    </p>

    <div v-if="overview.error" class="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
      Could not load rates: {{ overview.error.messages?.[0] || overview.error.message }}
    </div>

    <div class="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-gray-200 bg-white px-4 py-3 text-sm">
      <div class="text-gray-600">
        Last synced <span class="font-medium text-gray-900">{{ fmtDateTime(overview.data?.last_synced) }}</span>
        · Source: <span class="font-medium text-gray-900">{{ overview.data?.source || '—' }}</span>
        · Daily scheduler:
        <span
          class="font-medium"
          :class="overview.data?.scheduler_enabled ? 'text-green-700' : 'text-amber-700'"
        >
          {{ overview.data ? (overview.data.scheduler_enabled ? 'Enabled' : 'Disabled on this site') : '—' }}
        </span>
      </div>
      <button
        v-if="overview.data?.can_sync"
        class="rounded-md bg-gray-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
        :disabled="sync.loading"
        @click="sync.submit()"
      >
        {{ sync.loading ? 'Syncing…' : 'Sync Now' }}
      </button>
    </div>
    <div v-if="sync.error" class="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
      Sync failed: {{ sync.error.messages?.[0] || sync.error.message }}
    </div>

    <div v-if="featured.length" class="mb-4 grid grid-cols-5 gap-4">
      <div v-for="row in featured" :key="row.currency" class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="flex items-center justify-between">
          <span class="text-xs font-medium uppercase tracking-wide text-gray-500">{{ row.currency }}</span>
          <span
            class="text-xs font-medium"
            :class="changeClass(row)"
            :title="row.previous_date ? `vs ${fmtDate(row.previous_date)}` : 'No earlier synced date yet'"
          >
            {{ changeLabel(row) }}
          </span>
        </div>
        <div class="mt-1 text-xl font-semibold text-gray-900">{{ fmt(row.inverse) }}</div>
        <div class="text-xs text-gray-500">{{ base }} per 1 {{ row.currency }}</div>
        <div class="mt-1 text-xs text-gray-400">1 {{ base }} = {{ fmt(row.rate, 6) }} {{ row.currency }}</div>
      </div>
    </div>

    <div class="grid grid-cols-1 gap-4 md:grid-cols-3">
      <div class="rounded-lg border border-gray-200 bg-white md:col-span-2">
        <div class="border-b border-gray-200 px-4 py-3">
          <div class="text-sm font-medium text-gray-900">All Tracked Currencies</div>
          <div class="text-xs text-gray-500">{{ rates.length }} enabled currencies besides {{ base }}</div>
        </div>
        <div v-if="!rates.length" class="px-4 py-8 text-center text-sm text-gray-500">
          No currencies enabled besides {{ base }}.
        </div>
        <table v-else class="w-full text-sm">
          <thead class="border-b border-gray-200 bg-gray-50 text-left text-xs text-gray-500">
            <tr>
              <th class="px-4 py-2 font-medium">Pair</th>
              <th class="px-4 py-2 text-right font-medium">Rate</th>
              <th class="px-4 py-2 text-right font-medium">Inverse</th>
              <th class="px-4 py-2 text-right font-medium">Change</th>
              <th class="px-4 py-2 font-medium">Rate Date</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr v-for="row in rates" :key="row.currency">
              <td class="px-4 py-2 text-gray-900">{{ base }} → {{ row.currency }}</td>
              <td class="px-4 py-2 text-right tabular-nums text-gray-900">{{ fmt(row.rate, 6) }}</td>
              <td class="px-4 py-2 text-right tabular-nums text-gray-900">{{ fmt(row.inverse, 4) }}</td>
              <td class="px-4 py-2 text-right text-xs font-medium" :class="changeClass(row)">{{ changeLabel(row) }}</td>
              <td class="px-4 py-2 text-gray-500">
                <span v-if="row.date">{{ fmtDate(row.date) }}</span>
                <span v-else class="text-amber-700">Never synced</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="space-y-4 md:col-span-1">
        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="mb-2 text-sm font-medium text-gray-900">Unit Price in Other Currencies</div>
          <div v-if="!units.data?.length" class="text-sm text-gray-500">
            No priced property units yet.
          </div>
          <template v-else>
            <select v-model="selectedUnit" class="mb-3 w-full rounded-md border border-gray-300 px-2 py-1.5 text-sm">
              <option v-for="row in units.data" :key="row.name" :value="row.name">
                {{ row.name }}{{ row.project ? ` · ${row.project}` : '' }}
              </option>
            </select>
            <div v-if="unit" class="space-y-1.5 text-sm">
              <div class="flex justify-between">
                <span class="text-gray-500">{{ base }} (list price)</span>
                <span class="font-medium tabular-nums text-gray-900">{{ fmt(unit.list_price, 0) }}</span>
              </div>
              <div v-for="row in featured" :key="row.currency" class="flex justify-between">
                <span class="text-gray-500">{{ row.currency }}</span>
                <span class="tabular-nums text-gray-900">
                  {{ row.rate === null ? '—' : fmt(unit.list_price * row.rate, 0) }}
                </span>
              </div>
            </div>
          </template>
        </div>

        <div class="rounded-lg border border-gray-200 bg-white p-4">
          <div class="mb-2 text-sm font-medium text-gray-900">Sync Settings</div>
          <div class="space-y-1.5 text-sm">
            <div class="flex justify-between"><span class="text-gray-500">Base currency</span><span class="text-gray-900">{{ base }}</span></div>
            <div class="flex justify-between"><span class="text-gray-500">Schedule</span><span class="text-gray-900">Daily, automatic</span></div>
            <div class="flex justify-between">
              <span class="text-gray-500">Scheduler</span>
              <span :class="overview.data?.scheduler_enabled ? 'text-green-700' : 'text-amber-700'">
                {{ overview.data ? (overview.data.scheduler_enabled ? 'Enabled' : 'Disabled') : '—' }}
              </span>
            </div>
            <div class="flex justify-between"><span class="text-gray-500">Manual trigger</span><span class="text-gray-900">System Manager only</span></div>
            <div class="flex justify-between"><span class="text-gray-500">Tracked currencies</span><span class="text-gray-900">{{ rates.length }} enabled</span></div>
          </div>
          <p v-if="overview.data && !overview.data.scheduler_enabled" class="mt-3 text-xs text-amber-700">
            Frappe's scheduler is off on this site, so rates only change when someone presses
            Sync Now. Enable it (bench enable-scheduler) for the daily update to run on its own.
          </p>
        </div>
      </div>
    </div>
  </AppShell>
</template>
