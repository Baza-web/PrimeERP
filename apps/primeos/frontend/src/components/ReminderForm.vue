<script setup lang="ts">
// Writing down that a buyer was reminded, and the day they gave to pay by (PaymentReminders.vue).
import { computed, reactive } from 'vue'
import { call } from 'frappe-ui'
import { act } from '../docActions'
import { amountOf, sumOf, type Owed, type Reminder } from '../paymentMessages'
import { HOWS } from '../salesMessages'

const props = defineProps<{ reminder: Reminder; rows: Owed[]; today: string; furthest: string; restDays: number; answered?: boolean }>()
const emit = defineEmits<{ done: [ok: boolean]; cancel: [] }>()
const how = defineModel<string>('how', { required: true })
const doing = reactive({ reached: true, promised: '', note: '', busy: false })
/** only a call can go unanswered */
const isCall = computed(() => how.value.includes('all') && !props.answered)
const reached = computed(() => !isCall.value || doing.reached)
const id = props.reminder.plan
async function save() {
  if (doing.busy) return
  doing.busy = true
  const ok = await act('Written down', () =>
    call('primeos.prime_os.reminders.reminded', {
      plan: props.reminder.plan, how: how.value, instalments: JSON.stringify(props.rows.map((o) => o.row_name)), reached: reached.value ? 1 : 0,
      promised_on: reached.value && doing.promised ? doing.promised : undefined, note: doing.note,
    }),
  )
  doing.busy = false
  emit('done', !!ok)
}
</script>

<template>
  <form class="po-todo-form" @submit.prevent="save">
    <p class="text-sm text-gray-700">About {{ amountOf(reminder.currency, sumOf(rows)) }}: {{ rows.map((o) => o.label).join(', ') }}</p>
    <fieldset><legend class="po-label">{{ answered ? 'How did they answer?' : 'How did you remind them?' }}</legend>
      <div class="po-meet-chips"><button v-for="h in HOWS" :key="h" type="button" class="po-chip" :aria-pressed="how === h" @click="how = h">{{ h }}</button></div></fieldset>
    <fieldset v-if="isCall"><legend class="po-label">Did they answer?</legend>
      <div class="po-meet-chips"><button type="button" class="po-chip" :aria-pressed="doing.reached" @click="doing.reached = true">Yes</button><button type="button" class="po-chip" :aria-pressed="!doing.reached" @click="doing.reached = false">No answer</button></div></fieldset>
    <div v-if="reached"><label class="po-label" :for="`p-${id}`">They will pay by (if they gave a day)</label>
      <input :id="`p-${id}`" v-model="doing.promised" class="po-input max-w-60" type="date" :min="today" :max="furthest" />
      <p class="mt-1 text-sm text-gray-600">{{ doing.promised ? 'They are left in peace until that day.' : `Without a day, they come back on the list in ${restDays} days.` }}</p></div>
    <div><label class="po-label" :for="`m-${id}`">What they said (optional)</label><textarea :id="`m-${id}`" v-model="doing.note" class="po-input" rows="2" maxlength="1000" /></div>
    <div class="flex flex-wrap gap-2"><button type="submit" class="po-btn-primary min-h-11" :disabled="!how || doing.busy">{{ doing.busy ? 'Saving…' : 'Save' }}</button><button type="button" class="po-btn min-h-11" @click="emit('cancel')">Cancel</button></div>
  </form>
</template>
