<script setup lang="ts">
// Asking for leave, answering, and who is away (prime_os/leave.py, D64).
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { call } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import AttendanceDay from '../components/staff/AttendanceDay.vue'
import LeaveAnswers from '../components/staff/LeaveAnswers.vue'
import WhoIsAway from '../components/staff/WhoIsAway.vue'
import { confirmAct } from '../confirm'
import { act, errorMessage } from '../docActions'
import { countText, daysText, dayText, span, type Mine, type Request, type Seen } from '../leave'

const got = ref<Mine | null>(null)
const error = ref('')
async function load() {
  error.value = ''
  try {
    got.value = (await call('primeos.prime_os.leave.mine')) as Mine
    if (!form.type) form.type = types.value[0] || ''
  } catch (e) {
    error.value = errorMessage(e)
  }
}

const route = useRoute()
const router = useRouter()
const tabs = computed(() => [
  { key: 'mine', label: 'My leave', count: 0 },
  ...(got.value?.answers ? [{ key: 'answer', label: 'To answer', count: got.value.to_answer.length }] : []),
  { key: 'away', label: 'Who is away', count: 0 },
  ...(got.value?.answers ? [{ key: 'attendance', label: 'Attendance', count: 0 }] : []),
])
/** what the address asks for; else what waits for this person */
const tab = computed(() => {
  const asked = tabs.value.find((t) => t.key === route.query.tab)?.key
  return asked || (got.value?.to_answer.length || (got.value && !got.value.person && got.value.answers) ? 'answer' : 'mine')
})
// on a phone the row of tabs is wider than the screen
watch(tab, () => document.querySelector('.po-tabs [aria-pressed="true"]')?.scrollIntoView({ block: 'nearest', inline: 'center' }), { flush: 'post', immediate: true })
const show = (key: string) => router.replace({ query: { ...route.query, tab: key } })

// ---- asking
const form = reactive({ type: '', from: '', to: '', half: false, note: '', busy: false })
const seen = ref<Seen | null>(null)
const types = computed(() => [...new Set((got.value?.balances || []).map((b) => b.type)), ...(got.value?.unpaid || [])])
const oneDay = computed(() => !form.to || form.to === form.from)
watch(() => form.from, () => form.to && form.to < form.from && (form.to = ''))
let turn = 0
watch(
  () => [form.type, form.from, form.to, form.half && oneDay.value],
  async () => {
    const mine = ++turn
    seen.value = null
    if (!form.type || !form.from) return
    try {
      const found = (await call('primeos.prime_os.leave.count', asked())) as Seen
      if (mine === turn) seen.value = found
    } catch (e) {
      if (mine === turn) seen.value = { days: 0, left: null, off: [], away: [], problem: errorMessage(e) }
    }
  },
)
const asked = () => ({ leave_type: form.type, from_date: form.from, to_date: form.to || form.from, half_day: form.half && oneDay.value ? 1 : 0 })
async function send() {
  if (form.busy || !seen.value || seen.value.problem) return
  form.busy = true
  const ok = await act('Sent. You will hear in the bell.', () => call('primeos.prime_os.leave.ask', { ...asked(), note: form.note }))
  form.busy = false
  if (ok) Object.assign(form, { from: '', to: '', half: false, note: '' })
  await load()
}

