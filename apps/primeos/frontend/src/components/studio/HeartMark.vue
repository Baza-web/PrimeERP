<script setup lang="ts">
// The heart on a home the buyer loves: an outline, or filled.
defineProps<{ on?: boolean }>()
</script>

<template>
  <svg class="po-heart" :class="{ 'is-on': on }" viewBox="0 0 24 24" aria-hidden="true">
    <path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z" />
  </svg>
</template>
