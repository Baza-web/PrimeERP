<script setup lang="ts">
import { createResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { projectName } from '../projectNames'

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
    <h2 class="po-page-title">Documents</h2>
    <p class="po-page-sub">
      Files attached to agreements, handovers, contracts, tickets, projects and customers. You only see files on records you can open.
    </p>

    <div v-if="documents.loading" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="documents.error" class="po-alert">
      Could not load documents: {{ (documents.error as any)?.messages?.[0] || (documents.error as any)?.message }}
    </div>
    <div
      v-else-if="!documents.data || documents.data.length === 0"
      class="po-empty"
    >
      No documents yet. Attach a file to any record and it will show here.
    </div>
    <table v-else class="po-table">
      <thead class="po-thead">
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
            <a :href="row.file_url" target="_blank" rel="noopener" class="po-link">
              {{ row.file_name }}
            </a>
          </td>
          <td class="px-4 py-3 text-gray-700">{{ row.attached_to_doctype }}: {{ row.attached_to_doctype === 'Project' ? projectName(row.attached_to_name) : row.attached_to_name }}</td>
          <td class="px-4 py-3 text-gray-500">{{ fileSize(row.file_size) }}</td>
          <td class="px-4 py-3 text-gray-700">{{ row.owner }}</td>
          <td class="px-4 py-3 text-gray-500">{{ row.creation.slice(0, 16) }}</td>
        </tr>
      </tbody>
    </table>
  </AppShell>
</template>
