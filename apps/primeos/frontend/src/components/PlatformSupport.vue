<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { call, createResource, Dialog } from 'frappe-ui'
import { act, errorMessage } from '../docActions'
import { confirmAct } from '../confirm'

// The support desk: problems clients tell us about, by email or written down by hand. The support
// agent adds what it found as a note and proposes a reply; the owner reads it and sends it.
// Everything a client wrote is shown as text only.

interface Row {
  name: string
  subject: string
  status: string
  category: string
  person: string | null
  email: string | null
  business_name: string | null
  tenant: string | null
  has_draft: boolean
  creation: string
  last_client_on: string | null
}
interface Message {
  name: string
  kind: 'Client' | 'Us' | 'Note'
  by: string | null
  at: string
  text: string
  files: { name: string; size: number | null }[]
  automatic: boolean
  doubtful: boolean
  shortened: boolean
  state: string | null
}
interface Ticket extends Row {
  draft: string
  draft_by: string | null
  by_hand: boolean
  owners_only: boolean
  messages: Message[]
}
interface Mailbox {
  on: boolean
  address: string
  from_name: string
  imap_host: string
  imap_port: number
  smtp_host: string
  smtp_port: number
  has_password: boolean
  simple_answers: boolean
  read_on: string | null
  problem: string
}
const props = defineProps<{ shown: boolean }>()
const emit = defineEmits<{ count: [n: number] }>()

const API = 'primeos.saas_platform.support.'
const post = (what: string, args: Record<string, any> = {}) => call(API + what, args)
const list = createResource({ url: API + 'tickets', auto: true })
const all = computed<Row[]>(() => list.data?.tickets || [])
const statuses = computed<string[]>(() => list.data?.statuses || [])
const mailbox = computed<Mailbox | null>(() => list.data?.mailbox || null)
watch(
  () => list.data?.waiting,
  (n) => emit('count', n || 0),
)
watch(
  () => props.shown,
  (s) => s && list.data && list.reload(),
)

const only = ref('open')
const isOpen = (t: Row) => t.status !== 'Solved'
const shownRows = computed(() => all.value.filter((t) => (only.value === 'open' ? isOpen(t) : !only.value || t.status === only.value)))
const tone: Record<string, string> = {
  New: 'bg-amber-100 text-amber-800',
  'Working on it': 'bg-blue-100 text-blue-700',
  'Waiting for the client': 'bg-violet-100 text-violet-800',
  Solved: 'bg-emerald-100 text-emerald-800',
}
const date = (v: string) => new Date(v.replace(' ', 'T'))
function when(v: string) {
  const d = date(v)
  return isNaN(d.getTime()) ? v : d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}
function age(v: string) {
  const m = Math.max(0, Math.round((Date.now() - date(v).getTime()) / 60000))
  if (isNaN(m)) return ''
  if (m < 60) return `${m} min`
  if (m < 60 * 24) return `${Math.floor(m / 60)} h`
  const d = Math.floor(m / 1440)
  return d === 1 ? '1 day' : `${d} days`
}
const size = (n: number | null) => (n == null ? '' : n < 1024 * 1024 ? ` (${Math.max(1, Math.round(n / 1024))} KB)` : ` (${(n / 1048576).toFixed(1)} MB)`)
const who = (t: Row) => t.business_name || (t.email || t.person ? 'Unknown sender' : 'No sender')

