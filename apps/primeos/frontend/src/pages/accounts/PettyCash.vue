<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Dialog, toast } from 'frappe-ui'
import { accounts, amount, ask, changed, company, currency, day, expenseForm, ledgerLink, money, openEntry, paymentForm, range, saveCsv, useReport } from '../../accounts'
import AccountSelect from '../../components/accounts/AccountSelect.vue'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import DialogActions from '../../components/DialogActions.vue'
import { errorMessage } from '../../docActions'

const report = useReport('entries.petty_cash', () => ({ company: company.value }))
const boxes = computed<any[]>(() => report.data?.accounts || [])
const chosen = ref('')
watch(boxes, (rows) => {
  if (!rows.some((b) => b.account === chosen.value)) chosen.value = rows[0]?.account || ''
})
const box = computed(() => boxes.value.find((b) => b.account === chosen.value))
// a box of dollars is counted in dollars
const foreign = computed(() => (box.value && box.value.currency !== currency.value ? box.value.currency : ''))
const book = useReport('reports.general_ledger', () =>
  box.value && box.value.company === company.value
    ? { company: company.value, account: chosen.value, from_date: range.from, to_date: range.to }
    : null,
)

const c = reactive({ open: false, busy: false, error: '', counted: '' as string | number, note: '', post: false, account: '' })
function count() {
  Object.assign(c, { open: true, busy: false, error: '', counted: '', note: '', post: false, account: '' })
}
const difference = computed(() => (c.counted === '' ? 0 : Math.round((Number(c.counted) - (box.value?.balance || 0)) * 100) / 100))
async function saveCount() {
  if (c.busy) return
  c.busy = true
  c.error = ''
  try {
    const got = await ask('entries.count_cash', {
      company: company.value,
      account: chosen.value,
      counted: Number(c.counted),
      note: c.note,
      difference_account: difference.value && c.post ? c.account : null,
    })
    toast.success(got.difference ? `Counted. The difference is ${money(got.difference)}.` : 'Counted: it agrees with the ledger.')
    c.open = false
    changed.value++
  } catch (e) {
    c.error = errorMessage(e)
  } finally {
    c.busy = false
  }
}
function csv() {
  saveCsv(
    `Cash book ${chosen.value} ${range.from} ${range.to}`,
    ['Date', 'Number', 'What for', 'Other account', 'In', 'Out', `In the box (${currency.value})`],
    book.data.rows.map((r: any) => [r.date, r.voucher_no, r.remarks, r.against, r.debit, r.credit, r.balance]),
  )
}
</script>

