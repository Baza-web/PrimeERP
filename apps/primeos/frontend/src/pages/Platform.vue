<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { call, createResource, Dialog, toast } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DialogActions from '../components/DialogActions.vue'
import { act, errorMessage } from '../docActions'
import { confirmAct } from '../confirm'
import { platform } from '../platform'
import PlatformChecks from '../components/PlatformChecks.vue'
import PlatformEnquiries from '../components/PlatformEnquiries.vue'
import PlatformSupport from '../components/PlatformSupport.vue'

// The platform console: every business that runs on this installation, each on its own site with
// its own database and sign-ins. This screen only writes down what is wanted; the server sets the
// site up and reports back, so the list is re-read while anything is still under way.

interface Owner {
  email: string
  first_name: string | null
  state: 'Waiting' | 'Added'
  wants_link: boolean
  password_link: string | null
  link_made_on: string | null
  link_expired: boolean
  link_days_left: number | null
  // they have already chosen a password (or were set up before the console)
  has_password: boolean
}
interface Happening {
  tenant: string
  business_name: string | null
  action: string
  email: string | null
  by: string
  at: string
}
interface Subscription {
  plan: string | null
  starts: string | null
  until: string | null
  note: string | null
  auto_suspend: boolean
  // counted by the server: 0 on the last day that is paid for, below zero once it is over
  days_left: number | null
  ended: boolean
}
interface Tenant {
  name: string
  subscription: Subscription | null
  suspended_by_end: boolean
  // switched off in the owner's list of clients (Baza ERP): it comes back from there
  suspended_by_list: boolean
  // what the subscription says now, in short: sent back so a form left open cannot undo a renewal
  subscription_stamp: string
  business_name: string
  site: string
  company_name: string
  abbr: string
  status: 'Requested' | 'Setting up' | 'Waiting for address' | 'Live' | 'Suspended' | 'Failed'
  wanted: 'Live' | 'Suspended'
  note: string | null
  users: number | null
  last_seen: string | null
  set_up_on: string | null
  site_made: boolean
  creation: string
  owners: Owner[]
}

const API = 'primeos.saas_platform.api.'
// Someone signed in on the platform's site without the Platform Admin role is told so; the
// list is not even asked for (the server would refuse it).
const isAdmin = computed(() => platform.admin)
const list = createResource({ url: API + 'tenants', auto: isAdmin.value })
const tenants = computed<Tenant[]>(() => list.data?.tenants || [])
const summary = computed(() => list.data?.summary)
const domain = computed<string>(() => list.data?.domain || '')

const STEPS = ['Requested', 'Setting up', 'Waiting for address', 'Live'] as const
const tone: Record<string, string> = {
  Live: 'bg-emerald-100 text-emerald-800',
  Requested: 'bg-sky-100 text-sky-800',
  'Setting up': 'bg-sky-100 text-sky-800',
  'Waiting for address': 'bg-amber-100 text-amber-800',
  Suspended: 'bg-gray-200 text-gray-700',
  Failed: 'bg-red-100 text-red-800',
}
function label(t: Tenant) {
  if (t.status === 'Live' && t.wanted === 'Suspended') return 'Suspending'
  if (t.status === 'Suspended' && t.wanted === 'Live') return 'Coming back'
  return t.status
}
// Is the server still at work on this business? (A failed or suspended one is not: an owner
// waiting there is only added once it is live again.)
const underWay = (t: Tenant) =>
  ['Requested', 'Setting up', 'Waiting for address'].includes(t.status) ||
  (t.status === 'Live' && t.wanted === 'Suspended') ||
  (t.status === 'Suspended' && t.wanted === 'Live') ||
  (['Live', 'Waiting for address'].includes(t.status) && t.owners.some((o) => o.state === 'Waiting' || o.wants_link))

// Re-read while the server still has something to do.
let timer: ReturnType<typeof setInterval> | null = null
watch(
  () => tenants.value.some(underWay),
  (busy) => {
    if (busy && !timer) timer = setInterval(() => !list.loading && list.reload(), 15000)
    if (!busy && timer) {
      clearInterval(timer)
      timer = null
    }
  },
  { immediate: true },
)
onBeforeUnmount(() => timer && clearInterval(timer))

function initials(name: string) {
  const parts = name.trim().split(/\s+/)
  return ((parts[0]?.[0] || '') + (parts[1]?.[0] || '')).toUpperCase()
}
function when(value: string | null) {
  if (!value) return ''
  // a date with no time is that day wherever it is read, not midnight in Greenwich
  const d = new Date(value.length === 10 ? value + 'T00:00:00' : value.replace(' ', 'T'))
  return isNaN(d.getTime()) ? value : d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}
// A set-password link works for seven days from when it was made (counted by the server).
function linkLeft(o: Owner) {
  const days = o.link_days_left
  if (days == null) return ''
  return days > 1 ? `works for ${days} more days` : 'runs out within a day'
}
// A new link can be asked for once the old one is used or has run out, while the server can make one.
const canAskLink = (t: Tenant, o: Owner) =>
  !o.password_link && o.state === 'Added' && !o.wants_link && !isThisSite(t) && ['Live', 'Waiting for address'].includes(t.status)

// Where the browser will not copy for us (an old browser, a page not on https), the link is
// shown instead, selected, to be copied by hand.
const shownLink = ref<string | null>(null)
const linkKey = (t: Tenant, o: Owner) => `${t.name}|${o.email}`
async function copyLink(t: Tenant, o: Owner) {
  try {
    await navigator.clipboard.writeText(o.password_link || '')
    toast.success(`Link copied. Send it to ${o.email} privately.`)
  } catch {
    shownLink.value = linkKey(t, o)
    await nextTick()
    const field = document.getElementById(`po-link-${linkKey(t, o)}`) as HTMLInputElement | null
    field?.focus()
    field?.select()
    toast.error('Could not copy it for you. The link is shown: copy it by hand.')
  }
}

