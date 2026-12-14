<script setup lang="ts">
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

const documents = createResource({
  url: 'primeos.prime_os.documents_report.list_documents',
  auto: true,
})

function fileSize(bytes: number | string | undefined) {
  const n = Number(bytes || 0)
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Documents</h2>
    <p class="mb-4 text-sm text-gray-500">
      Every file attached to a Sales Agreement, Property Handover, Contract, Customer Service
      ticket, Project, Customer, Lead, Construction Milestone or BOQ — Frappe's own attachment
      system, not a new document store, shown only where you have read access to the underlying record.
    </p>

    <div v-if="documents.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="documents.error" class="text-sm text-red-600">
      Could not load documents: {{ (documents.error as any)?.messages?.[0] || (documents.error as any)?.message }}
    </div>
    <div
      v-else-if="!documents.data || documents.data.length === 0"
      class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
    >
      No documents yet — attach a file to any record (a Sales Agreement, Property Handover, etc.) and it will show up here.
    </div>
    <table v-else class="w-full overflow-hidden rounded-lg border border-gray-200 bg-white text-sm">
      <thead class="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500">
        <tr>
          <th class="px-4 py-2 font-medium">File</th>
          <th class="px-4 py-2 font-medium">Attached To</th>
          <th class="px-4 py-2 font-medium">Size</th>
          <th class="px-4 py-2 font-medium">Uploaded By</th>
          <th class="px-4 py-2 font-medium">Uploaded On</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="row in documents.data" :key="row.name">
          <td class="px-4 py-3">
            <a :href="row.file_url" target="_blank" rel="noopener" class="font-medium text-blue-600 hover:underline">
              {{ row.file_name }}
            </a>
          </td>
          <td class="px-4 py-3 text-gray-700">{{ row.attached_to_doctype }}: {{ row.attached_to_name }}</td>
          <td class="px-4 py-3 text-gray-500">{{ fileSize(row.file_size) }}</td>
          <td class="px-4 py-3 text-gray-700">{{ row.owner }}</td>
          <td class="px-4 py-3 text-gray-500">{{ row.creation }}</td>
        </tr>
      </tbody>
    </table>
  </AppShell>
</template>
