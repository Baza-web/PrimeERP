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

// The five companies this login screen names are the ones BRD.md item 1 confirmed with the
// client — not a placeholder list, the real company register entries this system runs on.
const companies = [
  'Prime Lands Public Limited',
  'Prime Lands Private Limited',
  'Bhoomi Private Limited',
  'Prime Melwa (Pvt) Ltd',
  'Muse',
]
</script>

<template>
  <div class="flex min-h-screen">
    <div class="hidden w-1/2 flex-col justify-between bg-gradient-to-br from-gray-900 via-blue-950 to-blue-800 p-12 text-white lg:flex">
      <div class="flex items-center gap-2">
        <span class="flex size-7 items-center justify-center rounded-md bg-white/10 text-sm font-bold">P</span>
        <span class="text-sm font-semibold">Prime OS</span>
      </div>

      <div>
        <h1 class="mb-4 text-3xl font-semibold leading-tight">
          One system.<br />Five companies.<br />Total control.
        </h1>
        <p class="mb-6 max-w-sm text-sm text-blue-200">
          Prime Group's enterprise ERP — projects, sales, finance and operations for every
          entity in the group, in one place. Your access is scoped automatically to the
          companies you're assigned to.
        </p>
        <div class="flex flex-wrap gap-2">
          <span
            v-for="c in companies"
            :key="c"
            class="rounded-full bg-white/10 px-3 py-1 text-xs text-blue-100"
          >
            {{ c }}
          </span>
        </div>
      </div>

      <p class="text-xs text-blue-300">© 2026 Prime Group. Internal use only.</p>
    </div>

    <div class="flex w-full items-center justify-center bg-gray-50 p-8 lg:w-1/2">
      <form class="w-full max-w-sm" @submit.prevent="onSubmit">
        <h2 class="mb-1 text-xl font-semibold text-gray-900">Sign in to Prime OS</h2>
        <p class="mb-6 text-sm text-gray-500">Use your Prime Group work email</p>

        <FormControl
          v-model="usr"
          type="text"
          label="Work email"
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

        <p class="mt-4 rounded-md bg-blue-50 px-3 py-2 text-xs text-blue-700">
          Super Admins see every company by default. Directors & Staff see only the companies
          an administrator has assigned them to — set in Admin Panel → Company Access.
        </p>
      </form>
    </div>
  </div>
</template>