// ---- one ticket ----
const open = ref<Ticket | null>(null)
const loading = ref('')
const reply = ref('')
const note = ref('')
const busy = ref(false)
const heading = ref<HTMLElement | null>(null)
function take(t: Ticket) {
  open.value = t
  reply.value = t.draft
}
async function show(name: string) {
  loading.value = name
  try {
    take(await call(API + 'ticket', { name }))
    note.value = ''
    await nextTick()
    heading.value?.focus({ preventScroll: true })
    heading.value?.scrollIntoView({ block: 'nearest' })
  } catch (e) {
    await act('', () => Promise.reject(e))
  } finally {
    loading.value = ''
  }
}
function close() {
  const name = open.value?.name
  open.value = null
  nextTick(() => document.getElementById(`po-sup-${name}`)?.focus())
}
/** Run something on the open ticket and show the ticket as the server now has it. */
async function change(done: string, fn: () => Promise<Ticket>, keepReply = true) {
  if (busy.value) return false
  busy.value = true
  const typed = reply.value
  const ok = await act(done, async () => take(await fn()))
  if (keepReply) reply.value = typed
  busy.value = false
  list.reload()
  return ok
}
async function send() {
  const t = open.value!
  const text = reply.value
  const ok = await change(
    'Reply sent.',
    async () => {
      if (!t.draft) {
        await post('save_draft', { name: t.name, text })
        t.draft = text
      }
      return post('send_reply', { name: t.name, text })
    },
    false,
  )
  if (!ok) reply.value = text
}
async function addNote() {
  if (await change('Note added.', () => post('add_note', { name: open.value!.name, text: note.value }))) note.value = ''
}
async function copyReply() {
  await act('Copied.', () => navigator.clipboard.writeText(reply.value))
}
function remove() {
  const t = open.value!
  confirmAct({
    title: `Delete ${t.name}?`,
    message: 'The conversation and the sender’s details are removed from here for good. The email itself stays in your mailbox.',
    confirmLabel: 'Delete',
    danger: true,
    done: 'Ticket deleted.',
    action: () => post('remove', { name: t.name }),
    then: () => {
      open.value = null
      list.reload()
    },
  })
}
const canSend = computed(() => !!open.value?.email && !!mailbox.value?.has_password)

// ---- a problem told some other way ----
const blank = () => ({ open: false, busy: false, error: '', subject: '', text: '', email: '', person: '', tenant: '' })
const form = reactive(blank())
async function create() {
  form.busy = true
  form.error = ''
  try {
    const { subject, text, email, person, tenant } = form
    take(await post('new_ticket', { subject, text, email, person, tenant }))
    Object.assign(form, blank())
    list.reload()
  } catch (e) {
    form.error = errorMessage(e)
  } finally {
    form.busy = false
  }
}

// ---- the mailbox ----
const settings = reactive({ open: false, busy: '', error: '', servers: false, address: '', from_name: '', password: '', imap_host: '', imap_port: 993, smtp_host: '', smtp_port: 465 })
const said = ref<Record<'reading' | 'sending', { ok: boolean; text: string }> | null>(null)
function openSettings() {
  const { address, from_name, imap_host, imap_port, smtp_host, smtp_port } = mailbox.value!
  Object.assign(settings, { open: true, busy: '', error: '', servers: false, password: '', address, from_name, imap_host, imap_port, smtp_host, smtp_port })
  said.value = null
}
const saved = () => {
  const m = mailbox.value!
  return !settings.password && (['address', 'from_name', 'imap_host', 'imap_port', 'smtp_host', 'smtp_port'] as const).every((k) => String(settings[k]).trim() === String(m[k]))
}
async function withSettings(what: string, fn: () => Promise<unknown>) {
  settings.busy = what
  settings.error = ''
  try {
    if (what !== 'forget' && what !== 'off' && !saved()) {
      const { address, from_name, password, imap_host, imap_port, smtp_host, smtp_port } = settings
      await post('save_mailbox', { address, from_name, password, imap_host, imap_port, smtp_host, smtp_port })
      settings.password = ''
    }
    await fn()
  } catch (e) {
    settings.error = errorMessage(e)
  } finally {
    settings.busy = ''
    await list.reload()
  }
}
const test = () => withSettings('test', async () => (said.value = await post('test_mailbox')))
const turnOn = () => withSettings('on', () => post('turn', { on: 1 }).then(() => (settings.open = false)))
const turnOff = () => withSettings('off', () => post('turn', { on: 0 }))
const forget = () => withSettings('forget', () => post('forget_mailbox').then(() => (settings.open = false)))
async function simpleAnswers(e: Event) {
  const on = (e.target as HTMLInputElement).checked
  await act(on ? 'The agent may now send simple answers.' : 'Every reply now waits for you.', () => post('allow_simple_answers', { on: on ? 1 : 0 }))
  list.reload()
}
</script>

