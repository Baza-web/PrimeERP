<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { call, createResource } from 'frappe-ui'
import { act, errorMessage } from '../docActions'

// What the nightly check of each business found: whether its records add up, and whether every
// flow still works. Only a platform admin sees this; the business is not told.

interface Check {
  area: string
  check: string
  ok: boolean
  detail: string
  seconds: number
}
interface Run {
  name: string
  at: string
  passed: number
  failed: number
  seconds: number
  by_hand: number
  sample_data: number
  problem: string | null
  checks?: Check[]
}
interface Business {
  site: string
  business_name: string
  status: string
  can_check: boolean
  wanted: number
  running: boolean
  no_answer: string | null
  last: Run | null
  history: Run[]
}
const props = defineProps<{ shown: boolean }>()
const emit = defineEmits<{ failed: [n: number] }>()

const API = 'primeos.saas_platform.checks.'
const list = createResource({ url: API + 'overview', auto: true })
const all = computed<Business[]>(() => list.data || [])
const wentWrong = (r: Run | null) => !!r && (r.failed > 0 || !!r.problem)
watch(all, (rows) => emit('failed', rows.filter((b) => wentWrong(b.last)).length))

// while a check is waiting or being made, look again now and then
const busy = computed(() => all.value.some((b) => b.wanted || b.running))
const timer = setInterval(() => {
  if (props.shown && busy.value && !document.hidden && !list.loading) list.reload()
}, 10000)
onBeforeUnmount(() => clearInterval(timer))

// ---- one run, its checks put together by area ----
interface Area {
  area: string
  passed: number
  failed: Check[]
  all: Check[]
}
function areas(checks: Check[] = []): Area[] {
  const out: Record<string, Area> = {}
  for (const c of checks) {
    const a = (out[c.area] ||= { area: c.area, passed: 0, failed: [], all: [] })
    a.all.push(c)
    if (c.ok) a.passed++
    else a.failed.push(c)
  }
  return Object.values(out).sort((a, b) => b.failed.length - a.failed.length)
}

// an earlier run, opened from a business's history: read once and kept
const chosen = ref<Record<string, string>>({})
const read = ref<Record<string, Run>>({})
const shownRun = (b: Business) => read.value[chosen.value[b.site]] || b.last
async function open(b: Business, name: string) {
  if (name !== b.last?.name && !read.value[name]) {
    try {
      read.value[name] = await call(API + 'read', { name })
    } catch {
      return list.reload()
    }
  }
  chosen.value[b.site] = name === b.last?.name ? '' : name
}

function when(value: string) {
  const d = new Date(value.replace(' ', 'T'))
  return isNaN(d.getTime()) ? value : d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}
const verdict = (r: Run) => (r.problem ? 'Not run' : r.failed ? `${r.failed} failed` : 'All passed')
const tone = (r: Run) => (wentWrong(r) ? 'bg-red-100 text-red-800' : 'bg-emerald-100 text-emerald-800')

async function checkNow(b: Business) {
  await act(`${b.business_name}: a check was asked for`, () => call(API + 'check_now', { tenant: b.site }))
  list.reload()
}
</script>

