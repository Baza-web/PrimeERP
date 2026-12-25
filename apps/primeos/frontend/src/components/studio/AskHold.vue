<script setup lang="ts">
// The buyer asks for a home to be held (DECISIONS D60). It holds nothing by itself: the sales team
// answers, and what is said here comes from the reservation they made, never from the request.
import { computed, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../../docActions'
import { day, type HoldAsked } from './buyerPage'

const props = defineProps<{ token: string; n: number; code: string; free: boolean; holds: HoldAsked[]; needsPhone: boolean; who: string }>()
const emit = defineEmits<{ asked: [holds: HoldAsked[]] }>()
const Team = computed(() => props.who || 'Our sales team')
const team = computed(() => props.who || 'our sales team')
const mine = computed(() => props.holds.find((h) => h.code === props.code) || null)
const other = computed(() => props.holds.find((h) => h.code !== props.code && h.status === 'Waiting') || null)
/** nothing is under way for this home, and it can be asked for */
const canAsk = computed(() => props.free && (!mine.value || ['Declined', 'Ended'].includes(mine.value.status)))
const open = ref(false)
const phone = ref('')
const note = ref('')
const busy = ref(false)
const error = ref('')
watch(() => props.code, () => {
  open.value = false
  error.value = ''
})
async function run(what: 'ask' | 'take_back', args: Record<string, unknown> = {}) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const got: any = await call(`primeos.sales_pipeline.hold.${what}`, { token: props.token, ...args })
    if (!got.open) error.value = 'This page has closed. Please call us about the home.'
    else if (!got.kept) error.value = 'You are signed in as a colleague: only the buyer can ask.'
    else {
      open.value = false
      emit('asked', got.holds)
    }
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = false
}
function ask() {
  if (props.needsPhone && !phone.value.trim()) return void (error.value = 'Write your phone number, so we can call you about it.')
  run('ask', { n: props.n, code: props.code, phone: phone.value.trim(), note: note.value.trim() })
}
</script>

<template>
  <div class="po-hold" :data-state="mine?.status">
    <div v-if="mine" class="po-hold-now" role="status">
      <span :class="{ Waiting: 'lucide-hourglass', Held: 'lucide-key-round', Signed: 'lucide-badge-check', Declined: 'lucide-message-circle', Ended: 'lucide-calendar-x' }[mine.status]" class="size-7 flex-none" aria-hidden="true" />
      <div class="min-w-0">
        <template v-if="mine.status === 'Held'"><p class="text-lg font-bold">Held for you{{ mine.until ? ` until ${day(mine.until)}` : '' }}</p><p>Nobody else can reserve {{ code }}{{ mine.until ? ' until then' : '' }}. {{ Team }} will go through the next step with you.</p></template>
        <template v-else-if="mine.status === 'Signed'"><p class="text-lg font-bold">Your agreement is signed</p><p>Congratulations on {{ code }}.</p></template>
        <template v-else-if="mine.status === 'Waiting'"><p class="text-lg font-bold">You asked us to hold <span class="whitespace-nowrap">{{ code }}</span></p><p>{{ Team }} will answer you. {{ free ? 'Until then the home is still on sale.' : 'The home has been reserved by somebody else in the meantime. They will tell you what is possible.' }}</p>
          <button type="button" class="po-family-link" :disabled="busy" @click="run('take_back')">I no longer wish to hold it</button></template>
        <template v-else-if="mine.status === 'Declined'"><p class="text-lg font-bold">We could not hold {{ code }} for you</p><p v-if="!mine.reply">{{ Team }} will gladly tell you more.</p></template>
        <template v-else><p class="text-lg font-bold">The hold on {{ code }} has ended</p><p>Speak to {{ team }} if you would still like it.</p></template>
        <p v-if="mine.reply" class="mt-1 break-words">“{{ mine.reply }}”</p>
      </div>
    </div>
    <template v-if="canAsk">
      <template v-if="!open">
        <p v-if="!mine">If this is the one, ask us to keep it for you while you decide.</p>
        <button type="button" class="po-btn-gold min-h-12" @click="open = true"><span class="lucide-key-round size-4" aria-hidden="true" /> Ask to hold {{ code }}</button>
      </template>
      <form v-else class="po-family-form" novalidate @submit.prevent="ask">
        <p>There is nothing to pay on this page. The home is yours to decide on once {{ team }} confirms it, until the day you will see here.</p>
        <p v-if="other" class="font-semibold">You have asked for {{ other.code }}. Asking for {{ code }} takes its place.</p>
        <label v-if="needsPhone">Your phone <input v-model="phone" class="po-input" type="tel" autocomplete="tel" maxlength="30" placeholder="077 123 4567" /></label>
        <label>Anything we should know? (optional) <textarea v-model="note" class="po-input" rows="2" maxlength="500" placeholder="For example, how long you would like" /></label>
        <div class="flex flex-wrap gap-2">
          <button type="submit" class="po-btn-gold min-h-12" :disabled="busy">{{ busy ? 'Sending…' : 'Send the request' }}</button>
          <button type="button" class="po-btn min-h-12" @click="open = false">Not now</button>
        </div>
      </form>
    </template>
    <p v-if="error" class="po-family-error" role="alert">{{ error }}</p>
  </div>
</template>