// ---- Plans -----------------------------------------------------------------------------
// What each one opens is the server's list (primeos/plans.json), the website's too.
const planNames = computed<string[]>(() => (list.data?.plans || []).map((p: { name: string }) => p.name))
function planText(name: string) {
  const at = planNames.value.indexOf(name)
  if (at < 0) return 'Every screen is open. Choose a plan to open only what they pay for.'
  const adds = list.data.plans[at].adds.join(', ')
  return `${at ? `Everything in ${planNames.value[at - 1]}, and: ` : 'Opens: '}${adds}. Screens outside the plan close; nothing is deleted.`
}

// ---- New business ---------------------------------------------------------------------
const fresh = () => ({
  open: false,
  busy: false,
  error: '',
  business_name: '',
  address: '',
  addressTouched: false,
  abbr: '',
  abbrTouched: false,
  country: 'Sri Lanka',
  currency: 'LKR',
  plan: '',
  owners: [{ email: '', first_name: '' }],
})
const form = reactive(fresh())
// Where the business is decides what its books are kept in; it can ask for US dollars instead.
const places = createResource({ url: API + 'places' })
const homeCurrency = computed(() => places.data?.find((p: { country: string }) => p.country === form.country)?.currency || 'LKR')
const bookCurrencies = computed(() => [...new Set([homeCurrency.value, 'USD'])])
watch(
  () => form.country,
  () => (form.currency = homeCurrency.value),
)
function openNew(from?: { business_name?: string | null; email?: string; person?: string }) {
  Object.assign(form, fresh(), { open: true })
  if (!places.data) places.fetch()
  if (!from) return
  form.business_name = from.business_name || ''
  form.owners = [{ email: from.email || '', first_name: (from.person || '').split(' ')[0] }]
}

// ---- The lists: the businesses, who asked on the website, and what the nightly checks found
const tab = ref<'businesses' | 'enquiries' | 'support' | 'checks'>('businesses')
const newEnquiries = ref(0)
const failedChecks = ref(0)
const openTickets = ref(0)
const slug = (s: string) =>
  s
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[^a-z0-9]+/g, '')
    .slice(0, 30)
function shortName(s: string) {
  const words = s.match(/[A-Za-z0-9]+/g) || []
  const a = words.length > 1 ? words.map((w) => w[0]).join('') : (words[0] || '').slice(0, 3)
  return a.toUpperCase().replace(/^[0-9]+/, '').slice(0, 6)
}
watch(
  () => form.business_name,
  (name) => {
    if (!form.addressTouched) form.address = slug(name)
    if (!form.abbrTouched) form.abbr = shortName(name)
  },
)
const addressOk = computed(() => /^[a-z][a-z0-9-]{1,30}[a-z0-9]$/.test(form.address))
const abbrOk = computed(() => /^[A-Z][A-Z0-9]{1,5}$/.test(form.abbr))
const filledOwners = computed(() => form.owners.filter((o) => o.email.trim()))
const ownersOk = computed(
  () => filledOwners.value.length > 0 && filledOwners.value.every((o) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(o.email.trim())),
)
const formOk = computed(() => !!form.business_name.trim() && addressOk.value && abbrOk.value && ownersOk.value)

async function submitNew() {
  form.busy = true
  form.error = ''
  try {
    await call(API + 'request_tenant', {
      business_name: form.business_name,
      address: form.address,
      abbr: form.abbr,
      country: form.country,
      currency: form.currency,
      plan: form.plan,
      owners: filledOwners.value,
    })
    form.open = false
    toast.success(`${form.business_name} is being set up. It takes about 10 minutes.`)
    list.reload()
  } catch (e) {
    form.error = errorMessage(e)
  } finally {
    form.busy = false
  }
}

// ---- Add an owner ----------------------------------------------------------------------
// Two steps: who, then a plain statement of what adding them gives, to be agreed to. An owner
// holds every role in the business, so this is the widest thing the console can hand out.
const owner = reactive({
  open: false,
  busy: false,
  error: '',
  tenant: null as Tenant | null,
  email: '',
  first_name: '',
  step: 'who' as 'who' | 'sure',
})
function openOwner(t: Tenant) {
  Object.assign(owner, { open: true, busy: false, error: '', tenant: t, email: '', first_name: '', step: 'who' })
}
const ownerOk = computed(() => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(owner.email.trim()))
function nextOwnerStep() {
  if (owner.step === 'who') {
    owner.error = ''
    owner.step = 'sure'
  } else submitOwner()
}
async function submitOwner() {
  owner.busy = true
  owner.error = ''
  try {
    await call(API + 'add_owner', { tenant: owner.tenant!.name, email: owner.email, first_name: owner.first_name })
    owner.open = false
    toast.success('Owner added. Their set-password link will show here in a minute.')
    list.reload()
  } catch (e) {
    owner.error = errorMessage(e)
  } finally {
    owner.busy = false
  }
}

// A set-password link lets whoever holds it choose that owner's password. It is always asked
// for in so many words; for an owner who already has a password it is asked a second time, and
// the server refuses the request without that second yes.
const link = reactive({ open: false, busy: false, error: '', tenant: null as Tenant | null, owner: null as Owner | null, asked: false })
function openLink(t: Tenant, o: Owner) {
  Object.assign(link, { open: true, busy: false, error: '', tenant: t, owner: o, asked: false })
}
const linkOk = computed(() => !!link.owner && (!link.owner.has_password || link.asked))
async function submitLink() {
  if (!link.tenant || !link.owner) return
  link.busy = true
  link.error = ''
  try {
    await call(API + 'new_link', {
      tenant: link.tenant.name,
      email: link.owner.email,
      confirm_signed_in: link.owner.has_password && link.asked ? 1 : 0,
    })
    link.open = false
    toast.success('A new link is being made. It will show here in a minute.')
    list.reload()
  } catch (e) {
    link.error = errorMessage(e)
  } finally {
    link.busy = false
  }
}

