<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { login } from '../session'
import { branding, loadBranding } from '../branding'

loadBranding()

const route = useRoute()

const usr = ref('')
const pwd = ref('')
const loading = ref(false)
const errorMessage = ref('')
// the email or password was refused (as opposed to no connection, or the server failing)
const refused = ref(false)

let leaving = false

// Where to go once signed in: the page that was asked for, if it is a page of this app.
function afterSignIn(): string {
  const asked = route.query.redirect
  try {
    const to = new URL(String((Array.isArray(asked) ? asked[0] : asked) || ''), window.location.origin)
    const inApp = to.pathname === '/prime-os' || to.pathname.startsWith('/prime-os/')
    if (to.origin === window.location.origin && inApp) return to.pathname + to.search + to.hash
  } catch {
    // not an address at all
  }
  return '/prime-os'
}

async function onSubmit() {
  errorMessage.value = ''
  refused.value = false
  loading.value = true
  try {
    await login(usr.value, pwd.value)
    // A full page load, not a route change: the page that comes back carries the new session's
    // CSRF token (www/prime_os.py), which every later request that changes something must send.
    // Only ever to a page of this app.
    leaving = true
    window.location.replace(afterSignIn())
  } catch (e: any) {
    refused.value = e?.status === 401 || e?.exc_type === 'AuthenticationError'
    errorMessage.value =
      e?.messages?.[0] || e?.message || 'Could not sign in — check your email and password.'
  } finally {
    // while the app loads again, the button stays busy
    if (!leaving) loading.value = false
  }
}

// The companies named here are the ones this site has chosen to list on its sign-in page
// (kept on the site, see prime_os/branding.py): another business's site never shows them.
const companies = computed(() => branding.companies)
const NUMBER_WORDS = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten']
const companiesLine = computed(() => {
  // the line keeps its place while the site is being asked, without saying something it may take back
  if (!branding.loaded) return '\u00a0'
  const n = companies.value.length
  if (n === 1) return 'One company.'
  return n > 1 && n < NUMBER_WORDS.length ? `${NUMBER_WORDS[n]} companies.` : 'Every company.'
})

// What the group runs on PRIME OS, for the sign-in panel. These are the product's own modules.
const pillars = [
  { icon: 'lucide-land-plot', title: 'Land to handover', text: 'Land bank, projects, construction and handover in one flow.' },
  { icon: 'lucide-handshake', title: 'Sales & collections', text: 'Leads, reservations, agreements and every installment due.' },
  { icon: 'lucide-landmark', title: 'Group finance', text: 'Consolidated across every company, from the real ledger.' },
]
const showPassword = ref(false)
</script>

