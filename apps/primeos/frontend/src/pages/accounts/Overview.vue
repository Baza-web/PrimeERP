<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import {
  SECTIONS,
  accounts,
  company,
  day,
  expenseForm,
  journalForm,
  ledgerLink,
  money,
  openEntry,
  paymentForm,
  range,
  sectionPath,
  useReport,
} from '../../accounts'
import { activeCompany } from '../../companyStore'
import FilterBar from '../../components/accounts/FilterBar.vue'
import RankedBars from '../../components/accounts/RankedBars.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import TrendChart from '../../components/accounts/TrendChart.vue'

const router = useRouter()
// one company, or all of them together when "all companies" is chosen and they share a currency
const one = computed(() => accounts.companies.find((c) => c.name === activeCompany.value)?.name || null)
const report = useReport('api.overview', () => ({ company: one.value, from_date: range.from, to_date: range.to }))
const d = computed(() => report.data)
const margin = computed(() => (d.value?.period.income ? (100 * d.value.period.profit) / d.value.period.income : null))
const thisMonth = computed(() => d.value?.trend[d.value.trend.length - 1])
const lastMonth = computed(() => d.value?.trend[d.value.trend.length - 2])
const names = computed(() => (one.value ? one.value : `${accounts.companies.length} companies together`))

const TONES: Record<string, string> = { bad: '#e11d48', warn: '#d97706', info: '#4f46e5' }
const DOORS = ['indigo', 'emerald', 'sky', 'violet', 'amber', 'teal', 'rose']
const doors = SECTIONS.flatMap((g) => g.items).filter((s) => s.slug)

function goTo(a: any) {
  if (a.query?.company) company.value = a.query.company
  const { company: _c, ...query } = a.query || {}
  router.push({ path: sectionPath(a.section), query })
}
function openSpent(account: string) {
  const row = d.value.spent.find((r: any) => r.account === account)
  company.value = row.company
  router.push(ledgerLink({ account }))
}
function openCompany(name: string) {
  company.value = name
  router.push(sectionPath('profit-and-loss'))
}
function openAccount(a: any) {
  company.value = a.company
  router.push(ledgerLink({ account: a.account }))
}
function change(now: number, then: number) {
  if (!then) return now ? 'nothing last month to compare with' : 'nothing in either month'
  const p = (100 * (now - then)) / Math.abs(then)
  return `${p >= 0 ? 'up' : 'down'} ${Math.abs(p).toFixed(0)}% on last month`
}
</script>

