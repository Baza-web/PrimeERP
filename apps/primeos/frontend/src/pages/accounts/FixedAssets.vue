<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { Dialog, toast } from 'frappe-ui'
import { accounts, ask, changed, company, currency, day, money, openEntry, saveCsv, today, useReport } from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'
import DialogActions from '../../components/DialogActions.vue'
import LinkField from '../../components/LinkField.vue'
import { confirmAct } from '../../confirm'
import { deskUrl, errorMessage } from '../../docActions'

const report = useReport('setup.assets', () => ({ company: company.value }))
const d = computed(() => report.data)
const gone = ref(false)
const rows = computed(() => (d.value?.rows || []).filter((r: any) => r.gone === gone.value))
const opened = ref('')
const one = useReport('setup.asset', () => (opened.value ? { name: opened.value } : null))
const a = computed(() => one.data)

const f = reactive({
  open: false, busy: false, error: '', item: null as string | null, name: '', location: null as string | null,
  bought: today(), amount: '' as string | number, written: '' as string | number, months: '' as string | number,
})
function add() {
  Object.assign(f, { open: true, busy: false, error: '', item: null, name: '', location: null, bought: today(), amount: '', written: '', months: '' })
}
async function save() {
  f.busy = true
  f.error = ''
  try {
    const got = await ask('setup.add_asset', {
      company: company.value, item_code: f.item, asset_name: f.name, location: f.location, purchase_date: f.bought,
      amount: Number(f.amount), written_off: Number(f.written || 0), months_written_off: Number(f.months || 0),
    })
    toast.success(`${got.name} is kept as a draft. Open it to put it on the register.`)
    f.open = false
    changed.value++
  } catch (e) {
    f.error = errorMessage(e)
  } finally {
    f.busy = false
  }
}
function post() {
  const { name, label } = a.value
  opened.value = ''
  confirmAct({
    title: `Put ${label} on the register?`,
    message: 'Its depreciation is posted by itself from then on, if its category has one.',
    confirmLabel: 'Put it on',
    done: `${label} is on the register.`,
    action: () => ask('setup.post_asset', { name }),
    then: () => changed.value++,
  })
}
function scrap() {
  const { name, label } = a.value
  opened.value = ''
  confirmAct({
    title: `Write off ${label}?`,
    message: 'What is left of its value is posted as a loss today, and it leaves the register. If it was sold, make a sales invoice for it instead.',
    confirmLabel: 'Write it off',
    danger: true,
    done: `${label} is written off.`,
    action: () => ask('setup.scrap', { name }),
    then: () => changed.value++,
  })
}
function entry(type: string, no: string) {
  opened.value = ''
  openEntry(type, no)
}
function csv() {
  saveCsv(
    `Fixed assets ${company.value} ${today()}`,
    ['Number', 'Asset', 'Category', 'Where', 'Bought', `Cost (${currency.value})`, 'Written off', 'Worth now', 'Status'],
    d.value.rows.map((r: any) => [r.name, r.label, r.category, r.location, r.bought, r.cost, r.written_off, r.value, r.status]),
  )
}
</script>

