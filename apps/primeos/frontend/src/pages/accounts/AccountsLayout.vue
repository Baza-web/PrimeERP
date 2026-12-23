<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AppShell from '../../components/AppShell.vue'
import EntryDialog from '../../components/accounts/EntryDialog.vue'
import ExpenseForm from '../../components/accounts/ExpenseForm.vue'
import JournalForm from '../../components/accounts/JournalForm.vue'
import PaymentForm from '../../components/accounts/PaymentForm.vue'
import '../../components/accounts/accounts.css'
import { SECTIONS, accounts, ask, company, loadAccounts, range, sectionPath, today, years } from '../../accounts'

// The Accounts department's frame: its own menu, the section in view, and the forms every section
// opens. Someone without access who comes by a link is told so; the server refuses them anyway.
const route = useRoute()
const slug = computed(() => route.path.replace(/\/+$/, '').split('/prime-os/accounts')[1]?.replace(/^\//, '') || '')
const group = computed(() => SECTIONS.find((g) => g.items.some((s) => s.slug === slug.value)) || SECTIONS[0])

// A link from the Management Panel or the bell names the company and the month its record is of.
watch(
  () => route.query,
  (q) => {
    if (q.company) company.value = String(q.company)
    if (q.from && !q.to && String(q.from) < range.from) Object.assign(range, { preset: 'custom', from: String(q.from), to: today() })
  },
  { immediate: true },
)

const tabs = ref<HTMLElement | null>(null)
const chips = ref<HTMLElement | null>(null)
// On a phone the rows scroll sideways: bring the chosen one into sight.
function reveal() {
  for (const [row, on] of [
    [tabs.value, '.po-tab-active'],
    [chips.value, '.acc-chip-on'],
  ] as const) {
    const el = row?.querySelector<HTMLElement>(on)
    if (row && el) row.scrollLeft = el.offsetLeft - row.offsetLeft - 16
  }
}
watch(slug, reveal, { flush: 'post' })

watch(
  () => accounts.on,
  (on) => {
    if (!on) return
    ask('reports.years')
      .then((rows: any) => (years.value = rows || []))
      .catch(() => undefined)
    setTimeout(reveal)
  },
  { immediate: true },
)
onMounted(() => loadAccounts())
</script>

<template>
  <AppShell>
    <div class="acc-page">
      <div v-if="!accounts.loaded && accounts.error" class="po-alert flex flex-wrap items-center justify-between gap-3" role="alert">
        <span>{{ accounts.error }}</span>
        <button type="button" class="po-btn" @click="loadAccounts()">Try again</button>
      </div>
      <p v-else-if="!accounts.loaded" class="text-sm" style="color: var(--po-muted)" role="status">Loading…</p>
      <div v-else-if="!accounts.on" class="po-empty">
        <p class="font-semibold" style="color: var(--po-ink)">Accounts is not open to you</p>
        <p>It is for people the owner of the business has given access to, in the Admin Panel, where it is part of the subscription.</p>
        <router-link class="po-btn" to="/prime-os">Back to the dashboard</router-link>
      </div>
      <div v-else-if="!accounts.companies.length" class="po-empty">
        <p>You have access to Accounts, but not to any company yet. The owner can give it in the Admin Panel.</p>
      </div>
      <template v-else>
        <nav class="acc-nav acc-screen" aria-label="Accounts">
          <div ref="tabs" class="po-tabs">
            <router-link
              v-for="g in SECTIONS"
              :key="g.title"
              :to="sectionPath(g.items[0].slug)"
              class="po-tab inline-flex items-center justify-center"
              :class="{ 'po-tab-active': g === group }"
              :aria-current="g === group ? 'true' : undefined"
              >{{ g.title }}</router-link
            >
          </div>
        </nav>
        <nav v-if="group.items.length > 1" ref="chips" class="acc-subnav acc-screen" :aria-label="group.title">
          <router-link
            v-for="s in group.items"
            :key="s.slug"
            :to="sectionPath(s.slug)"
            class="acc-chip"
            :class="{ 'acc-chip-on': s.slug === slug }"
            :aria-current="s.slug === slug ? 'page' : undefined"
          >
            <span :class="s.icon" aria-hidden="true" />{{ s.label }}
          </router-link>
        </nav>
        <div v-else class="mb-4" />
        <router-view />
        <EntryDialog />
        <PaymentForm />
        <ExpenseForm />
        <JournalForm />
      </template>
    </div>
  </AppShell>
</template>
