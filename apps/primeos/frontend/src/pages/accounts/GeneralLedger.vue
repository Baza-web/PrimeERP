<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { amount, company, currency, day, money, openEntry, range, saveCsv, short, useReport } from '../../accounts'
import AccountSelect from '../../components/accounts/AccountSelect.vue'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import LinkField from '../../components/LinkField.vue'

// Every line of the ledger. The other reports open this page on the account behind a figure, for
// the same days; what it is opened on is in the address, so it can be kept or sent.
const route = useRoute()
const router = useRouter()
const f = reactive({ account: '', party_type: '', party: null as string | null, cash: '' })
const shown = ref(200)

watch(
  () => route.query,
  (q) => {
    if (route.path.indexOf('general-ledger') < 0) return
    if (q.from && q.to && (q.from !== range.from || q.to !== range.to)) {
      Object.assign(range, { preset: 'custom', from: String(q.from), to: String(q.to) })
    }
    Object.assign(f, {
      account: String(q.account || ''),
      party_type: String(q.party_type || ''),
      party: (q.party as string) || null,
      cash: String(q.cash || ''),
    })
  },
  { immediate: true },
)
function put(change: Record<string, any>) {
  const next: Record<string, any> = { account: f.account, party_type: f.party_type, party: f.party, cash: f.cash, ...change }
  const query: Record<string, string> = {}
  for (const [k, v] of Object.entries(next)) if (v) query[k] = v
  router.replace({ query })
}
// an account belongs to one company
watch(company, (now, old) => old && now !== old && f.account && put({ account: '' }))

const report = useReport('reports.general_ledger', () => ({
  company: company.value,
  from_date: range.from,
  to_date: range.to,
  account: f.account || null,
  party_type: f.party ? f.party_type : null,
  party: f.party,
  cash: f.cash ? 1 : 0,
}))
watch(() => report.data, () => (shown.value = 200))
const d = computed(() => report.data)
const running = computed(() => d.value?.opening !== null && d.value?.opening !== undefined)
const title = computed(() => (f.cash ? 'Cash and bank book' : f.account ? short(f.account) : f.party || 'General ledger'))
const side = (v: number) => (Math.abs(v) < 0.005 ? '' : v > 0 ? ' Dr' : ' Cr')

function csv() {
  const rows = d.value.rows.map((r: any) => [
    r.date, r.voucher_type, r.voucher_no, r.account, r.party, r.remarks, r.debit, r.credit, ...(running.value ? [r.balance] : []),
  ])
  if (running.value) {
    rows.unshift([d.value.from, '', '', 'Opening balance', '', '', '', '', d.value.opening])
    rows.push([d.value.to, '', '', 'Closing balance', '', '', d.value.total.debit, d.value.total.credit, d.value.closing])
  }
  saveCsv(
    `${title.value} ${company.value} ${d.value.from} ${d.value.to}`,
    ['Date', 'Kind', 'Number', 'Account', 'Customer or supplier', 'Details', `Debit (${currency.value})`, 'Credit', ...(running.value ? ['Balance'] : [])],
    rows,
  )
}
</script>

<template>
  <div>
    <SectionHead
      :title="title"
      sub="Every line posted in these days. Open one to see both its sides."
      csv
      print
      :from="range.from"
      :to="range.to"
      :no-export="!d?.rows.length"
      @csv="csv"
    />
    <FilterBar>
      <div class="acc-wide">
        <label class="po-label" for="acc-gl-account">Account</label>
        <AccountSelect
          input-id="acc-gl-account"
          :model-value="f.account"
          :company="company"
          placeholder="All accounts"
          @update:model-value="put({ account: $event, cash: '' })"
        />
      </div>
      <div>
        <label class="po-label" for="acc-gl-side">For</label>
        <select
          id="acc-gl-side"
          class="po-input"
          :value="f.party_type"
          @change="put({ party_type: ($event.target as HTMLSelectElement).value, party: '' })"
        >
          <option value="">Everyone</option>
          <option value="Customer">A customer</option>
          <option value="Supplier">A supplier</option>
        </select>
      </div>
      <div v-if="f.party_type">
        <label class="po-label" for="acc-gl-party">{{ f.party_type }}</label>
        <LinkField input-id="acc-gl-party" :model-value="f.party" :doctype="f.party_type" @update:model-value="put({ party: $event })" />
      </div>
      <div v-if="f.cash" class="acc-wide">
        <button type="button" class="po-btn" @click="put({ cash: '' })">Show every account</button>
      </div>
    </FilterBar>

    <ReportState :report="report">
      <div v-if="running" class="mb-4 acc-pair grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <div class="po-kpi po-tone-slate"><div class="po-kpi-label">Opening</div><div class="po-kpi-value">{{ money(Math.abs(d.opening)) }}{{ side(d.opening) }}</div></div>
        <div class="po-kpi po-tone-sky"><div class="po-kpi-label">Debits</div><div class="po-kpi-value">{{ money(d.total.debit) }}</div></div>
        <div class="po-kpi po-tone-amber"><div class="po-kpi-label">Credits</div><div class="po-kpi-value">{{ money(d.total.credit) }}</div></div>
        <div class="po-kpi po-tone-indigo"><div class="po-kpi-label">Closing</div><div class="po-kpi-value">{{ money(Math.abs(d.closing)) }}{{ side(d.closing) }}</div></div>
      </div>
      <p v-else-if="d.rows.length" class="mb-3 text-[13px] tabular-nums" style="color: var(--po-muted)">
        {{ d.rows.length }} lines · debits {{ money(d.total.debit) }} · credits {{ money(d.total.credit) }}
      </p>
      <div v-if="!d.rows.length" class="po-empty"><p>Nothing was posted in these dates.</p></div>
      <template v-else>
        <table class="po-table">
          <thead class="po-thead">
            <tr>
              <th class="px-4">Entry</th>
              <th class="px-4">Date</th>
              <th class="px-4">Account</th>
              <th class="px-4">Details</th>
              <th class="px-4 text-right">Debit</th>
              <th class="px-4 text-right">Credit</th>
              <th v-if="running" class="px-4 text-right">Balance</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(r, i) in d.rows.slice(0, shown)" :key="i">
              <td class="whitespace-nowrap px-4 py-2">
                <button type="button" class="acc-open font-semibold" @click="openEntry(r.voucher_type, r.voucher_no)">{{ r.voucher_no }}</button><span v-if="r.files" class="acc-clip" :title="r.files === 1 ? '1 paper kept with it' : `${r.files} papers kept with it`"><span class="lucide-paperclip size-3.5" aria-hidden="true" /><span class="sr-only">Has papers</span></span>
              </td>
              <td class="whitespace-nowrap px-4 py-2">{{ day(r.date) }}</td>
              <td class="px-4 py-2">{{ short(r.account) }}</td>
              <td class="px-4 py-2">
                <span class="line-clamp-2 max-w-md">{{ [r.party, r.remarks].filter(Boolean).join(' · ') || r.voucher_type }}</span>
              </td>
              <td class="acc-num px-4 py-2" v-text="amount(r.debit)" />
              <td class="acc-num px-4 py-2" v-text="amount(r.credit)" />
              <td v-if="running" class="acc-num px-4 py-2 font-semibold">{{ money(Math.abs(r.balance)) }}{{ side(r.balance) }}</td>
            </tr>
          </tbody>
        </table>
        <div v-if="d.rows.length > shown" class="acc-screen mt-4 text-center">
          <button type="button" class="po-btn" @click="shown += 500">Show more ({{ d.rows.length - shown }} left)</button>
        </div>
      </template>
    </ReportState>
  </div>
</template>