<template>
  <div>
    <SectionHead title="Fixed assets" sub="What was bought to keep: what it cost, what has been written off, and what it is worth now." csv print :on="today()" :no-export="!d?.rows.length" @csv="csv">
      <button v-if="accounts.can.asset && d?.items" type="button" class="po-btn-primary" @click="add"><span class="lucide-plus size-4" aria-hidden="true" />Add an asset</button>
    </SectionHead>
    <FilterBar dates="none">
      <div>
        <label class="po-label" for="acc-gone">Show</label>
        <select id="acc-gone" v-model="gone" class="po-input">
          <option :value="false">In use</option>
          <option :value="true">Sold or written off</option>
        </select>
      </div>
    </FilterBar>
    <ReportState :report="report">
      <div class="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
        <div class="po-kpi po-tone-sky"><div class="po-kpi-label">Cost</div><div class="po-kpi-value">{{ money(d.total.cost) }}</div></div>
        <div class="po-kpi po-tone-amber"><div class="po-kpi-label">Written off so far</div><div class="po-kpi-value">{{ money(d.total.written_off) }}</div></div>
        <div class="po-kpi po-tone-emerald"><div class="po-kpi-label">Worth now</div><div class="po-kpi-value">{{ money(d.total.value) }}</div></div>
      </div>
      <div v-if="!d.items && !d.rows.length" class="po-empty">
        <p>
          No fixed assets yet. An asset is made from an item marked “Is Fixed Asset”, whose category says which accounts it uses and how it
          loses value. Set those up once, then assets are added here or come from their purchase invoice.
        </p>
        <div class="flex flex-wrap justify-center gap-2">
          <a class="po-btn" :href="deskUrl('Asset Category')" target="_blank" rel="noopener">New asset category</a>
          <a class="po-btn" :href="deskUrl('Item')" target="_blank" rel="noopener">New item</a>
        </div>
      </div>
      <template v-else>
        <div v-if="d.drafts.length" class="po-card mb-4 p-4">
          <h3 class="po-section-title">Written, not on the register yet</h3>
          <button v-for="r in d.drafts" :key="r.name" type="button" class="acc-line" @click="opened = r.name">
            <span class="min-w-0 flex-1 truncate font-semibold">{{ r.label }}</span><span class="tabular-nums">{{ money(r.cost) }}</span>
          </button>
        </div>
        <div v-if="!rows.length" class="po-empty"><p>{{ gone ? 'Nothing was sold or written off.' : 'Nothing is on the register yet.' }}</p></div>
        <table v-else class="po-table">
          <thead class="po-thead">
            <tr>
              <th class="px-4">Asset</th>
              <th class="px-4">Category</th>
              <th class="px-4">Where</th>
              <th class="px-4">Bought</th>
              <th class="px-4 text-right">Cost</th>
              <th class="px-4 text-right">Written off</th>
              <th class="px-4 text-right">Worth now</th>
              <th class="px-4">Status</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.name">
              <td class="px-4 py-2"><button type="button" class="acc-open font-semibold" @click="opened = r.name">{{ r.label }}</button></td>
              <td class="px-4 py-2">{{ r.category }}</td>
              <td class="px-4 py-2">{{ r.location }}</td>
              <td class="whitespace-nowrap px-4 py-2">{{ day(r.bought) }}</td>
              <td class="acc-num px-4 py-2">{{ money(r.cost) }}</td>
              <td class="acc-num px-4 py-2">{{ money(r.written_off) }}</td>
              <td class="acc-num px-4 py-2 font-semibold">{{ money(r.value) }}</td>
              <td class="px-4 py-2">{{ r.status }}</td>
            </tr>
          </tbody>
        </table>
      </template>
    </ReportState>

    <Dialog :model-value="!!opened" :title="a?.label || opened" size="xl" @update:model-value="(v: boolean) => !v && (opened = '')">
      <template #default>
        <ReportState :report="one">
          <p class="mb-3 text-sm" style="color: var(--po-ink-2)">
            {{ a.name }} · {{ a.category }} · {{ a.location }}<br />Bought {{ day(a.bought) }} for {{ money(a.cost) }} {{ a.currency }}
          </p>
          <button v-if="a.purchase" type="button" class="po-link min-h-11" @click="entry('Purchase Invoice', a.purchase.voucher_no)">Its bill: {{ a.purchase.voucher_no }}</button>
          <button v-if="a.scrapped_by" type="button" class="po-link min-h-11" @click="entry('Journal Entry', a.scrapped_by)">Written off by {{ a.scrapped_by }}</button>
          <h3 class="po-section-title">Depreciation</h3>
          <p v-if="!a.schedule.length" class="text-sm" style="color: var(--po-muted)">
            {{ a.depreciates ? 'The schedule is made when it goes on the register.' : 'Its category has no depreciation, so its value stays as it is.' }}
          </p>
          <div v-else class="max-h-72 overflow-y-auto rounded-xl border" style="border-color: var(--po-line)">
            <table class="acc-sheet po-keep-table">
              <thead><tr><th scope="col">Month</th><th scope="col">Written off</th><th scope="col">Entry</th></tr></thead>
              <tbody>
                <tr v-for="(s, i) in a.schedule" :key="i">
                  <td>{{ day(s.date) }}</td>
                  <td>{{ money(s.amount) }}</td>
                  <td><button v-if="s.journal_entry" type="button" class="po-link" @click="entry('Journal Entry', s.journal_entry)">Posted</button><span v-else style="color: var(--po-muted)">To come</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </ReportState>
      </template>
      <template #actions>
        <div class="flex flex-wrap justify-end gap-2">
          <button v-if="a?.can.scrap" type="button" class="po-btn po-btn-text-danger" @click="scrap">Write it off</button>
          <button v-if="a?.can.submit" type="button" class="po-btn-primary" @click="post">Put it on the register</button>
          <button v-else type="button" class="po-btn" @click="opened = ''">Close</button>
        </div>
      </template>
    </Dialog>

    <Dialog v-model="f.open" title="Add an asset you already own" size="xl">
      <template #default>
        <p class="mb-4 text-[13px]" style="color: var(--po-muted)">
          Its cost is not posted again: it is in the books already, from its bill or the opening balances. A new purchase comes in through its
          purchase invoice.
        </p>
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div><label class="po-label" for="acc-as-item">Item</label><LinkField v-model="f.item" input-id="acc-as-item" doctype="Item" :filters="{ is_fixed_asset: 1, disabled: 0 }" /></div>
          <div><label class="po-label" for="acc-as-name">Name</label><input id="acc-as-name" v-model="f.name" class="po-input" maxlength="140" /></div>
          <div><label class="po-label" for="acc-as-where">Where it is</label><LinkField v-model="f.location" input-id="acc-as-where" doctype="Location" /></div>
          <div><label class="po-label" for="acc-as-date">Bought on</label><input id="acc-as-date" v-model="f.bought" type="date" :max="today()" class="po-input" /></div>
          <div><label class="po-label" for="acc-as-cost">What it cost ({{ currency }})</label><input id="acc-as-cost" v-model="f.amount" type="number" min="0" step="0.01" inputmode="decimal" class="po-input" /></div>
          <div><label class="po-label" for="acc-as-off">Already written off</label><input id="acc-as-off" v-model="f.written" type="number" min="0" step="0.01" inputmode="decimal" class="po-input" /></div>
          <div><label class="po-label" for="acc-as-months">Number of depreciations already posted</label><input id="acc-as-months" v-model="f.months" type="number" min="0" step="1" inputmode="numeric" class="po-input" /></div>
        </div>
        <div v-if="f.error" class="acc-error mt-4" role="alert">{{ f.error }}</div>
      </template>
      <template #actions>
        <DialogActions confirm-label="Keep as draft" :busy="f.busy" :disabled="!f.item || !f.name.trim() || !f.location || !(Number(f.amount) > 0)" @cancel="f.open = false" @confirm="save" />
      </template>
    </Dialog>
  </div>
</template>