// ---- Subscription ----------------------------------------------------------------------
// A note of what the business has subscribed to and the last day that is paid for. It does
// something by itself only where "suspend when it ends" is ticked.
const sub = reactive({
  open: false,
  busy: false,
  error: '',
  tenant: null as Tenant | null,
  plan: '',
  starts: '',
  until: '',
  auto: false,
  note: '',
  was: '',
})
// shut by a person, not by the date: a renewal alone does not open it again
const subStaysShut = computed(() => !!sub.tenant && sub.tenant.wanted === 'Suspended' && !sub.tenant.suspended_by_end)
function openSub(t: Tenant) {
  const s = t.subscription
  Object.assign(sub, {
    open: true,
    busy: false,
    error: '',
    tenant: t,
    plan: s?.plan || '',
    starts: s?.starts || '',
    until: s?.until || '',
    auto: s?.auto_suspend || false,
    note: s?.note || '',
    was: t.subscription_stamp,
  })
}
const subProblem = computed(() => {
  if (sub.starts && sub.until && sub.until < sub.starts) return 'The last day cannot be before the first.'
  if (sub.auto && !sub.until) return 'Give the last day, so there is a day to suspend it on.'
  return ''
})
function extend(months: number) {
  // from the last day that is paid for, or from today where that has passed or was never given
  const now = list.data?.today ? new Date(list.data.today + 'T00:00:00') : new Date()
  const last = sub.until ? new Date(sub.until + 'T00:00:00') : now
  const from = last > now ? last : now
  const day = from.getDate()
  const to = new Date(from.getFullYear(), from.getMonth() + months, 1)
  // 31 January and one month is the last day of February, not a day in March
  to.setDate(Math.min(day, new Date(to.getFullYear(), to.getMonth() + 1, 0).getDate()))
  const two = (n: number) => String(n).padStart(2, '0')
  sub.until = `${to.getFullYear()}-${two(to.getMonth() + 1)}-${two(to.getDate())}`
}
async function submitSub() {
  if (!sub.tenant || subProblem.value) return
  const t = sub.tenant
  sub.busy = true
  sub.error = ''
  try {
    const row = await call(API + 'set_subscription', {
      tenant: t.name,
      plan: sub.plan,
      starts: sub.starts,
      until: sub.until,
      auto_suspend: sub.auto ? 1 : 0,
      note: sub.note,
      was: sub.was,
    })
    sub.open = false
    toast.success(
      t.suspended_by_end && row?.wanted === 'Live' ? `Renewed. ${t.business_name} is coming back.` : 'Subscription saved.',
    )
    list.reload()
  } catch (e) {
    sub.error = errorMessage(e)
  } finally {
    sub.busy = false
  }
}
function subLeft(s: Subscription) {
  const d = s.days_left
  if (d == null) return 'No end date'
  if (d < 0) return `Ended ${when(s.until)}`
  if (d === 0) return 'Last day today'
  return d === 1 ? '1 day left' : `${d} days left`
}
function subTone(s: Subscription) {
  if (s.days_left == null) return 'bg-gray-100 text-gray-700'
  if (s.days_left < 0) return 'bg-red-100 text-red-800'
  return s.days_left <= 14 ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'
}