<template>
  <div>
    <SectionHead title="Accounts" sub="The books of the business: what it has, what it is owed, what it earned and spent.">
      <button v-if="accounts.can.post" type="button" class="po-btn" @click="expenseForm = {}">
        <span class="lucide-receipt size-4" aria-hidden="true" />Record an expense
      </button>
      <button v-if="accounts.can.journal" type="button" class="po-btn" @click="journalForm = {}">
        <span class="lucide-notebook-pen size-4" aria-hidden="true" />Journal entry
      </button>
      <button v-if="accounts.can.pay" type="button" class="po-btn-primary" @click="paymentForm = { kind: 'Receive' }">
        <span class="lucide-plus size-4" aria-hidden="true" />Record a payment
      </button>
    </SectionHead>
    <FilterBar all />

    <ReportState :report="report">
      <div v-if="d.choose_company" class="po-empty">
        <p>Your companies keep their books in different currencies ({{ d.currencies.join(', ') }}), which are not added up. Choose one above.</p>
      </div>
      <template v-else>
        <p class="mb-3 text-[13px]" style="color: var(--po-muted)">
          {{ names }} · {{ d.currency }} · income and expense from {{ day(d.from) }} to {{ day(d.to) }}; the rest is as of today
        </p>
        <div class="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
          <div class="po-kpi po-tone-emerald">
            <span class="po-kpi-icon"><span class="lucide-arrow-down-left" aria-hidden="true" /></span>
            <div class="po-kpi-label">Income</div>
            <div class="po-kpi-value">{{ money(d.period.income, 0) }}</div>
            <div class="po-kpi-hint">This month {{ change(thisMonth.income, lastMonth.income) }}</div>
          </div>
          <div class="po-kpi po-tone-amber">
            <span class="po-kpi-icon"><span class="lucide-arrow-up-right" aria-hidden="true" /></span>
            <div class="po-kpi-label">Expenses</div>
            <div class="po-kpi-value">{{ money(d.period.expense, 0) }}</div>
            <div class="po-kpi-hint">This month {{ change(thisMonth.expense, lastMonth.expense) }}</div>
          </div>
          <div class="po-kpi" :class="d.period.profit < 0 ? 'po-tone-rose' : 'po-tone-indigo'">
            <span class="po-kpi-icon"><span class="lucide-trending-up" aria-hidden="true" /></span>
            <div class="po-kpi-label">Net profit</div>
            <div class="po-kpi-value" :class="{ 'acc-neg': d.period.profit < 0 }">{{ money(d.period.profit, 0) }}</div>
            <div class="po-kpi-hint">{{ margin === null ? 'No income in these dates' : `${margin.toFixed(1)}% of income` }}</div>
          </div>
        </div>
        <div class="acc-pair mb-5 grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
          <router-link :to="ledgerLink({ cash: 1 })" class="po-kpi po-tone-sky">
            <span class="po-kpi-icon"><span class="lucide-landmark" aria-hidden="true" /></span>
            <div class="po-kpi-label">In the bank</div>
            <div class="po-kpi-value" :class="{ 'acc-neg': d.cash.bank < 0 }">{{ money(d.cash.bank, 0) }}</div>
          </router-link>
          <router-link :to="sectionPath('petty-cash')" class="po-kpi po-tone-teal">
            <span class="po-kpi-icon"><span class="lucide-wallet" aria-hidden="true" /></span>
            <div class="po-kpi-label">Cash</div>
            <div class="po-kpi-value" :class="{ 'acc-neg': d.cash.cash < 0 }">{{ money(d.cash.cash, 0) }}</div>
          </router-link>
          <router-link :to="sectionPath('customer-ageing')" class="po-kpi po-tone-violet">
            <span class="po-kpi-icon"><span class="lucide-user-round-check" aria-hidden="true" /></span>
            <div class="po-kpi-label">Owed to us</div>
            <div class="po-kpi-value">{{ money(d.receivable.total, 0) }}</div>
            <div class="po-kpi-hint">{{ money(d.receivable.late, 0) }} late</div>
          </router-link>
          <router-link :to="sectionPath('supplier-ageing')" class="po-kpi po-tone-rose">
            <span class="po-kpi-icon"><span class="lucide-truck" aria-hidden="true" /></span>
            <div class="po-kpi-label">We owe</div>
            <div class="po-kpi-value">{{ money(d.payable.total, 0) }}</div>
            <div class="po-kpi-hint">{{ money(d.payable.late, 0) }} late</div>
          </router-link>
        </div>

        <div class="mb-5 grid grid-cols-1 gap-4 lg:grid-cols-5">
          <section class="po-card p-4 lg:col-span-3">
            <h3 class="po-section-title">Income and expense, last 6 months</h3>
            <TrendChart :months="d.trend" :currency="d.currency" />
          </section>
          <section class="po-card p-4 lg:col-span-2">
            <h3 class="po-section-title">Needs attention</h3>
            <p v-if="!d.attention.length" class="flex items-center gap-2 py-3 text-sm" style="color: var(--po-ink-2)">
              <span class="lucide-circle-check size-5 text-green-700" aria-hidden="true" />Nothing is waiting.
            </p>
            <component
              :is="a.section ? 'button' : 'div'"
              v-for="(a, i) in d.attention"
              :key="i"
              class="acc-line"
              @click="a.section && goTo(a)"
            >
              <span class="acc-dot" :style="{ background: TONES[a.tone] }" aria-hidden="true" />
              <span class="flex-1">{{ a.text }}</span>
              <span v-if="a.section" class="lucide-chevron-right size-4 shrink-0" style="color: var(--po-faint)" aria-hidden="true" />
            </component>
          </section>
        </div>

        <div class="mb-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
          <section class="po-card p-4">
            <h3 class="po-section-title">What the money went on</h3>
            <p v-if="!d.spent.length" class="py-3 text-sm" style="color: var(--po-muted)">No expenses in these dates.</p>
            <RankedBars
              :rows="d.spent.map((r: any) => ({ key: r.account, label: one ? r.label : `${r.label} · ${r.company}`, value: r.value }))"
              @open="openSpent"
            />
          </section>
          <section class="po-card p-4">
            <template v-if="!one && d.by_company.length">
              <h3 class="po-section-title">Profit by company</h3>
              <RankedBars :rows="d.by_company.map((r: any) => ({ key: r.company, label: r.company, value: r.value }))" @open="openCompany" />
            </template>
            <template v-else>
              <h3 class="po-section-title">Where the cash is</h3>
              <p v-if="!d.cash.accounts.length" class="py-3 text-sm" style="color: var(--po-muted)">No cash or bank account holds anything yet.</p>
              <button v-for="a in d.cash.accounts" :key="a.account" type="button" class="acc-line" @click="openAccount(a)">
                <span :class="a.kind === 'Bank' ? 'lucide-landmark' : 'lucide-wallet'" class="size-4 shrink-0" aria-hidden="true" />
                <span class="min-w-0 flex-1 truncate">{{ a.account_name }}</span>
                <span class="font-semibold tabular-nums" :class="{ 'acc-neg': a.balance < 0 }">{{ money(a.balance) }}<span v-if="a.currency !== d.currency" class="block text-right text-xs font-normal" style="color: var(--po-muted)">{{ money(a.own) }} {{ a.currency }}</span></span>
              </button>
            </template>
          </section>
        </div>

        <h3 class="po-section-title">Everything in Accounts</h3>
        <div class="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <router-link
            v-for="(s, i) in doors"
            :key="s.slug"
            :to="sectionPath(s.slug)"
            class="po-card acc-door"
            :class="`po-tone-${DOORS[i % DOORS.length]}`"
          >
            <span class="acc-door-icon"><span :class="s.icon" aria-hidden="true" /></span>
            <span class="min-w-0 flex-1">
              <span class="block text-[14.5px] font-semibold" style="color: var(--po-ink)">{{ s.label }}</span>
              <span class="block text-[13px] leading-snug" style="color: var(--po-muted)">{{ s.says }}</span>
            </span>
            <span class="lucide-chevron-right size-4 shrink-0" style="color: var(--po-faint)" aria-hidden="true" />
          </router-link>
        </div>

        <section class="po-card p-4">
          <div class="mb-1 flex items-center justify-between gap-3">
            <h3 class="po-section-title !mb-0">Latest in the ledger</h3>
            <router-link class="po-link inline-flex min-h-11 items-center" :to="ledgerLink({})">Open the ledger</router-link>
          </div>
          <p v-if="!d.recent.length" class="py-3 text-sm" style="color: var(--po-muted)">Nothing has been posted yet.</p>
          <button
            v-for="r in d.recent"
            :key="r.voucher_no"
            type="button"
            class="acc-line"
            @click="openEntry(r.voucher_type, r.voucher_no)"
          >
            <span class="min-w-0 flex-1">
              <span class="block truncate font-semibold" style="color: var(--po-ink)">{{ r.voucher_no }}</span>
              <span class="block truncate text-[12.5px]" style="color: var(--po-muted)"
                >{{ day(r.posting_date) }} · {{ r.party || (r.remarks !== 'No Remarks' && r.remarks) || r.voucher_type
                }}{{ one ? '' : ' · ' + r.company }}</span
              >
            </span>
            <span class="font-semibold tabular-nums">{{ money(r.amount) }}</span>
          </button>
        </section>
      </template>
    </ReportState>
  </div>
</template>
