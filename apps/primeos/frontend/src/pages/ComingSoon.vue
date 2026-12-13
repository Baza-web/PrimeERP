<script setup lang="ts">
import AppShell from '../components/AppShell.vue'

defineProps<{
  title: string
  phase?: string
}>()
</script>

<template>
  <AppShell>
    <div class="flex min-h-[60vh] flex-col items-center justify-center text-center">
      <div class="mb-3 text-sm font-medium uppercase tracking-wide text-blue-600">
        Coming {{ phase || 'in a later phase' }}
      </div>
      <h2 class="mb-2 text-xl font-semibold text-gray-900">{{ title }}</h2>
      <p class="max-w-md text-sm text-gray-500">
        This module is part of the approved Prime OS roadmap but isn't built yet. It will go
        live here, wired to real data, once its phase is delivered.
      </p>
    </div>
  </AppShell>
</template>
