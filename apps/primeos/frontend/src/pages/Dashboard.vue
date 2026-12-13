<script setup lang="ts">
import { createListResource } from 'frappe-ui'
import AppHeader from '../components/AppHeader.vue'

const templates = createListResource({
  doctype: 'Payment Plan Template',
  fields: ['name', 'template_name', 'project', 'is_default'],
  orderBy: 'modified desc',
  pageLength: 20,
  auto: true,
})
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AppHeader />

    <main class="mx-auto max-w-3xl p-6">
      <h2 class="mb-1 text-base font-medium text-gray-900">Payment Plan Templates</h2>
      <p class="mb-4 text-sm text-gray-500">
        Live from the real backend — the Phase 1 frontend scaffold's first authenticated,
        connected screen.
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
    </main>
  </div>
</template>
