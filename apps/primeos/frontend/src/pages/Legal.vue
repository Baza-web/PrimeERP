<script setup lang="ts">
import { computed, nextTick, reactive, ref } from 'vue'
import { call, createListResource, Dialog, toast } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DialogActions from '../components/DialogActions.vue'
import FilesDialog from '../components/FilesDialog.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import { errorMessage } from '../docActions'
import { can, loadPermissions } from '../permissions'
import { activeCompany } from '../companyStore'

loadPermissions(['Contract'])

const contracts = createListResource({
  doctype: 'Contract',
  fields: [
    'name', 'party_type', 'party_name', 'party_full_name', 'company', 'status', 'fulfilment_status',
    'start_date', 'end_date', 'fulfilment_deadline', 'document_type', 'document_name', 'docstatus',
  ],
  filters: { docstatus: ['<', 2] },
  orderBy: 'modified desc',
  pageLength: 50,
  auto: true,
})

const selected = ref<string | null>(null)
// The contract shown in the panel. Two picked quickly can be answered out of order: only the
// answer to the latest question is kept, so the panel never shows (or acts on) another contract.
const open = ref<Record<string, any> | null>(null)
const openFailed = ref(false)
const panel = ref<HTMLElement | null>(null)
let asked = 0
async function load(name: string) {
  const mine = ++asked
  openFailed.value = false
  try {
    const doc = await call('frappe.client.get', { doctype: 'Contract', name })
    if (mine === asked) open.value = doc
  } catch {
    if (mine === asked) openFailed.value = true
  }
}
async function pick(name: string) {
  if (selected.value !== name) open.value = null
  selected.value = name
  const mine = asked + 1
  await load(name)
  // On a phone the contract opens under the list: bring it into view, once it is there to be seen.
  await nextTick()
  if (mine !== asked) return
  if (window.matchMedia('(max-width: 1023px)').matches) {
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    panel.value?.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' })
  }
}

const statusStyles: Record<string, string> = {
  Unsigned: 'bg-gray-100 text-gray-700',
  Active: 'bg-green-100 text-green-700',
  Inactive: 'bg-gray-200 text-gray-600',
}

const fulfilmentStyles: Record<string, string> = {
  'N/A': 'text-gray-400',
  Unfulfilled: 'text-amber-700',
  'Partially Fulfilled': 'text-amber-700',
  Fulfilled: 'text-green-700',
  Lapsed: 'text-red-700',
}

const counts = computed(() => {
  const rows = contracts.data || []
  return {
    total: rows.length,
    active: rows.filter((r: any) => r.status === 'Active').length,
    unsigned: rows.filter((r: any) => r.status === 'Unsigned').length,
    lapsed: rows.filter((r: any) => r.fulfilment_status === 'Lapsed').length,
  }
})

// The terms are kept as formatted text. They are typed and shown here as plain paragraphs.
function escapeHtml(text: string) {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}
function termsToHtml(text: string) {
  return String(text || '')
    .split(/\n/)
    .map((line) => `<p>${escapeHtml(line) || '<br>'}</p>`)
    .join('')
}
function termsToText(html: string) {
  const marked = String(html || '').replace(/<\/(p|div|li|h[1-6])>|<br\s*\/?>/gi, '$&\n')
  // an inert parser: the stored markup is never put into the page
  const text = new DOMParser().parseFromString(marked, 'text/html').body.textContent || ''
  return text.replace(/\n{3,}/g, '\n\n').trim()
}

const partyDoctype = (values: Record<string, any>) => values.party_type || 'Customer'
const newFields: FieldDef[] = [
  { fieldname: 'party_type', label: 'The other party is a', type: 'select', reqd: true, options: ['Customer', 'Supplier', 'Employee'] },
  { fieldname: 'party_name', label: 'Other party', type: 'link', doctype: partyDoctype, reqd: true, clearOn: ['party_type'] },
  { fieldname: 'company', label: 'Our company', type: 'link', doctype: 'Company', reqd: true },
  { fieldname: 'start_date', label: 'Starts on', type: 'date', reqd: true },
  { fieldname: 'end_date', label: 'Ends on', type: 'date', help: 'Leave empty for a contract with no end date.' },
  {
    fieldname: 'contract_terms',
    label: 'Terms',
    type: 'textarea',
    reqd: true,
    help: 'The contract is saved unsigned. Record the signature once the other party has signed.',
  },
]
const editFields: FieldDef[] = [
  { fieldname: 'start_date', label: 'Starts on', type: 'date', reqd: true },
  { fieldname: 'end_date', label: 'Ends on', type: 'date', help: 'Leave empty for a contract with no end date.' },
]

