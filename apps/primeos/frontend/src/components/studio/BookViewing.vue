<script setup lang="ts">
// The form on a project's public page: a viewing on a day, or a call. It reaches the sales team as a lead
// (property/public_page.py), and says what happens next; nothing here promises that a time is theirs.
import { computed, nextTick, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../../docActions'
import { nextDays, TIMES, whenOf } from './visitDays'

const props = defineProps<{
  pageKey: string
  code: string | null
  choices: { key: string; label: string }[]
  /** the kind of home they were looking at when they pressed "Ask about this home" */
  about: { name: string; label: string; group: string } | null
  first: string
  last: string
}>()
const emit = defineEmits<{ dropAbout: [] }>()
const near = nextDays(props.first)
const wants = ref('')
watch(() => props.about, (a) => a && (wants.value = a.group), { immediate: true })
const how = ref<'visit' | 'call'>('visit')
const on = ref('')
const at = ref('')
const name = ref('')
const phone = ref('')
const email = ref('')
const note = ref('')
const website = ref('')
const busy = ref(false)
const error = ref('')
const thanks = ref<HTMLElement | null>(null)
const done = ref<{ full?: boolean; visit: { scheduled_on: string } | null } | null>(null)
/** the viewing they asked for before they pressed "Change it": asking for a call does not take it back */
const stands = ref('')
const missing = computed(() =>
  how.value === 'visit' && !on.value ? 'Choose a day, or ask us to call you.'
    : how.value === 'visit' && !at.value ? 'Choose a time.'
      : !name.value.trim() ? 'Write your name, so we know whom to welcome.'
        : !phone.value.trim() ? 'Write your phone number, so we can confirm.' : '',
)
watch(missing, () => (error.value = ''))
async function send() {
  if (busy.value) return
  error.value = missing.value
  if (missing.value) return
  busy.value = true
  try {
    const got: any = await call('primeos.property.public_page.enquire', {
      key: props.pageKey, code: props.code, name: name.value, phone: phone.value, email: email.value, note: note.value, website: website.value,
      wants: wants.value, kind: props.about?.name || null, day: how.value === 'visit' ? on.value : null, time: how.value === 'visit' ? at.value : null,
    })
    if (got.open) {
      done.value = got
      if (got.visit) stands.value = got.visit.scheduled_on
      // the form is gone: whoever listens or uses keys goes on from here, and a phone shows it
      nextTick(() => thanks.value?.focus({ preventScroll: true }))
      nextTick(() => thanks.value?.scrollIntoView({ block: 'center' }))
    } else error.value = 'This page has closed. Please call us.'
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = false
}
</script>

<template>
  <div v-if="done" class="pp-done">
    <span class="lucide-check size-7" aria-hidden="true" />
    <h3 ref="thanks" tabindex="-1">Thank you, {{ name.trim().split(' ')[0] }}</h3>
    <p v-if="done.visit">You asked to come on <strong>{{ whenOf(done.visit.scheduled_on) }}</strong>. We will call you to confirm it.</p>
    <p v-else-if="done.full">Many people have asked to come. We will call you on <strong>{{ phone }}</strong> to agree a day.</p>
    <p v-else>We will call you on <strong>{{ phone }}</strong>.<template v-if="stands"> Until then we keep your request for {{ whenOf(stands) }}.</template></p>
    <button type="button" class="pp-link" @click="done = null">Change it</button>
  </div>
  <form v-else class="pp-form" novalidate @submit.prevent="send">
    <p v-if="about" class="pp-about-home"><span>About <strong>{{ about.label }}</strong></span> <button type="button" aria-label="Not about this home" @click="emit('dropAbout')"><span class="lucide-x size-4" aria-hidden="true" /></button></p>
    <fieldset v-if="choices.length > 1">
      <legend>What are you looking for?</legend>
      <div class="pp-picks"><button v-for="c in choices" :key="c.key" type="button" :aria-pressed="wants === c.key" @click="wants = wants === c.key ? '' : c.key">{{ c.label }}</button></div>
    </fieldset>
    <fieldset>
      <legend>How shall we meet?</legend>
      <div class="pp-picks">
        <button type="button" :aria-pressed="how === 'visit'" @click="how = 'visit'">Book a private viewing</button>
        <button type="button" :aria-pressed="how === 'call'" @click="how = 'call'">Please call me</button>
      </div>
    </fieldset>
    <template v-if="how === 'visit'">
      <fieldset>
        <legend>Which day?</legend>
        <div class="pp-days"><button v-for="d in near" :key="d.key" type="button" :aria-pressed="on === d.key" @click="on = d.key"><small>{{ d.week }}</small>{{ d.date }}</button></div>
        <label class="pp-other">Another day <input v-model="on" type="date" :min="first" :max="last" /></label>
      </fieldset>
      <fieldset>
        <legend>What time?</legend>
        <div class="pp-times"><button v-for="t in TIMES" :key="t" type="button" :aria-pressed="at === t" @click="at = t">{{ t }}</button></div>
      </fieldset>
    </template>
    <div class="pp-two">
      <label>Your name <input v-model="name" autocomplete="name" maxlength="100" required /></label>
      <label>Your phone <input v-model="phone" type="tel" autocomplete="tel" maxlength="30" placeholder="077 123 4567" required /></label>
    </div>
    <label>Your email (optional) <input v-model="email" type="email" autocomplete="email" maxlength="140" /></label>
    <label>Anything we should know? (optional) <textarea v-model="note" rows="2" maxlength="500" /></label>
    <label class="pp-trap" aria-hidden="true">Leave this empty <input v-model="website" tabindex="-1" autocomplete="off" /></label>
    <p v-if="error" class="pp-error" role="alert">{{ error }}</p>
    <button type="submit" class="pp-gold pp-wide" :disabled="busy">{{ busy ? 'Sending…' : how === 'visit' ? 'Ask for this viewing' : 'Ask for a call' }}</button>
    <p class="pp-small">We use your details only to answer you about this project.</p>
  </form>
</template>
