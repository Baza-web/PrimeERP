<script setup lang="ts">
import { Button } from 'frappe-ui'
import { useRouter } from 'vue-router'
import { session, logout } from '../session'

const router = useRouter()

const navItems = [
  { to: '/prime-os', label: 'Dashboard' },
  { to: '/prime-os/land-parcels', label: 'Land Parcels' },
  { to: '/prime-os/properties', label: 'Properties' },
  { to: '/prime-os/sales-pipeline', label: 'Sales Pipeline' },
  { to: '/prime-os/collections', label: 'Collections' },
]

async function onLogout() {
  await logout()
  router.replace('/prime-os/login')
}
</script>

<template>
  <header class="flex items-center justify-between border-b border-gray-200 bg-white px-6 py-4">
    <div class="flex items-center gap-6">
      <h1 class="text-lg font-semibold text-gray-900">PRIME OS</h1>
      <nav class="flex gap-4 text-sm">
        <router-link
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="text-gray-500 hover:text-gray-900"
          active-class="font-medium text-gray-900"
          >{{ item.label }}</router-link
        >
      </nav>
    </div>
    <div class="flex items-center gap-4">
      <span class="text-sm text-gray-600">{{ session.fullName || session.user }}</span>
      <Button variant="outline" @click="onLogout">Sign out</Button>
    </div>
  </header>
</template>