<template>
  <div>
    <SectionHead title="Petty cash" sub="What should be in each cash box, what went in and out, and when it was last counted." csv print :from="range.from" :to="range.to" :no-export="!book.data?.rows.length" @csv="csv">
      <template v-if="box && accounts.can.post">
        <button type="button" class="po-btn" @click="count"><span class="lucide-coins size-4" aria-hidden="true" />Count the cash</button>
        <button type="button" class="po-btn" @click="paymentForm = { kind: 'Internal Transfer' }">Move money</button>
        <button type="button" class="po-btn-primary" @click="expenseForm = { account: chosen }">
          <span class="lucide-plus size-4" aria-hidden="true" />Record an expense
        </button>
      </template>
    </SectionHead>
    <FilterBar>
      <div v-if="boxes.length > 1" class="acc-wide">
        <label class="po-label" for="acc-box">Cash box</label>
        <select id="acc-box" v-model="chosen" class="po-input">
          <option v-for="b in boxes" :key="b.account" :value="b.account">{{ b.account_name }}</option>
        </select>
      </div>
    </FilterBar>
    <ReportState :report="report" :empty="!boxes.length" says="This company has no cash account yet. Add one in the chart of accounts, with the type Cash.">
      <div v-if="box" class="mb-5 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div class="po-kpi" :class="box.balance < 0 ? 'po-tone-rose' : 'po-tone-teal'">
          <span class="po-kpi-icon"><span class="lucide-wallet" aria-hidden="true" /></span>
          <div class="po-kpi-label">{{ box.account_name }}, now</div>
          <div class="po-kpi-value" :class="{ 'acc-neg': box.balance < 0 }">{{ money(box.balance) }}{{ foreign ? ` ${foreign}` : '' }}</div>
          <div class="po-kpi-hint">{{ box.balance < 0 ? 'Below zero: something put in was not written down' : 'By the ledger, today' }}</div>
        </div>
        <div class="po-card p-4 lg:col-span-2">
          <h3 class="po-section-title">Counts</h3>
          <p v-if="!box.counts.length" class="text-sm" style="color: var(--po-muted)">This box has not been counted here yet.</p>
          <ul class="max-h-40 space-y-2 overflow-y-auto text-[13.5px]" style="color: var(--po-ink-2)">
            <li v-for="n in box.counts" :key="n.creation">
              <span class="font-semibold">{{ day(n.creation) }}</span> · {{ n.comment_by }}<br />{{ n.content }}
            </li>
          </ul>
        </div>
      </div>
      <h3 class="po-section-title">In and out{{ foreign ? `, in ${currency}` : '' }}</h3>
      <ReportState :report="book" :empty="!book.data?.rows.length" says="Nothing went in or out in these dates.">
        <p class="mb-3 text-[13px] tabular-nums" style="color: var(--po-muted)">
          At the start {{ money(book.data.opening) }} · in {{ money(book.data.total.debit) }} · out {{ money(book.data.total.credit) }} · at the
          end {{ money(book.data.closing) }}
        </p>
        <table class="po-table">
          <thead class="po-thead">
            <tr>
              <th class="px-4">Entry</th>
              <th class="px-4">Date</th>
              <th class="px-4">What for</th>
              <th class="px-4 text-right">In</th>
              <th class="px-4 text-right">Out</th>
              <th class="px-4 text-right">In the box</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(r, i) in book.data.rows" :key="i">
              <td class="whitespace-nowrap px-4 py-2"><button type="button" class="acc-open font-semibold" @click="openEntry(r.voucher_type, r.voucher_no)">{{ r.voucher_no }}</button><span v-if="r.files" class="acc-clip" :title="r.files === 1 ? '1 paper kept with it' : `${r.files} papers kept with it`"><span class="lucide-paperclip size-3.5" aria-hidden="true" /><span class="sr-only">Has papers</span></span></td>
              <td class="whitespace-nowrap px-4 py-2">{{ day(r.date) }}</td>
              <td class="px-4 py-2"><span class="line-clamp-2">{{ r.remarks || r.against }}</span></td>
              <td class="acc-num px-4 py-2" v-text="amount(r.debit)" />
              <td class="acc-num px-4 py-2" v-text="amount(r.credit)" />
              <td class="acc-num px-4 py-2 font-semibold">{{ money(r.balance) }}</td>
            </tr>
          </tbody>
        </table>
        <router-link class="po-link acc-screen mt-3 inline-flex min-h-11 items-center" :to="ledgerLink({ account: chosen })">Open in the general ledger</router-link>
      </ReportState>
    </ReportState>

    <Dialog v-model="c.open" title="Count the cash">
      <template #default>
        <div class="space-y-4">
          <p class="text-sm" style="color: var(--po-ink-2)">
            The ledger says <b>{{ money(box?.balance) }}</b> {{ foreign || currency }} is in {{ box?.account_name }}.
          </p>
          <div>
            <label class="po-label" for="acc-count">What you counted</label>
            <input id="acc-count" v-model="c.counted" type="number" min="0" step="0.01" inputmode="decimal" class="po-input" />
          </div>
          <template v-if="c.counted !== ''">
            <p class="text-sm font-semibold" :class="difference ? 'acc-neg' : 'text-green-700'">
              {{ !difference ? 'It agrees with the ledger.' : difference > 0 ? `${money(difference)} more than the ledger says` : `${money(-difference)} less than the ledger says` }}
            </p>
            <p v-if="difference && foreign" class="text-[13px]" style="color: var(--po-muted)">The count is kept. A difference in {{ foreign }} is posted in ERPNext, where its rate is set.</p>
            <template v-else-if="difference">
              <label class="flex min-h-11 items-center gap-2 text-sm">
                <input v-model="c.post" type="checkbox" class="size-4" />Post the difference, so the ledger says what is really there
              </label>
              <div v-if="c.post">
                <label class="po-label" for="acc-count-to">Post it to</label>
                <AccountSelect v-model="c.account" input-id="acc-count-to" :company="company" :roots="['Expense', 'Income']" />
              </div>
            </template>
          </template>
          <div>
            <label class="po-label" for="acc-count-note">Note</label>
            <input id="acc-count-note" v-model="c.note" class="po-input" maxlength="300" />
          </div>
          <div v-if="c.error" class="acc-error" role="alert">{{ c.error }}</div>
        </div>
      </template>
      <template #actions>
        <DialogActions
          confirm-label="Save the count"
          :busy="c.busy"
          :disabled="c.counted === '' || Number(c.counted) < 0 || (!!difference && c.post && !c.account)"
          @cancel="c.open = false"
          @confirm="saveCount"
        />
      </template>
    </Dialog>
  </div>
</template>
