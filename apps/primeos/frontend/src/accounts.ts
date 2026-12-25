import { computed, reactive, ref, watch } from 'vue'
import { call, toast } from 'frappe-ui'
import { addPapers } from './files'
import { activeCompany } from './companyStore'
import { errorMessage } from './docActions'
import { session } from './session'

// The Accounts department: whether this person has it here, and what its screens share (the
// company and dates in view, the entry that is open, the forms). The server decides who may see
// what on every call (accounts_desk/access.py); this only decides what is shown.

export interface AccountsCompany {
  name: string
  currency: string
}

export const accounts = reactive({
  user: null as string | null,
  loaded: false,
  on: false,
  companies: [] as AccountsCompany[],
  can: {} as Record<string, boolean>,
  error: '',
})

export const ask = (method: string, args: Record<string, any> = {}): Promise<any> => call(`primeos.accounts_desk.${method}`, args)

let asking: Promise<void> | null = null

export function loadAccounts(again = false): Promise<void> {
  const user = session.user
  if (accounts.user !== user) {
    // somebody else signed in on this tab: nothing of the last person's stays
    Object.assign(accounts, { user, loaded: false, on: false, companies: [], can: {}, error: '' })
    asking = null
    resetView()
  }
  if (!user || (accounts.loaded && !again)) return Promise.resolve()
  if (!asking) {
    asking = ask('api.context')
      .then((r: any) => {
        if (accounts.user !== user) return
        serverDay = r?.today || ''
        if (range.preset !== 'custom') setPreset(range.preset)
        Object.assign(accounts, { on: !!r?.on, companies: r?.companies || [], can: r?.can || {}, loaded: true, error: '' })
      })
      .catch((e: any) => {
        if (accounts.user === user) accounts.error = errorMessage(e)
      })
      .then(() => {
        if (accounts.user === user) asking = null
      })
  }
  return asking
}

// ---- the company and the days in view ---------------------------------------------------------

// A report is for one company. With "all companies" chosen, it is the first one the person has.
export const company = computed<string>({
  get: () =>
    accounts.companies.find((c) => c.name === activeCompany.value)?.name || accounts.companies[0]?.name || '',
  set: (name) => (activeCompany.value = name || null),
})
export const currency = computed(() => accounts.companies.find((c) => c.name === company.value)?.currency || '')

