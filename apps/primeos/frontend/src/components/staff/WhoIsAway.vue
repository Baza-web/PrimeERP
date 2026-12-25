<script setup lang="ts">
// Who is away in the next thirty days. Names and days only: the kind of leave can be private.
import { computed, reactive } from 'vue'
import { call } from 'frappe-ui'
import { act } from '../../docActions'
import { dayText, onStrip, plus, span, type Away } from '../../leave'

const props = defineProps<{ rows: Away[]; today: string }>()
const emit = defineEmits<{ done: [] }>()
const off = reactive({ name: '', note: '', busy: false })
async function callOff(r: Away) {
  off.busy = true
  const ok = await act(`Called off. ${r.name} is told.`, () => call('primeos.prime_os.leave.call_back', { name: r.request, note: off.note }))
  off.busy = false
  if (ok) Object.assign(off, { name: '', note: '' })
  emit('done')
}
const LENGTH = 31
const now = computed(() => props.rows.filter((r) => r.from_date <= props.today))
const several = computed(() => new Set(props.rows.map((r) => r.company)).size > 1)
const weeks = computed(() => [0, 7, 14, 21, 28].map((n) => ({ n, text: n ? dayText(plus(props.today, n)) : 'Today' })))
</script>

<template>
  <section aria-label="Who is away">
    <p v-if="!rows.length" class="po-empty">Nobody has approved leave in the next 30 days.</p>
    <template v-else>
      <p class="mb-4 text-gray-800"><strong>{{ now.length }}</strong> away today<template v-if="now.length">: {{ now.map((r) => r.name).join(', ') }}</template></p>
      <div class="po-card p-4 sm:p-5">
        <div class="po-away-row po-away-head" aria-hidden="true"><span /><div class="po-away-strip"><small v-for="w in weeks" :key="w.n" :style="{ gridColumn: `${w.n + 1} / span 3` }">{{ w.text }}</small></div></div>
        <ul><li v-for="(r, i) in rows" :key="i" class="po-away-row">
          <div class="min-w-0"><strong class="text-gray-900">{{ r.name }}</strong> <span v-if="r.sample" class="po-pill bg-gray-100 text-gray-700">Sample</span>
            <p class="text-sm text-gray-600">{{ span(r.from_date, r.to_date) }}{{ r.half_day ? ', half a day' : '' }}<template v-if="r.department || several"> · {{ [r.department, several && r.company].filter(Boolean).join(', ') }}</template></p>
            <button v-if="r.request && off.name !== r.request" type="button" class="po-link min-h-11 text-sm" :aria-label="`Call off the leave of ${r.name}`" @click="Object.assign(off, { name: r.request, note: '' })">Call off</button></div>
          <div class="po-away-strip" aria-hidden="true"><i v-for="n in LENGTH" :key="n" :style="{ gridColumn: n }" /><b :style="onStrip(today, LENGTH, r.from_date, r.to_date)" /></div>
          <form v-if="r.request && off.name === r.request" class="po-todo-form md:col-span-2" @submit.prevent="callOff(r)">
            <div><label class="po-label" :for="`o-${r.request}`">Why is it called off? They read this, and get their days back.</label><textarea :id="`o-${r.request}`" v-model="off.note" class="po-input" rows="2" maxlength="500" required /></div>
            <div class="flex flex-wrap gap-2"><button type="submit" class="po-btn-danger min-h-11" :disabled="off.busy || !off.note.trim()">{{ off.busy ? 'Saving…' : 'Call it off' }}</button><button type="button" class="po-btn min-h-11" @click="off.name = ''">Keep it</button></div></form>
        </li></ul>
      </div>
    </template>
  </section>
</template>
