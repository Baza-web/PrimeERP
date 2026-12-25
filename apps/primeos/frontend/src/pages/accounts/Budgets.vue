<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Dialog, toast } from 'frappe-ui'
import { useRouter } from 'vue-router'
import { accounts, ask, changed, company, currency, ledgerLink, money, saveCsv, short, useReport, years } from '../../accounts'
import AccountSelect from '../../components/accounts/AccountSelect.vue'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import DialogActions from '../../components/DialogActions.vue'
import { errorMessage } from '../../docActions'

// What may be spent on each kind of expense in a year, against what the ledger says was spent.
interface Row {
  budget: string
  account: string
  account_name: string
  project: string | null
  on: string
  amount: number
  spent: number
  left: number
  used: number | null
  action: string
}
const router = useRouter()
const year = ref('')
const report = useReport('budgets.budgets', () => ({ company: company.value, year: year.value || null }))
const d = computed(() => report.data)
const rows = computed<Row[]>(() => d.value?.rows || [])
watch(d, (got) => got && !year.value && (year.value = got.year.name))

// Money goes out unevenly, so being a little ahead of the calendar says nothing; well ahead does.
function look(r: Row) {
  if (r.left < 0) return { tone: '#be123c', pill: 'bg-red-100 text-red-700', says: 'Over' }
  if ((r.used || 0) > d.value.gone + 10) return { tone: '#b45309', pill: 'bg-amber-100 text-amber-800', says: 'Ahead of the year' }
  return { tone: '#0f766e', pill: 'bg-green-100 text-green-700', says: 'Within' }
}
// a small budget passed many times over says nothing as an exact figure
const percent = (n: number) => (n > 999 ? 'Over 999%' : `${Math.round(n)}%`)
const over = computed(() => rows.value.filter((r) => r.left < 0).length)
const open = (r: { account: string; project?: string | null }) =>
  router.push(ledgerLink({ account: r.account, from: d.value.year.start, to: d.value.year.end }))

const f = reactive({
  open: false, busy: false, error: '', budget: '', name: '', account: '', project: '', amount: '' as string | number, action: 'Warn', removing: false,
})
const projects = ref<{ name: string; project_name: string }[]>([])
const before = ref<{ year: string; spent: number } | null>(null)
function edit(r?: Partial<Row>) {
  Object.assign(f, {
    open: true, busy: false, error: '', removing: false,
    budget: r?.budget || '', name: r?.budget ? r.account_name + (r.on ? ` · ${r.on}` : '') : '', account: r?.account || '', project: r?.project || '',
    amount: r?.budget ? r.amount : '', action: r?.action === 'Stop' ? 'Stop' : 'Warn',
  })
  if (!r?.budget) ask('budgets.projects', { company: company.value }).then((got) => (projects.value = got)).catch(() => (projects.value = []))
}
watch(
  () => [f.open, f.account, f.project],
  async () => {
    before.value = null
    if (!f.open || !f.account || !year.value) return
    const asked = f.account + f.project
    const got = await ask('budgets.last_year', { company: company.value, account: f.account, year: year.value, project: f.project || null, budget: f.budget || null }).catch(() => null)
    if (asked === f.account + f.project) before.value = got
  },
)
const ready = computed(() => !!f.account && Number(f.amount) > 0)
async function save(remove = false) {
  if (f.busy || (!remove && !ready.value)) return
  f.busy = true
  f.error = ''
  try {
    await ask('budgets.set_budget', {
      company: company.value, year: year.value, account: f.account, amount: remove ? 0 : Number(f.amount),
      project: f.project || null, action: f.action, budget: f.budget || null,
    })
    toast.success(remove ? 'The budget is taken away.' : 'The budget is set.')
    f.open = false
    changed.value++
  } catch (e) {
    f.error = errorMessage(e)
  } finally {
    f.busy = false
  }
}
function csv() {
  saveCsv(
    `Budgets ${company.value} ${year.value}`,
    ['Account', 'For', `Budget (${currency.value})`, 'Spent', 'Left', 'Used %'],
    rows.value.map((r) => [r.account, r.on || 'Whole company', r.amount, r.spent, r.left, r.used]),
  )
}
</script>

