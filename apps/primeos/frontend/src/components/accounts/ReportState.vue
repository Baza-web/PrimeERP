<script setup lang="ts">
// Loading, failed, nothing to show, or the report itself.
defineProps<{ report: { data: any; error: string; loading: boolean; load: () => void }; empty?: boolean; says?: string }>()
</script>

<template>
  <div :aria-busy="report.loading">
    <div v-if="report.error" class="po-alert flex flex-wrap items-center justify-between gap-3" role="alert">
      <span>{{ report.error }}</span>
      <button type="button" class="po-btn" @click="report.load()">Try again</button>
    </div>
    <div v-else-if="!report.data" class="po-card animate-pulse space-y-3 p-5" role="status">
      <span class="sr-only">Loading…</span>
      <div v-for="i in 5" :key="i" class="h-5 rounded bg-gray-100" :style="{ width: 100 - i * 9 + '%' }" />
    </div>
    <div v-else :class="{ 'opacity-60 transition-opacity': report.loading }">
      <div v-if="empty" class="po-empty">
        <p>{{ says || 'Nothing in these dates.' }}</p>
        <slot name="empty" />
      </div>
      <slot v-else />
    </div>
  </div>
</template>