<template>
  <section aria-label="Checks of each business">
    <p class="mb-4 max-w-3xl text-sm text-gray-600">
      Every running business is checked each night: that its records add up, and that every flow still works, on made-up records
      that are taken back at once. Only platform admins see this. Nothing about it shows in the business's own system.
    </p>
    <p v-if="list.loading && !list.data" class="text-sm text-gray-500">Loading…</p>
    <div v-else-if="list.error && !list.data" class="po-alert" role="alert">
      Could not load the checks: {{ errorMessage(list.error) }}
      <button type="button" class="po-link ml-2" @click="list.reload()">Try again</button>
    </div>
    <div v-else-if="!all.length" class="po-empty">
      <span class="lucide-list-checks mb-2 size-8 text-gray-300" aria-hidden="true" />
      No business is set up yet, so there is nothing to check.
    </div>

    <article v-for="b in all" :key="b.site" class="po-card mb-5 p-4 text-[13px] sm:p-5">
      <header class="flex flex-wrap items-start justify-between gap-3">
        <div class="min-w-0">
          <h3 class="text-[15px] font-semibold" style="color: var(--po-ink)">{{ b.business_name }}</h3>
          <p class="break-all text-gray-600">{{ b.site }}</p>
        </div>
        <button
          v-if="b.can_check"
          type="button"
          class="po-btn"
          :disabled="!!b.wanted || b.running"
          :aria-label="`Check ${b.business_name} now`"
          @click="checkNow(b)"
        >
          <span class="lucide-list-checks mr-1.5 size-4" aria-hidden="true" />
          {{ b.running ? 'Checking…' : b.wanted ? 'Waiting for the server…' : 'Check now' }}
        </button>
        <span v-else class="po-pill bg-gray-200 text-gray-700">{{ b.status }}</span>
      </header>
      <p v-if="b.no_answer" class="po-alert mt-3" role="status">The check started {{ when(b.no_answer) }} gave no answer.</p>
      <p v-if="!b.last" class="mt-3 text-gray-600">Not checked yet.</p>

      <template v-if="shownRun(b)">
        <div class="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1">
          <span class="po-pill" :class="tone(shownRun(b)!)">{{ verdict(shownRun(b)!) }}</span>
          <span class="text-gray-600">
            {{ when(shownRun(b)!.at) }}<template v-if="!shownRun(b)!.problem">
              · {{ shownRun(b)!.passed }} of {{ shownRun(b)!.passed + shownRun(b)!.failed }} passed ·
              {{ Math.round(shownRun(b)!.seconds) }} s</template
            ><template v-if="shownRun(b)!.sample_data"> · sample data loaded</template>
          </span>
          <button v-if="chosen[b.site]" type="button" class="po-link" @click="chosen[b.site] = ''">Back to the latest</button>
        </div>
        <p v-if="shownRun(b)!.problem" class="po-alert mt-3">{{ shownRun(b)!.problem }}</p>

        <div class="mt-4 grid items-start gap-2 md:grid-cols-2 xl:grid-cols-3">
          <details
            v-for="a in areas(shownRun(b)!.checks)"
            :key="`${shownRun(b)!.name} ${a.area}`"
            class="min-w-0 rounded-xl border px-3"
            :class="a.failed.length ? 'border-red-200 bg-red-50/60 md:col-span-2 xl:col-span-3' : ''"
            :style="a.failed.length ? undefined : 'border-color: var(--po-line)'"
            :open="a.failed.length > 0"
          >
            <summary class="flex min-h-11 cursor-pointer items-center gap-2 font-semibold" style="color: var(--po-ink)">
              <span
                class="size-4 shrink-0"
                :class="a.failed.length ? 'lucide-circle-x text-red-600' : 'lucide-circle-check text-emerald-600'"
                aria-hidden="true"
              />
              <span class="min-w-0 flex-1">{{ a.area }}</span>
              <span class="shrink-0 font-medium" :class="a.failed.length ? 'text-red-800' : 'text-gray-600'">
                {{ a.failed.length ? `${a.failed.length} of ${a.all.length} failed` : `${a.passed} passed` }}
              </span>
            </summary>
            <ul class="space-y-2 pb-3">
              <li v-for="c in [...a.failed, ...a.all.filter((x) => x.ok)]" :key="c.check" class="flex items-start gap-2">
                <span
                  class="mt-0.5 size-3.5 shrink-0"
                  :class="c.ok ? 'lucide-check text-emerald-600' : 'lucide-x text-red-600'"
                  aria-hidden="true"
                />
                <div class="min-w-0">
                  <span class="sr-only">{{ c.ok ? 'Passed:' : 'Failed:' }}</span>
                  <span :class="c.ok ? 'text-gray-600' : 'font-medium'" :style="c.ok ? undefined : 'color: var(--po-ink)'">{{ c.check }}</span>
                  <p v-if="c.detail" class="break-words text-gray-700">{{ c.detail }}</p>
                </div>
              </li>
            </ul>
          </details>
        </div>
      </template>

      <details v-if="b.history.length > 1" class="mt-3">
        <summary class="po-link inline-flex min-h-11 cursor-pointer items-center">Earlier checks</summary>
        <ul class="flex flex-wrap gap-2 pt-1">
          <li v-for="r in b.history" :key="r.name">
            <button
              type="button"
              class="po-btn"
              :aria-pressed="shownRun(b)?.name === r.name"
              :style="shownRun(b)?.name === r.name ? 'border-color: var(--po-brand)' : undefined"
              @click="open(b, r.name)"
            >
              <span class="mr-1.5 size-2 rounded-full" :class="wentWrong(r) ? 'bg-red-600' : 'bg-emerald-600'" aria-hidden="true" />
              {{ when(r.at) }}: {{ verdict(r) }}
            </button>
          </li>
        </ul>
      </details>
    </article>
  </section>
</template>
