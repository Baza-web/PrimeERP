<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Dialog, toast } from 'frappe-ui'
import { accounts, ask, changed, company, currency, journalForm, money, tell, today } from '../../accounts'
import { errorMessage } from '../../docActions'
import { projectName } from '../../projectNames'
import LinkField from '../LinkField.vue'
import AccountSelect, { accountRow } from './AccountSelect.vue'

// A journal entry: what was debited, what was credited, and why. It can be posted at once or
// kept as a draft; either way ERPNext wants both sides to be the same.
interface Line {
  id: number
  account: string
  party_type: string
  party: string | null
  debit: string | number
  credit: string | number
  remark: string | null
  project?: string | null // kept from the entry this one copies
}
const KINDS = [
  { value: 'Journal Entry', label: 'Adjustment', says: 'Any correction or entry between accounts.' },
  { value: 'Opening Entry', label: 'Opening balances', says: 'What each account held when the books began here. The other side is the temporary opening account.' },
  { value: 'Contra Entry', label: 'Between cash and bank', says: 'Money banked or drawn.' },
  { value: 'Bank Entry', label: 'Bank', says: 'Money in or out of a bank account; needs its number.' },
  { value: 'Cash Entry', label: 'Cash', says: 'Money in or out of a cash box.' },
  { value: 'Write Off Entry', label: 'Write-off', says: 'An amount that will not be received or paid.' },
]
let nextId = 1
const blank = (): Line => ({ id: nextId++, account: '', party_type: '', party: null, debit: '', credit: '', remark: null })
const busy = ref('')
const loading = ref(false)
const error = ref('')
const f = reactive({
  name: '',
  modified: '',
  company: '',
  kind: 'Journal Entry',
  date: today(),
  remark: '',
  reference: '',
  lines: [] as Line[],
})
const show = computed({ get: () => !!journalForm.value, set: (v) => !v && !busy.value && (journalForm.value = null) })

