<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { Dialog, toast } from 'frappe-ui'
import { useRouter } from 'vue-router'
import { accounts, ask, changed, company, currency, ledgerLink, money, range, saveCsv, short, useReport } from '../../accounts'
import AccountSelect from '../../components/accounts/AccountSelect.vue'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import DialogActions from '../../components/DialogActions.vue'
import { act, errorMessage } from '../../docActions'

const router = useRouter()
const report = useReport('setup.tax_rates', () => ({ company: company.value }))
const side = ref('')
const rows = computed(() => (report.data?.rows || []).filter((r: any) => !side.value || r.side === side.value))
const can = computed(() => accounts.can.sales_tax || accounts.can.purchase_tax)
const says = (t: any) => (t.fixed ? `${money(t.amount)} fixed` : `${t.rate}%`)

const f = reactive({ open: false, busy: false, error: '', side: 'Sales', title: '', rate: '' as string | number, account: '' })
function add() {
  Object.assign(f, { open: true, busy: false, error: '', side: accounts.can.sales_tax ? 'Sales' : 'Purchase', title: '', rate: '', account: '' })
}
async function save() {
  f.busy = true
  f.error = ''
  try {
    await ask('setup.add_tax_rate', { company: company.value, side: f.side, title: f.title, rate: Number(f.rate), account: f.account })
    toast.success(`${f.title} is added.`)
    f.open = false
    changed.value++
  } catch (e) {
    f.error = errorMessage(e)
  } finally {
    f.busy = false
  }
}
const working = ref('')
async function use(r: any) {
  working.value = r.name
  if (await act(r.disabled ? `${r.title} is offered again.` : `${r.title} is no longer offered.`, () => ask('setup.use_tax_rate', { side: r.side, name: r.name, on: r.disabled ? 1 : 0 }))) changed.value++
  working.value = ''
}
function csv() {
  saveCsv(
    `Tax rates ${company.value}`,
    ['Name', 'For', 'Rate', 'Kept in', 'Offered'],
    rows.value.flatMap((r: any) => r.taxes.map((t: any) => [r.title, r.side, says(t), t.account, r.disabled ? 'No' : 'Yes'])),
  )
}
</script>

<template>
  <div>
    <SectionHead title="Tax rates" sub="The taxes that can be put on a sale or a purchase, and the account each is kept in." csv print :no-export="!rows.length" @csv="csv">
      <button v-if="can" type="button" class="po-btn-primary" @click="add"><span class="lucide-plus size-4" aria-hidden="true" />New rate</button>
    </SectionHead>
    <FilterBar dates="none">
      <div class="acc-wide">
        <label class="po-label" for="acc-side">For</label>
        <select id="acc-side" v-model="side" class="po-input">
          <option value="">Sales and purchases</option>
          <option value="Sales">Sales</option>
          <option value="Purchase">Purchases</option>
        </select>
      </div>
    </FilterBar>
    <ReportState :report="report" :empty="!rows.length" says="No tax rates are set up for this company.">
      <table class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4">Name</th>
            <th class="px-4">For</th>
            <th class="px-4 text-right">Rate</th>
            <th class="px-4">Kept in</th>
            <th class="px-4">Status</th>
            <th class="px-4"><span class="sr-only">Change</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="r.side + r.name">
            <td class="px-4 py-2 font-semibold" style="color: var(--po-ink)">{{ r.title }}</td>
            <td class="px-4 py-2">{{ r.side === 'Sales' ? 'Sales' : 'Purchases' }}</td>
            <td class="acc-num px-4 py-2">{{ r.taxes.map(says).join(' + ') }}</td>
            <td class="px-4 py-2">
              <span>
                <button v-for="(t, i) in r.taxes" :key="i" type="button" class="acc-open" @click="router.push(ledgerLink({ account: t.account, from: range.from, to: range.to }))">{{ short(t.account) }}</button>
              </span>
            </td>
            <td class="px-4 py-2">
              <span class="po-pill" :class="r.disabled ? 'bg-gray-100 text-gray-700' : 'bg-green-100 text-green-700'">{{ r.disabled ? 'Not offered' : r.default ? 'Used by default' : 'Offered' }}</span>
            </td>
            <td class="po-row-actions px-4 py-2 text-right">
              <button v-if="r.can_change" type="button" class="po-btn" :disabled="working === r.name" @click="use(r)">{{ r.disabled ? 'Offer it' : 'Stop offering' }}</button>
            </td>
          </tr>
        </tbody>
      </table>
    </ReportState>
    <p v-if="!can" class="mt-3 text-[13px]" style="color: var(--po-muted)">Rates are changed by someone with full access to Accounts.</p>

    <Dialog v-model="f.open" title="New tax rate">
      <template #default>
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label class="po-label" for="acc-t-side">For</label>
            <select id="acc-t-side" v-model="f.side" class="po-input">
              <option v-if="accounts.can.sales_tax" value="Sales">Sales</option>
              <option v-if="accounts.can.purchase_tax" value="Purchase">Purchases</option>
            </select>
          </div>
          <div>
            <label class="po-label" for="acc-t-rate">Rate, %</label>
            <input id="acc-t-rate" v-model="f.rate" type="number" min="0" max="100" step="0.01" inputmode="decimal" class="po-input" />
          </div>
          <div class="sm:col-span-2">
            <label class="po-label" for="acc-t-name">Name</label>
            <input id="acc-t-name" v-model="f.title" class="po-input" maxlength="100" />
          </div>
          <div class="sm:col-span-2">
            <label class="po-label" for="acc-t-account">Account it is kept in ({{ currency }})</label>
            <AccountSelect v-model="f.account" input-id="acc-t-account" :company="company" :kinds="['Tax']" placeholder="Choose a tax account…" />
          </div>
        </div>
        <div v-if="f.error" class="acc-error mt-4" role="alert">{{ f.error }}</div>
      </template>
      <template #actions>
        <DialogActions confirm-label="Add rate" :busy="f.busy" :disabled="!f.title.trim() || f.rate === '' || !f.account" @cancel="f.open = false" @confirm="save" />
      </template>
    </Dialog>
  </div>
</template>
