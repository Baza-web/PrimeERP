<script setup lang="ts">
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Button, FormControl } from 'frappe-ui'
import { login } from '../session'

const router = useRouter()
const route = useRoute()

const usr = ref('')
const pwd = ref('')
const loading = ref(false)
const errorMessage = ref('')

async function onSubmit() {
  errorMessage.value = ''
  loading.value = true
  try {
    await login(usr.value, pwd.value)
    const redirect = (route.query.redirect as string) || '/prime-os'
    router.replace(redirect)
  } catch (e: any) {
    errorMessage.value =
      e?.messages?.[0] || e?.message || 'Could not sign in — check your email and password.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="flex min-h-screen items-center justify-center bg-gray-50">
    <form
      class="w-full max-w-sm rounded-lg border border-gray-200 bg-white p-8 shadow-sm"
      @submit.prevent="onSubmit"
    >
      <h1 class="mb-1 text-xl font-semibold text-gray-900">PRIME OS</h1>
      <p class="mb-6 text-sm text-gray-500">Sign in with your Frappe account</p>

      <FormControl
        v-model="usr"
        type="text"
        label="Email"
        placeholder="you@primelands.lk"
        autocomplete="username"
        class="mb-4"
      />
      <FormControl
        v-model="pwd"
        type="password"
        label="Password"
        autocomplete="current-password"
        class="mb-4"
      />

      <p v-if="errorMessage" class="mb-4 text-sm text-red-600">{{ errorMessage }}</p>

      <Button variant="solid" class="w-full justify-center" :loading="loading" type="submit">
        Sign in
      </Button>
    </form>
  </div>
</template>
