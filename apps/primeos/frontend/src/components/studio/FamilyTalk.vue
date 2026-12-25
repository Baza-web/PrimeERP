<script setup lang="ts">
// The buyer asks their family (DECISIONS D59). On the buyer's own page: open a page for them, pass it
// on, and read what they think. On the family's page: say what you think of the home on show.
import { computed, onMounted, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../../docActions'
import HeartMark from './HeartMark.vue'

interface Opinion {
  id: string
  person: string
  code: string
  opinion: 'Love it' | 'Maybe' | 'Not for me'
  note: string
  mine: boolean
}
const props = defineProps<{ token: string; n: number; code: string; codes: string[]; buyer: string; contact: string; project: string; family: boolean; gone: boolean }>()
const CHOICES = [
  { is: 'Love it', icon: '' },
  { is: 'Maybe', icon: 'lucide-circle-help' },
  { is: 'Not for me', icon: 'lucide-thumbs-down' },
] as const

const on = ref(false)
const path = ref<string | null>(null)
const said = ref<Opinion[]>([])
const loaded = ref(false)
const busy = ref(false)
const error = ref('')
const told = ref('')

// this device's own word: it lets somebody change what they said, and says nothing about them
const word = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('')
// A phone or a tablet may go from hand to hand: each person on it keeps their own word.
interface Person { key: string; name: string }
const people = ref<Person[]>([])
const me = ref<Person>({ key: props.family ? word() : '', name: '' })
if (props.family) {
  try {
    const was = JSON.parse(localStorage.getItem('po-family-people') || '[]')
    people.value = Array.isArray(was) ? was.filter((p) => p?.key && p?.name) : []
  } catch {
    // it begins anew
  }
  if (people.value.length) me.value = people.value[0]
}
/** whoever answered last on this device is asked first the next time */
function remember() {
  people.value = [me.value, ...people.value.filter((p) => p.key !== me.value.key)].slice(0, 6)
  try {
    localStorage.setItem('po-family-people', JSON.stringify(people.value))
  } catch {
    // then this page knows them until it is closed
  }
}

function take(got: any) {
  if (!got?.open) {
    error.value = 'This page has closed. Ask the person who sent it.'
    return false
  }
  on.value = got.on
  path.value = got.path
  said.value = got.opinions
  if (got.kept === false) error.value = 'You are signed in as a colleague: only the buyer and their family can change this.'
  return got.kept !== false
}
async function run(what: string, args: Record<string, unknown> = {}) {
  if (busy.value) return false
  busy.value = true
  error.value = ''
  told.value = ''
  try {
    return take(await call(`primeos.property.family.${what}`, { token: props.token, key: me.value.key || undefined, ...args }))
  } catch (e) {
    error.value = errorMessage(e)
    return false
  } finally {
    busy.value = false
  }
}
async function read() {
  try {
    take(await call('primeos.property.family.opinions', { token: props.token, key: me.value.key || undefined }))
  } catch {
    // the rest of the page does not wait for this
  }
  fill()
}
onMounted(async () => {
  await read()
  loaded.value = true
})

// ---- the buyer passes it on
const address = computed(() => (path.value ? `${window.location.origin}${path.value}` : ''))
const words = computed(() => `I am looking at ${props.codes.length > 1 ? `${props.codes.length} homes` : `home ${props.code}`} at ${props.project}. Have a look, and tell me what you think.`)
const whatsapp = computed(() => `https://wa.me/?text=${encodeURIComponent(`${words.value}\n${address.value}`)}`)
const canShare = typeof navigator !== 'undefined' && !!navigator.share
async function pass() {
  try {
    await navigator.share({ title: props.project, text: words.value, url: address.value })
  } catch {
    // they closed the sheet
  }
}
const copied = ref(false)
const blocked = ref(false)
async function copy() {
  try {
    await navigator.clipboard.writeText(address.value)
    copied.value = true
    setTimeout(() => (copied.value = false), 2500)
  } catch {
    blocked.value = true
  }
}
const closing = ref(false)
async function close() {
  if (!closing.value) return void (closing.value = true)
  closing.value = false
  if (await run('share', { on: 0 })) told.value = 'Their page is closed. If you open it again, the link they have works again.'
}

// ---- somebody of the family answers
const name = ref(me.value.name)
const choice = ref('')
const note = ref('')
const mine = computed(() => said.value.find((o) => o.mine && o.code === props.code) || null)
const changing = ref(false)
function fill() {
  choice.value = mine.value?.opinion || ''
  note.value = mine.value?.note || ''
  name.value = said.value.find((o) => o.mine)?.person || me.value.name
  changing.value = false
}
watch(() => props.code, () => {
  error.value = told.value = ''
  fill()
})
/** they have answered here before: the name stays theirs, and another person starts afresh */
const known = computed(() => said.value.some((o) => o.mine))
const others = computed(() => people.value.filter((p) => p.key !== me.value.key))
async function hand(to?: Person) {
  error.value = told.value = ''
  me.value = to || { key: word(), name: '' }
  await read()
}
async function give() {
  if (!choice.value) return void (error.value = 'Choose what you think of this home first.')
  if (!name.value.trim()) return void (error.value = `Write your name, so ${props.buyer} knows it is from you.`)
  if (await run('give', { name: name.value.trim(), opinion: choice.value, note: note.value.trim(), n: props.n, code: props.code })) {
    me.value.name = name.value.trim()
    remember()
    changing.value = false
    const left = props.codes.filter((c) => !said.value.some((o) => o.mine && o.code === c))
    told.value = left.length ? `Thank you. ${left.length === 1 ? `And what about ${left[0]}?` : `${left.length} more homes to look at.`}` : `Thank you. ${props.buyer} can read it now.`
  }
}

// ---- what everyone said, home by home
const groups = computed(() =>
  props.codes.map((code) => {
    const rows = said.value.filter((o) => o.code === code)
    return { code, rows, love: rows.filter((o) => o.opinion === 'Love it').length }
  }).filter((g) => g.rows.length),
)
const voices = computed(() => new Set(said.value.map((o) => o.person)).size)
const removing = ref('')
async function remove(id: string) {
  if (removing.value !== id) return void (removing.value = id)
  removing.value = ''
  if (await run('take_away', { id })) fill()
}
defineExpose({ said })
</script>

<template>
  <div class="po-family">
    <template v-if="family">
      <div v-if="mine && !changing" class="po-family-done" role="status">
        <span class="po-family-face"><HeartMark v-if="mine.opinion === 'Love it'" on /><span v-else :class="CHOICES.find((c) => c.is === mine!.opinion)?.icon" aria-hidden="true" /></span>
        <div class="min-w-0"><p class="text-lg font-bold">{{ code }}: {{ mine.opinion }}</p><p v-if="mine.note" class="break-words">“{{ mine.note }}”</p>
          <p v-if="told" class="mt-1 font-semibold">{{ told }}</p>
          <button v-if="!gone" type="button" class="po-family-link" @click="changing = true">Change it</button></div>
      </div>
      <form v-else-if="!gone" class="po-family-form" novalidate @submit.prevent="give">
        <fieldset><legend>What do you think of {{ code }}?</legend>
          <div class="po-family-choices">
            <button v-for="c in CHOICES" :key="c.is" type="button" :aria-pressed="choice === c.is" :data-love="c.is === 'Love it' || undefined" @click="choice = c.is"><HeartMark v-if="!c.icon" :on="choice === c.is" /><span v-else :class="c.icon" aria-hidden="true" />{{ c.is }}</button>
          </div></fieldset>
        <p v-if="known">Your name is {{ name }}.</p>
        <label v-else>Your name <input v-model="name" class="po-input" autocomplete="given-name" maxlength="40" /></label>
        <label>A word to {{ buyer }} (optional) <textarea v-model="note" class="po-input" rows="2" maxlength="240" /></label>
        <p class="po-family-small">{{ buyer }}, everyone with this page and {{ contact || 'our sales team' }} can read it.</p>
        <button type="submit" class="po-btn-gold min-h-12 justify-center" :disabled="busy">{{ busy ? 'Sending…' : 'Send my opinion' }}</button>
      </form>
      <p v-if="known || others.length" class="po-family-small">
        <button v-for="p in others" :key="p.key" type="button" class="po-family-link mr-4" :disabled="busy" @click="hand(p)">I am {{ p.name }}</button>
        <button v-if="known" type="button" class="po-family-link" :disabled="busy" @click="hand()">Somebody else here wants to answer</button>
      </p>
    </template>

    <template v-else-if="loaded">
      <div v-if="!on" class="po-family-open">
        <p>Open a page for the people who decide with you. They see {{ codes.length > 1 ? 'these homes' : 'this home' }} without the price, and say what they think. You read it here.</p>
        <button type="button" class="po-btn-gold min-h-12" :disabled="busy" @click="run('share', { on: 1 })"><span class="lucide-users size-4" aria-hidden="true" /> {{ busy ? 'Opening…' : 'Ask my family' }}</button>
        <p v-if="told" class="po-family-small" role="status">{{ told }}</p>
      </div>
      <div v-else class="po-family-open">
        <p>{{ voices ? 'Send the page to anyone else you would like to hear from.' : 'Their page is ready. Send it to them.' }}</p>
        <div class="flex flex-wrap gap-2">
          <a :href="whatsapp" target="_blank" rel="noopener" class="po-btn-whatsapp min-h-12"><span class="lucide-message-circle size-4" aria-hidden="true" /> WhatsApp</a>
          <button v-if="canShare" type="button" class="po-btn min-h-12" @click="pass"><span class="lucide-share-2 size-4" aria-hidden="true" /> Share</button>
          <button type="button" class="po-btn min-h-12" @click="copy">{{ copied ? 'Copied' : 'Copy the link' }}</button>
        </div>
        <label v-if="blocked" class="grid gap-1">Copy this address <input class="po-input" readonly :value="address" @focus="($event.target as HTMLInputElement).select()" /></label>
        <p class="po-family-small">{{ contact || 'Our sales team' }} can read what they write.
          <button type="button" class="po-family-link" :disabled="busy" @click="close">{{ closing ? 'Yes, close their page' : 'Close their page' }}</button></p>
      </div>
    </template>

    <p v-if="error" class="po-family-error" role="alert">{{ error }}</p>

    <div v-for="g in groups" :key="g.code" class="po-family-home">
      <h3>{{ g.code }} <span v-if="g.love"><HeartMark on /> {{ g.love }} of {{ g.rows.length }}</span></h3>
      <ul><li v-for="o in g.rows" :key="o.id">
        <span class="po-family-face"><HeartMark v-if="o.opinion === 'Love it'" on /><span v-else :class="CHOICES.find((c) => c.is === o.opinion)?.icon" aria-hidden="true" /></span>
        <div class="min-w-0 flex-1"><p><strong>{{ o.person }}</strong>{{ o.mine ? ' (you)' : '' }} · {{ o.opinion }}</p><p v-if="o.note" class="break-words text-gray-700">“{{ o.note }}”</p></div>
        <button v-if="!family || o.mine" type="button" class="po-family-link" :aria-label="`Remove what ${o.person} said about ${o.code}`" @click="remove(o.id)">{{ removing === o.id ? 'Yes, remove' : 'Remove' }}</button>
      </li></ul>
    </div>
  </div>
</template>