<template>
  <section aria-label="Support" class="po-support">
    <p v-if="list.loading && !list.data" class="text-sm text-gray-500">Loading…</p>
    <div v-else-if="list.error && !list.data" class="po-alert" role="alert">
      Could not load the support tickets: {{ errorMessage(list.error) }}
      <button type="button" class="po-link ml-2" @click="list.reload()">Try again</button>
    </div>
    <template v-else-if="mailbox">
      <!-- the mailbox, in a line -->
      <div class="po-card mb-5 flex flex-wrap items-center gap-x-4 gap-y-3 p-4 text-sm" :class="open ? 'max-lg:hidden' : ''">
        <span class="lucide-mail size-5 shrink-0" style="color: var(--po-brand)" aria-hidden="true" />
        <div class="min-w-0 flex-1 basis-56">
          <template v-if="mailbox.on">
            <p class="font-semibold [overflow-wrap:anywhere]" style="color: var(--po-ink)">Reading {{ mailbox.address }}</p>
            <p class="text-gray-600">{{ mailbox.read_on ? `Last looked ${when(mailbox.read_on)}.` : 'It looks every five minutes.' }}</p>
          </template>
          <template v-else>
            <p class="font-semibold" style="color: var(--po-ink)">{{ mailbox.address ? 'The support mailbox is turned off' : 'No support mailbox yet' }}</p>
            <p class="text-gray-600">Add one, and each email a client sends becomes a ticket here.</p>
          </template>
          <p v-if="mailbox.problem" class="mt-1 text-red-700" role="alert">{{ mailbox.problem }}</p>
        </div>
        <div class="flex w-full flex-wrap gap-2 sm:w-auto">
          <button type="button" class="po-btn min-h-11 flex-1 sm:flex-none" @click="openSettings">Mailbox</button>
          <button type="button" class="po-btn-primary min-h-11 flex-1 sm:flex-none" @click="Object.assign(form, blank(), { open: true })">New ticket</button>
        </div>
        <label v-if="mailbox.on" class="flex min-h-11 w-full cursor-pointer items-start gap-3 border-t pt-3" style="border-color: var(--po-line)">
          <input type="checkbox" class="mt-0.5 size-5 shrink-0 accent-indigo-600" :checked="mailbox.simple_answers" @change="simpleAnswers" />
          <span>
            <b style="color: var(--po-ink)">Send simple answers without asking me</b>
            <span class="block text-gray-600">Only how-to help, and only to owners you know. Money, prices, access, passwords and changes to data always wait for you.</span>
          </span>
        </label>
      </div>

      <div v-if="!all.length && !open" class="po-empty">
        <span class="lucide-life-buoy mb-2 size-8 text-gray-300" aria-hidden="true" />
        <div class="font-semibold" style="color: var(--po-ink)">No problems reported</div>
        <p class="mt-1 max-w-md text-sm text-gray-600">
          {{ mailbox.on ? `What clients write to ${mailbox.address} shows here.` : 'Press Mailbox to add the address clients write to.' }}
          If a client phones or messages you, press New ticket and paste in what they said.
        </p>
      </div>

      <div v-else class="grid gap-5 lg:grid-cols-[minmax(280px,360px)_minmax(0,1fr)] lg:items-start">
        <!-- the list -->
        <div :class="open ? 'max-lg:hidden' : ''">
          <label for="po-sup-status" class="po-label">Show</label>
          <select id="po-sup-status" v-model="only" class="po-input mb-3 min-h-11">
            <option value="open">Open ({{ all.filter(isOpen).length }})</option>
            <option v-for="s in statuses" :key="s" :value="s">{{ s }} ({{ all.filter((t) => t.status === s).length }})</option>
            <option value="">All ({{ all.length }})</option>
          </select>
          <p v-if="!shownRows.length" class="po-empty">None here.</p>
          <ul class="grid gap-2">
            <li v-for="t in shownRows" :key="t.name">
              <button
                :id="`po-sup-${t.name}`"
                type="button"
                class="po-card po-ticket w-full p-3.5 text-left text-[13px]"
                :class="open?.name === t.name ? 'is-open' : ''"
                :aria-current="open?.name === t.name || undefined"
                :aria-busy="loading === t.name"
                @click="show(t.name)"
              >
                <span class="flex items-start justify-between gap-2">
                  <b class="line-clamp-2 text-[14px] [overflow-wrap:anywhere]" style="color: var(--po-ink)">{{ t.subject }}</b>
                  <span class="shrink-0 text-gray-600">{{ age(t.last_client_on || t.creation) }}<span class="sr-only"> ago</span></span>
                </span>
                <span class="mt-0.5 block truncate text-gray-600">{{ who(t) }}</span>
                <span class="mt-2 flex flex-wrap items-center gap-2">
                  <span class="po-pill" :class="tone[t.status]">{{ t.status }}</span>
                  <span v-if="t.has_draft" class="font-semibold" style="color: var(--po-brand)">Reply ready</span>
                </span>
              </button>
            </li>
          </ul>
        </div>

        <!-- one ticket -->
        <p v-if="!open" class="po-empty max-lg:hidden">Choose a ticket to read it.</p>
        <article v-else class="po-card min-w-0 p-4 text-sm sm:p-5">
          <button type="button" class="po-link mb-2 inline-flex min-h-11 items-center gap-1 lg:hidden" @click="close">
            <span class="lucide-arrow-left size-4" aria-hidden="true" /> All tickets
          </button>
          <header class="mb-4 flex flex-wrap items-start justify-between gap-3">
            <div class="min-w-0 flex-1 basis-60">
              <h3 ref="heading" tabindex="-1" class="text-[17px] font-semibold outline-none [overflow-wrap:anywhere]" style="color: var(--po-ink)">{{ open.subject }}</h3>
              <p class="text-gray-600 [overflow-wrap:anywhere]">{{ [open.name, who(open), open.person, open.email].filter(Boolean).join(' · ') }}</p>
            </div>
            <div class="flex w-full flex-wrap gap-2 sm:w-auto">
              <span class="flex-1 sm:flex-none">
                <label :for="`po-st-${open.name}`" class="po-label">Status</label>
                <select :id="`po-st-${open.name}`" class="po-input min-h-11" :value="open.status" :disabled="busy" @change="change('Status changed.', () => post('set_status', { name: open!.name, status: ($event.target as HTMLSelectElement).value }))">
                  <option v-for="s in statuses" :key="s">{{ s }}</option>
                </select>
              </span>
              <span class="flex-1 sm:flex-none">
                <label :for="`po-ct-${open.name}`" class="po-label">About</label>
                <select :id="`po-ct-${open.name}`" class="po-input min-h-11" :value="open.category" :disabled="busy" @change="change('Changed.', () => post('set_category', { name: open!.name, category: ($event.target as HTMLSelectElement).value }))">
                  <option v-for="c in list.data.categories" :key="c">{{ c }}</option>
                </select>
              </span>
            </div>
          </header>

          <ol class="grid gap-3" aria-label="Conversation">
            <li v-for="m in open.messages" :key="m.name" class="po-said" :class="`is-${m.kind.toLowerCase()}`">
              <p class="mb-1 flex flex-wrap gap-x-2 text-xs text-gray-600">
                <b class="[overflow-wrap:anywhere]" style="color: var(--po-ink-2)">{{ m.kind === 'Note' ? `Note by ${m.by}` : m.kind === 'Us' ? `Us, by ${m.by}` : m.by }}</b>
                <span>{{ when(m.at) }}</span>
                <span v-if="m.kind === 'Note'" class="font-semibold text-amber-900">Only you see this</span>
                <span v-if="m.automatic">Sent automatically</span>
                <span v-if="m.state === 'Sending'" class="font-semibold text-red-700">May not have been sent</span>
                <span v-if="m.doubtful" class="font-semibold text-red-700">Sender not confirmed</span>
              </p>
              <p class="whitespace-pre-line [overflow-wrap:anywhere]" style="color: var(--po-ink)">{{ m.text }}</p>
              <p v-if="m.shortened" class="mt-1 text-xs text-gray-600">This email was longer. The rest is in the mailbox.</p>
              <p v-if="m.files.length" class="mt-2 text-xs text-gray-600 [overflow-wrap:anywhere]">
                Attached, not opened here: {{ m.files.map((f) => f.name + size(f.size)).join(', ') }}
              </p>
            </li>
          </ol>

          <!-- the reply -->
          <div class="mt-5 border-t pt-4" style="border-color: var(--po-line)">
            <label :for="`po-re-${open.name}`" class="po-label">{{ open.draft ? `Reply written by ${open.draft_by}, waiting for you` : 'Write a reply' }}</label>
            <textarea :id="`po-re-${open.name}`" v-model="reply" rows="6" class="po-input" placeholder="Hello, …" />
            <p v-if="!open.email" class="mt-1 text-gray-600">This ticket has no email address, so a reply cannot be sent from here.</p>
            <p v-else-if="!mailbox.has_password" class="mt-1 text-gray-600">Add the support mailbox to send from here. Until then, copy the reply and send it yourself.</p>
            <p v-else-if="open.owners_only" class="mt-1 text-gray-600">Replies about “{{ open.category }}” always wait for you.</p>
            <div class="mt-3 flex flex-wrap gap-2">
              <button v-if="canSend" type="button" class="po-btn-primary min-h-11" :disabled="busy || !reply.trim()" @click="send">Send to client</button>
              <button v-else type="button" class="po-btn-primary min-h-11" :disabled="!reply.trim()" @click="copyReply">Copy</button>
              <button type="button" class="po-btn min-h-11" :disabled="busy || !reply.trim() || reply === open.draft" @click="change('Saved.', () => post('save_draft', { name: open!.name, text: reply }), false)">Save for later</button>
              <button v-if="open.draft" type="button" class="po-btn min-h-11" :disabled="busy" @click="change('Reply thrown away.', () => post('save_draft', { name: open!.name, text: '' }), false)">Discard</button>
            </div>
          </div>

          <form class="mt-5 border-t pt-4" style="border-color: var(--po-line)" @submit.prevent="addNote">
            <label :for="`po-no-${open.name}`" class="po-label">Add a note (the client never sees it)</label>
            <textarea :id="`po-no-${open.name}`" v-model="note" rows="2" class="po-input" />
            <div class="mt-3 flex flex-wrap items-center justify-between gap-2">
              <button type="submit" class="po-btn min-h-11" :disabled="busy || !note.trim()">Add note</button>
              <button type="button" class="po-link-danger min-h-11 px-2" @click="remove">Delete ticket</button>
            </div>
          </form>
        </article>
      </div>
    </template>

    <Dialog v-model="form.open" title="New ticket">
      <template #default>
        <form class="grid gap-3" @submit.prevent="create">
          <p class="text-sm text-gray-600">For a problem told by phone, message or in person. Nobody is emailed.</p>
          <div>
            <label for="po-nt-subject" class="po-label">What is it about?</label>
            <input id="po-nt-subject" v-model="form.subject" class="po-input min-h-11" maxlength="140" required />
          </div>
          <div>
            <label for="po-nt-text" class="po-label">What did they say?</label>
            <textarea id="po-nt-text" v-model="form.text" rows="5" class="po-input" required />
          </div>
          <div>
            <label for="po-nt-tenant" class="po-label">Business (optional)</label>
            <select id="po-nt-tenant" v-model="form.tenant" class="po-input min-h-11">
              <option value="">Not one of ours, or not known</option>
              <option v-for="b in list.data?.businesses" :key="b.name" :value="b.name">{{ b.business_name }}</option>
            </select>
          </div>
          <div class="grid gap-3 sm:grid-cols-2">
            <div>
              <label for="po-nt-person" class="po-label">Their name (optional)</label>
              <input id="po-nt-person" v-model="form.person" class="po-input min-h-11" autocomplete="off" />
            </div>
            <div>
              <label for="po-nt-email" class="po-label">Their email (optional)</label>
              <input id="po-nt-email" v-model="form.email" type="email" class="po-input min-h-11" autocomplete="off" />
            </div>
          </div>
          <p v-if="form.error" class="po-alert" role="alert">{{ form.error }}</p>
        </form>
      </template>
      <template #actions>
        <div class="flex justify-end gap-2">
          <button type="button" class="po-btn min-h-11" @click="form.open = false">Cancel</button>
          <button type="button" class="po-btn-primary min-h-11" :disabled="form.busy || !form.subject.trim() || !form.text.trim()" @click="create">
            {{ form.busy ? 'Saving…' : 'Create' }}
          </button>
        </div>
      </template>
    </Dialog>

    <Dialog v-model="settings.open" title="Support mailbox">
      <template #default>
        <form class="grid gap-3 text-sm" autocomplete="off" @submit.prevent="turnOn">
          <p class="text-gray-600">Use a mailbox kept only for support. Email already in it is left alone, and nothing in it is ever deleted.</p>
          <div>
            <label for="po-mb-address" class="po-label">Email address</label>
            <input id="po-mb-address" v-model="settings.address" type="email" class="po-input min-h-11" autocomplete="off" placeholder="support@your-domain.com" />
          </div>
          <div>
            <label for="po-mb-password" class="po-label">Mailbox password</label>
            <input id="po-mb-password" v-model="settings.password" type="password" class="po-input min-h-11" autocomplete="new-password" :placeholder="mailbox?.has_password ? 'Saved. Type only to change it' : ''" />
            <p class="mt-1 text-gray-600">Kept encrypted. It is never shown again.</p>
          </div>
          <div>
            <label for="po-mb-from" class="po-label">Name clients see</label>
            <input id="po-mb-from" v-model="settings.from_name" class="po-input min-h-11" maxlength="60" placeholder="Support" autocomplete="off" />
          </div>
          <button type="button" class="po-link min-h-11 justify-self-start" :aria-expanded="settings.servers" @click="settings.servers = !settings.servers">
            {{ settings.servers ? 'Hide mail servers' : 'Mail servers (set for Hostinger)' }}
          </button>
          <div v-if="settings.servers" class="grid grid-cols-[minmax(0,1fr)_90px] gap-3">
            <div>
              <label for="po-mb-imap" class="po-label">Reading (IMAP)</label>
              <input id="po-mb-imap" v-model="settings.imap_host" class="po-input min-h-11" />
            </div>
            <div>
              <label for="po-mb-imapp" class="po-label">Port</label>
              <input id="po-mb-imapp" v-model="settings.imap_port" inputmode="numeric" class="po-input min-h-11" />
            </div>
            <div>
              <label for="po-mb-smtp" class="po-label">Sending (SMTP)</label>
              <input id="po-mb-smtp" v-model="settings.smtp_host" class="po-input min-h-11" />
            </div>
            <div>
              <label for="po-mb-smtpp" class="po-label">Port</label>
              <input id="po-mb-smtpp" v-model="settings.smtp_port" inputmode="numeric" class="po-input min-h-11" />
            </div>
          </div>
          <ul v-if="said" class="grid gap-1" role="status">
            <li v-for="k in ['reading', 'sending'] as const" :key="k" :class="said[k].ok ? 'text-emerald-800' : 'text-red-700'">
              <b>{{ k === 'reading' ? 'Reading email' : 'Sending email' }}:</b> {{ said[k].text }}
            </li>
          </ul>
          <p v-if="settings.error" class="po-alert" role="alert">{{ settings.error }}</p>
        </form>
      </template>
      <template #actions>
        <div class="flex flex-wrap justify-end gap-2">
          <button v-if="mailbox?.has_password" type="button" class="po-link-danger mr-auto min-h-11 px-2" :disabled="!!settings.busy" @click="forget">Forget this mailbox</button>
          <button v-if="mailbox?.on" type="button" class="po-btn min-h-11" :disabled="!!settings.busy" @click="turnOff">Turn off</button>
          <button type="button" class="po-btn min-h-11" :disabled="!!settings.busy" @click="test">{{ settings.busy === 'test' ? 'Testing…' : 'Test' }}</button>
          <button type="button" class="po-btn-primary min-h-11" :disabled="!!settings.busy" @click="mailbox?.on && saved() ? (settings.open = false) : turnOn()">
            {{ settings.busy === 'on' ? 'Checking…' : mailbox?.on ? (saved() ? 'Done' : 'Save') : 'Save and turn on' }}
          </button>
        </div>
      </template>
    </Dialog>
  </section>
</template>

<style scoped>
/* the console's buttons and fields are 36px: here they are worked from a phone too */
.min-h-11 {
  min-height: 44px;
}
.po-ticket {
  transition: border-color 0.15s;
}
.po-ticket:hover,
.po-ticket.is-open {
  border-color: var(--po-brand);
}
.po-ticket.is-open {
  box-shadow: inset 3px 0 0 var(--po-brand);
}
.po-ticket:focus-visible {
  outline: 2px solid var(--po-brand);
  outline-offset: 2px;
}
.po-said {
  border-radius: 12px;
  padding: 10px 14px;
  background: #f3f5fb;
}
.po-said.is-us {
  margin-left: 24px;
  background: #ecebff;
}
.po-said.is-note {
  border: 1px dashed #d6a84a;
  background: #fffaeb;
}
</style>
