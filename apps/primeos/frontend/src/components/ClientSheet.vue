<script setup lang="ts">
// A lead's client sheet: what the buyer said at their latest meeting, taken by the Studio's meeting guide.
import { computed } from 'vue'
import { createResource } from 'frappe-ui'

const props = defineProps<{ lead: string }>()
const sheet = createResource({ url: 'primeos.sales_pipeline.meeting.of_lead', params: { lead: props.lead }, auto: true })
const m = computed(() => sheet.data?.latest || null)
const s = computed(() => m.value?.sheet || {})
const day = (v: string) => new Date(v.replace(' ', 'T')).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
const amount = (v: number) => v.toLocaleString('en-US', { maximumFractionDigits: 0 })
const rows = computed(() => {
  const a = s.value
  const home = [a.bedrooms ? `${a.bedrooms} bedroom${a.bedrooms > 1 ? 's' : ''}` : '', a.view, a.floors].filter(Boolean).join(', ')
  return [
    ['Profession', a.profession],
    ['Nationality', a.nationality],
    ['Who decides', a.deciders],
    ['Purpose', a.purpose],
    ['Home they want', home],
    ['What matters', (a.priorities || []).join(', ')],
    ['Price range', a.budget_to ? `${m.value?.currency || ''} ${amount(a.budget_from || 0)} to ${amount(a.budget_to)}` : ''],
    ['Payment plan', a.payment_plan],
    ['Pays by', [a.payment_method, a.funding].filter(Boolean).join(', ')],
    ['Will decide', a.timeline],
    ['Concerns', (a.concerns || []).join(', ')],
    ['Home recommended', [m.value?.first_choice, m.value?.second_choice ? `then ${m.value.second_choice}` : ''].filter(Boolean).join(', ')],
    ['Homes they liked', (m.value?.homes || []).join(', ')],
    ['Next step', [a.next_step, a.next_step_on ? day(a.next_step_on) : ''].filter(Boolean).join(', ')],
  ].filter((r) => r[1]) as [string, string][]
})
const after = computed(() => (sheet.data?.follow_ups || []) as { name: string; kind: string; about: string; due_on: string; status: string; done_on: string; how: string; note: string }[])
const tone: Record<string, string> = { Hot: 'bg-red-100 text-red-700', Warm: 'bg-amber-100 text-amber-800', Cold: 'bg-sky-100 text-sky-800' }
</script>

<template>
  <section class="mt-5 border-t border-gray-100 pt-4" aria-label="Client sheet">
    <div class="mb-2 flex items-center justify-between gap-2">
      <h3 class="text-sm font-bold text-gray-900">Client sheet</h3>
      <span v-if="s.temperature" class="po-pill" :class="tone[s.temperature]">{{ s.temperature }}</span>
    </div>
    <p v-if="sheet.loading && !sheet.data" class="text-sm text-gray-500">Loading…</p>
    <p v-else-if="sheet.error" class="text-sm text-red-700">The client sheet could not be loaded.</p>
    <p v-else-if="!m" class="text-sm text-gray-500">No meeting yet. Open the project in the Studio and choose Meeting guide.</p>
    <template v-else>
      <p class="mb-3 text-xs text-gray-500">
        {{ m.project_name || 'A project since removed' }}, {{ day(m.held_on) }}{{ m.finished ? '' : ', not finished' }}<template v-if="sheet.data.count > 1"> · {{ sheet.data.count }} meetings</template>
      </p>
      <dl class="space-y-1.5 text-sm">
        <div v-for="[label, value] in rows" :key="label" class="flex justify-between gap-4">
          <dt class="flex-none text-gray-500">{{ label }}</dt>
          <dd class="min-w-0 text-right text-gray-900">{{ value }}</dd>
        </div>
      </dl>
      <template v-if="s.open_questions">
        <h4 class="mt-3 text-xs font-bold text-gray-700">To answer in writing</h4>
        <p class="whitespace-pre-line text-sm text-gray-900">{{ s.open_questions }}</p>
      </template>
      <template v-if="s.notes">
        <h4 class="mt-3 text-xs font-bold text-gray-700">Notes</h4>
        <p class="whitespace-pre-line text-sm text-gray-900">{{ s.notes }}</p>
      </template>
      <template v-if="after.length">
        <h4 class="mt-3 text-xs font-bold text-gray-700">After the meeting</h4>
        <ul class="mt-1 space-y-2 text-sm">
          <li v-for="f in after" :key="f.name" class="flex gap-2">
            <span :class="f.status === 'Done' ? 'lucide-check text-emerald-700' : 'lucide-clock text-gray-500'" class="mt-0.5 size-4 flex-none" aria-hidden="true" />
            <span class="min-w-0"><span class="text-gray-900">{{ f.kind === 'Next step' ? f.about : f.kind }}</span><span class="text-gray-500">, {{ f.status === 'Done' ? `${day(f.done_on)}, ${f.how}` : `to do by ${day(f.due_on)}` }}</span><span v-if="f.note" class="block whitespace-pre-line text-gray-600">{{ f.note }}</span></span>
          </li>
        </ul>
      </template>
    </template>
  </section>
</template>