<template>
  <div class="flex min-h-screen">
    <div
      class="relative hidden w-[54%] flex-col justify-between overflow-hidden p-12 text-white lg:flex"
      style="
        background:
          radial-gradient(520px 380px at 85% 10%, rgba(244, 114, 182, 0.35), transparent 70%),
          radial-gradient(620px 460px at 0% 100%, rgba(56, 189, 248, 0.28), transparent 70%),
          linear-gradient(135deg, #1e1b6b 0%, #4338ca 45%, #7c3aed 100%);
      "
    >
      <div
        class="pointer-events-none absolute inset-0 opacity-[0.07]"
        style="
          background-image:
            linear-gradient(#fff 1px, transparent 1px), linear-gradient(90deg, #fff 1px, transparent 1px);
          background-size: 44px 44px;
        "
        aria-hidden="true"
      />
      <div class="relative flex items-center gap-3">
        <span class="flex size-10 items-center justify-center rounded-xl bg-white text-lg font-extrabold text-indigo-700"
          >{{ branding.product[0] }}</span
        >
        <div class="leading-tight">
          <div class="text-base font-bold tracking-tight">{{ branding.product }}</div>
          <div v-if="branding.name" class="max-w-xs truncate text-xs text-indigo-100/80">{{ branding.name }}</div>
        </div>
      </div>

      <div class="relative">
        <h1 class="mb-4 text-[44px] font-extrabold leading-[1.05] tracking-tight">
          One system.<br />{{ companiesLine }}<br />
          <span class="bg-gradient-to-r from-amber-200 to-pink-200 bg-clip-text text-transparent">Total control.</span>
        </h1>
        <p class="mb-8 max-w-md text-[15px] leading-relaxed text-indigo-100">
          Projects, sales, finance and operations for every company in the group, in one place. You
          see the companies you are assigned to.
        </p>

        <div class="mb-8 grid max-w-xl grid-cols-3 gap-3">
          <div
            v-for="p in pillars"
            :key="p.title"
            class="rounded-2xl border border-white/15 bg-white/10 p-4 backdrop-blur"
          >
            <span class="mb-3 flex size-9 items-center justify-center rounded-xl bg-white/15">
              <span :class="p.icon" class="size-[18px]" aria-hidden="true" />
            </span>
            <div class="mb-1 text-sm font-semibold">{{ p.title }}</div>
            <div class="text-xs leading-snug text-indigo-100/85">{{ p.text }}</div>
          </div>
        </div>

        <div class="flex max-w-xl flex-wrap gap-2">
          <span
            v-for="c in companies"
            :key="c"
            class="rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-medium text-indigo-50"
          >
            {{ c }}
          </span>
        </div>
      </div>

      <p class="relative text-xs text-indigo-200/80">
        © 2026 {{ branding.name || branding.product }}. Internal use only.
      </p>
    </div>

    <div class="po-app flex w-full items-center justify-center p-6 lg:w-[46%]">
      <form class="po-card w-full max-w-md p-8" @submit.prevent="onSubmit">
        <div class="mb-6 flex items-center gap-3 lg:hidden">
          <span
            class="flex size-9 items-center justify-center rounded-xl text-base font-extrabold text-white"
            style="background: var(--po-grad)"
            >{{ branding.product[0] }}</span
          >
          <span class="text-base font-bold tracking-tight" style="color: var(--po-ink)">{{ branding.product }}</span>
        </div>
        <h2 class="mb-1 text-2xl font-bold tracking-tight" style="color: var(--po-ink)">Welcome back</h2>
        <p class="mb-6 text-sm" style="color: var(--po-muted)">
          <template v-if="branding.name">
            Sign in to <strong class="break-words" style="color: var(--po-ink)">{{ branding.name }}</strong> with your work
            email.
          </template>
          <template v-else>Sign in with your work email.</template>
        </p>

        <label for="login-email" class="po-label">Work email</label>
        <input
          id="login-email"
          v-model="usr"
          type="text"
          class="po-input mb-4"
          placeholder="you@company.com"
          autocomplete="username"
          required
        />

        <label for="login-password" class="po-label">Password</label>
        <div class="relative mb-4">
          <input
            id="login-password"
            v-model="pwd"
            :type="showPassword ? 'text' : 'password'"
            class="po-input pr-11"
            autocomplete="current-password"
            required
          />
          <button
            type="button"
            class="absolute inset-y-0 right-1 flex w-9 cursor-pointer items-center justify-center text-gray-400 hover:text-gray-600"
            :aria-label="showPassword ? 'Hide password' : 'Show password'"
            @click="showPassword = !showPassword"
          >
            <span :class="showPassword ? 'lucide-eye-off' : 'lucide-eye'" class="size-4" aria-hidden="true" />
          </button>
        </div>

        <div v-if="errorMessage" role="alert" class="po-alert mb-4">
          <p>{{ errorMessage }}</p>
          <p v-if="refused && branding.name" class="mt-1 text-xs">
            This is {{ branding.name }}'s system. An account for another business signs in at that business's own
            address. Passwords need their capital letters.
          </p>
        </div>

        <button type="submit" class="po-btn-primary w-full" style="min-height: 42px" :disabled="loading">
          {{ loading ? 'Signing in…' : 'Sign in' }}
        </button>

        <div
          class="mt-5 flex gap-2.5 rounded-xl p-3 text-xs leading-relaxed"
          style="background: var(--po-brand-soft); color: #3730a3"
        >
          <span class="lucide-shield-check mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>
            Your access is set by an administrator: Super Admins see every company, everyone else
            sees the companies they are assigned to.
          </span>
        </div>
      </form>
    </div>
  </div>
</template>
