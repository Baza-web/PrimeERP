<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { call, createResource } from 'frappe-ui'
import { act, errorMessage } from '../docActions'
import { confirmAct } from '../confirm'

// People who asked about the product on its public website. The platform admin works down the
// list here and, when one of them signs up, opens a business for them.

interface Enquiry {
  name: string
  person: string
  email: string
  phone: string | null
  business_name: string | null
  plan: string | null
  size: string | null
  message: string | null
  status: string
  handled_by: string | null
  creation: string
}
const emit = defineEmits<{ count: [n: number]; openBusiness: [from: Enquiry] }>()

const API = 'primeos.saas_platform.enquiries.'
const list = createResource({ url: API + 'enquiries', auto: true })
const all = computed<Enquiry[]>(() => list.data?.enquiries || [])
const statuses = computed<string[]>(() => list.data?.statuses || [])
watch(
  () => list.data?.new,
  (n) => emit('count', n || 0),
)

const only = ref('')
const shown = computed(() => (only.value ? all.value.filter((e) => e.status === only.value) : all.value))
const tone: Record<string, string> = {
  New: 'bg-amber-100 text-amber-800',
  'In talks': 'bg-sky-100 text-sky-800',
  Won: 'bg-emerald-100 text-emerald-800',
  Closed: 'bg-gray-200 text-gray-700',
}
function when(value: string) {
  const d = new Date(value.replace(' ', 'T'))
  return isNaN(d.getTime()) ? value : d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}
async function setStatus(e: Enquiry, status: string) {
  await act(`${e.person}: ${status}`, () => call(API + 'set_status', { name: e.name, status }))
  list.reload()
}
function remove(e: Enquiry) {
  confirmAct({
    title: `Delete the enquiry from ${e.person}?`,
    message: 'Their name, email and message are removed for good.',
    confirmLabel: 'Delete',
    danger: true,
    done: 'Enquiry deleted.',
    action: () => call(API + 'remove', { name: e.name }),
    then: () => list.reload(),
  })
}
</script>

<template>
  <section aria-label="Enquiries from the website">
    <p v-if="list.loading && !list.data" class="text-sm text-gray-500">Loading…</p>
    <div v-else-if="list.error && !list.data" class="po-alert" role="alert">
      Could not load the enquiries: {{ errorMessage(list.error) }}
      <button type="button" class="po-link ml-2" @click="list.reload()">Try again</button>
    </div>
    <div v-else-if="!all.length" class="po-empty">
      <span class="lucide-inbox mb-2 size-8 text-gray-300" aria-hidden="true" />
      No enquiries yet. What people send from the website shows here.
    </div>
    <template v-else>
      <div class="mb-4 max-w-[220px]">
        <label for="po-enq-status" class="po-label">Show</label>
        <select id="po-enq-status" v-model="only" class="po-input">
          <option value="">All ({{ all.length }})</option>
          <option v-for="s in statuses" :key="s" :value="s">{{ s }} ({{ all.filter((e) => e.status === s).length }})</option>
        </select>
      </div>
      <p v-if="!shown.length" class="po-empty">None with this status.</p>
      <div class="grid gap-4 lg:grid-cols-2">
        <article v-for="e in shown" :key="e.name" class="po-card p-4 text-[13px]">
          <header class="mb-2 flex items-start justify-between gap-3">
            <div class="min-w-0">
              <h3 class="truncate text-[15px] font-semibold" style="color: var(--po-ink)">{{ e.person }}</h3>
              <p class="truncate text-gray-600">{{ [e.business_name, when(e.creation)].filter(Boolean).join(' · ') }}</p>
            </div>
            <span class="po-pill shrink-0" :class="tone[e.status]">{{ e.status }}</span>
          </header>
          <p class="flex flex-wrap gap-x-4 gap-y-1">
            <a class="po-link break-all" :href="`mailto:${encodeURIComponent(e.email).replace('%40', '@')}`">{{ e.email }}</a>
            <a v-if="e.phone" class="po-link" :href="`tel:${e.phone.replace(/[^+0-9]/g, '')}`">{{ e.phone }}</a>
          </p>
          <p v-if="e.plan || e.size" class="mt-2 text-gray-600">{{ [e.plan, e.size].filter(Boolean).join(' · ') }}</p>
          <p v-if="e.message" class="mt-2 whitespace-pre-line break-words" style="color: var(--po-ink-2)">{{ e.message }}</p>
          <footer class="mt-3 flex flex-wrap items-center gap-3 border-t pt-3" style="border-color: var(--po-line)">
            <label :for="`po-enq-${e.name}`" class="sr-only">Status of {{ e.person }}</label>
            <select
              :id="`po-enq-${e.name}`"
              class="po-input !w-auto"
              :value="e.status"
              @change="setStatus(e, ($event.target as HTMLSelectElement).value)"
            >
              <option v-for="s in statuses" :key="s" :value="s">{{ s }}</option>
            </select>
            <button type="button" class="po-btn" @click="emit('openBusiness', e)">Open a business</button>
            <button type="button" class="po-link-danger ml-auto" :aria-label="`Delete the enquiry from ${e.person}`" @click="remove(e)">Delete</button>
          </footer>
        </article>
      </div>
    </template>
  </section>
</template>
