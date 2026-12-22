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
      <span
        class="mb-5 flex size-16 items-center justify-center rounded-2xl text-white"
        style="background: var(--po-grad); box-shadow: 0 18px 30px -16px rgba(79, 70, 229, 0.9)"
      >
        <span class="lucide-sparkles size-7" aria-hidden="true" />
      </span>
      <div class="mb-2 text-xs font-semibold uppercase tracking-[0.14em]" style="color: var(--po-brand)">
        Coming {{ phase || 'soon' }}
      </div>
      <h2 class="po-page-title">{{ title }}</h2>
      <p class="mt-1 max-w-md text-sm" style="color: var(--po-muted)">
        This screen is planned but not built yet. It will appear here, with live data, when it is ready.
      </p>
    </div>
  </AppShell>
</template>
