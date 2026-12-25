<script setup lang="ts">
// Requests that wait for a yes or a no (prime_os/leave.py).
import { reactive } from 'vue'
import { call } from 'frappe-ui'
import { act } from '../../docActions'
import { daysText, span, type Waiting } from '../../leave'

defineProps<{ rows: Waiting[] }>()
const emit = defineEmits<{ done: [] }>()
const doing = reactive({ name: '', yes: true, note: '', busy: false })
const begin = (r: Waiting, yes: boolean) => Object.assign(doing, { name: r.name, yes, note: doing.name === r.name ? doing.note : '' })
async function save(r: Waiting) {
  if (doing.busy) return
  doing.busy = true
  const ok = await act(doing.yes ? `Approved. ${r.person} is told.` : `Answered. ${r.person} is told.`, () =>
    call('primeos.prime_os.leave.answer', { name: r.name, yes: doing.yes ? 1 : 0, note: doing.note }),
  )
  doing.busy = false
  // refused, or no connection: what was typed stays
  if (ok) Object.assign(doing, { name: '', note: '' })
  // also when it was refused: it may have been answered or taken back meanwhile
  emit('done')
}
</script>

<template>
  <section aria-label="Leave to answer">
    <p v-if="!rows.length" class="po-empty">Nobody is waiting for an answer.</p>
    <ol class="grid gap-3">
      <li v-for="r in rows" :key="r.name" class="po-card p-4">
        <div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
          <div class="min-w-0"><h3 class="font-bold text-gray-900">{{ r.person }} <span v-if="r.sample" class="po-pill ml-1 bg-gray-100 text-gray-700">Sample</span></h3>
            <p class="text-sm text-gray-600">{{ [r.department, r.company].filter(Boolean).join(' · ') }}</p></div>
          <div class="sm:text-right"><strong class="block text-lg font-extrabold text-gray-900">{{ span(r.from_date, r.to_date) }}</strong><span class="text-sm text-gray-700">{{ daysText(r.days) }}, {{ r.type }}</span></div>
        </div>
        <p v-if="r.note" class="mt-2 text-gray-800">“{{ r.note }}”</p>
        <p class="mt-2 text-sm text-gray-700"><template v-if="r.left !== null">{{ daysText(r.left).replace(/^h/, 'H') }} left after this. </template>
          <span v-if="r.away.length" class="font-semibold text-amber-800">Away in those days too: {{ r.away.join(', ') }}.</span><template v-else>Nobody else is away then.</template></p>
        <p v-if="r.answers" class="mt-1 text-sm text-gray-600">{{ r.answers }} answers for them. You can answer as HR.</p>
        <div class="mt-3 flex flex-wrap gap-2">
          <button type="button" class="po-btn-primary min-h-11" :aria-expanded="doing.name === r.name && doing.yes" @click="begin(r, true)"><span class="lucide-check size-4" aria-hidden="true" /> Approve</button>
          <button type="button" class="po-btn min-h-11" :aria-expanded="doing.name === r.name && !doing.yes" @click="begin(r, false)">Not this time</button>
        </div>
        <form v-if="doing.name === r.name" class="po-todo-form" @submit.prevent="save(r)">
          <div><label class="po-label" :for="`n-${r.name}`">{{ doing.yes ? 'A word with the yes (optional)' : 'Why not? They read this.' }}</label>
            <textarea :id="`n-${r.name}`" v-model="doing.note" class="po-input" rows="2" maxlength="500" :required="!doing.yes" /></div>
          <div class="flex flex-wrap gap-2"><button type="submit" class="po-btn-primary min-h-11" :disabled="doing.busy || (!doing.yes && !doing.note.trim())">{{ doing.busy ? 'Sending…' : doing.yes ? 'Approve the leave' : 'Send the answer' }}</button>
            <button type="button" class="po-btn min-h-11" @click="doing.name = ''">Cancel</button></div>
        </form>
      </li>
    </ol>
  </section>
</template>
