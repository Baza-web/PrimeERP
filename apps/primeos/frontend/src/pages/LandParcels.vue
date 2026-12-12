<script setup lang="ts">
import { createListResource } from 'frappe-ui'
import { Button } from 'frappe-ui'
import { useRouter } from 'vue-router'
import { session, logout } from '../session'

const router = useRouter()

const parcels = createListResource({
  doctype: 'Land Parcel',
  fields: ['name', 'parcel_name', 'company', 'status', 'extent_perches', 'asking_price'],
  orderBy: 'modified desc',
  pageLength: 20,
  auto: true,
})

async function onLogout() {
  await logout()
  router.replace('/prime-os/login')
}

const statusStyles: Record<string, string> = {
  Prospecting: 'bg-gray-100 text-gray-700',
  'Due Diligence': 'bg-blue-100 text-blue-700',
  Negotiation: 'bg-amber-100 text-amber-700',
  'Agreement Signed': 'bg-indigo-100 text-indigo-700',
  Acquired: 'bg-green-100 text-green-700',
  Rejected: 'bg-red-100 text-red-700',
}
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <header class="flex items-center justify-between border-b border-gray-200 bg-white px-6 py-4">
      <div class="flex items-center gap-6">
        <h1 class="text-lg font-semibold text-gray-900">PRIME OS</h1>
        <nav class="flex gap-4 text-sm">
          <router-link to="/prime-os" class="text-gray-500 hover:text-gray-900">Dashboard</router-link>
          <router-link to="/prime-os/land-parcels" class="font-medium text-gray-900"
            >Land Parcels</router-link
          >
        </nav>
      </div>
      <div class="flex items-center gap-4">
        <span class="text-sm text-gray-600">{{ session.fullName || session.user }}</span>
        <Button variant="outline" @click="onLogout">Sign out</Button>
      </div>
    </header>

    <main class="mx-auto max-w-4xl p-6">
      <h2 class="mb-1 text-base font-medium text-gray-900">Land Parcels</h2>
      <p class="mb-4 text-sm text-gray-500">
        Live from the real backend — the land acquisition pipeline, Phase 2.
      </p>

      <div v-if="parcels.loading" class="text-sm text-gray-500">Loading…</div>
      <div v-else-if="parcels.error" class="text-sm text-red-600">
        Could not load parcels: {{ parcels.error.messages?.[0] || parcels.error.message }}
      </div>
      <div
        v-else-if="!parcels.data || parcels.data.length === 0"
        class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
      >
        No land parcels yet — the acquisition pipeline is built and tested, waiting on real
        prospects to be entered.
      </div>
      <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
        <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
          <tr>
            <th class="px-4 py-2 font-medium">Parcel</th>
            <th class="px-4 py-2 font-medium">Company</th>
            <th class="px-4 py-2 font-medium">Extent (Perches)</th>
            <th class="px-4 py-2 font-medium">Asking Price</th>
            <th class="px-4 py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in parcels.data" :key="row.name">
            <td class="px-4 py-3 font-medium text-gray-900">{{ row.parcel_name }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.company }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.extent_perches ?? '—' }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.asking_price ?? '—' }}</td>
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
    </main>
  </div>
</template>