export function iso(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
// Today where the business is, as the server says it; the browser's own date only until it has.
let serverDay = ''
export const today = () => serverDay || iso(new Date())

export interface Year {
  name: string
  start: string
  end: string
}
export const years = ref<Year[]>([])

export const range = reactive({ preset: 'month', from: '', to: '' })
export const PRESETS = [
  { key: 'month', label: 'This month' },
  { key: 'last-month', label: 'Last month' },
  { key: 'quarter', label: 'Last 3 months' },
  { key: 'year', label: 'This financial year' },
  { key: 'last-year', label: 'Last financial year' },
  { key: 'custom', label: 'Dates of my own' },
]

export function setPreset(key: string) {
  range.preset = key
  const now = new Date(today() + 'T00:00:00')
  const y = now.getFullYear()
  const m = now.getMonth()
  const year = years.value.find((f) => f.start <= today() && f.end >= today())
  if (key === 'month') Object.assign(range, { from: iso(new Date(y, m, 1)), to: today() })
  if (key === 'last-month') Object.assign(range, { from: iso(new Date(y, m - 1, 1)), to: iso(new Date(y, m, 0)) })
  if (key === 'quarter') Object.assign(range, { from: iso(new Date(y, m - 2, 1)), to: today() })
  if (key === 'year') Object.assign(range, { from: year?.start || `${y}-01-01`, to: today() })
  if (key === 'last-year') {
    const before = years.value.find((f) => f.end < (year?.start || `${y}-01-01`))
    Object.assign(range, { from: before?.start || `${y - 1}-01-01`, to: before?.end || `${y - 1}-12-31` })
  }
}

function resetView() {
  years.value = []
  setPreset('month')
  opened.value = null
  journalForm.value = null
  paymentForm.value = null
  expenseForm.value = null
}

// ---- reading a report -------------------------------------------------------------------------

// Goes up each time something is posted, cancelled or matched, so every report on screen is read
// again and never shows the books as they were.
export const changed = ref(0)

export function useReport(method: string, args: () => Record<string, any> | null) {
  const state = reactive({ data: null as any, error: '', loading: false, load })
  let seq = 0
  async function load() {
    const mine = ++seq
    const given = args()
    if (!given) {
      Object.assign(state, { data: null, error: '', loading: false })
      return
    }
    state.loading = true
    state.error = ''
    try {
      const data = await ask(method, given)
      if (mine === seq) state.data = data
    } catch (e) {
      if (mine === seq) Object.assign(state, { data: null, error: errorMessage(e) })
    } finally {
      if (mine === seq) state.loading = false
    }
  }
  watch(
    () => JSON.stringify([args(), changed.value]),
    () => load(),
    { immediate: true },
  )
  return state
}

// ---- what is open on top ----------------------------------------------------------------------

export const opened = ref<{ type: string; no: string } | null>(null)
export const openEntry = (type: string, no: string) => (opened.value = { type, no })

export const journalForm = ref<{ name?: string; copy?: boolean; kind?: string } | null>(null)
export const paymentForm = ref<{ kind: string; party_type?: string; party?: string; account?: string } | null>(null)
export const expenseForm = ref<{ account?: string } | null>(null)

/** Something was posted, and the server has more to say about it: a budget it went past. */
export function tell(got: { warnings?: string[] }) {
  // after "it is posted", so that this one is on top
  for (const words of got.warnings || []) setTimeout(() => toast.warning(words, { duration: 12000 }), 300)
  return got
}

/** An entry is in the ledger: say so, then add its papers. It is posted from here on, so a photo
 * that will not go up must not look like an entry that failed: it opens, to add the photo again. */
export async function posted(got: { voucher_type: string; voucher_no: string; warnings?: string[] }, papers: File[] = []) {
  changed.value++
  toast.success(`${got.voucher_no} is posted.${papers.length ? ' Adding its photo…' : ''}`)
  tell(got)
  if (!papers.length) return
  const failed = await addPapers(got.voucher_type, got.voucher_no, papers)
  changed.value++
  if (failed.length < papers.length) toast.success(papers.length - failed.length === 1 ? 'Its photo is added.' : 'Its papers are added.')
  if (!failed.length) return
  toast.error(`${got.voucher_no} is posted, but ${failed.map((x) => x.name).join(', ')} could not be added: ${failed[0].why} Add it here again.`, { duration: 12000 })
  openEntry(got.voucher_type, got.voucher_no)
}

resetView()

// ---- words and figures --------------------------------------------------------------------------

export function money(value: any, digits = 2) {
  if (value === null || value === undefined || value === '') return ''
  const n = Number(value)
  // -0.00 is zero
  return (Math.abs(n) < 0.005 ? 0 : n).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}
/** Zero is left blank, as on a ledger page. */
export const amount = (value: any) => (Math.abs(Number(value || 0)) < 0.005 ? '' : money(value))

export function day(value: any) {
  if (!value) return ''
  const d = new Date(String(value).slice(0, 10) + 'T00:00:00')
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** An account without the company's letters at the end, which every account of it carries. */
export const short = (name: any) => String(name || '').replace(/ - [^-]+$/, '')

export const KINDS: Record<string, string> = {
  Receive: 'Received',
  Pay: 'Paid',
  'Internal Transfer': 'Moved',
}

export const STATUS_STYLE: Record<string, string> = {
  Posted: 'bg-green-100 text-green-700',
  Draft: 'bg-amber-100 text-amber-700',
  Cancelled: 'bg-gray-100 text-gray-700',
}

/** The general ledger, opened on one account (or everything under a heading), for these days. */
export function ledgerLink(query: Record<string, any>) {
  const q: Record<string, string> = {}
  for (const [k, v] of Object.entries(query)) if (v) q[k] = String(v)
  return { path: '/prime-os/accounts/general-ledger', query: q }
}

// ---- taking a table away -----------------------------------------------------------------------

function cell(value: any) {
  if (value === null || value === undefined) return ''
  if (typeof value === 'number') return String(value)
  let text = String(value)
  // a spreadsheet runs a cell that starts like a formula: text from outside must not
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

export function saveCsv(name: string, heads: string[], rows: any[][]) {
  const text = [heads, ...rows].map((r) => r.map(cell).join(',')).join('\r\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob(['\ufeff' + text], { type: 'text/csv;charset=utf-8' }))
  link.download = `${name.replace(/[^\w.-]+/g, '-')}.csv`
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

// ---- the sections ------------------------------------------------------------------------------

export interface Section {
  slug: string
  label: string
  says: string
  icon: string
}
export const SECTIONS: { title: string; items: Section[] }[] = [
  { title: 'Overview', items: [{ slug: '', label: 'Overview', says: '', icon: 'lucide-layout-dashboard' }] },
  {
    title: 'Money',
    items: [
      { slug: 'payments', label: 'Payments', says: 'Money received and paid, and what each one settled.', icon: 'lucide-arrow-left-right' },
      { slug: 'petty-cash', label: 'Petty cash', says: 'Small expenses, and counting the box.', icon: 'lucide-wallet' },
      { slug: 'bank-reconciliation', label: 'Bank reconciliation', says: 'Match the bank’s statement to the ledger.', icon: 'lucide-landmark' },
    ],
  },
  {
    title: 'Ledger',
    items: [
      { slug: 'journal-entries', label: 'Journal entries', says: 'Adjustments and opening balances, both sides shown.', icon: 'lucide-notebook-pen' },
      { slug: 'general-ledger', label: 'General ledger', says: 'Every line, by account, customer or supplier.', icon: 'lucide-book-open' },
      { slug: 'chart-of-accounts', label: 'Chart of accounts', says: 'All accounts and what each one holds.', icon: 'lucide-list-tree' },
    ],
  },
  {
    title: 'Statements',
    items: [
      { slug: 'trial-balance', label: 'Trial balance', says: 'Every account, debits against credits.', icon: 'lucide-scale' },
      { slug: 'profit-and-loss', label: 'Profit and loss', says: 'What was earned, spent and left over.', icon: 'lucide-trending-up' },
      { slug: 'balance-sheet', label: 'Balance sheet', says: 'What the business owns and owes on a day.', icon: 'lucide-layers' },
      { slug: 'budgets', label: 'Budgets', says: 'What may be spent this year, and how much is left.', icon: 'lucide-gauge' },
      { slug: 'cash-flow', label: 'Cash flow', says: 'Where the cash came from and went.', icon: 'lucide-waves' },
    ],
  },
  {
    title: 'Customers & suppliers',
    items: [
      { slug: 'customer-ageing', label: 'Customer ageing', says: 'Who owes us, and how late they are.', icon: 'lucide-user-round-check' },
      { slug: 'supplier-ageing', label: 'Supplier ageing', says: 'Whom we owe, and how late we are.', icon: 'lucide-truck' },
      { slug: 'statements', label: 'Statements', says: 'One customer’s or supplier’s account, to print or send.', icon: 'lucide-file-text' },
    ],
  },
  {
    title: 'Set-up',
    items: [
      { slug: 'fixed-assets', label: 'Fixed assets', says: 'What was bought to keep, and what it is worth now.', icon: 'lucide-building' },
      { slug: 'tax-rates', label: 'Tax rates', says: 'Taxes on sales and purchases, and their accounts.', icon: 'lucide-percent' },
      { slug: 'health-check', label: 'Health check', says: 'Is everything balanced and posted?', icon: 'lucide-heart-pulse' },
    ],
  },
]
export const sectionPath = (slug: string) => `/prime-os/accounts${slug ? '/' + slug : ''}`
