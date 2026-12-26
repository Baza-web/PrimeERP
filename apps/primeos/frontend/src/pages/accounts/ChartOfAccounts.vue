<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Dialog, toast } from 'frappe-ui'
import { useRouter } from 'vue-router'
import { accounts, ask, changed, company, currency, ledgerLink, money, range, saveCsv, today, useReport } from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import DialogActions from '../../components/DialogActions.vue'
import LinkField from '../../components/LinkField.vue'
import { errorMessage } from '../../docActions'

const router = useRouter()
const report = useReport('reports.chart', () => ({ company: company.value }))
const find = ref('')
const used = ref(false)
const closed = reactive<Record<string, boolean>>({})
watch(company, () => Object.keys(closed).forEach((k) => delete closed[k]))

const rows = computed(() => {
  const all: any[] = report.data?.rows || []
  const text = find.value.trim().toLowerCase()
  if (text) return all.filter((r) => `${r.account_number || ''} ${r.account_name}`.toLowerCase().includes(text))
  const parents = Object.fromEntries(all.map((r) => [r.name, r.parent_account]))
  const inUse = new Set<string>()
  for (const r of all) if (!r.is_group && r.used) for (let a = r.name; a && !inUse.has(a); a = parents[a]) inUse.add(a)
  const out: any[] = []
  let hiddenUnder = -1
  for (const r of all) {
    if (hiddenUnder >= 0 && r.indent > hiddenUnder) continue
    hiddenUnder = r.is_group && closed[r.name] ? r.indent : -1
    if (used.value && !inUse.has(r.name)) continue
    out.push(r)
  }
  return out
})
function open(r: any) {
  router.push(ledgerLink({ account: r.name, from: range.from, to: range.to }))
}

const f = reactive({
  open: false, busy: false, error: '', name: '', group: false,
  account_name: '', account_number: '', account_type: '', parent: '', is_group: false, disabled: false, currency: '' as string | null,
})
/** only money itself can be kept in another currency */
const holdsMoney = computed(() => !f.is_group && ['Bank', 'Cash'].includes(f.account_type))
const TYPES = ['Bank', 'Cash', 'Receivable', 'Payable', 'Tax', 'Fixed Asset', 'Accumulated Depreciation', 'Depreciation', 'Cost of Goods Sold', 'Equity', 'Chargeable']
const headings = computed(() => (report.data?.rows || []).filter((r: any) => r.is_group))
function add(parent = '') {
  Object.assign(f, { open: true, busy: false, error: '', name: '', account_name: '', account_number: '', account_type: '', parent, is_group: false, disabled: false, currency: currency.value })
}
function edit(r: any) {
  Object.assign(f, { open: true, busy: false, error: '', name: r.name, group: !!r.is_group, account_name: r.account_name, account_number: r.account_number || '', disabled: !!r.disabled })
}
async function save() {
  if (f.busy) return
  f.busy = true
  f.error = ''
  try {
    if (f.name) {
      await ask('setup.change_account', { name: f.name, account_name: f.account_name, account_number: f.account_number, disabled: f.disabled ? 1 : 0 })
    } else {
      await ask('setup.add_account', {
        company: company.value, parent: f.parent, account_name: f.account_name, account_number: f.account_number,
        account_type: f.account_type, is_group: f.is_group ? 1 : 0, currency: (holdsMoney.value && f.currency) || null,
      })
    }
    toast.success(f.name ? 'The account is saved.' : `${f.account_name} is added.`)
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
    `Chart of accounts ${company.value} ${today()}`,
    ['Number', 'Account', 'Under', 'Kind', 'Type', `Balance (${currency.value})`, 'Out of use'],
    report.data.rows.map((r: any) => [r.account_number, r.account_name, r.parent_account, r.root_type, r.is_group ? 'Heading' : r.account_type, r.balance, r.disabled ? 'Yes' : '']),
  )
}
</script>

