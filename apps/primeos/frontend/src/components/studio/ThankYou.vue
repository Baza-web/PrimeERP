<script setup lang="ts">
// The thank-you after a meeting: written from the client sheet, read and changed by the salesperson,
// sent from their own WhatsApp or mail. Nothing leaves from here by itself (DECISIONS D58).
import { computed, onMounted, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../../docActions'
import { localToday, mailTo, whatsappTo } from '../../salesMessages'
import { addPage, thankedHomes, thankYou, type Thanks } from '../../thankYou'

const props = withDefaults(defineProps<{ meeting: string; showPrices?: boolean }>(), { showPrices: true })
const emit = defineEmits<{ sent: [how: string]; ready: [open: boolean] }>()

const data = ref<Thanks | null>(null)
const error = ref('')
const prices = ref(false)
const page = ref('')
const text = ref('')
/** the words are the salesperson's own now: what is ticked no longer writes over them */
const own = ref(false)
const making = ref(false)
const how = ref('')
const done = ref(false)
const closing = ref(false)
const copied = ref(false)

const homes = computed(() => (data.value ? thankedHomes(data.value).homes : []))
const priced = computed(() => props.showPrices && homes.value.some((h) => h.price))
const demo = computed(() => prices.value && homes.value.some((h) => h.price && h.price_is_demo))
const taken = computed(() => (data.value?.liked || []).filter((h) => h.gone).map((h) => h.code))
const address = (path: string) => window.location.origin + path
function write() {
  if (!data.value) return
  text.value = thankYou(data.value, { prices: prices.value, page: page.value, today: localToday(), me: data.value.me })
  own.value = false
}
async function load() {
  error.value = ''
  try {
    const got: Thanks = await call('primeos.sales_pipeline.meeting.thanks', { meeting: props.meeting })
    data.value = got
    page.value = got.page ? address(got.page) : ''
    // a demo price goes to a buyer only when the salesperson says so
    prices.value = priced.value && !homes.value.some((h) => h.price_is_demo)
    done.value = !got.task
    write()
    emit('ready', !got.not_to_contact)
  } catch (e) {
    error.value = errorMessage(e)
  }
}
onMounted(load)
watch(prices, () => own.value || write())

async function makePage() {
  const t = data.value
  if (!t || !homes.value.length || making.value) return
  making.value = true
  error.value = ''
  try {
    const me = await call('primeos.property.buyer_link.my_contact', { property_unit: homes.value[0].name }).catch(() => ({ name: t.me, phone: '' }))
    const made = await call('primeos.property.buyer_link.create', {
      property_unit: homes.value[0].name, more_homes: JSON.stringify(homes.value.slice(1, 6).map((h) => h.name)), buyer_name: t.buyer_name,
      mobile: t.mobile, email: t.email, show_price: prices.value ? 1 : 0, contact_name: me.name || t.me, contact_phone: me.phone || '',
    })
    page.value = address(made.path)
    if (own.value) text.value = addPage(text.value, page.value)
    else write()
  } catch (e) {
    error.value = errorMessage(e)
  }
  making.value = false
}
const subject = computed(() => (data.value?.project_name ? `Thank you, from ${data.value.project_name}` : 'Thank you'))
async function copy() {
  try {
    await navigator.clipboard.writeText(text.value)
    copied.value = true
    window.setTimeout(() => (copied.value = false), 2500)
  } catch {
    window.prompt('Copy the message', text.value)
  }
}
/** The app cannot know that it was sent: the salesperson says so. */
async function sentIt() {
  if (closing.value) return
  closing.value = true
  error.value = ''
  try {
    if (data.value?.task) await call('primeos.sales_pipeline.follow_up.done', { name: data.value.task, how: how.value || 'WhatsApp' })
    done.value = true
    emit('sent', how.value)
  } catch (e) {
    error.value = errorMessage(e)
  }
  closing.value = false
}
</script>

<template>
  <section class="po-thanks" aria-label="Thank-you message">
    <div v-if="error" class="po-alert" role="alert">{{ error }} <button v-if="!data" type="button" class="po-link min-h-11" @click="load">Try again</button></div>
    <p v-if="!data && !error" class="text-sm text-gray-500" role="status">Writing the thank-you…</p>
    <p v-else-if="data?.not_to_contact" class="rounded-lg bg-amber-50 p-3 text-sm font-medium text-amber-800">{{ data.buyer_name }} asked not to be contacted, so there is no message to send.</p>
    <template v-else-if="data">
      <h3 class="po-thanks-title"><span class="lucide-heart-handshake size-5" aria-hidden="true" /> Your thank-you is ready</h3>
      <p class="mb-3 text-sm text-gray-600">Read it, change what you like, and send it from your own phone.</p>
      <div class="mb-3 grid gap-2">
        <label v-if="priced" class="po-thanks-pick"><input v-model="prices" type="checkbox" /> <span>The prices<small v-if="demo"> · demo prices, and the message says so</small></span></label>
        <p v-if="page" class="po-thanks-pick"><span class="lucide-check size-5 text-green-700" aria-hidden="true" /> <span>Their private page <a :href="page" target="_blank" rel="noopener" class="po-link">See it</a></span></p>
        <button v-else-if="data.can_share && homes.length" type="button" class="po-thanks-pick" :disabled="making" @click="makePage"><span class="lucide-plus size-5 text-indigo-700" aria-hidden="true" /> <span>{{ making ? 'Making the page…' : homes.length > 1 ? `Add their private page of these ${Math.min(homes.length, 6)} homes` : 'Add their private page of this home' }}</span></button>
      </div>
      <label :for="`po-thanks-${meeting}`" class="sr-only">The message</label>
      <textarea :id="`po-thanks-${meeting}`" v-model="text" class="po-input po-thanks-text" rows="13" @input="own = true" />
      <p v-if="own" class="mt-1 text-xs text-gray-600">Your own words are kept. <button type="button" class="po-link min-h-11" @click="write">Write it again for me</button></p>
      <p v-if="taken.length" class="mt-2 text-xs text-amber-800">{{ taken.join(', ') }} {{ taken.length > 1 ? 'are' : 'is' }} no longer available, so the message leaves {{ taken.length > 1 ? 'them' : 'it' }} out.</p>
      <div class="mt-3 grid gap-2">
        <a :href="whatsappTo(data.mobile, text)" target="_blank" rel="noopener" class="po-btn-whatsapp w-full" @click="how = 'WhatsApp'"><span class="lucide-send size-4" aria-hidden="true" /> {{ data.mobile ? `WhatsApp to +${data.mobile}` : 'Send on WhatsApp' }}</a>
        <div class="grid grid-cols-2 gap-2">
          <a :href="mailTo(data.email, subject, text)" class="po-btn min-h-11 justify-center" @click="how = 'Email'"><span class="lucide-mail size-4" aria-hidden="true" /> Email</a>
          <button type="button" class="po-btn min-h-11 justify-center" @click="copy">{{ copied ? 'Copied' : 'Copy' }}</button>
        </div>
        <p v-if="done" class="flex min-h-11 items-center justify-center gap-2 text-sm font-semibold text-green-700" role="status"><span class="lucide-check size-4" aria-hidden="true" /> The thank-you is done</p>
        <button v-else type="button" class="po-btn min-h-11 w-full justify-center" :class="{ 'po-thanks-now': how }" :disabled="closing" @click="sentIt"><span class="lucide-check size-4" aria-hidden="true" /> {{ closing ? 'Saving…' : 'I have sent it' }}</button>
      </div>
    </template>
  </section>
</template>
