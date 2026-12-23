<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Dialog } from 'frappe-ui'
import { accounts, amount, company, currency, day, money, openEntry, paymentForm, saveCsv, sectionPath, today, useReport } from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'

const props = defineProps<{ side: 'Customer' | 'Supplier' }>()
const customers = computed(() => props.side === 'Customer')
const on = ref(today())
const report = useReport('reports.ageing', () => ({ company: company.value, party_type: props.side, on: on.value }))
const d = computed(() => report.data)
const BANDS = [
  { key: 'not_due', label: 'Not due yet', short: 'Not due', color: '#4f46e5' },
  { key: 'b1', label: '1 to 30 days late', short: '1–30', color: '#f59e0b' },
  { key: 'b2', label: '31 to 60', short: '31–60', color: '#d97706' },
  { key: 'b3', label: '61 to 90', short: '61–90', color: '#ea580c' },
  { key: 'b4', label: '91 to 120', short: '91–120', color: '#dc2626' },
  { key: 'b5', label: 'Over 120', short: '120+', color: '#991b1b' },
]
const owed = computed(() => BANDS.reduce((s, b) => s + (d.value?.total[b.key] || 0), 0))

const party = ref<any>(null)
watch([company, () => props.side], () => (party.value = null))
const items = useReport('reports.open_items', () =>
  party.value ? { company: company.value, party_type: props.side, party: party.value.party, on: on.value } : null,
)
function pay() {
  paymentForm.value = { kind: customers.value ? 'Receive' : 'Pay', party_type: props.side, party: party.value.party }
  party.value = null
}
function open(r: any) {
  party.value = null
  openEntry(r.voucher_type, r.voucher_no)
}
function csv() {
  saveCsv(
    `${props.side} ageing ${company.value} ${d.value.on}`,
    [props.side, ...BANDS.map((b) => b.label), 'Paid ahead', `Total (${currency.value})`],
    [...d.value.rows, { name: 'Total', ...d.value.total }].map((r: any) => [r.name, ...BANDS.map((b) => r[b.key]), -r.advance, r.outstanding]),
  )
}
</script>

<template>
  <div>
    <SectionHead
      :title="customers ? 'Customer ageing' : 'Supplier ageing'"
      :sub="customers ? 'Who owes us on their bills, and how many days past due they are.' : 'Whom we owe, and how many days past due we are.'"
      csv print :on="on" :no-export="!d?.rows.length" @csv="csv"
    />
    <FilterBar v-model:day="on" dates="day" />
    <p v-if="customers" class="mb-4 text-[13px]" style="color: var(--po-muted)">
      This is what has been billed. Instalments still to come on a home are in
      <router-link class="po-link !text-[13px]" to="/prime-os/collections">Collections</router-link>; money received there before a bill shows here as paid ahead.
    </p>
    <ReportState
      :report="report"
      :empty="!d?.rows.length"
      :says="customers ? 'No customer has an open bill on this day.' : 'No supplier has an open bill on this day.'"
    >
      <div class="po-card mb-4 p-4">
        <div class="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h3 class="po-section-title !mb-0">{{ customers ? 'Owed to us' : 'We owe' }} {{ money(owed) }}</h3>
          <span v-if="d.total.advance" class="text-[13px]" style="color: var(--po-muted)">{{ money(d.total.advance) }} paid ahead</span>
        </div>
        <div v-if="owed" class="flex h-3 gap-[2px] overflow-hidden rounded-full" aria-hidden="true">
          <template v-for="b in BANDS" :key="b.key">
            <span v-if="d.total[b.key] > 0" :style="{ width: (100 * d.total[b.key]) / owed + '%', background: b.color }" />
          </template>
        </div>
        <dl class="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[13px] sm:grid-cols-3 lg:grid-cols-6">
          <div v-for="b in BANDS" :key="b.key">
            <dt class="flex items-center gap-1.5" style="color: var(--po-muted)"><i class="size-2.5 rounded-sm" :style="{ background: b.color }" />{{ b.label }}</dt>
            <dd class="font-semibold tabular-nums" style="color: var(--po-ink)">{{ money(d.total[b.key]) }}</dd>
          </div>
        </dl>
      </div>
      <table class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4">{{ side }}</th>
            <th v-for="b in BANDS" :key="b.key" class="px-3 text-right">{{ b.short }}</th>
            <th class="px-3 text-right">Paid ahead</th>
            <th class="px-4 text-right">Total</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in d.rows" :key="r.party">
            <td class="px-4 py-1.5"><button type="button" class="acc-open font-semibold" @click="party = r">{{ r.name }}</button></td>
            <td v-for="b in BANDS" :key="b.key" class="acc-num px-3 py-1.5" v-text="amount(r[b.key])" />
            <td class="acc-num px-3 py-1.5" v-text="amount(r.advance)" />
            <td class="acc-num px-4 py-1.5 font-semibold">{{ money(r.outstanding) }}</td>
          </tr>
        </tbody>
      </table>
    </ReportState>

    <Dialog :model-value="!!party" :title="party?.name" size="2xl" @update:model-value="(v: boolean) => !v && (party = null)">
      <template #default>
        <ReportState :report="items" :empty="!items.data?.rows.length" says="Nothing is open.">
          <button v-for="r in items.data.rows" :key="r.voucher_no" type="button" class="acc-line" @click="open(r)">
            <span class="min-w-0 flex-1">
              <span class="block truncate font-semibold" style="color: var(--po-ink)">{{ r.voucher_no }}</span>
              <span class="block text-[12.5px]" style="color: var(--po-muted)"
                >{{ day(r.date) }}<template v-if="r.outstanding > 0"> · due {{ day(r.due) }}</template
                ><template v-if="r.paid"> · {{ money(r.paid) }} of {{ money(r.invoiced) }} paid</template></span
              >
            </span>
            <span class="text-right">
              <span class="block font-semibold tabular-nums">{{ money(r.outstanding) }}</span>
              <span class="block text-[12.5px]" :class="r.late_days ? 'acc-neg' : ''">{{
                r.outstanding < 0 ? 'paid ahead' : r.late_days ? `${r.late_days} days late` : 'not due'
              }}</span>
            </span>
          </button>
          <p class="mt-2 flex justify-between border-t px-2.5 pt-3 text-sm font-semibold" style="border-color: var(--po-line)">
            <span>Total ({{ currency }})</span><span class="tabular-nums">{{ money(items.data.outstanding) }}</span>
          </p>
        </ReportState>
      </template>
      <template #actions>
        <div class="flex flex-wrap justify-end gap-2">
          <router-link v-if="party" class="po-btn" :to="{ path: sectionPath('statements'), query: { party_type: side, party: party.party } }">
            Statement of account
          </router-link>
          <button v-if="accounts.can.pay" type="button" class="po-btn-primary" @click="pay">
            {{ customers ? 'Record money received' : 'Record a payment' }}
          </button>
        </div>
      </template>
    </Dialog>
  </div>
</template>
