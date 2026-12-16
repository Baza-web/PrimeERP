<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createResource, createListResource } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'

type PlanDoctype = 'Sale Payment Plan' | 'Payment Plan Template'
interface Row {
  name?: string
  period_label: string
  percent_of_price: number
  due_date_basis: string
  milestone?: string | null
  paid_amount?: number
  linked_payment_entry?: string | null
  due_date?: string | null
}

const CAL = 'Calendar Month from Agreement Date'
const MILESTONE = 'Construction Milestone'

const plans = createResource({ url: 'primeos.prime_os.payment_plan_builder.list_plans', auto: true })
const milestones = createListResource({
  doctype: 'Construction Milestone',
  fields: ['name', 'milestone_name', 'project'],
  orderBy: 'sequence asc',
  pageLength: 1000,
  auto: true,
})

const selected = ref<{ doctype: PlanDoctype; name: string } | null>(null)
const rows = ref<Row[]>([])
const dirty = ref(false)
const notice = ref('')
const fillPercent = ref(4)
const newTemplateName = ref('')

const doc = createResource({
  url: 'frappe.client.get',
  makeParams: () => ({ doctype: selected.value?.doctype, name: selected.value?.name }),
  onSuccess: (data: any) => loadRows(data),
})

watch(
  () => plans.data,
  (data) => {
    if (selected.value || !data) return
    const first = data.plans[0]
      ? { doctype: 'Sale Payment Plan' as const, name: data.plans[0].name }
      : data.templates[0]
        ? { doctype: 'Payment Plan Template' as const, name: data.templates[0].name }
        : null
    if (first) select(first.doctype, first.name)
  },
)

function select(doctype: PlanDoctype, name: string) {
  if (dirty.value && !window.confirm('Discard unsaved changes to this plan?')) return
  selected.value = { doctype, name }
  notice.value = ''
  doc.reload()
}

function loadRows(data: any) {
  rows.value = (data.installments || []).map((r: any) => ({
    name: r.name,
    period_label: r.period_label,
    percent_of_price: r.percent_of_price,
    due_date_basis: r.due_date_basis || CAL,
    milestone: r.milestone,
    paid_amount: r.paid_amount,
    linked_payment_entry: r.linked_payment_entry,
    due_date: r.due_date,
  }))
  dirty.value = false
}

const isSalePlan = computed(() => selected.value?.doctype === 'Sale Payment Plan')
const planSummary = computed(() =>
  isSalePlan.value ? plans.data?.plans.find((p: any) => p.name === selected.value?.name) : null,
)
const project = computed(() =>
  isSalePlan.value ? planSummary.value?.project : doc.data?.project,
)
const projectMilestones = computed(() =>
  (milestones.data || []).filter((m: any) => !project.value || m.project === project.value),
)

const total = computed(() => rows.value.reduce((sum, r) => sum + (Number(r.percent_of_price) || 0), 0))
const totalOk = computed(() => Math.abs(total.value - 100) <= 0.01)

function isLocked(row: Row) {
  return isSalePlan.value && ((row.paid_amount || 0) > 0 || !!row.linked_payment_entry)
}
const lockedCount = computed(() => rows.value.filter(isLocked).length)

function amountOf(row: Row) {
  if (!isSalePlan.value || !doc.data) return null
  return ((Number(row.percent_of_price) || 0) / 100) * (doc.data.total_price || 0)
}

function changed() {
  dirty.value = true
  notice.value = ''
}

function addRow() {
  rows.value.push({ period_label: `Month ${rows.value.length + 1}`, percent_of_price: 0, due_date_basis: CAL })
  changed()
}

function removeRow(index: number) {
  rows.value.splice(index, 1)
  changed()
}

function move(index: number, delta: number) {
  const target = index + delta
  const [row] = rows.value.splice(index, 1)
  rows.value.splice(target, 0, row)
  changed()
}

function canMove(index: number, delta: number) {
  const target = index + delta
  if (target < 0 || target >= rows.value.length) return false
  return !isLocked(rows.value[index]) && !isLocked(rows.value[target])
}

