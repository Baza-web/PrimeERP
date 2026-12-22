<script setup lang="ts">
import { ToastProvider } from 'frappe-ui'
import ConfirmHost from './components/ConfirmHost.vue'
</script>

<template>
  <router-view />
  <ConfirmHost />
  <ToastProvider />
</template>
