<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Dialog, toast } from 'frappe-ui'
import { accounts, ask, changed, company, currency, day, money, openEntry, range, saveCsv, short, useReport } from '../../accounts'
import AccountSelect from '../../components/accounts/AccountSelect.vue'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import DialogActions from '../../components/DialogActions.vue'
import { confirmAct } from '../../confirm'
import { act, errorMessage } from '../../docActions'

const banks = useReport('bank.bank_accounts', () => ({ company: company.value }))
const chosen = ref('')
watch(
  () => banks.data,
  (d) => {
    if (!d?.rows.some((b: any) => b.name === chosen.value)) chosen.value = d?.rows[0]?.name || ''
  },
)
const show = ref('open')
const report = useReport('bank.lines', () =>
  banks.data?.rows.some((b: any) => b.name === chosen.value)
    ? { bank_account: chosen.value, from_date: range.from, to_date: range.to, show: show.value }
    : null,
)
const d = computed(() => report.data)

// ---- a new bank account
const b = reactive({ open: false, busy: false, error: '', account: '', bank: '', account_name: '', number: '' })
function addBank() {
  const free = banks.data.free
  Object.assign(b, { open: true, busy: false, error: '', account: free.length === 1 ? free[0].name : '', bank: '', account_name: free.length === 1 ? free[0].account_name : '', number: '' })
}
async function saveBank() {
  b.busy = true
  b.error = ''
  try {
    const got = await ask('bank.add_bank_account', { company: company.value, account: b.account, bank: b.bank, account_name: b.account_name, bank_account_no: b.number })
    b.open = false
    chosen.value = got.name
    banks.load()
  } catch (e) {
    b.error = errorMessage(e)
  } finally {
    b.busy = false
  }
}

// ---- a statement
const u = reactive({ open: false, busy: false, error: '', name: '', text: '', first: 1, read: null as any })
function upload() {
  Object.assign(u, { open: true, busy: false, error: '', name: '', text: '', first: 1, read: null })
}
async function pick(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  if (file.size > 3_000_000) {
    u.error = 'That file is too large for a statement. Take a shorter period.'
    return
  }
  u.name = file.name
  u.text = await file.text()
  read()
}
async function read() {
  if (!u.text) return
  u.busy = true
  u.error = ''
  u.read = null
  try {
    u.read = await ask('bank.read_statement', { bank_account: chosen.value, text: u.text, day_first: u.first })
  } catch (e) {
    u.error = errorMessage(e)
  } finally {
    u.busy = false
  }
}
async function add() {
  u.busy = true
  u.error = ''
  try {
    const got = await ask('bank.add_statement', { bank_account: chosen.value, rows: u.read.rows })
    toast.success(`${got.added} lines added${got.already ? `, ${got.already} were here already` : ''}.`)
    const days = u.read.rows.map((r: any) => r.date).sort()
    // show the days that were just brought in
    if (days.length && (days[0] < range.from || days[days.length - 1] > range.to)) {
      Object.assign(range, { preset: 'custom', from: days[0] < range.from ? days[0] : range.from, to: days[days.length - 1] > range.to ? days[days.length - 1] : range.to })
    }
    u.open = false
    changed.value++
  } catch (e) {
    u.error = errorMessage(e)
  } finally {
    u.busy = false
  }
}

// ---- one line, matched
const line = ref<any>(null)
const picked = ref<string[]>([])
const postTo = ref('')
const working = ref(false)
const found = useReport('bank.matches', () => (line.value?.open ? { line: line.value.name } : null))
function openLine(r: any) {
  line.value = r
  picked.value = []
  postTo.value = ''
}
watch(
  () => found.data,
  (m) => {
    const exact = m?.rows.filter((r: any) => r.exact) || []
    if (exact.length === 1) picked.value = [exact[0].voucher_no]
  },
)
const chosenRows = computed(() => (found.data?.rows || []).filter((r: any) => picked.value.includes(r.voucher_no)))
const chosenSum = computed(() => chosenRows.value.reduce((s: number, r: any) => s + r.amount, 0))
async function run(done: string, action: () => Promise<any>) {
  if (working.value) return
  working.value = true
  const ok = await act(done, action)
  working.value = false
  if (ok) {
    line.value = null
    changed.value++
  }
}
const match = () =>
  run('Matched.', () => ask('bank.match', { line: line.value.name, vouchers: chosenRows.value.map((r: any) => ({ voucher_type: r.voucher_type, voucher_no: r.voucher_no })) }))