function fillRemainder() {
  const step = Number(fillPercent.value)
  let remaining = Math.round((100 - total.value) * 10000) / 10000
  if (!(step > 0) || remaining <= 0) return
  while (remaining > step + 1e-9) {
    rows.value.push({ period_label: `Month ${rows.value.length + 1}`, percent_of_price: step, due_date_basis: CAL })
    remaining = Math.round((remaining - step) * 10000) / 10000
  }
  rows.value.push({
    period_label: `Month ${rows.value.length + 1} — final balance`,
    percent_of_price: remaining,
    due_date_basis: CAL,
  })
  changed()
}

const save = createResource({
  url: 'primeos.prime_os.payment_plan_builder.save_rows',
  onSuccess: (data: any) => {
    doc.setData(data)
    loadRows(data)
    plans.reload()
    notice.value = 'Saved.'
  },
})

function submit() {
  if (!selected.value) return
  save.submit({ doctype: selected.value.doctype, name: selected.value.name, rows: JSON.stringify(rows.value) })
}

const saveTemplate = createResource({
  url: 'primeos.prime_os.payment_plan_builder.save_as_template',
  onSuccess: (name: string) => {
    newTemplateName.value = ''
    plans.reload()
    notice.value = `Saved as new template "${name}". This plan and the original template are unchanged.`
  },
})

function fmtMoney(value: number | null | undefined) {
  if (value === null || value === undefined) return '—'
  return value.toLocaleString('en-US', { maximumFractionDigits: 0 })
}

