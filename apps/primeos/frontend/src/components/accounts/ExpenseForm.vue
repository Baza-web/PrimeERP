<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Dialog } from 'frappe-ui'
import { ask, company, currency, expenseForm, posted, today } from '../../accounts'
import { errorMessage } from '../../docActions'
import DialogActions from '../DialogActions.vue'
import AccountSelect, { accountRow } from './AccountSelect.vue'
import PaperTray from './PaperTray.vue'

// An expense paid on the spot, from the cash box or the bank.
const busy = ref(false)
const error = ref('')
const show = computed({ get: () => !!expenseForm.value, set: (v) => !v && !busy.value && (expenseForm.value = null) })
const f = reactive({ account: '', expense: '', amount: '' as string | number, date: today(), remark: '', reference: '', project: '' })
const papers = ref<File[]>([])
const projects = ref<{ name: string; project_name: string }[]>([])
watch(expenseForm, (open) => {
  if (!open) return
  error.value = ''
  Object.assign(f, { account: open.account || '', expense: '', amount: '', date: today(), remark: '', reference: '', project: '' })
  papers.value = []
  projects.value = []
  ask('budgets.projects', { company: company.value }).then((rows) => (projects.value = rows)).catch(() => {})
})
const fromBank = computed(() => accountRow(company.value, f.account)?.account_type === 'Bank')
const problem = computed(() => {
  if (!(Number(f.amount) > 0)) return 'Enter the amount.'
  if (!f.expense) return 'Choose what kind of expense it is.'
  if (!f.account) return 'Choose what it was paid from.'
  if (!f.remark.trim()) return 'Say what it was for.'
  if (!f.date || f.date > today()) return 'Give the day it was paid (not in the future).'
  if (fromBank.value && !f.reference.trim()) return 'Give the transfer or cheque number.'
  return ''
})
async function save() {
  if (busy.value || problem.value) return
  busy.value = true
  error.value = ''
  try {
    const got = await ask('entries.spend', {
      company: company.value,
      account: f.account,
      expense_account: f.expense,
      amount: Number(f.amount),
      remark: f.remark,
      posting_date: f.date,
      reference_no: f.reference.trim() || null,
      project: f.project || null,
    })
    expenseForm.value = null
    await posted(got, papers.value)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Dialog v-model="show" title="Record an expense" size="xl">
    <template #default>
      <p class="mb-4 text-[13px]" style="color: var(--po-muted)">
        {{ company }}, in {{ currency }}. For a supplier’s bill, record the payment under Payments instead.
      </p>
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label class="po-label" for="acc-exp-amount">Amount</label>
          <input id="acc-exp-amount" v-model="f.amount" type="number" min="0" step="0.01" inputmode="decimal" class="po-input" />
        </div>
        <div>
          <label class="po-label" for="acc-exp-date">Paid on</label>
          <input id="acc-exp-date" v-model="f.date" type="date" :max="today()" class="po-input" />
        </div>
        <div>
          <label class="po-label" for="acc-exp-kind">Kind of expense</label>
          <AccountSelect v-model="f.expense" input-id="acc-exp-kind" :company="company" :roots="['Expense']" />
        </div>
        <div>
          <label class="po-label" for="acc-exp-from">Paid from</label>
          <AccountSelect v-model="f.account" input-id="acc-exp-from" :company="company" :kinds="['Cash', 'Bank']" />
        </div>
        <div class="sm:col-span-2">
          <label class="po-label" for="acc-exp-what">What it was for</label>
          <input id="acc-exp-what" v-model="f.remark" class="po-input" maxlength="500" />
        </div>
        <div v-if="fromBank" class="sm:col-span-2">
          <label class="po-label" for="acc-exp-ref">Transfer or cheque number</label>
          <input id="acc-exp-ref" v-model="f.reference" class="po-input" maxlength="140" />
        </div>
        <div v-if="projects.length" class="sm:col-span-2">
          <label class="po-label" for="acc-exp-project">Project (only if it was for one)</label>
          <select id="acc-exp-project" v-model="f.project" class="po-input">
            <option value="">No project</option>
            <option v-for="p in projects" :key="p.name" :value="p.name">{{ p.project_name }}</option>
          </select>
        </div>
        <PaperTray id="acc-exp-paper" v-model="papers" class="sm:col-span-2" label="Receipt" :busy="busy" />
      </div>
      <div v-if="error" class="acc-error mt-4" role="alert">{{ error }}</div>
      <p v-else-if="problem" class="mt-4 text-[13px]" style="color: var(--po-muted)">{{ problem }}</p>
    </template>
    <template #actions>
      <DialogActions confirm-label="Post expense" :busy="busy" :disabled="!!problem" @cancel="show = false" @confirm="save" />
    </template>
  </Dialog>
</template>