const filesOpen = ref(false)
const newForm = ref(false)
const editForm = ref(false)
const newDefaults = computed(() => ({ party_type: 'Customer', company: activeCompany.value || '' }))
const completeNew = (doc: Record<string, any>) => ({ ...doc, contract_terms: termsToHtml(doc.contract_terms) })

function reload() {
  contracts.reload()
  if (selected.value) load(selected.value)
}
function saved(doc: { name?: string }) {
  contracts.reload()
  if (doc?.name) pick(doc.name)
}

// Recording the signature: who signed for the other party, and when. This also submits the
// contract, after which its dates are fixed.
// An unsigned contract can have its signature recorded; a draft can still have its dates changed.
const mayRecord = computed(() => !!open.value && open.value.docstatus < 2 && !open.value.is_signed && can('Contract', 'submit'))
const mayChange = computed(() => !!open.value && open.value.docstatus === 0 && can('Contract', 'write'))
const editName = ref<string | null>(null)
function openEdit() {
  if (!open.value) return
  editName.value = open.value.name
  editForm.value = true
}

// The day is given as a date and judged by the server's calendar: a person's own clock or time
// zone must not decide whether "today" has come.
function todayLocal() {
  const d = new Date()
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}
const sign = reactive({ open: false, busy: false, error: '', name: '', party: '', signee: '', signedOn: '' })
function openSign() {
  if (!open.value) return
  Object.assign(sign, {
    open: true,
    busy: false,
    error: '',
    name: open.value.name,
    party: open.value.party_full_name || open.value.party_name,
    signee: open.value.party_full_name || '',
    signedOn: todayLocal(),
  })
}
const signProblem = computed(() => {
  if (!sign.signee.trim()) return 'Give the name of the person who signed.'
  if (!sign.signedOn) return 'Give the day it was signed.'
  return ''
})
async function saveSign() {
  if (sign.busy || signProblem.value || !sign.name) return
  sign.busy = true
  sign.error = ''
  try {
    await call('primeos.prime_os.legal.sign_contract', {
      name: sign.name,
      signee: sign.signee.trim(),
      signed_on: sign.signedOn,
    })
    sign.open = false
    toast.success('Signature recorded')
    reload()
  } catch (e) {
    sign.error = errorMessage(e)
  } finally {
    sign.busy = false
  }
}
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div>
        <h2 class="po-page-title">Legal</h2>
        <p class="po-page-sub">Contracts and agreements, with their status and end dates.</p>
      </div>
      <div class="po-page-actions">
        <button v-if="can('Contract', 'create')" class="po-btn-primary" @click="newForm = true">
          <span class="lucide-plus" aria-hidden="true" /> New contract
        </button>
      </div>
    </div>

    <div v-if="contracts.data" class="mb-5 grid grid-cols-2 gap-4 md:grid-cols-4">
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-file-signature" aria-hidden="true" /></span>
        <div class="po-kpi-label">Total Contracts</div>
        <div class="po-kpi-value">{{ counts.total }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-circle-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Active</div>
        <div class="po-kpi-value">{{ counts.active }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-file-signature" aria-hidden="true" /></span>
        <div class="po-kpi-label">Unsigned</div>
        <div class="po-kpi-value">{{ counts.unsigned }}</div>
      </div>
      <div class="po-kpi po-tone-rose">
        <span class="po-kpi-icon"><span class="lucide-triangle-alert" aria-hidden="true" /></span>
        <div class="po-kpi-label">Lapsed</div>
        <div class="po-kpi-value">{{ counts.lapsed }}</div>
      </div>
    </div>

    <div v-if="contracts.list.loading && !contracts.data" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="contracts.list.error" class="po-alert">
      Could not load contracts: {{ contracts.list.error.messages?.[0] || contracts.list.error.message }}
    </div>
    <div v-else-if="!contracts.data || contracts.data.length === 0" class="po-empty">
      <span>No contracts yet.</span>
      <button v-if="can('Contract', 'create')" class="po-btn-primary" @click="newForm = true">
        Add the first contract
      </button>
    </div>
    <div v-else class="grid grid-cols-1 gap-4 lg:grid-cols-3">
      <div class="lg:col-span-2">
        <table class="po-table">
          <thead class="po-thead">
            <tr>
              <th class="px-4 py-2 font-medium">Party</th>
              <th class="px-4 py-2 font-medium">Company</th>
              <th class="px-4 py-2 font-medium">Status</th>
              <th class="px-4 py-2 font-medium">Fulfilment</th>
              <th class="px-4 py-2 font-medium">Start</th>
              <th class="px-4 py-2 font-medium">End / Deadline</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-200">
            <tr
              v-for="row in contracts.data"
              :key="row.name"
              class="cursor-pointer"
              :class="{ 'po-row-selected': selected === row.name }"
              tabindex="0"
              @click="pick(row.name)"
              @keydown.enter="pick(row.name)"
              @keydown.space.prevent="pick(row.name)"
            >
              <td class="px-4 py-3 font-medium text-gray-900">
                {{ row.party_full_name || row.party_name }}
                <span class="block text-xs font-normal text-gray-400">{{ row.party_type }}</span>
              </td>
              <td class="px-4 py-3 text-gray-700">{{ row.company || '—' }}</td>
              <td class="px-4 py-3">
                <span class="po-pill" :class="statusStyles[row.status] || 'bg-gray-100 text-gray-700'">
                  {{ row.status }}
                </span>
              </td>
              <td
                class="px-4 py-3 text-xs font-medium"
                :class="fulfilmentStyles[row.fulfilment_status] || 'text-gray-500'"
              >
                {{ row.fulfilment_status || 'N/A' }}
              </td>
              <td class="whitespace-nowrap px-4 py-3 text-gray-700">{{ row.start_date || '—' }}</td>
              <td class="px-4 py-3 text-gray-700">{{ row.end_date || row.fulfilment_deadline || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div ref="panel" class="po-card scroll-mt-20 p-4 lg:col-span-1">
        <div v-if="!selected" class="text-sm text-gray-500">Select a contract to read its terms.</div>
        <div v-else-if="!open && openFailed" class="po-alert">Could not open this contract.</div>
        <div v-else-if="!open" class="text-sm text-gray-500">Loading…</div>
        <template v-else>
          <div class="mb-1 text-sm font-medium text-gray-900">
            {{ open.party_full_name || open.party_name }}
          </div>
          <div class="text-xs text-gray-500">
            {{ open.name }} · {{ open.party_type }} · {{ open.company }}
          </div>
          <div class="mt-2 text-xs text-gray-600">
            {{ open.start_date || 'No start date' }} to {{ open.end_date || 'no end date' }}
          </div>
          <div v-if="open.is_signed" class="mt-1 text-xs text-green-700">
            Signed by {{ open.signee || 'the other party' }}
            <span v-if="open.signed_on">on {{ String(open.signed_on).slice(0, 10) }}</span>
          </div>
          <div v-if="open.document_name" class="mt-1 text-xs text-gray-500">
            Linked to {{ open.document_type }}: {{ open.document_name }}
          </div>
          <div class="po-panel-actions">
            <button v-if="mayRecord" class="po-btn-primary" @click="openSign">Record signature</button>
            <button v-if="mayChange" class="po-btn" @click="openEdit">Change dates</button>
            <button class="po-btn" @click="filesOpen = true"><span class="lucide-paperclip" aria-hidden="true" />Files</button>
          </div>
          <div class="po-section-title">Terms</div>
          <p class="whitespace-pre-line break-words text-sm text-gray-700">
            {{ termsToText(open.contract_terms) || 'No terms written.' }}
          </p>
        </template>
      </div>
    </div>

    <FilesDialog v-if="open" v-model="filesOpen" doctype="Contract" :name="open.name" :may-add="can('Contract', 'write')" />
    <DocForm
      v-model="newForm"
      title="New contract"
      doctype="Contract"
      :fields="newFields"
      :defaults="newDefaults"
      :before-insert="completeNew"
      submit-label="Save contract"
      @saved="saved"
    />
    <DocForm
      v-model="editForm"
      title="Change the contract's dates"
      doctype="Contract"
      :name="editName"
      :fields="editFields"
      @saved="reload"
    />
    <Dialog v-model="sign.open" title="Record signature">
      <template #default>
        <div class="space-y-4">
          <div class="rounded-lg bg-gray-50 px-3 py-2 text-sm text-gray-700">
            <div class="font-medium text-gray-900">{{ sign.party }}</div>
            <div class="text-xs text-gray-500">{{ sign.name }}</div>
          </div>
          <p class="text-sm text-gray-600">
            Record this once the other party has signed. The contract is then final: its dates and terms can no
            longer be changed here.
          </p>
          <div>
            <label for="po-sign-name" class="po-label">Signed by (for the other party)</label>
            <input id="po-sign-name" v-model="sign.signee" type="text" maxlength="140" class="po-input" autocomplete="off" />
          </div>
          <div>
            <label for="po-sign-on" class="po-label">Signed on</label>
            <input id="po-sign-on" v-model="sign.signedOn" type="date" class="po-input" />
          </div>
          <p v-if="sign.error" class="po-alert" role="alert">{{ sign.error }}</p>
          <p v-else-if="signProblem" class="text-xs font-medium text-red-700" role="alert">{{ signProblem }}</p>
        </div>
      </template>
      <template #actions>
        <DialogActions
          confirm-label="Record signature"
          :busy="sign.busy"
          :disabled="!!signProblem"
          @cancel="sign.open = false"
          @confirm="saveSign"
        />
      </template>
    </Dialog>
  </AppShell>
</template>
