<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import AppShell from '../components/AppShell.vue'
import { platform } from '../platform'

// Shown in place of a screen the business's subscription does not include.
const route = useRoute()
const feature = computed(() => platform.plan.features.find((f) => f.routes.includes(String(route.params.page))))
</script>

<template>
  <AppShell>
    <div class="po-card mx-auto mt-8 flex max-w-lg flex-col items-center p-8 text-center">
      <span class="po-tone-indigo mb-4 inline-flex size-14 items-center justify-center rounded-2xl text-white" style="background: var(--po-grad)">
        <span class="lucide-lock-keyhole size-6" aria-hidden="true" />
      </span>
      <template v-if="feature">
        <h2 class="po-page-title">{{ feature.name }} comes with {{ feature.from }}</h2>
        <p class="mt-2 text-sm" style="color: var(--po-muted)">
          Your business is on the {{ platform.plan.plan }} plan. Ask the person who looks after your subscription to move up, and this
          opens straight away. Anything you recorded here before is kept.
        </p>
      </template>
      <h2 v-else class="po-page-title">This page is open to you</h2>
      <router-link to="/prime-os" class="po-btn-primary mt-5">Back to the dashboard</router-link>
    </div>
  </AppShell>
</template>
