<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { amount, company, currency, day, ledgerLink, money, range, saveCsv, useReport } from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'

const router = useRouter()
const zero = ref(false)
const report = useReport('reports.trial_balance', () => ({
  company: company.value,
  from_date: range.from,
  to_date: range.to,
  zero: zero.value ? 1 : 0,
}))
const d = computed(() => report.data)
const open = (r: any) => router.push(ledgerLink({ account: r.account, from: d.value.from, to: d.value.to }))
// a phone has room for one figure: the closing, with its side
function closing(r: any) {
  const v = r.closing_debit - r.closing_credit
  return Math.abs(v) < 0.005 ? '0.00' : `${money(Math.abs(v))} ${v > 0 ? 'Dr' : 'Cr'}`
}
const KEYS = ['opening_debit', 'opening_credit', 'debit', 'credit', 'closing_debit', 'closing_credit']
function csv() {
  saveCsv(
    `Trial balance ${company.value} ${d.value.from} ${d.value.to}`,
    ['Account', 'Heading', 'Opening debit', 'Opening credit', 'Debit', 'Credit', `Closing debit (${currency.value})`, 'Closing credit'],
    [...d.value.rows.map((r: any) => [r.label, r.group ? 'Yes' : '', ...KEYS.map((k) => r[k])]), ['Total', '', ...KEYS.map((k) => d.value.total[k])]],
  )
}
</script>

<template>
  <div>
    <SectionHead
      title="Trial balance"
      sub="Every account’s debits against its credits. The two totals have to be the same."
      csv print :from="d?.from" :to="d?.to" :no-export="!d?.rows.length" @csv="csv"
    />
    <FilterBar>
      <label class="acc-wide flex min-h-11 items-center gap-2 text-sm" style="color: var(--po-ink-2)">
        <input v-model="zero" type="checkbox" class="size-4" />Show accounts at zero
      </label>
    </FilterBar>
    <ReportState :report="report" :empty="!d?.rows.length" says="Nothing is in the ledger up to these dates.">
      <p v-if="d.moved" class="acc-note mb-3">
        A trial balance covers one financial year, so this one starts on {{ day(d.from) }}. What came before is in the opening columns.
      </p>
      <p class="mb-3 flex items-center gap-2 text-sm font-semibold" :class="d.balanced ? 'text-green-700' : 'acc-neg'">
        <span :class="d.balanced ? 'lucide-circle-check' : 'lucide-triangle-alert'" class="size-5" aria-hidden="true" />
        {{ d.balanced ? 'It balances: debits and credits are the same.' : 'It does not balance. The health check shows which entries are wrong.' }}
      </p>
      <div class="po-card overflow-x-auto">
        <table class="acc-sheet po-keep-table">
          <thead>
            <tr>
              <th scope="col">Account</th>
              <th scope="col" class="hidden xl:table-cell">Opening debit</th>
              <th scope="col" class="hidden xl:table-cell">Opening credit</th>
              <th scope="col" class="hidden sm:table-cell">Debit</th>
              <th scope="col" class="hidden sm:table-cell">Credit</th>
              <th scope="col" class="hidden sm:table-cell">Closing debit</th>
              <th scope="col" class="hidden sm:table-cell">Closing credit</th>
              <th scope="col" class="sm:hidden">Closing</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in d.rows" :key="r.account" :class="{ 'acc-group': r.group }">
              <td :style="{ paddingLeft: r.indent * 14 + 12 + 'px' }">
                <button type="button" class="acc-open" @click="open(r)">{{ r.label }}</button>
              </td>
              <td class="hidden xl:table-cell">{{ amount(r.opening_debit) }}</td>
              <td class="hidden xl:table-cell">{{ amount(r.opening_credit) }}</td>
              <td class="hidden sm:table-cell">{{ amount(r.debit) }}</td>
              <td class="hidden sm:table-cell">{{ amount(r.credit) }}</td>
              <td class="hidden sm:table-cell">{{ amount(r.closing_debit) }}</td>
              <td class="hidden sm:table-cell">{{ amount(r.closing_credit) }}</td>
              <td class="sm:hidden">{{ closing(r) }}</td>
            </tr>
            <tr class="acc-total">
              <td>Total</td>
              <td class="hidden xl:table-cell">{{ money(d.total.opening_debit) }}</td>
              <td class="hidden xl:table-cell">{{ money(d.total.opening_credit) }}</td>
              <td class="hidden sm:table-cell">{{ money(d.total.debit) }}</td>
              <td class="hidden sm:table-cell">{{ money(d.total.credit) }}</td>
              <td class="hidden sm:table-cell">{{ money(d.total.closing_debit) }}</td>
              <td class="hidden sm:table-cell">{{ money(d.total.closing_credit) }}</td>
              <td class="!whitespace-normal !py-2 sm:hidden">
                {{ money(d.total.closing_debit) }} Dr<br />{{ money(d.total.closing_credit) }} Cr
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </ReportState>
  </div>
</template>