watch(journalForm, async (open) => {
  if (!open) return
  error.value = ''
  Object.assign(f, {
    name: '',
    modified: '',
    company: company.value,
    kind: open.kind || 'Journal Entry',
    date: today(),
    remark: '',
    reference: '',
    lines: [blank(), blank()],
  })
  if (!open.name) return
  loading.value = true
  try {
    const d = await ask('entries.journal_draft', { name: open.name })
    if (journalForm.value !== open) return
    Object.assign(f, {
      name: open.copy ? '' : d.name,
      modified: open.copy ? '' : d.modified,
      company: d.company,
      kind: KINDS.some((k) => k.value === d.kind) ? d.kind : 'Journal Entry',
      date: open.copy ? today() : d.posting_date,
      remark: d.remark || '',
      reference: open.copy ? '' : d.reference_no || '',
      lines: d.lines.map((l: any) => ({ ...blank(), ...l, party_type: l.party_type || '', debit: l.debit || '', credit: l.credit || '' })),
    })
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
})

const sum = (side: 'debit' | 'credit') => Math.round(f.lines.reduce((s, l) => s + Number(l[side] || 0), 0) * 100) / 100
const debit = computed(() => sum('debit'))
const credit = computed(() => sum('credit'))
const off = computed(() => Math.round((debit.value - credit.value) * 100) / 100)

// An account that is owed by, or owed to, somebody needs to say whom.
function needs(l: Line) {
  const type = accountRow(f.company, l.account)?.account_type
  return type === 'Receivable' ? 'Customer' : type === 'Payable' ? 'Supplier' : ''
}
function setAccount(l: Line, name: string) {
  l.account = name
  const side = needs(l)
  if (side !== l.party_type) Object.assign(l, { party_type: side, party: null })
}
function add() {
  const l = blank()
  // the new line takes what is missing, which is nearly always what it is for
  if (off.value > 0) l.credit = off.value
  if (off.value < 0) l.debit = -off.value
  f.lines.push(l)
}
const used = computed(() => f.lines.filter((l) => l.account || Number(l.debit) || Number(l.credit)))
const problem = computed(() => {
  if (used.value.length < 2) return 'Fill at least two lines: what was debited, and what was credited.'
  const bare = used.value.find((l) => !l.account || (!Number(l.debit) && !Number(l.credit)))
  if (bare) return 'Each line needs an account and an amount.'
  if (used.value.some((l) => Number(l.debit) && Number(l.credit))) return 'A line is either a debit or a credit, not both.'
  const nobody = used.value.find((l) => needs(l) && !l.party)
  if (nobody) return `Say which ${needs(nobody).toLowerCase()} each such line is for.`
  if (!f.date || f.date > today()) return 'Give the day of the entry (not in the future).'
  if (f.kind === 'Bank Entry' && !f.reference.trim()) return 'Give the transfer or cheque number.'
  return ''
})

async function save(post: boolean) {
  if (busy.value || problem.value) return
  busy.value = post ? 'post' : 'draft'
  error.value = ''
  try {
    const got = await ask('entries.save_journal', {
      company: f.company,
      posting_date: f.date,
      kind: f.kind,
      remark: f.remark,
      reference_no: f.reference.trim() || null,
      name: f.name || null,
      modified: f.modified || null,
      post: post ? 1 : 0,
      lines: used.value.map(({ account, party_type, party, debit, credit, remark, project }) => ({
        account,
        party_type: party ? party_type : null,
        party,
        debit: Number(debit || 0),
        credit: Number(credit || 0),
        remark,
        project,
      })),
    })
    toast.success(post ? `${got.voucher_no} is posted.` : `${got.voucher_no} is kept as a draft.`)
    tell(got)
    journalForm.value = null
    changed.value++
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <Dialog v-model="show" :title="f.name ? `Edit ${f.name}` : 'New journal entry'" size="4xl">
    <template #default>
      <p v-if="loading" class="text-sm" role="status">Loading…</p>
      <div v-else class="space-y-4">
        <p class="text-[13px]" style="color: var(--po-muted)">
          {{ f.company }}, in {{ currency }}. {{ KINDS.find((k) => k.value === f.kind)?.says }}
        </p>
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label class="po-label" for="acc-je-kind">Kind</label>
            <select id="acc-je-kind" v-model="f.kind" class="po-input">
              <option v-for="k in KINDS" :key="k.value" :value="k.value">{{ k.label }}</option>
            </select>
          </div>
          <div>
            <label class="po-label" for="acc-je-date">Date</label>
            <input id="acc-je-date" v-model="f.date" type="date" :max="today()" class="po-input" />
          </div>
          <div>
            <label class="po-label" for="acc-je-ref">Reference number</label>
            <input id="acc-je-ref" v-model="f.reference" class="po-input" maxlength="140" />
          </div>
          <div class="sm:col-span-3">
            <label class="po-label" for="acc-je-remark">What it is for</label>
            <input id="acc-je-remark" v-model="f.remark" class="po-input" maxlength="1000" />
          </div>
        </div>

        <div>
          <div class="acc-jline acc-jhead !mb-1">
            <span class="po-label">Account</span><span class="po-label">Debit</span><span class="po-label">Credit</span><span />
          </div>
          <div v-for="(l, i) in f.lines" :key="l.id" class="acc-jline">
            <div class="space-y-2">
              <AccountSelect
                :model-value="l.account"
                :company="f.company"
                :label="`Account on line ${i + 1}`"
                @update:model-value="setAccount(l, $event)"
              />
              <LinkField v-if="needs(l)" v-model="l.party" :doctype="needs(l)" :placeholder="`Which ${needs(l).toLowerCase()}?`" />
              <p v-if="l.project" class="mt-1 text-xs" style="color: var(--po-muted)">For {{ projectName(l.project) }}</p>
            </div>
            <input
              v-model="l.debit"
              type="number"
              min="0"
              step="0.01"
              inputmode="decimal"
              class="po-input text-right"
              placeholder="Debit"
              :aria-label="`Debit on line ${i + 1}`"
            />
            <input
              v-model="l.credit"
              type="number"
              min="0"
              step="0.01"
              inputmode="decimal"
              class="po-input text-right"
              placeholder="Credit"
              :aria-label="`Credit on line ${i + 1}`"
            />
            <button
              type="button"
              class="acc-x"
              :disabled="f.lines.length <= 2"
              :class="{ 'opacity-40': f.lines.length <= 2 }"
              :aria-label="`Remove line ${i + 1}`"
              @click="f.lines.splice(i, 1)"
            >
              <span class="lucide-x size-4" aria-hidden="true" />
            </button>
          </div>
          <button type="button" class="po-btn" @click="add"><span class="lucide-plus size-4" aria-hidden="true" />Add a line</button>
        </div>

        <div class="flex flex-wrap items-center gap-x-6 gap-y-1 rounded-xl bg-gray-50 px-4 py-3 text-sm tabular-nums" aria-live="polite">
          <span>Debits <b>{{ money(debit) }}</b></span>
          <span>Credits <b>{{ money(credit) }}</b></span>
          <span v-if="off" class="acc-neg font-semibold">{{ money(Math.abs(off)) }} still to {{ off > 0 ? 'credit' : 'debit' }}</span>
          <span v-else-if="debit" class="font-semibold text-green-700">Both sides are the same</span>
        </div>
        <div v-if="error" class="acc-error" role="alert">{{ error }}</div>
        <p v-else-if="problem" class="text-[13px]" style="color: var(--po-muted)">{{ problem }}</p>
      </div>
    </template>
    <template #actions>
      <div class="flex flex-wrap justify-end gap-2">
        <button type="button" class="po-btn" :disabled="!!busy" @click="show = false">Cancel</button>
        <button type="button" class="po-btn" :disabled="!!busy || !!problem || !!off" @click="save(false)">
          {{ busy === 'draft' ? 'Saving…' : 'Keep as draft' }}
        </button>
        <button
          v-if="accounts.can.post"
          type="button"
          class="po-btn-primary"
          :disabled="!!busy || !!problem || !!off"
          @click="save(true)"
        >
          {{ busy === 'post' ? 'Posting…' : 'Post' }}
        </button>
      </div>
    </template>
  </Dialog>
</template>