function takeBack(r: Request) {
  confirmAct({
    title: r.docstatus ? 'Give this leave back?' : 'Take this request back?',
    message: r.docstatus ? `${span(r.from_date, r.to_date)} becomes working days again, and you keep the days.` : 'Nobody will answer it. You can ask again.',
    confirmLabel: r.docstatus ? 'Give it back' : 'Take it back',
    done: r.docstatus ? 'The days are yours again' : 'Taken back',
    action: () => call('primeos.prime_os.leave.withdraw', { name: r.name }),
    then: load,
  })
}
const STATES: Record<string, { text: string; tone: string }> = {
  Open: { text: 'Waiting for an answer', tone: 'bg-amber-100 text-amber-800' },
  Approved: { text: 'Approved', tone: 'bg-emerald-100 text-emerald-800' },
  Rejected: { text: 'Not approved', tone: 'bg-red-100 text-red-700' },
  Cancelled: { text: 'Called off', tone: 'bg-gray-100 text-gray-700' },
}
const month = computed(() => Object.entries(got.value?.month || {}).map(([s, n]) => `${n} ${{ Present: 'here', 'Work From Home': 'at home', 'Half Day': 'half', Absent: 'absent', 'On Leave': 'on leave' }[s] || s}`).join(' · '))
load()
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Leave</h2>
        <p class="po-page-sub">Ask for days off, and see who is away.</p>
      </div>
    </div>
    <div v-if="error" class="po-alert mb-4" role="alert">{{ error }} <button type="button" class="po-link min-h-11" @click="load">Try again</button></div>
    <p v-if="!got && !error" class="text-sm text-gray-500">Loading…</p>

    <template v-if="got">
      <div class="po-tabs mb-5" role="group" aria-label="Leave">
        <button v-for="t in tabs" :key="t.key" type="button" class="po-tab" :class="{ 'po-tab-active': tab === t.key }" :aria-pressed="tab === t.key" @click="show(t.key)">{{ t.label }}<span v-if="t.count" class="po-tab-count">{{ t.count }}</span></button>
      </div>

      <template v-if="tab === 'mine'">
        <div v-if="!got.person" class="po-empty"><span>Your sign-in is not joined to a staff record yet, so there is no leave to show.</span>
          <span v-if="got.hr">Under HR, choose the person and “Sign-in”.</span><span v-else>Ask HR to join it.</span></div>
        <div v-else class="po-leave">
          <form class="po-card grid content-start gap-4 p-5" @submit.prevent="send">
            <h3 class="text-lg font-extrabold text-gray-900">Ask for leave</h3>
            <fieldset><legend class="po-label">What kind?</legend>
              <div class="po-meet-chips"><button v-for="t in types" :key="t" type="button" class="po-chip" :aria-pressed="form.type === t" @click="form.type = t">{{ t }}</button></div>
              <p v-if="!got.balances?.length" class="mt-2 text-sm text-gray-600">HR has not entered your days for this year yet. Until then, only unpaid leave can be asked for.</p></fieldset>
            <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div><label class="po-label" for="lv-from">First day off</label><input id="lv-from" v-model="form.from" class="po-input" type="date" required :min="got.first" :max="got.last" /></div>
              <div><label class="po-label" for="lv-to">Last day off</label><input id="lv-to" v-model="form.to" class="po-input" type="date" :min="form.from || got.first" :max="got.last" /><p class="mt-1 text-sm text-gray-600">Empty for one day.</p></div>
            </div>
            <label v-if="form.from && oneDay" class="flex min-h-11 items-center gap-3 text-gray-800"><input v-model="form.half" type="checkbox" class="size-5" /> Only half of that day</label>
            <div><label class="po-label" for="lv-note">A word about it (optional)</label><textarea id="lv-note" v-model="form.note" class="po-input" rows="2" maxlength="500" /><p class="mt-1 text-sm text-gray-600">Seen only by {{ got.approver ? `${got.approver} and HR` : 'HR' }}.</p></div>
            <div aria-live="polite">
              <p v-if="seen?.problem" class="font-semibold text-red-700">{{ seen.problem }}</p>
              <template v-else-if="seen"><p class="font-semibold text-gray-900">{{ countText(seen, form.type) }}</p>
                <p v-if="seen.away.length" class="mt-1 text-sm text-amber-800">Away in those days too: {{ seen.away.join(', ') }}.</p></template>
            </div>
            <button type="submit" class="po-btn-primary min-h-11 justify-self-start" :disabled="form.busy || !seen || !!seen.problem">{{ form.busy ? 'Sending…' : `Send to ${got.approver || 'HR'}` }}</button>
          </form>

          <div class="grid content-start gap-4">
            <section v-if="got.balances?.length" class="po-card p-5" aria-label="My days">
              <h3 class="mb-3 text-lg font-extrabold text-gray-900">My days</h3>
              <ul class="grid gap-4"><li v-for="b in got.balances" :key="b.type + b.from_date">
                <div class="flex items-baseline justify-between gap-3"><span class="font-semibold text-gray-800">{{ b.type }}<small v-if="b.from_date > got.today" class="font-normal text-gray-600"> from {{ dayText(b.from_date) }}</small></span><span class="text-gray-600"><strong class="text-xl font-extrabold text-gray-900">{{ b.left }}</strong> of {{ b.given }} left</span></div>
                <div class="po-leave-bar" aria-hidden="true"><i v-if="b.taken" class="po-leave-taken" :style="{ flexGrow: b.taken }" /><i v-if="b.waiting" class="po-leave-waits" :style="{ flexGrow: b.waiting }" /><i v-if="b.left > 0" :style="{ flexGrow: Math.max(b.left, 0) }" /></div>
                <p class="text-sm text-gray-600">{{ b.taken }} taken or approved<template v-if="b.waiting">, {{ b.waiting }} waiting</template></p></li></ul>
            </section>
            <section v-if="got.holidays?.length || month" class="po-card p-5 text-gray-700">
              <template v-if="got.holidays?.length"><h3 class="mb-2 text-lg font-extrabold text-gray-900">Next holidays</h3>
                <ul class="grid gap-1"><li v-for="h in got.holidays" :key="h.day" class="flex justify-between gap-3"><span>{{ h.what }}</span><span class="whitespace-nowrap font-semibold">{{ dayText(h.day, true) }}</span></li></ul></template>
              <p v-if="month" class="text-sm text-gray-600" :class="{ 'mt-3': got.holidays?.length }">My attendance this month: {{ month }}</p>
            </section>
          </div>

          <section class="po-leave-wide" aria-label="My requests">
            <h3 class="mb-3 text-lg font-extrabold text-gray-900">My requests</h3>
            <p v-if="!got.requests?.length" class="po-empty">You have not asked for leave yet.</p>
            <ul class="grid gap-3"><li v-for="r in got.requests" :key="r.name" class="po-card flex flex-wrap items-center justify-between gap-3 p-4">
              <div class="min-w-0"><strong class="text-gray-900">{{ span(r.from_date, r.to_date) }}</strong><span class="text-gray-600"> · {{ daysText(r.days) }} · {{ r.type }}</span>
                <p v-if="r.answer" class="text-sm text-gray-700">{{ r.answered_by }}: “{{ r.answer }}”</p><p v-else-if="r.answered_by && r.docstatus === 1" class="text-sm text-gray-600">Answered by {{ r.answered_by }}</p></div>
              <div class="flex flex-wrap items-center gap-2"><span class="po-pill" :class="STATES[r.status]?.tone">{{ STATES[r.status]?.text || r.status }}</span>
                <button v-if="r.can_withdraw" type="button" class="po-btn min-h-11" @click="takeBack(r)">{{ r.docstatus ? 'Give it back' : 'Take it back' }}</button></div>
            </li></ul>
          </section>
        </div>
      </template>

      <LeaveAnswers v-else-if="tab === 'answer'" :rows="got.to_answer" @done="load" />
      <WhoIsAway v-else-if="tab === 'away'" :rows="got.away" :today="got.today" @done="load" />
      <AttendanceDay v-else />
    </template>
  </AppShell>
</template>