<template>
  <div>
    <SectionHead title="Budgets" sub="What may be spent in a year, and how much of it is left." csv print :from="d?.year.start" :to="d?.year.end" :no-export="!rows.length" @csv="csv">
      <button v-if="accounts.can.budget" type="button" class="po-btn-primary" @click="edit()">
        <span class="lucide-plus size-4" aria-hidden="true" />Set a budget
      </button>
    </SectionHead>
    <FilterBar dates="none">
      <div class="acc-wide">
        <label class="po-label" for="acc-year">Financial year</label>
        <select id="acc-year" v-model="year" class="po-input">
          <option v-for="y in years" :key="y.name" :value="y.name">{{ y.name }}</option>
        </select>
      </div>
    </FilterBar>
    <ReportState :report="report">
      <div v-if="rows.length" class="mb-5 grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <div class="po-kpi po-tone-indigo">
          <span class="po-kpi-icon"><span class="lucide-gauge" aria-hidden="true" /></span>
          <div class="po-kpi-label">Budget</div>
          <div class="po-kpi-value">{{ money(d.budget, 0) }}</div>
          <div class="po-kpi-hint">Whole company, {{ d.year.name }}</div>
        </div>
        <div class="po-kpi po-tone-amber">
          <span class="po-kpi-icon"><span class="lucide-arrow-up-right" aria-hidden="true" /></span>
          <div class="po-kpi-label">Spent of it</div>
          <div class="po-kpi-value">{{ money(d.spent, 0) }}</div>
          <div class="po-kpi-hint">{{ percent(d.budget ? (d.spent / d.budget) * 100 : 0) }} used</div>
        </div>
        <div class="po-kpi po-tone-sky">
          <span class="po-kpi-icon"><span class="lucide-calendar" aria-hidden="true" /></span>
          <div class="po-kpi-label">Year gone</div>
          <div class="po-kpi-value">{{ Math.round(d.gone) }}%</div>
          <div class="po-kpi-hint">The dark line on each bar</div>
        </div>
        <div class="po-kpi" :class="over ? 'po-tone-rose' : 'po-tone-teal'">
          <span class="po-kpi-icon"><span :class="over ? 'lucide-triangle-alert' : 'lucide-circle-check'" aria-hidden="true" /></span>
          <div class="po-kpi-label">Over budget</div>
          <div class="po-kpi-value">{{ over }}</div>
          <div class="po-kpi-hint">of {{ rows.length }}</div>
        </div>
      </div>
      <div v-if="!rows.length" class="po-card mb-5 p-6 text-center text-sm" style="color: var(--po-ink-2)">
        No budgets are set for {{ d.year.name }}.
        <template v-if="!accounts.can.budget">Someone with full access to Accounts can set them.</template>
      </div>
      <table v-else class="po-table mb-6">
        <thead class="po-thead">
          <tr>
            <th class="px-4">Account</th>
            <th class="px-4">For</th>
            <th class="px-4 text-right">Budget</th>
            <th class="px-4 text-right">Spent</th>
            <th class="px-4 text-right">Left</th>
            <th class="px-4">Used</th>
            <th class="px-4">Status</th>
            <th v-if="accounts.can.budget" class="px-4" aria-label="Change" />
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="r.budget + r.account">
            <td class="px-4 py-2"><button type="button" class="acc-open font-semibold" @click="open(r)">{{ r.account_name }}</button></td>
            <td class="px-4 py-2">{{ r.on || 'Whole company' }}</td>
            <td class="acc-num px-4 py-2">{{ money(r.amount) }}</td>
            <td class="acc-num px-4 py-2">{{ money(r.spent) }}</td>
            <td class="acc-num px-4 py-2 font-semibold" :class="{ 'acc-neg': r.left < 0 }">{{ money(r.left) }}</td>
            <td class="px-4 py-2">
              <span class="flex items-center justify-end gap-2 sm:justify-start">
                <span class="acc-meter" aria-hidden="true">
                  <i :style="{ width: Math.min(100, Math.max(0, r.used || 0)) + '%', background: look(r).tone }" />
                  <b v-if="d.gone < 100" :style="{ left: d.gone + '%' }" />
                </span>
                <span class="min-w-12 whitespace-nowrap text-right tabular-nums">{{ percent(r.used || 0) }}</span>
              </span>
            </td>
            <td class="px-4 py-2">
              <span class="po-pill" :class="look(r).pill">{{ look(r).says }}</span>
              <span v-if="r.action === 'Stop'" class="ml-1 text-xs" style="color: var(--po-muted)">Limit</span>
            </td>
            <td v-if="accounts.can.budget" class="po-row-actions px-4 py-2 text-right">
              <button type="button" class="po-btn" :aria-label="`Change the budget of ${r.account_name}`" @click="edit(r)">Change</button>
            </td>
          </tr>
        </tbody>
      </table>
      <section v-if="d.unplanned.length" class="po-card p-4">
        <h3 class="po-section-title">Spent this year with no budget</h3>
        <div v-for="u in d.unplanned" :key="u.account" class="acc-line">
          <button type="button" class="acc-open min-w-0 flex-1" @click="open(u)">{{ short(u.account) }}</button>
          <span class="font-semibold tabular-nums">{{ money(u.spent) }}</span>
          <button v-if="accounts.can.budget" type="button" class="po-btn acc-screen" :aria-label="`Set a budget for ${short(u.account)}`" @click="edit({ account: u.account })">Set one</button>
        </div>
      </section>
    </ReportState>

    <Dialog v-model="f.open" :title="f.budget ? 'Change a budget' : 'Set a budget'">
      <template #default>
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <p v-if="f.budget" class="text-sm font-semibold sm:col-span-2" style="color: var(--po-ink)">{{ f.name }}, {{ year }}</p>
          <template v-else>
            <div :class="{ 'sm:col-span-2': !projects.length }">
              <label class="po-label" for="acc-b-account">Kind of expense</label>
              <AccountSelect v-model="f.account" input-id="acc-b-account" :company="company" :roots="['Expense']" />
            </div>
            <div v-if="projects.length">
              <label class="po-label" for="acc-b-project">For</label>
              <select id="acc-b-project" v-model="f.project" class="po-input">
                <option value="">Whole company</option>
                <option v-for="p in projects" :key="p.name" :value="p.name">{{ p.project_name }}</option>
              </select>
            </div>
          </template>
          <div>
            <label class="po-label" for="acc-b-amount">For the whole of {{ year }}, in {{ currency }}</label>
            <input id="acc-b-amount" v-model="f.amount" type="number" min="0" step="0.01" inputmode="decimal" class="po-input" aria-describedby="acc-b-before" />
            <p id="acc-b-before" class="mt-1 text-[13px]" style="color: var(--po-muted)">
              <template v-if="before">{{ before.year }}: {{ money(before.spent) }} spent</template>
            </p>
          </div>
          <div>
            <label class="po-label" for="acc-b-action">When it is passed</label>
            <select id="acc-b-action" v-model="f.action" class="po-input">
              <option value="Warn">Post it, and say so</option>
              <option value="Stop">Do not let it be posted</option>
            </select>
          </div>
        </div>
        <p v-if="f.action === 'Stop'" class="mt-3 text-[13px]" style="color: var(--po-muted)">
          This stops supplier bills and stock entries on this account too, not only expenses entered here.
        </p>
        <button v-if="f.budget && !f.removing" type="button" class="po-btn po-btn-text-danger mt-4" @click="f.removing = true">Take this budget away</button>
        <div v-if="f.removing" class="acc-note mt-4 flex flex-wrap items-center justify-between gap-2">
          The money already spent stays as it is.
          <button type="button" class="po-btn po-btn-text-danger" :disabled="f.busy" @click="save(true)">Take it away</button>
        </div>
        <div v-if="f.error" class="acc-error mt-4" role="alert">{{ f.error }}</div>
      </template>
      <template #actions>
        <DialogActions confirm-label="Save budget" :busy="f.busy" :disabled="!ready" @cancel="f.open = false" @confirm="save()" />
      </template>
    </Dialog>
  </div>
</template>
