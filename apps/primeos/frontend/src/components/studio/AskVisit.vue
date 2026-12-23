<script setup lang="ts">
// Asking to come and see: a day, a time, and who is coming. It reaches the sales team as a visit
// they still have to confirm, and the page says so; nothing here promises that somebody will be there.
import { computed, ref } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../../docActions'
import type { VisitAsked } from './buyerPage'

const props = defineProps<{ token: string; n: number; code: string; homes: number; asked: VisitAsked | null; needsName: boolean; needsPhone: boolean; who: string; first: string; last: string }>()
const emit = defineEmits<{ asked: [visit: VisitAsked] }>()
const TIMES = Array.from({ length: 9 }, (_, i) => `${String(i + 9).padStart(2, '0')}:00`)

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
// "Tomorrow" is the business's tomorrow, which the page was told: the visitor may be in another time zone.
const ahead = (n: number) => {
  const [y, m, d] = props.first.split('-').map(Number)
  return new Date(y, m - 1, d + n)
}
// the next week as buttons, any other day from the calendar
const near = Array.from({ length: 6 }, (_, i) => ahead(i)).map((d) => ({ key: iso(d), week: d.toLocaleDateString('en-GB', { weekday: 'short' }), date: d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) }))
const on = ref('')
const at = ref('')
const name = ref('')
const phone = ref('')
const note = ref('')
const all = ref(props.homes > 1)
const busy = ref(false)
const error = ref('')
const changing = ref(false)
const missing = computed(() =>
  !on.value ? 'Choose a day first.' : !at.value ? 'Choose a time first.' : props.needsName && !name.value.trim() ? 'Write your name, so we know who is coming.' : props.needsPhone && !phone.value.trim() ? 'Write your phone number, so we can confirm the visit.' : '',
)
const when = computed(() => {
  if (!props.asked) return ''
  const d = new Date(props.asked.scheduled_on.replace(' ', 'T').slice(0, 19))
  return `${d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })} at ${d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`
})
async function send() {
  if (busy.value) return
  error.value = missing.value
  if (missing.value) return
  busy.value = true
  try {
    const answer = await call('primeos.property.buyer_link.ask_visit', {
      token: props.token, n: props.n, day: on.value, time: at.value, name: name.value.trim(), phone: phone.value.trim(), note: note.value.trim(), all_homes: all.value ? 1 : 0,
    })
    if (answer.open) {
      changing.value = false
      emit('asked', answer.visit)
    } else error.value = 'This page has closed. Please call us to arrange your visit.'
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = false
}
</script>

<template>
  <div v-if="asked && !changing" class="po-visit-done" role="status">
    <span class="lucide-calendar-check size-7 flex-none" aria-hidden="true" />
    <div>
      <p class="text-lg font-bold">{{ when }}</p>
      <p>{{ asked.status === 'Requested' ? `Asked for. ${who} will confirm it with you.` : 'Your visit is confirmed.' }}</p>
      <button v-if="asked.status === 'Requested'" type="button" class="po-visit-link" @click="changing = true">Choose another time</button>
    </div>
  </div>
  <form v-else class="po-visit" novalidate @submit.prevent="send">
    <fieldset>
      <legend>Which day?</legend>
      <div class="po-visit-days">
        <button v-for="d in near" :key="d.key" type="button" :aria-pressed="on === d.key" @click="on = d.key"><small>{{ d.week }}</small>{{ d.date }}</button>
      </div>
      <label class="po-visit-other">Another day <input v-model="on" type="date" :min="first" :max="last" /></label>
    </fieldset>
    <fieldset>
      <legend>What time?</legend>
      <div class="po-visit-times">
        <button v-for="t in TIMES" :key="t" type="button" :aria-pressed="at === t" @click="at = t">{{ t }}</button>
      </div>
    </fieldset>
    <label v-if="needsName">Your name <input v-model="name" autocomplete="name" maxlength="100" required /></label>
    <label v-if="needsPhone">Your phone <input v-model="phone" type="tel" autocomplete="tel" maxlength="30" placeholder="077 123 4567" required /></label>
    <label v-if="homes > 1" class="po-visit-all"><input v-model="all" type="checkbox" /> Show me all {{ homes }} homes, not only {{ code }}</label>
    <label>Anything we should know? (optional) <textarea v-model="note" rows="2" maxlength="500" /></label>
    <p v-if="error" class="po-visit-error" role="alert">{{ error }}</p>
    <button type="submit" class="po-btn-gold min-h-12 w-full justify-center" :disabled="busy"><span class="lucide-calendar-check size-4" aria-hidden="true" /> {{ busy ? 'Sending…' : 'Ask for this visit' }}</button>
  </form>
</template>
