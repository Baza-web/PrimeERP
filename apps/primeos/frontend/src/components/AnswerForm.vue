<script setup lang="ts">
// A sales manager writes what the team says to one objection of a project, and confirms its facts.
import { nextTick, onMounted, reactive, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { act } from '../docActions'
import { confirmAct } from '../confirm'
import type { Answer } from './studio/objections'

const props = defineProps<{ project: string; projectName: string; answer: Answer | null }>()
const emit = defineEmits<{ close: []; saved: [topic: string] }>()
const a = props.answer
const form = reactive({ topic: a?.topic || '', heard: a?.heard || '', say: a?.say || '', ask: a?.ask || '', words: (a?.words || []).join('\n'), fact: a?.draft || '', confirmed: !!a?.confirmed })
// facts that are taken away are not confirmed any more
watch(() => form.fact.trim(), (fact) => fact || (form.confirmed = false))
const busy = ref(false)
const panel = ref<HTMLElement | null>(null)
let from: HTMLElement | null = null
onMounted(() => {
  from = document.activeElement as HTMLElement | null
  nextTick(() => panel.value?.focus())
})
function close() {
  emit('close')
  nextTick(() => from?.isConnected && from.focus())
}
function keys(e: KeyboardEvent) {
  if (e.key === 'Escape') return close()
  if (e.key !== 'Tab' || !panel.value) return
  const all = [...panel.value.querySelectorAll<HTMLElement>('button:not(:disabled), input, textarea')]
  const [first, last] = [all[0], all[all.length - 1]]
  if (e.shiftKey ? document.activeElement === first || document.activeElement === panel.value : document.activeElement === last) {
    e.preventDefault()
    ;(e.shiftKey ? last : first).focus()
  }
}
async function save() {
  if (busy.value) return
  busy.value = true
  const ok = await act('Answer saved', () => call('primeos.sales_pipeline.answers.save', { project: props.project, ...form, topic: form.topic.trim(), confirmed: form.confirmed ? 1 : 0, is_new: a ? 0 : 1 }))
  busy.value = false
  if (ok) {
    emit('saved', form.topic.trim())
    close()
  }
}
function putBack() {
  const topic = a!.topic
  confirmAct({
    title: a!.added ? `Take away “${topic}”?` : 'Go back to the first wording?',
    message: a!.added ? 'The sales team will not see this answer any more.' : `Your wording and the facts written for ${props.projectName} are deleted.`,
    confirmLabel: a!.added ? 'Take it away' : 'Go back',
    danger: true,
    done: a!.added ? 'Taken away' : 'Back to the first wording',
    action: () => call('primeos.sales_pipeline.answers.put_back', { project: props.project, topic }),
    then: () => {
      emit('saved', '')
      close()
    },
  })
}
</script>

<template>
  <div class="po-sell" @click.self="close">
    <div ref="panel" class="po-sell-panel" role="dialog" aria-modal="true" :aria-label="a ? `Answer: ${a.topic}` : 'New answer'" tabindex="-1" @keydown="keys">
      <header class="po-sell-head">
        <div class="min-w-0">
          <div class="text-xl font-extrabold tracking-tight">{{ a ? a.topic : 'New answer' }}</div>
          <div class="text-sm opacity-85">For {{ projectName }}</div>
        </div>
        <button type="button" class="po-btn-glass !px-3" aria-label="Close" @click="close"><span class="lucide-x size-5" aria-hidden="true" /></button>
      </header>
      <form class="po-sell-body" @submit.prevent="save">
        <div v-if="!a"><label class="po-label" for="po-ans-topic">Short name</label><input id="po-ans-topic" v-model="form.topic" class="po-input" maxlength="60" required placeholder="Pets" /></div>
        <div><label class="po-label" for="po-ans-heard">What the buyer says</label><input id="po-ans-heard" v-model="form.heard" class="po-input" maxlength="300" required /></div>
        <div><label class="po-label" for="po-ans-say">Say now</label><textarea id="po-ans-say" v-model="form.say" class="po-input min-h-28" rows="4" maxlength="1000" required /><p class="mt-1 text-xs text-gray-600">Two or three short sentences, easy to say aloud. No figures here: they go under the facts.</p></div>
        <div><label class="po-label" for="po-ans-ask">Then ask</label><input id="po-ans-ask" v-model="form.ask" class="po-input" maxlength="500" /></div>
        <div>
          <label class="po-label" for="po-ans-fact">The facts</label>
          <p v-if="a?.confirm" class="mb-2 text-sm text-gray-600">To confirm: {{ a.confirm }}.</p>
          <textarea id="po-ans-fact" v-model="form.fact" class="po-input min-h-28" rows="4" maxlength="2000" />
          <label class="mt-2 flex min-h-11 items-start gap-2 text-sm"><input v-model="form.confirmed" type="checkbox" class="mt-0.5 size-5 flex-none" :disabled="!form.fact.trim()" /> <span>These facts are confirmed. The sales team sees them and may say them to buyers.</span></label>
          <p v-if="a?.confirmed && a.confirmed_by" class="text-xs text-gray-600">Confirmed by {{ a.confirmed_by }} on {{ a.confirmed_on }}. Changed facts are confirmed again in your name.</p>
        </div>
        <div><label class="po-label" for="po-ans-words">Words to listen for</label><textarea id="po-ans-words" v-model="form.words" class="po-input min-h-24" rows="4" /><p class="mt-1 text-xs text-gray-600">One on each line. “price + high” means both words, anywhere in the sentence.</p></div>
        <div class="flex flex-wrap gap-2">
          <button type="submit" class="po-btn-primary min-h-11" :disabled="busy">{{ busy ? 'Saving…' : 'Save' }}</button>
          <button v-if="a?.own" type="button" class="po-btn min-h-11" :disabled="busy" @click="putBack">{{ a.added ? 'Take away' : 'Go back to the first wording' }}</button>
        </div>
      </form>
    </div>
  </div>
</template>