const post = () => run('Posted and matched.', () => ask('bank.post_line', { line: line.value.name, account: postTo.value }))
const undo = () => run('The match is undone.', () => ask('bank.unmatch', { line: line.value.name }))
function removeLine() {
  const name = line.value.name
  line.value = null
  confirmAct({
    title: 'Take this line out?',
    message: 'Use this for a line that should not have been brought in. If it was matched, the match is undone. The ledger does not change.',
    confirmLabel: 'Take it out',
    danger: true,
    done: 'The line is taken out.',
    action: () => ask('bank.remove_line', { line: name }),
    then: () => changed.value++,
  })
}
function csv() {
  saveCsv(
    `Bank lines ${chosen.value} ${d.value.from} ${d.value.to}`,
    ['Date', 'Description', 'Reference', `Amount (${d.value.currency})`, 'Left to match', 'Matched with'],
    d.value.rows.map((r: any) => [r.date, r.description, r.reference_number, r.amount, r.unallocated_amount, r.matched.map((m: any) => m.voucher_no).join(' ')]),
  )
}
</script>

<template>
  <div>
    <SectionHead title="Bank reconciliation" sub="Bring in the bank’s statement, then match each line to the entry in the ledger." csv print :from="range.from" :to="range.to" :no-export="!d?.rows.length" @csv="csv">
      <button v-if="accounts.can.bank_account && banks.data?.rows.length && banks.data?.free.length" type="button" class="po-btn" @click="addBank">Set up another account</button>
      <button v-if="accounts.can.statement && chosen" type="button" class="po-btn-primary" @click="upload">
        <span class="lucide-upload size-4" aria-hidden="true" />Bring in a statement
      </button>
    </SectionHead>
    <FilterBar>
      <div v-if="banks.data?.rows.length" class="acc-wide">
        <label class="po-label" for="acc-bank">Bank account</label>
        <select id="acc-bank" v-model="chosen" class="po-input">
          <option v-for="a in banks.data.rows" :key="a.name" :value="a.name">{{ a.name }}</option>
        </select>
      </div>
      <div v-if="banks.data?.rows.length" class="acc-wide">
        <label class="po-label" for="acc-show">Lines</label>
        <select id="acc-show" v-model="show" class="po-input">
          <option value="open">Not matched</option>
          <option value="done">Matched</option>
          <option value="all">All</option>
        </select>
      </div>
    </FilterBar>

    <ReportState :report="banks" :empty="!banks.data?.rows.length" :says="banks.data?.free.length ? 'No bank account is set up for this company yet.' : 'This company has no bank account in its books yet. Add one in the chart of accounts, under Bank Accounts, with the type Bank. Then set it up here.'">
      <template #empty>
        <button v-if="accounts.can.bank_account && banks.data?.free.length" type="button" class="po-btn-primary" @click="addBank">Set up a bank account</button>
        <router-link v-else-if="!banks.data?.free.length" class="po-btn" to="/prime-os/accounts/chart-of-accounts">Open the chart of accounts</router-link>
      </template>
      <ReportState :report="report">
        <div class="mb-4 acc-pair grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
          <div class="po-kpi" :class="d.open ? 'po-tone-amber' : 'po-tone-emerald'">
            <div class="po-kpi-label">Not matched</div>
            <div class="po-kpi-value">{{ d.open }}</div>
            <div class="po-kpi-hint">{{ money(d.open_amount) }}</div>
          </div>
          <div class="po-kpi po-tone-emerald"><div class="po-kpi-label">Matched</div><div class="po-kpi-value">{{ d.done }}</div></div>
          <div class="po-kpi po-tone-indigo">
            <div class="po-kpi-label">Our ledger</div>
            <div class="po-kpi-value">{{ money(d.ledger) }}</div>
            <div class="po-kpi-hint">on {{ day(d.to) }}</div>
          </div>
          <div class="po-kpi po-tone-sky">
            <div class="po-kpi-label">The bank should say</div>
            <div class="po-kpi-value">{{ money(d.expected) }}</div>
            <div class="po-kpi-hint">without what it has not cleared</div>
          </div>
        </div>
        <div v-if="!d.rows.length" class="po-empty">
          <p>{{ show === 'open' && d.done ? 'Every line in these dates is matched.' : 'No statement lines in these dates.' }}</p>
        </div>
        <table v-else class="po-table">
          <thead class="po-thead">
            <tr>
              <th class="px-4">What the bank says</th>
              <th class="px-4">Date</th>
              <th class="px-4">Reference</th>
              <th class="px-4 text-right">Amount</th>
              <th class="px-4">Ledger</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in d.rows" :key="r.name">
              <td class="px-4 py-2"><button type="button" class="acc-open font-semibold" @click="openLine(r)">{{ r.description || r.reference_number || r.name }}</button></td>
              <td class="whitespace-nowrap px-4 py-2">{{ day(r.date) }}</td>
              <td class="px-4 py-2" v-text="r.reference_number || ''" />
              <td class="acc-num px-4 py-2 font-semibold" :class="{ 'acc-neg': r.amount < 0 }">{{ money(r.amount) }}</td>
              <td class="px-4 py-2">
                <span class="po-pill" :class="r.open ? 'bg-amber-100 text-amber-700' : 'bg-green-100 text-green-700'">{{
                  !r.open ? 'Matched' : r.matched.length ? 'Partly matched' : 'Not matched'
                }}</span>
              </td>
            </tr>
          </tbody>
        </table>
        <details v-if="d.uncleared.length" class="po-card mt-4 p-4">
          <summary class="cursor-pointer text-sm font-semibold" style="color: var(--po-ink)">
            In our ledger, but not seen on the bank’s statement ({{ d.uncleared.length }})
          </summary>
          <button v-for="r in d.uncleared" :key="r.voucher_no" type="button" class="acc-line" @click="openEntry(r.voucher_type, r.voucher_no)">
            <span class="min-w-0 flex-1">
              <span class="block truncate font-semibold">{{ r.voucher_no }}</span>
              <span class="block truncate text-[12.5px]" style="color: var(--po-muted)">{{ day(r.date) }} · {{ short(r.against) }}<template v-if="r.reference"> · {{ r.reference }}</template></span>
            </span>
            <span class="font-semibold tabular-nums" :class="{ 'acc-neg': r.amount < 0 }">{{ money(r.amount) }}</span>
          </button>
        </details>
      </ReportState>
    </ReportState>

    <Dialog v-model="b.open" title="Set up a bank account">
      <template #default>
        <div class="space-y-4">
          <div>
            <label class="po-label" for="acc-b-ledger">Account in the books</label>
            <select id="acc-b-ledger" v-model="b.account" class="po-input">
              <option value="">Choose…</option>
              <option v-for="a in banks.data?.free" :key="a.name" :value="a.name">{{ a.account_name }}</option>
            </select>
          </div>
          <div>
            <label class="po-label" for="acc-b-bank">Bank</label>
            <input v-if="banks.data?.can_add_bank" id="acc-b-bank" v-model="b.bank" class="po-input" list="acc-banks" maxlength="120" />
            <select v-else id="acc-b-bank" v-model="b.bank" class="po-input">
              <option value="">Choose…</option>
              <option v-for="n in banks.data?.banks" :key="n" :value="n">{{ n }}</option>
            </select>
            <datalist id="acc-banks"><option v-for="n in banks.data?.banks" :key="n" :value="n" /></datalist>
            <p v-if="!banks.data?.can_add_bank && !banks.data?.banks.length" class="po-help">No bank is listed yet. The owner of the business adds the first one here.</p>
          </div>
          <div>
            <label class="po-label" for="acc-b-name">What you call it</label>
            <input id="acc-b-name" v-model="b.account_name" class="po-input" maxlength="100" />
          </div>
          <div>
            <label class="po-label" for="acc-b-number">Account number</label>
            <input id="acc-b-number" v-model="b.number" class="po-input" maxlength="30" />
          </div>
          <div v-if="b.error" class="acc-error" role="alert">{{ b.error }}</div>
        </div>
      </template>
      <template #actions>
        <DialogActions confirm-label="Set up" :busy="b.busy" :disabled="!b.account || !b.bank.trim() || !b.account_name.trim()" @cancel="b.open = false" @confirm="saveBank" />
      </template>
    </Dialog>

    <Dialog v-model="u.open" title="Bring in a statement" size="2xl">
      <template #default>
        <div class="space-y-4">
          <p class="text-sm" style="color: var(--po-ink-2)">
            Download the statement from your bank as a CSV file and choose it here. It needs a date column, and an amount or separate
            columns for money in and out. Nothing is added until you say so.
          </p>
          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label class="po-label" for="acc-u-file">File</label>
              <input id="acc-u-file" type="file" accept=".csv,.txt,text/csv" class="po-input" @change="pick" />
            </div>
            <div>
              <label class="po-label" for="acc-u-first">A date like 03/04 is</label>
              <select id="acc-u-first" v-model="u.first" class="po-input" @change="read">
                <option :value="1">3 April (day first)</option>
                <option :value="0">4 March (month first)</option>
              </select>
            </div>
          </div>
          <p v-if="u.busy" class="text-sm" role="status">Working…</p>
          <div v-if="u.error" class="acc-error" role="alert">{{ u.error }}</div>
          <template v-if="u.read">
            <p class="text-sm font-semibold" style="color: var(--po-ink)">
              {{ u.read.rows.length }} new lines<template v-if="u.read.already">, {{ u.read.already }} already here</template>
            </p>
            <div v-if="u.read.unread" class="acc-note">
              {{ u.read.unread === 1 ? 'One row' : `${u.read.unread} rows` }} could not be read and will be left out:
              <div v-for="p in u.read.problems" :key="p.line" class="truncate text-xs">Row {{ p.line }}: {{ p.text }}</div>
            </div>
            <div v-if="u.read.rows.length" class="max-h-72 overflow-y-auto rounded-xl border" style="border-color: var(--po-line)">
              <div v-for="(r, i) in u.read.rows.slice(0, 100)" :key="i" class="flex items-center gap-3 border-b px-3 py-2 text-sm last:border-0" style="border-color: var(--po-line)">
                <span class="min-w-0 flex-1"
                  ><span class="block truncate">{{ r.description || r.reference }}</span><span class="text-xs" style="color: var(--po-muted)">{{ day(r.date) }}</span></span
                >
                <span class="font-semibold tabular-nums" :class="{ 'acc-neg': r.amount < 0 }">{{ money(r.amount) }}</span>
              </div>
              <p v-if="u.read.rows.length > 100" class="p-3 text-xs">and {{ u.read.rows.length - 100 }} more</p>
            </div>
          </template>
        </div>
      </template>
      <template #actions>
        <DialogActions confirm-label="Add these lines" :busy="u.busy" :disabled="!u.read?.rows.length" @cancel="u.open = false" @confirm="add" />
      </template>
    </Dialog>

    <Dialog :model-value="!!line" title="A line from the bank" size="2xl" @update:model-value="(v: boolean) => !v && (line = null)">
      <template v-if="line" #default>
        <div class="mb-4 flex items-start justify-between gap-4 rounded-xl bg-gray-50 px-4 py-3 text-sm">
          <span class="min-w-0"><b class="block break-words" style="color: var(--po-ink)">{{ line.description }}</b>{{ day(line.date) }}<template v-if="line.reference_number"> · {{ line.reference_number }}</template></span>
          <b class="tabular-nums" :class="{ 'acc-neg': line.amount < 0 }">{{ money(line.amount) }}</b>
        </div>
        <template v-if="line.matched.length">
          <h3 class="po-section-title">Matched with</h3>
          <button v-for="m in line.matched" :key="m.voucher_no" type="button" class="acc-line" @click="((line = null), openEntry(m.voucher_type, m.voucher_no))">
            <span class="flex-1 font-semibold">{{ m.voucher_no }}</span><span class="tabular-nums">{{ money(m.amount) }}</span>
          </button>
        </template>
        <template v-if="line.open">
          <h3 class="po-section-title">Which entry is it?</h3>
          <ReportState :report="found">
            <p v-if="!found.data.rows.length" class="text-sm" style="color: var(--po-muted)">Nothing in the ledger looks like it.</p>
            <div class="max-h-64 overflow-y-auto">
              <label v-for="r in found.data.rows" :key="r.voucher_no" class="acc-line cursor-pointer hover:bg-gray-50">
                <input v-model="picked" type="checkbox" :value="r.voucher_no" class="size-4" />
                <span class="min-w-0 flex-1">
                  <span class="block truncate font-semibold">{{ r.voucher_no }}</span>
                  <span class="block truncate text-[12.5px]" style="color: var(--po-muted)">{{ [day(r.date), r.party, r.reference].filter(Boolean).join(' · ') }}</span>
                </span>
                <span v-if="r.exact" class="po-pill bg-green-100 text-green-700">Same amount</span>
                <span class="font-semibold tabular-nums">{{ money(r.amount) }}</span>
              </label>
            </div>
            <p v-if="picked.length" class="mt-2 text-[13px]" style="color: var(--po-muted)">
              {{ money(chosenSum) }} chosen of {{ money(found.data.left) }}
            </p>
          </ReportState>
          <div v-if="!line.matched.length && accounts.can.post" class="mt-4 border-t pt-4" style="border-color: var(--po-line)">
            <label class="po-label" for="acc-post-to">Not in the ledger yet, such as a bank charge or interest? Post it to</label>
            <div class="flex flex-wrap gap-2">
              <div class="min-w-0 flex-1"><AccountSelect v-model="postTo" input-id="acc-post-to" :company="company" :roots="['Expense', 'Income']" /></div>
              <button type="button" class="po-btn" :disabled="!postTo || working" @click="post">Post and match</button>
            </div>
          </div>
        </template>
      </template>
      <template #actions>
        <div v-if="line" class="flex flex-wrap justify-end gap-2">
          <button type="button" class="po-btn po-btn-text-danger" :disabled="working" @click="removeLine">Take the line out</button>
          <button v-if="line.matched.length" type="button" class="po-btn" :disabled="working" @click="undo">Undo the match</button>
          <button v-if="line.open" type="button" class="po-btn-primary" :disabled="!chosenRows.length || working" @click="match">{{ working ? 'Working…' : 'Match' }}</button>
        </div>
      </template>
    </Dialog>
  </div>
</template>