function fmtDate(value: string | null | undefined) {
  if (!value) return '—'
  return new Date(value).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

function errorText(resource: any) {
  return resource.error?.messages?.[0] || resource.error?.message
}
</script>

<template>
  <AppShell>
    <h2 class="mb-1 text-base font-medium text-gray-900">Payment Plans</h2>
    <p class="mb-4 text-sm text-gray-500">
      Installment schedules, editable per project template and per sale. Editing one customer's
      plan never changes the template it was copied from; save it as a new template to reuse it.
      Rows must total 100%. On a sale plan, a row with a recorded payment is locked and can't be
      removed, moved or re-priced. Monthly commitments and overdue amounts are on the Collections
      screen.
    </p>

    <div v-if="plans.error" class="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
      Could not load plans: {{ errorText(plans) }}
    </div>

    <div class="grid grid-cols-1 gap-4 md:grid-cols-4">
      <div class="space-y-4 md:col-span-1">
        <div class="rounded-lg border border-gray-200 bg-white">
          <div class="border-b border-gray-200 px-4 py-2 text-xs font-medium uppercase tracking-wide text-gray-500">
            Sale Plans
          </div>
          <div v-if="!plans.data?.plans.length" class="px-4 py-3 text-sm text-gray-500">
            No sale plans yet — one is created when a sale agreement is signed.
          </div>
          <button
            v-for="p in plans.data?.plans"
            :key="p.name"
            class="block w-full border-b border-gray-100 px-4 py-2 text-left text-sm last:border-0 hover:bg-gray-50"
            :class="{ 'bg-blue-50': selected?.name === p.name }"
            @click="select('Sale Payment Plan', p.name)"
          >
            <div class="font-medium text-gray-900">{{ p.customer }}</div>
            <div class="text-xs text-gray-500">{{ p.property_unit }} · LKR {{ fmtMoney(p.total_price) }}</div>
          </button>
        </div>

        <div class="rounded-lg border border-gray-200 bg-white">
          <div class="border-b border-gray-200 px-4 py-2 text-xs font-medium uppercase tracking-wide text-gray-500">
            Templates
          </div>
          <div v-if="!plans.data?.templates.length" class="px-4 py-3 text-sm text-gray-500">No templates yet.</div>
          <button
            v-for="t in plans.data?.templates"
            :key="t.name"
            class="block w-full border-b border-gray-100 px-4 py-2 text-left text-sm last:border-0 hover:bg-gray-50"
            :class="{ 'bg-blue-50': selected?.name === t.name }"
            @click="select('Payment Plan Template', t.name)"
          >
            <div class="font-medium text-gray-900">{{ t.template_name }}</div>
            <div class="text-xs text-gray-500">
              {{ t.project || 'All projects' }}<span v-if="t.is_default"> · Default</span>
            </div>
          </button>
        </div>
      </div>

      <div class="md:col-span-3">
        <div
          v-if="!selected"
          class="rounded-lg border border-dashed border-gray-300 bg-white px-4 py-8 text-center text-sm text-gray-500"
        >
          Select a sale plan or template to edit its installments.
        </div>

        <div v-else class="rounded-lg border border-gray-200 bg-white">
          <div class="flex flex-wrap items-start justify-between gap-3 border-b border-gray-200 px-4 py-3">
            <div>
              <div class="text-sm font-medium text-gray-900">
                <template v-if="isSalePlan">
                  {{ doc.data?.customer }} · {{ doc.data?.property_unit }}
                </template>
                <template v-else>{{ doc.data?.template_name }}</template>
              </div>
              <div class="text-xs text-gray-500">
                <template v-if="isSalePlan">
                  {{ selected.name }} · LKR {{ fmtMoney(doc.data?.total_price) }}
                  · from template {{ doc.data?.template || '—' }}
                  · {{ doc.data?.anchor_date ? `anchored ${fmtDate(doc.data.anchor_date)}` : 'no anchor date yet' }}
                </template>
                <template v-else>
                  Template · {{ doc.data?.project || 'All projects' }}{{ doc.data?.is_default ? ' · Default' : '' }}
                </template>
              </div>
            </div>
            <div class="text-right">
              <div class="text-xs uppercase tracking-wide text-gray-500">Total of all installments</div>
              <div class="text-lg font-semibold" :class="totalOk ? 'text-green-700' : 'text-red-600'">
                {{ total.toFixed(2) }}%
              </div>
              <div v-if="!totalOk" class="text-xs text-red-600">
                {{ total < 100 ? `${(100 - total).toFixed(2)}% still to allocate` : `${(total - 100).toFixed(2)}% over` }}
              </div>
            </div>
          </div>

          <div v-if="isSalePlan && !doc.data?.anchor_date" class="border-b border-gray-100 bg-amber-50 px-4 py-2 text-xs text-amber-800">
            Due dates are set once this plan has an anchor date (the sale agreement's date). Amounts are calculated now.
          </div>
          <div v-if="lockedCount" class="border-b border-gray-100 bg-gray-50 px-4 py-2 text-xs text-gray-600">
            {{ lockedCount }} row(s) have recorded payments and are locked.
          </div>

          <div v-if="doc.loading && !doc.data" class="px-4 py-6 text-sm text-gray-500">Loading…</div>
          <table v-else class="w-full text-sm">
            <thead class="border-b border-gray-200 bg-gray-50 text-left text-xs text-gray-500">
              <tr>
                <th class="w-10 px-3 py-2 font-medium">#</th>
                <th class="px-3 py-2 font-medium">Period</th>
                <th class="w-24 px-3 py-2 font-medium">%</th>
                <th v-if="isSalePlan" class="px-3 py-2 text-right font-medium">Amount (LKR)</th>
                <th class="px-3 py-2 font-medium">Due basis</th>
                <th v-if="isSalePlan" class="px-3 py-2 font-medium">Due date</th>
                <th class="w-28 px-3 py-2"></th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100">
              <tr v-for="(row, i) in rows" :key="row.name || `new-${i}`" :class="{ 'bg-gray-50': isLocked(row) }">
                <td class="px-3 py-1.5 text-gray-500">{{ i + 1 }}</td>
                <td class="px-3 py-1.5">
                  <input
                    v-model="row.period_label"
                    class="w-full rounded border border-gray-200 px-2 py-1 text-sm"
                    @input="changed"
                  />
                </td>
                <td class="px-3 py-1.5">
                  <input
                    v-model.number="row.percent_of_price"
                    type="number" min="0" step="0.5"
                    class="w-full rounded border border-gray-200 px-2 py-1 text-right text-sm disabled:bg-gray-100"
                    :disabled="isLocked(row)"
                    @input="changed"
                  />
                </td>
                <td v-if="isSalePlan" class="px-3 py-1.5 text-right tabular-nums text-gray-900">{{ fmtMoney(amountOf(row)) }}</td>
                <td class="px-3 py-1.5">
                  <select
                    v-model="row.due_date_basis"
                    class="rounded border border-gray-200 px-1 py-1 text-xs disabled:bg-gray-100"
                    :disabled="isLocked(row)"
                    @change="changed"
                  >
                    <option :value="CAL">Calendar month</option>
                    <option :value="MILESTONE">Construction milestone</option>
                  </select>
                  <select
                    v-if="row.due_date_basis === MILESTONE"
                    v-model="row.milestone"
                    class="ml-1 max-w-40 rounded border border-gray-200 px-1 py-1 text-xs disabled:bg-gray-100"
                    :disabled="isLocked(row)"
                    @change="changed"
                  >
                    <option :value="null">{{ projectMilestones.length ? 'Pick milestone…' : 'No milestones yet' }}</option>
                    <option v-for="m in projectMilestones" :key="m.name" :value="m.name">{{ m.milestone_name }}</option>
                  </select>
                </td>
                <td v-if="isSalePlan" class="px-3 py-1.5 text-gray-500">{{ fmtDate(row.due_date) }}</td>
                <td class="px-3 py-1.5 text-right whitespace-nowrap">
                  <span v-if="isLocked(row)" class="text-xs text-gray-500" title="Has a recorded payment">Paid · locked</span>
                  <template v-else>
                    <button class="px-1 text-gray-400 hover:text-gray-900 disabled:opacity-30" :disabled="!canMove(i, -1)" title="Move up" @click="move(i, -1)">↑</button>
                    <button class="px-1 text-gray-400 hover:text-gray-900 disabled:opacity-30" :disabled="!canMove(i, 1)" title="Move down" @click="move(i, 1)">↓</button>
                    <button class="px-1 text-gray-400 hover:text-red-600" title="Remove row" @click="removeRow(i)">✕</button>
                  </template>
                </td>
              </tr>
            </tbody>
          </table>

          <div class="flex flex-wrap items-center gap-3 border-t border-gray-200 px-4 py-3 text-sm">
            <button class="rounded-md border border-gray-300 px-3 py-1.5 font-medium text-gray-700 hover:bg-gray-50" @click="addRow">
              + Add installment row
            </button>
            <div class="flex items-center gap-2 text-gray-600">
              Fill remainder at
              <input v-model.number="fillPercent" type="number" min="0.5" step="0.5" class="w-16 rounded border border-gray-200 px-2 py-1 text-right" />
              % a month
              <button
                class="rounded-md border border-gray-300 px-3 py-1.5 font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-40"
                :disabled="total >= 100"
                @click="fillRemainder"
              >
                Fill
              </button>
            </div>
            <div class="ml-auto flex items-center gap-3">
              <span v-if="notice" class="text-green-700">{{ notice }}</span>
              <span v-else-if="dirty" class="text-amber-700">Unsaved changes</span>
              <button
                class="rounded-md bg-gray-900 px-3 py-1.5 font-medium text-white disabled:opacity-40"
                :disabled="!dirty || !totalOk || save.loading"
                @click="submit"
              >
                {{ save.loading ? 'Saving…' : 'Save' }}
              </button>
            </div>
          </div>
          <div v-if="save.error" class="border-t border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
            Not saved: {{ errorText(save) }}
          </div>

          <div v-if="isSalePlan" class="flex flex-wrap items-center gap-2 border-t border-gray-200 px-4 py-3 text-sm">
            <span class="text-gray-600">Reuse this schedule:</span>
            <input
              v-model="newTemplateName"
              placeholder="New template name"
              class="w-64 rounded border border-gray-200 px-2 py-1"
            />
            <button
              class="rounded-md border border-gray-300 px-3 py-1.5 font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-40"
              :disabled="!newTemplateName.trim() || dirty || saveTemplate.loading"
              :title="dirty ? 'Save your changes first' : ''"
              @click="saveTemplate.submit({ plan: selected.name, template_name: newTemplateName })"
            >
              Save as new template
            </button>
            <span v-if="saveTemplate.error" class="text-red-600">{{ errorText(saveTemplate) }}</span>
          </div>
        </div>
      </div>
    </div>
  </AppShell>
</template>