// ---- History: who did what -------------------------------------------------------------
const history = reactive({ open: false, loading: false, error: '', tenant: null as Tenant | null, rows: [] as Happening[] })
async function openHistory(t: Tenant | null) {
  Object.assign(history, { open: true, loading: true, error: '', tenant: t, rows: [] })
  try {
    history.rows = (await call(API + 'history', t ? { tenant: t.name } : { limit: 100 })) || []
  } catch (e) {
    history.error = errorMessage(e)
  } finally {
    history.loading = false
  }
}
function whenExactly(value: string) {
  const d = new Date(value.replace(' ', 'T'))
  return isNaN(d.getTime())
    ? value
    : d.toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function suspend(t: Tenant) {
  confirmAct({
    title: `Suspend ${t.business_name}?`,
    message: `Nobody will be able to sign in at ${t.site} until you bring it back. Its data is kept exactly as it is.`,
    confirmLabel: 'Suspend',
    danger: true,
    done: `${t.business_name} is being suspended.`,
    action: () => call(API + 'set_wanted', { tenant: t.name, wanted: 'Suspended' }),
    then: () => list.reload(),
  })
}
async function resume(t: Tenant) {
  if (await act(`${t.business_name} is coming back.`, () => call(API + 'set_wanted', { tenant: t.name, wanted: 'Live' }))) list.reload()
}
async function retry(t: Tenant) {
  if (await act('Trying again.', () => call(API + 'retry', { tenant: t.name }))) list.reload()
}
// A request can be taken back until its business has gone live. Nothing on the server is ever
// deleted from here: a site the server had already made stays there, empty.
const canWithdraw = (t: Tenant) => ['Requested', 'Failed', 'Waiting for address'].includes(t.status) && !t.set_up_on
function withdraw(t: Tenant) {
  confirmAct({
    title: `Withdraw ${t.business_name}?`,
    message: t.site_made
      ? `The request is taken off this list. The empty site already made for it stays on the server, and ${t.site} cannot be asked for again until that site is removed there by hand.`
      : 'The request is removed. No site has been made for it.',
    confirmLabel: 'Withdraw',
    danger: true,
    done: 'Request withdrawn.',
    action: () => call(API + 'withdraw', { tenant: t.name }),
    then: () => list.reload(),
  })
}
const isThisSite = (t: Tenant) => t.site === list.data?.this_site
const search = ref('')
const shown = computed(() => {
  const q = search.value.trim().toLowerCase()
  return q ? tenants.value.filter((t) => (t.business_name + ' ' + t.site).toLowerCase().includes(q)) : tenants.value
})
</script>

<template>
  <AppShell>
    <div class="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 class="po-page-title">Businesses</h2>
        <p class="po-page-sub !mb-0">Each business runs on its own site, with its own database, files and sign-ins.</p>
      </div>
      <div v-if="isAdmin" class="flex flex-wrap items-center gap-2">
        <button type="button" class="po-btn" @click="openHistory(null)">
          <span class="lucide-history mr-1.5 size-4" aria-hidden="true" />
          History
        </button>
        <button type="button" class="po-btn-primary" @click="openNew()">
          <span class="lucide-plus mr-1.5 size-4" aria-hidden="true" />
          New business
        </button>
      </div>
    </div>

    <div v-if="!isAdmin" class="po-empty" role="status">
      <span class="lucide-lock mb-2 size-8 text-gray-300" aria-hidden="true" />
      <div class="font-semibold" style="color: var(--po-ink)">You are signed in, but not as a platform admin.</div>
      <p class="mt-1 max-w-md text-sm text-gray-600">
        Only a platform admin can see the businesses or open a new one. Ask one to give your account the Platform Admin role.
      </p>
    </div>

    <div v-if="isAdmin" class="mb-5 flex flex-wrap gap-2" role="tablist" aria-label="Lists">
      <button
        v-for="t in [
          { key: 'businesses', label: 'Businesses' },
          { key: 'enquiries', label: 'Enquiries' },
          { key: 'support', label: 'Support' },
          { key: 'checks', label: 'Checks' },
        ] as const"
        :key="t.key"
        type="button"
        role="tab"
        :aria-selected="tab === t.key"
        :class="tab === t.key ? 'po-btn-primary' : 'po-btn'"
        @click="tab = t.key"
      >
        {{ t.label }}
        <span v-if="t.key === 'support' && openTickets" class="ml-2 rounded-full bg-amber-400 px-2 text-xs font-bold text-amber-950">
          {{ openTickets }}<span class="sr-only"> waiting for us</span>
        </span>
        <span v-if="t.key === 'enquiries' && newEnquiries" class="ml-2 rounded-full bg-amber-400 px-2 text-xs font-bold text-amber-950">
          {{ newEnquiries }}<span class="sr-only"> new</span>
        </span>
        <span v-if="t.key === 'checks' && failedChecks" class="ml-2 rounded-full bg-red-600 px-2 text-xs font-bold text-white">
          {{ failedChecks }}<span class="sr-only"> businesses with a failed check</span>
        </span>
      </button>
    </div>

    <PlatformEnquiries v-if="isAdmin" v-show="tab === 'enquiries'" @count="newEnquiries = $event" @open-business="openNew" />
    <PlatformSupport v-if="isAdmin" v-show="tab === 'support'" :shown="tab === 'support'" @count="openTickets = $event" />
    <PlatformChecks v-if="isAdmin" v-show="tab === 'checks'" :shown="tab === 'checks'" @failed="failedChecks = $event" />

    <div v-if="summary && tab === 'businesses'" class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-building-2" aria-hidden="true" /></span>
        <div class="po-kpi-label">Businesses</div>
        <div class="po-kpi-value">{{ summary.total }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-circle-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Live</div>
        <div class="po-kpi-value">{{ summary.live }}</div>
        <div v-if="summary.ending || summary.ended" class="po-kpi-hint">
          {{ [summary.ending && `${summary.ending} ending soon`, summary.ended && `${summary.ended} ended`].filter(Boolean).join(', ') }}
        </div>
      </div>
      <div class="po-kpi po-tone-amber">
        <span class="po-kpi-icon"><span class="lucide-loader" aria-hidden="true" /></span>
        <div class="po-kpi-label">Being set up</div>
        <div class="po-kpi-value">{{ summary.open }}</div>
        <div v-if="summary.failed" class="po-kpi-hint">{{ summary.failed }} failed</div>
      </div>
      <div class="po-kpi po-tone-sky">
        <span class="po-kpi-icon"><span class="lucide-users" aria-hidden="true" /></span>
        <div class="po-kpi-label">People who can sign in</div>
        <div class="po-kpi-value">{{ summary.people }}</div>
        <div v-if="summary.suspended" class="po-kpi-hint">{{ summary.suspended }} suspended</div>
      </div>
    </div>

    <!-- A re-read that fails keeps what is on screen: the note goes above the list, not in its place. -->
    <div v-if="isAdmin && list.error && list.data" class="po-alert mb-4" role="alert">
      Could not refresh the list just now: {{ errorMessage(list.error) }}. What is shown may be a minute old.
    </div>
    <template v-if="!isAdmin || tab !== 'businesses'" />
    <div v-else-if="list.loading && !list.data" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="list.error && !list.data" class="po-alert" role="alert">
      Could not load the businesses: {{ errorMessage(list.error) }}
      <button type="button" class="po-link ml-2" @click="list.reload()">Try again</button>
    </div>
    <div v-else-if="!tenants.length" class="po-empty">
      <span class="lucide-building-2 mb-2 size-8 text-gray-300" aria-hidden="true" />
      No businesses yet.
      <button type="button" class="po-btn-primary mt-3" @click="openNew()">Open the first one</button>
    </div>
    <template v-else>
      <div v-if="tenants.length > 6" class="mb-4 max-w-sm">
        <label for="po-biz-search" class="sr-only">Find a business</label>
        <input id="po-biz-search" v-model="search" type="search" class="po-input" placeholder="Find a business or address" />
      </div>
      <div class="grid gap-4 lg:grid-cols-2 2xl:grid-cols-3">
        <article v-for="t in shown" :key="t.name" class="po-card flex flex-col !p-0">
          <header class="flex items-start gap-3 p-4 pb-3">
            <span
              class="flex size-11 shrink-0 items-center justify-center rounded-xl text-sm font-bold text-white"
              style="background: var(--po-grad)"
              aria-hidden="true"
              >{{ initials(t.business_name) }}</span
            >
            <div class="min-w-0 flex-1">
              <h3 class="truncate text-[15px] font-semibold" style="color: var(--po-ink)">{{ t.business_name }}</h3>
              <a
                v-if="t.status === 'Live'"
                :href="`https://${t.site}/prime-os`"
                target="_blank"
                rel="noopener"
                class="po-link block truncate text-[13px]"
                >{{ t.site }}</a
              >
              <div v-else class="truncate text-[13px] text-gray-500">{{ t.site }}</div>
            </div>
            <span class="po-pill shrink-0" :class="tone[t.status]">{{ label(t) }}</span>
          </header>

          <!-- How far the setting up has got -->
          <div v-if="STEPS.includes(t.status as any) && t.status !== 'Live'" class="px-4 pb-3">
            <ol class="flex items-center gap-1.5" :aria-label="`Setting up: ${t.status}`">
              <li
                v-for="(s, i) in STEPS"
                :key="s"
                class="h-1.5 flex-1 rounded-full"
                :class="i <= STEPS.indexOf(t.status as any) ? 'bg-indigo-500' : 'bg-gray-200'"
              />
            </ol>
            <p class="mt-2 text-[13px] text-gray-600">{{ t.note }}</p>
            <p v-if="t.status === 'Waiting for address' && list.data?.server_ip" class="mt-1 text-[13px] text-gray-600">
              DNS: an A record for <strong>{{ t.site }}</strong> to <strong>{{ list.data.server_ip }}</strong>.
            </p>
          </div>
          <p v-else-if="t.status === 'Failed'" class="mx-4 mb-3 rounded-lg bg-red-50 px-3 py-2 text-[13px] text-red-800" role="alert">
            {{ t.note || 'The setting up failed.' }}
          </p>
          <p v-else-if="t.status === 'Suspended'" class="px-4 pb-3 text-[13px] text-gray-600">
            {{ t.suspended_by_list ? 'Switched off in your list of clients in Baza ERP. Switch it on there to bring it back. ' : t.suspended_by_end ? 'The subscription ended. ' : '' }}Nobody can sign in. The data is kept.
          </p>

          <dl v-if="t.status === 'Live' || t.status === 'Suspended'" class="grid grid-cols-3 gap-2 border-t px-4 py-3 text-[13px]" style="border-color: var(--po-line)">
            <div>
              <dt class="text-gray-500">People</dt>
              <dd class="font-semibold tabular-nums" style="color: var(--po-ink)">{{ t.users ?? '—' }}</dd>
            </div>
            <div>
              <dt class="text-gray-500">Last sign-in</dt>
              <dd class="font-semibold" style="color: var(--po-ink)">{{ when(t.last_seen) || '—' }}</dd>
            </div>
            <div>
              <dt class="text-gray-500">Since</dt>
              <dd class="font-semibold" style="color: var(--po-ink)">{{ when(t.set_up_on) || '—' }}</dd>
            </div>
          </dl>

          <section
            v-if="!isThisSite(t)"
            class="border-t px-4 py-3 text-[13px]"
            style="border-color: var(--po-line)"
            :aria-label="`Subscription of ${t.business_name}`"
          >
            <div class="mb-1.5 flex items-center justify-between">
              <h4 class="text-[12px] font-semibold uppercase tracking-wide text-gray-500">Subscription</h4>
              <button
                type="button"
                class="po-link"
                :aria-label="`${t.subscription ? 'Change' : 'Add'} the subscription of ${t.business_name}`"
                @click="openSub(t)"
              >
                {{ t.subscription ? 'Change' : 'Add' }}
              </button>
            </div>
            <p v-if="!t.subscription" class="text-gray-500">None written down.</p>
            <template v-else>
              <div class="flex items-center justify-between gap-2">
                <span class="min-w-0 truncate font-medium" style="color: var(--po-ink)">{{ t.subscription.plan || 'No plan named' }}</span>
                <span class="po-pill shrink-0" :class="subTone(t.subscription)">{{ subLeft(t.subscription) }}</span>
              </div>
              <p v-if="t.subscription.until && !t.subscription.ended" class="mt-0.5 text-gray-600">
                Until {{ when(t.subscription.until) }}{{ t.subscription.auto_suspend ? ', then suspended by itself' : '' }}
              </p>
              <p v-if="t.subscription.note" class="mt-0.5 break-words text-gray-600">{{ t.subscription.note }}</p>
            </template>
          </section>

          <section class="border-t px-4 py-3" style="border-color: var(--po-line)" :aria-label="`Owners of ${t.business_name}`">
            <div class="mb-1.5 flex items-center justify-between">
              <h4 class="text-[12px] font-semibold uppercase tracking-wide text-gray-500">Owners</h4>
              <button v-if="!isThisSite(t)" type="button" class="po-link text-[13px]" :aria-label="`Add owner to ${t.business_name}`" @click="openOwner(t)">
                Add owner
              </button>
            </div>
            <p v-if="!t.owners.length" class="text-[13px] text-gray-500">None noted here.</p>
            <ul class="space-y-2">
              <li v-for="o in t.owners" :key="o.email" class="text-[13px]">
                <div class="flex items-center justify-between gap-2">
                  <span class="min-w-0 truncate" style="color: var(--po-ink-2)">
                    <span v-if="o.first_name" class="font-medium">{{ o.first_name }} · </span>{{ o.email }}
                  </span>
                  <span v-if="o.state === 'Waiting'" class="shrink-0 text-gray-500">
                    {{ ['Live', 'Waiting for address'].includes(t.status) ? 'Being added' : 'Added once it is live' }}
                  </span>
                  <span v-else-if="o.wants_link" class="shrink-0 text-gray-500">Making a link</span>
                  <button
                    v-else-if="canAskLink(t, o)"
                    type="button"
                    class="po-link shrink-0"
                    :aria-label="`New password link for ${o.email}`"
                    @click="openLink(t, o)"
                  >
                    New password link
                  </button>
                </div>
                <p v-if="o.link_expired && !o.wants_link" class="mt-0.5 text-[12px] text-amber-700">The set-password link has run out.</p>
                <div v-if="o.password_link" class="mt-1 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    class="po-btn !min-h-[34px] !px-2.5 !py-1 text-[12.5px]"
                    :aria-label="`Copy set-password link for ${o.email}`"
                    @click="copyLink(t, o)"
                  >
                    <span class="lucide-copy mr-1.5 size-3.5" aria-hidden="true" />
                    Copy set-password link
                  </button>
                  <span class="text-[12px] text-gray-500">{{ linkLeft(o) }}</span>
                  <input
                    v-if="shownLink === linkKey(t, o)"
                    :id="`po-link-${linkKey(t, o)}`"
                    type="text"
                    readonly
                    class="po-input w-full !text-[12.5px]"
                    :value="o.password_link"
                    :aria-label="`Set-password link for ${o.email}`"
                    @focus="($event.target as HTMLInputElement).select()"
                  />
                </div>
              </li>
            </ul>
          </section>

          <footer v-if="!isThisSite(t)" class="mt-auto flex flex-wrap items-center gap-2 border-t px-4 py-3" style="border-color: var(--po-line)">
            <a v-if="t.status === 'Live'" :href="`https://${t.site}/prime-os`" target="_blank" rel="noopener" class="po-btn">
              <span class="lucide-external-link mr-1.5 size-4" aria-hidden="true" />
              Open
            </a>
            <button
              v-if="t.status === 'Live' && t.wanted === 'Live'"
              type="button"
              class="po-link-danger ml-auto text-[13px]"
              :aria-label="`Suspend ${t.business_name}`"
              @click="suspend(t)"
            >
              Suspend
            </button>
            <button
              v-if="t.status === 'Suspended' && t.wanted === 'Suspended' && t.suspended_by_end && !t.suspended_by_list"
              type="button"
              class="po-btn-success"
              :aria-label="`Renew ${t.business_name}`"
              @click="openSub(t)"
            >
              Renew
            </button>
            <button
              v-else-if="t.status === 'Suspended' && t.wanted === 'Suspended' && !t.suspended_by_list"
              type="button"
              class="po-btn-success"
              :aria-label="`Bring back ${t.business_name}`"
              @click="resume(t)"
            >
              Bring back
            </button>
            <button v-if="t.status === 'Failed'" type="button" class="po-btn-primary" :aria-label="`Try again to set up ${t.business_name}`" @click="retry(t)">
              Try again
            </button>
            <button type="button" class="po-link text-[13px]" :aria-label="`History of ${t.business_name}`" @click="openHistory(t)">History</button>
            <button
              v-if="canWithdraw(t)"
              type="button"
              class="po-link-danger ml-auto text-[13px]"
              :aria-label="`Withdraw ${t.business_name}`"
              @click="withdraw(t)"
            >
              Withdraw
            </button>
          </footer>
          <footer v-else class="mt-auto border-t px-4 py-3 text-[13px] text-gray-500" style="border-color: var(--po-line)">
            This is the platform's own site.
          </footer>
        </article>
      </div>
      <p v-if="!shown.length" class="po-empty">No business matches “{{ search }}”.</p>
    </template>

    <Dialog v-model="form.open" title="New business">
      <template #default>
        <p class="mb-4 text-sm text-gray-600">
          The business gets its own site and database. Nothing is shared with any other business.
        </p>
        <form class="space-y-4" novalidate @submit.prevent="formOk && !form.busy && submitNew()">
          <div>
            <label for="po-biz-name" class="po-label">Business name</label>
            <input id="po-biz-name" v-model="form.business_name" type="text" class="po-input" autocomplete="off" />
          </div>
          <div>
            <label for="po-biz-address" class="po-label">Address</label>
            <div class="flex items-center gap-2">
              <input
                id="po-biz-address"
                v-model="form.address"
                type="text"
                class="po-input"
                autocomplete="off"
                autocapitalize="none"
                spellcheck="false"
                :aria-invalid="!!form.address && !addressOk"
                aria-describedby="po-biz-address-help"
                @input="form.addressTouched = true"
              />
              <span class="shrink-0 text-sm text-gray-500">.{{ domain }}</span>
            </div>
            <p id="po-biz-address-help" class="po-help" :class="{ '!text-red-700': form.address && !addressOk }">
              3 to 32 small letters, digits or hyphens, starting with a letter. It cannot be changed later.
            </p>
          </div>
          <div>
            <label for="po-biz-abbr" class="po-label">Short name for the accounts</label>
            <input
              id="po-biz-abbr"
              v-model="form.abbr"
              type="text"
              class="po-input !w-32"
              autocomplete="off"
              :aria-invalid="!!form.abbr && !abbrOk"
              aria-describedby="po-biz-abbr-help"
              @input="((form.abbrTouched = true), (form.abbr = form.abbr.toUpperCase()))"
            />
            <p id="po-biz-abbr-help" class="po-help" :class="{ '!text-red-700': form.abbr && !abbrOk }">
              2 to 6 capital letters or digits. It is put after account names, e.g. “Cash - {{ form.abbr || 'AB' }}”.
            </p>
          </div>
          <div class="grid gap-4 sm:grid-cols-2">
            <div>
              <label for="po-biz-country" class="po-label">Country</label>
              <select id="po-biz-country" v-model="form.country" class="po-input">
                <option v-if="!places.data">{{ form.country }}</option>
                <option v-for="p in places.data || []" :key="p.country" :value="p.country">{{ p.country }}</option>
              </select>
            </div>
            <div>
              <label for="po-biz-currency" class="po-label">Books kept in</label>
              <select id="po-biz-currency" v-model="form.currency" class="po-input" aria-describedby="po-biz-currency-help">
                <option v-for="c in bookCurrencies" :key="c" :value="c">{{ c }}</option>
              </select>
              <p id="po-biz-currency-help" class="po-help">It cannot be changed once the accounts are in use.</p>
            </div>
          </div>
          <div>
            <label for="po-biz-plan" class="po-label">Plan</label>
            <select id="po-biz-plan" v-model="form.plan" class="po-input" aria-describedby="po-biz-plan-help">
              <option value="">No plan: everything is open</option>
              <option v-for="p in planNames" :key="p" :value="p">{{ p }}</option>
            </select>
            <p id="po-biz-plan-help" class="po-help">{{ planText(form.plan) }}</p>
          </div>
          <fieldset>
            <legend class="po-label">Owners</legend>
            <!-- on a phone the two fields stack, so the email has the whole width -->
            <div v-for="(o, i) in form.owners" :key="i" class="mb-3 flex flex-wrap items-center gap-2 sm:mb-2 sm:flex-nowrap">
              <input v-model="o.email" type="email" class="po-input w-full sm:w-auto sm:flex-1" placeholder="Email" :aria-label="`Owner ${i + 1} email`" autocomplete="off" />
              <input v-model="o.first_name" type="text" class="po-input min-w-0 flex-1 sm:!w-36 sm:flex-none" placeholder="First name" :aria-label="`Owner ${i + 1} first name`" autocomplete="off" />
              <button
                v-if="form.owners.length > 1"
                type="button"
                class="flex size-11 shrink-0 items-center justify-center rounded-lg text-gray-500 hover:bg-gray-100"
                :aria-label="`Remove owner ${i + 1}`"
                @click="form.owners.splice(i, 1)"
              >
                <span class="lucide-x size-4" aria-hidden="true" />
              </button>
            </div>
            <button type="button" class="po-link text-[13px]" @click="form.owners.push({ email: '', first_name: '' })">Add another owner</button>
            <p class="po-help">
              An owner can see and do everything in their own business. Each gets a link to choose their own password; no password is set here.
            </p>
          </fieldset>
          <p v-if="form.error" class="po-alert" role="alert">{{ form.error }}</p>
          <!-- so Enter in a field sets it up, as the button does -->
          <button type="submit" class="sr-only" tabindex="-1" aria-hidden="true">Set it up</button>
        </form>
      </template>
      <template #actions>
        <DialogActions confirm-label="Set it up" :busy="form.busy" :disabled="!formOk" @cancel="form.open = false" @confirm="submitNew" />
      </template>
    </Dialog>

    <Dialog v-model="owner.open" :title="owner.tenant ? `Add an owner to ${owner.tenant.business_name}` : 'Add an owner'">
      <template #default>
        <form v-if="owner.step === 'who'" class="space-y-4" novalidate @submit.prevent="ownerOk && nextOwnerStep()">
          <div>
            <label for="po-owner-email" class="po-label">Email</label>
            <input id="po-owner-email" v-model="owner.email" type="email" class="po-input" autocomplete="off" />
          </div>
          <div>
            <label for="po-owner-name" class="po-label">First name</label>
            <input id="po-owner-name" v-model="owner.first_name" type="text" class="po-input" autocomplete="off" />
          </div>
          <p class="po-help">They will be able to see and do everything in this business, and nothing in any other.</p>
          <button type="submit" class="sr-only" tabindex="-1" aria-hidden="true">Continue</button>
        </form>
        <div v-else class="space-y-3 text-sm" style="color: var(--po-ink-2)">
          <p>
            <strong>{{ owner.email.trim().toLowerCase() }}</strong> will be an owner of
            <strong>{{ owner.tenant?.business_name }}</strong
            >.
          </p>
          <ul class="list-disc space-y-1.5 pl-5">
            <li>An owner can see and change everything in the business: sales, money, staff and settings.</li>
            <li>If someone in the business already signs in with this email, that account is raised to an owner.</li>
            <li>A set-password link for them will show here. Send it only to them, privately.</li>
            <li>Your name, the time and this email are written in the history.</li>
          </ul>
          <p v-if="owner.error" class="po-alert" role="alert">{{ owner.error }}</p>
        </div>
      </template>
      <template #actions>
        <DialogActions
          :confirm-label="owner.step === 'who' ? 'Continue' : 'Yes, add as owner'"
          :cancel-label="owner.step === 'who' ? 'Cancel' : 'Back'"
          :busy="owner.busy"
          :disabled="!ownerOk"
          @cancel="owner.step === 'who' ? (owner.open = false) : (owner.step = 'who')"
          @confirm="nextOwnerStep"
        />
      </template>
    </Dialog>

    <Dialog v-model="link.open" title="New password link">
      <template #default>
        <div v-if="link.owner && link.tenant" class="space-y-3 text-sm" style="color: var(--po-ink-2)">
          <p>
            A new set-password link will be made for <strong>{{ link.owner.email }}</strong
            >, an owner of <strong>{{ link.tenant.business_name }}</strong
            >.
          </p>
          <ul class="list-disc space-y-1.5 pl-5">
            <li>Whoever opens the link chooses this owner's password and can then see and change everything in the business.</li>
            <li>Any earlier link stops working. The new one works for seven days.</li>
            <li>Send it only to this owner, privately. Your name and the time are written in the history.</li>
          </ul>
          <div v-if="link.owner.has_password" class="rounded-lg bg-amber-50 p-3 text-amber-900" role="alert">
            <p class="font-semibold">This owner already has a password.</p>
            <p class="mt-1">A new link lets its holder replace that password and sign in as them. Make one only because they asked you to.</p>
            <label class="mt-3 flex min-h-[44px] cursor-pointer items-center gap-2.5 font-medium">
              <input v-model="link.asked" type="checkbox" class="size-5 rounded border-amber-400" />
              {{ link.owner.email }} has asked me for a new link
            </label>
          </div>
          <p v-if="link.error" class="po-alert" role="alert">{{ link.error }}</p>
        </div>
      </template>
      <template #actions>
        <DialogActions confirm-label="Make the link" :busy="link.busy" :disabled="!linkOk" @cancel="link.open = false" @confirm="submitLink" />
      </template>
    </Dialog>

    <Dialog v-model="sub.open" :title="sub.tenant ? `Subscription of ${sub.tenant.business_name}` : 'Subscription'">
      <template #default>
        <form class="space-y-4" novalidate @submit.prevent="!subProblem && !sub.busy && submitSub()">
          <div>
            <label for="po-sub-plan" class="po-label">Plan</label>
            <select id="po-sub-plan" v-model="sub.plan" class="po-input" aria-describedby="po-sub-plan-help">
              <option value="">No plan: everything is open</option>
              <option v-if="sub.plan && !planNames.includes(sub.plan)" :value="sub.plan">{{ sub.plan }} (opens everything)</option>
              <option v-for="p in planNames" :key="p" :value="p">{{ p }}</option>
            </select>
            <p id="po-sub-plan-help" class="po-help">{{ planText(sub.plan) }}</p>
          </div>
          <div class="grid gap-4 sm:grid-cols-2">
            <div>
              <label for="po-sub-from" class="po-label">First day</label>
              <input id="po-sub-from" v-model="sub.starts" type="date" class="po-input" />
            </div>
            <div>
              <label for="po-sub-until" class="po-label">Last day paid for</label>
              <input id="po-sub-until" v-model="sub.until" type="date" class="po-input" :aria-invalid="!!subProblem" aria-describedby="po-sub-until-help" />
            </div>
          </div>
          <div class="flex flex-wrap items-center gap-2" role="group" aria-label="Move the last day on">
            <button type="button" class="po-btn" @click="extend(1)">+ 1 month</button>
            <button type="button" class="po-btn" @click="extend(3)">+ 3 months</button>
            <button type="button" class="po-btn" @click="extend(12)">+ 1 year</button>
          </div>
          <p id="po-sub-until-help" class="po-help" :class="{ '!text-red-700': subProblem }">
            {{ subProblem || 'Leave the last day empty if it has no end.' }}
          </p>
          <label class="flex min-h-[44px] cursor-pointer items-start gap-2.5 text-sm" style="color: var(--po-ink-2)">
            <input v-model="sub.auto" type="checkbox" class="mt-0.5 size-5 rounded border-gray-400" aria-describedby="po-sub-auto-help" />
            <span>
              <span class="font-medium" style="color: var(--po-ink)">Suspend it when the subscription ends</span>
              <span id="po-sub-auto-help" class="block text-gray-600">
                The day after the last day, nobody can sign in until you renew it here. The data is kept. Left unticked, the date is only a reminder to you.
              </span>
            </span>
          </label>
          <div>
            <label for="po-sub-note" class="po-label">Note</label>
            <textarea id="po-sub-note" v-model="sub.note" rows="2" maxlength="500" class="po-input" />
          </div>
          <p v-if="subStaysShut" class="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
            This business was suspended by a person. Saving here does not open it again: use Bring back on its card for that.
          </p>
          <p v-if="sub.error" class="po-alert" role="alert">{{ sub.error }}</p>
          <button type="submit" class="sr-only" tabindex="-1" aria-hidden="true">Save</button>
        </form>
      </template>
      <template #actions>
        <DialogActions confirm-label="Save" :busy="sub.busy" :disabled="!!subProblem" @cancel="sub.open = false" @confirm="submitSub" />
      </template>
    </Dialog>

    <Dialog v-model="history.open" :title="history.tenant ? `History of ${history.tenant.business_name}` : 'History'">
      <template #default>
        <p class="mb-3 text-sm text-gray-600">What platform admins have done here, newest first. It cannot be changed.</p>
        <div v-if="history.loading" class="text-sm text-gray-500" role="status">Loading…</div>
        <p v-else-if="history.error" class="po-alert" role="alert">{{ history.error }}</p>
        <p v-else-if="!history.rows.length" class="text-sm text-gray-500">Nothing has been written down yet.</p>
        <ol v-else class="max-h-[60vh] space-y-2.5 overflow-y-auto pr-1">
          <li v-for="(h, i) in history.rows" :key="i" class="rounded-lg border px-3 py-2 text-[13px]" style="border-color: var(--po-line)">
            <div class="font-semibold" style="color: var(--po-ink)">
              {{ h.action }}<span v-if="h.email" class="font-normal"> · {{ h.email }}</span>
            </div>
            <div class="mt-0.5 text-gray-600">
              <span v-if="!history.tenant">{{ h.business_name || h.tenant }} · </span>{{ h.by }} · {{ whenExactly(h.at) }}
            </div>
          </li>
        </ol>
      </template>
      <template #actions>
        <DialogActions cancel-label="Close" hide-confirm @cancel="history.open = false" />
      </template>
    </Dialog>
  </AppShell>
</template>