<template>
  <div>
    <SectionHead title="Chart of accounts" sub="Every account and what it holds today. A heading holds what is under it." csv print :on="today()" @csv="csv">
      <button v-if="accounts.can.account" type="button" class="po-btn-primary" @click="add()">
        <span class="lucide-plus size-4" aria-hidden="true" />New account
      </button>
    </SectionHead>
    <FilterBar dates="none">
      <div class="acc-wide grow">
        <label class="po-label" for="acc-find">Find an account</label>
        <input id="acc-find" v-model="find" type="search" class="po-input" placeholder="Name or number" />
      </div>
      <label class="acc-wide flex min-h-11 items-center gap-2 text-sm" style="color: var(--po-ink-2)">
        <input v-model="used" type="checkbox" class="size-4" />Only accounts in use
      </label>
    </FilterBar>
    <ReportState :report="report" :empty="!rows.length" says="No account has that name or number.">
      <div class="po-card overflow-hidden">
        <table class="acc-sheet po-keep-table">
          <thead>
            <tr>
              <th scope="col">Account</th>
              <th scope="col" class="hidden md:table-cell">Type</th>
              <th scope="col">Balance</th>
              <th v-if="accounts.can.account" scope="col" class="acc-screen w-12"><span class="sr-only">Change</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.name" :class="{ 'acc-group': r.is_group }">
              <td :style="{ paddingLeft: (find ? 0 : r.indent * 14) + 6 + 'px' }">
                <span class="flex items-center gap-1">
                  <button
                    v-if="r.is_group && !find"
                    type="button"
                    class="acc-x shrink-0"
                    :aria-expanded="!closed[r.name]"
                    :aria-label="`${closed[r.name] ? 'Show' : 'Hide'} what is under ${r.account_name}`"
                    @click="closed[r.name] = !closed[r.name]"
                  >
                    <span :class="closed[r.name] ? 'lucide-chevron-right' : 'lucide-chevron-down'" class="size-4" aria-hidden="true" />
                  </button>
                  <button type="button" class="acc-open" :class="{ 'acc-leaf': !r.is_group && !find }" @click="open(r)">
                    <span>{{ r.account_number ? r.account_number + ' ' : '' }}{{ r.account_name }}</span>
                  </button>
                  <span v-if="r.disabled" class="po-pill bg-gray-100 text-gray-700">Out of use</span>
                </span>
              </td>
              <td class="hidden md:table-cell" style="color: var(--po-muted)">{{ r.is_group ? '' : r.account_type }}</td>
              <td :class="{ 'acc-neg': r.balance < 0 }">{{ r.is_group || r.used ? money(r.balance) : '–' }}</td>
              <td v-if="accounts.can.account" class="acc-screen !px-1">
                <button type="button" class="acc-x" :aria-label="`Change ${r.account_name}`" @click="edit(r)">
                  <span class="lucide-pencil size-4" aria-hidden="true" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </ReportState>

    <Dialog v-model="f.open" :title="f.name ? 'Change the account' : 'New account'">
      <template #default>
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div class="sm:col-span-2">
            <label class="po-label" for="acc-a-name">Name</label>
            <input id="acc-a-name" v-model="f.account_name" class="po-input" maxlength="120" />
          </div>
          <div>
            <label class="po-label" for="acc-a-number">Number (if you use them)</label>
            <input id="acc-a-number" v-model="f.account_number" class="po-input" maxlength="20" />
          </div>
          <template v-if="!f.name">
            <div>
              <label class="po-label" for="acc-a-type">Type</label>
              <select id="acc-a-type" v-model="f.account_type" class="po-input" :disabled="f.is_group">
                <option value="">Ordinary</option>
                <option v-for="t in TYPES" :key="t" :value="t">{{ t }}</option>
              </select>
            </div>
            <div v-if="holdsMoney" class="sm:col-span-2">
              <label class="po-label" for="acc-a-money">The currency it is kept in</label>
              <LinkField v-model="f.currency" input-id="acc-a-money" doctype="Currency" :filters="{ enabled: 1 }" />
              <p class="mt-1 text-[13px]" style="color: var(--po-muted)">It cannot be changed once money has moved on it.</p>
            </div>
            <div class="sm:col-span-2">
              <label class="po-label" for="acc-a-under">Under</label>
              <select id="acc-a-under" v-model="f.parent" class="po-input">
                <option value="">Choose a heading…</option>
                <option v-for="h in headings" :key="h.name" :value="h.name">{{ '\u00a0\u00a0'.repeat(h.indent) }}{{ h.account_name }}</option>
              </select>
            </div>
            <label class="flex min-h-11 items-center gap-2 text-sm sm:col-span-2">
              <input v-model="f.is_group" type="checkbox" class="size-4" />It is a heading, with accounts under it
            </label>
          </template>
          <label v-else-if="!f.group" class="flex min-h-11 items-center gap-2 text-sm sm:col-span-2">
            <input v-model="f.disabled" type="checkbox" class="size-4" />Out of use (its history stays, nothing new can be posted to it)
          </label>
        </div>
        <div v-if="f.error" class="acc-error mt-4" role="alert">{{ f.error }}</div>
      </template>
      <template #actions>
        <DialogActions
          :confirm-label="f.name ? 'Save' : 'Add account'"
          :busy="f.busy"
          :disabled="!f.account_name.trim() || (!f.name && !f.parent)"
          @cancel="f.open = false"
          @confirm="save"
        />
      </template>
    </Dialog>
  </div>
</template>
