<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { call, createListResource, createResource, Dialog } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DialogActions from '../components/DialogActions.vue'
import DiscountLimits from '../components/DiscountLimits.vue'
import HoldRequests from '../components/HoldRequests.vue'
import HomeOffers from '../components/HomeOffers.vue'
import MakeOffer from '../components/studio/MakeOffer.vue'
import FilesDialog from '../components/FilesDialog.vue'
import DocForm, { type FieldDef } from '../components/DocForm.vue'
import LinkField from '../components/LinkField.vue'
import { activeCompany } from '../companyStore'
import { act, runDocMethod, setValues, submitDoc } from '../docActions'
import { confirmAct } from '../confirm'
import { can, loadPermissions } from '../permissions'
import { planHas } from '../platform'
import { localToday } from '../salesMessages'
import { projectName } from '../projectNames'

loadPermissions(['Buyer Link', 'Discount Approval Threshold', 'Site Visit', 'Property Quotation', 'Reservation', 'Sales Agreement', 'Sale Payment Plan'])

type Tab = 'visits' | 'offers' | 'holds' | 'quotations' | 'reservations' | 'agreements'
// a plan without quotations and reservations has the visits alone
const selling = planHas('sales')
const holding = selling && planHas('studio')
const allTabs: { key: Tab; label: string }[] = [
  { key: 'visits', label: 'Site Visits' },
  { key: 'offers', label: 'Offers' },
  { key: 'holds', label: 'Hold requests' },
  { key: 'quotations', label: 'Quotations' },
  { key: 'reservations', label: 'Reservations' },
  { key: 'agreements', label: 'Agreements' },
]
const tabs = selling ? allTabs.filter((t) => !['offers', 'holds'].includes(t.key) || holding) : allTabs.slice(0, 1)
const route = useRoute()
const router = useRouter()
const asked = () => tabs.find((t) => t.key === route.query.tab)?.key
const tab = ref<Tab>(asked() || (selling ? 'reservations' : 'visits'))
// a link to one of the lists works from this page too (the bell, the panel)
watch(() => route.query.tab, () => asked() && (tab.value = asked()!))
function show(key: Tab) {
  tab.value = key
  // so that the same link opens its list again after another one was looked at
  router.replace({ query: { ...route.query, tab: key } })
}
/** how many buyers wait for an answer about a home they asked us to hold */
const holdsWait = ref(0)
/** and how many about an offer */
const offersWait = ref(0)
/** the quotation an offer is being made from */
const offerFrom = ref('')
const offersSeen = ref(0)
/** the discount is settled, the price is real, and it has not run out */
const canOffer = (row: any) =>
  holding && can('Buyer Link', 'create') && ['No Discount', 'Approved'].includes(row.discount_status) && !row.price_is_demo && !['Rejected', 'Expired'].includes(row.status) && (!row.valid_till || row.valid_till >= localToday())

// Every list follows the company switcher in the top bar.
const companyFilter = () => (activeCompany.value ? { company: activeCompany.value } : {})

const visits = createListResource({
  doctype: 'Site Visit',
  filters: companyFilter(),
  fields: [
    'name', 'lead', 'lead.lead_name as lead_name', 'project', 'project.project_name as project_name',
    'property_unit', 'scheduled_on', 'conducted_by', 'status', 'feedback', 'request_note',
  ],
  orderBy: 'scheduled_on desc',
  pageLength: 50,
  auto: true,
})

const quotations = createListResource({
  doctype: 'Property Quotation',
  filters: companyFilter(),
  fields: [
    'name', 'customer', 'property_unit', 'quoted_price', 'price_is_demo', 'discount_amount', 'final_price',
    'valid_till', 'discount_status', 'discount_approved_by', 'status',
  ],
  orderBy: 'modified desc',
  pageLength: 50,
  auto: true,
})

const reservations = createListResource({
  doctype: 'Reservation',
  filters: companyFilter(),
  fields: [
    'name', 'property_unit', 'customer', 'quotation', 'sales_agent', 'sales_agent.agent_name as agent_name',
    'reserved_on', 'expiry_date', 'status',
  ],
  orderBy: '`tabReservation`.modified desc',
  pageLength: 50,
  auto: true,
})

const agreements = createListResource({
  doctype: 'Sales Agreement',
  filters: companyFilter(),
  fields: [
    'name', 'reservation', 'property_unit', 'customer', 'sale_price', 'discount_amount',
    'agreement_date', 'sale_payment_plan', 'docstatus',
  ],
  orderBy: 'modified desc',
  pageLength: 50,
  auto: true,
})

const lists = { visits, quotations, reservations, agreements }

// Headline figures are counted on the server over every record, not over the rows loaded here.
const summary = createResource({
  url: 'primeos.sales_pipeline.pipeline.summary',
  params: { company: activeCompany.value },
  auto: true,
})

function reloadAll() {
  visits.reload()
  quotations.reload()
  reservations.reload()
  agreements.reload()
  summary.reload()
}

watch(activeCompany, (company) => {
  for (const list of Object.values(lists)) {
    list.update({ filters: companyFilter() })
    list.reload()
  }
  summary.update({ params: { company } })
  summary.reload()
})

// a visit a buyer asked for on their private page or from a home's QR code
async function confirmVisit(row: { name: string }) {
  if (await act('Visit confirmed. Let the buyer know.', () => setValues('Site Visit', row.name, { status: 'Scheduled' }))) visits.reload()
}

const visitStatusStyles: Record<string, string> = {
  Requested: 'bg-violet-100 text-violet-800',
  Scheduled: 'bg-blue-100 text-blue-700',
  Completed: 'bg-green-100 text-green-700',
  'No Show': 'bg-amber-100 text-amber-700',
  Cancelled: 'bg-red-100 text-red-700',
}
const discountStatusStyles: Record<string, string> = {
  'No Discount': 'bg-gray-100 text-gray-600',
  'Pending Approval': 'bg-amber-100 text-amber-700',
  Approved: 'bg-green-100 text-green-700',
  Rejected: 'bg-red-100 text-red-700',
}
const reservationStatusStyles: Record<string, string> = {
  Active: 'bg-amber-100 text-amber-700',
  Converted: 'bg-green-100 text-green-700',
  Expired: 'bg-gray-200 text-gray-700',
  Cancelled: 'bg-red-100 text-red-700',
}
const agreementStatusLabel: Record<number, string> = { 0: 'Draft', 1: 'Signed', 2: 'Cancelled' }
const agreementStatusStyles: Record<number, string> = {
  0: 'bg-gray-100 text-gray-700',
  1: 'bg-green-100 text-green-700',
  2: 'bg-red-100 text-red-700',
}

// A reservation already has an agreement once a draft points at it (a signed one converts it).
const reservationsWithAgreement = computed(() => new Set<string>(summary.data?.draft_agreement_reservations || []))

// Approve / Reject are offered only for a discount within the user's own authority.
function canDecide(row: any) {
  const price = Number(row.quoted_price) || 0
  if (!price || !can('Property Quotation', 'write')) return false
  return (100 * (Number(row.discount_amount) || 0)) / price <= (Number(summary.data?.max_discount_percent) || 0)
}

function money(value: number | string | null | undefined) {
  return (Number(value) || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })
}
function dateTime(value: string | null) {
  return value ? value.slice(0, 16) : '—'
}
function today() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

// ---- Forms -------------------------------------------------------------------------------

const visitFields: FieldDef[] = [
  { fieldname: 'lead', label: 'Lead', type: 'link', doctype: 'Lead', reqd: true, readOnlyOnEdit: true },
  { fieldname: 'project', label: 'Project', type: 'link', doctype: 'Project', reqd: true, readOnlyOnEdit: true },
  {
    fieldname: 'property_unit',
    label: 'Unit Shown',
    type: 'link',
    doctype: 'Property Unit',
    filters: (v) => (v.project ? { project: v.project } : {}),
  },
  { fieldname: 'scheduled_on', label: 'Scheduled On', type: 'datetime', reqd: true },
  { fieldname: 'conducted_by', label: 'Conducted By', type: 'link', doctype: 'Sales Agent' },
  {
    fieldname: 'status',
    label: 'Status',
    type: 'select',
    reqd: true,
    options: ['Requested', 'Scheduled', 'Completed', 'No Show', 'Cancelled'],
  },
  { fieldname: 'feedback', label: 'Feedback', type: 'textarea' },
]

const quotationFields: FieldDef[] = [
  { fieldname: 'customer', label: 'Customer', type: 'link', doctype: 'Customer', reqd: true, readOnlyOnEdit: true },
  { fieldname: 'lead', label: 'Lead', type: 'link', doctype: 'Lead' },
  {
    fieldname: 'property_unit',
    label: 'Unit',
    type: 'link',
    doctype: 'Property Unit',
    filters: { status: 'Available' },
    reqd: true,
    readOnlyOnEdit: true,
    help: "Quoted at the unit's list price. Any reduction is entered below as a discount and needs approval.",
  },
  { fieldname: 'discount_amount', label: 'Discount Amount', type: 'number' },
  { fieldname: 'valid_till', label: 'Valid Till', type: 'date' },
  {
    fieldname: 'status',
    label: 'Status',
    type: 'select',
    reqd: true,
    options: ['Draft', 'Sent', 'Accepted', 'Rejected', 'Expired'],
  },
]

const reservationFields: FieldDef[] = [
  {
    fieldname: 'property_unit',
    label: 'Unit',
    type: 'link',
    doctype: 'Property Unit',
    filters: { status: 'Available' },
    reqd: true,
    help: 'Only Available units can be reserved. Reserving takes the unit off the market at once.',
  },
  { fieldname: 'customer', label: 'Customer', type: 'link', doctype: 'Customer', reqd: true },
  {
    fieldname: 'quotation',
    label: 'Quotation',
    type: 'link',
    doctype: 'Property Quotation',
    filters: (v) => ({
      discount_status: ['in', ['No Discount', 'Approved']],
      status: ['not in', ['Rejected', 'Expired']],
      ...(v.property_unit ? { property_unit: v.property_unit } : {}),
      ...(v.customer ? { customer: v.customer } : {}),
    }),
    clearOn: ['property_unit', 'customer'],
    help: 'Optional. Only quotations for this unit and customer whose discount is settled.',
  },
  { fieldname: 'sales_agent', label: 'Sales Agent', type: 'link', doctype: 'Sales Agent' },
  { fieldname: 'reservation_fee', label: 'Reservation Fee', type: 'number' },
  { fieldname: 'reserved_on', label: 'Reserved On', type: 'date', reqd: true },
  { fieldname: 'expiry_date', label: 'Expiry Date', type: 'date', reqd: true },
]

const agreementFields: FieldDef[] = [
  {
    fieldname: 'reservation',
    label: 'Reservation',
    type: 'link',
    doctype: 'Reservation',
    filters: { status: 'Active' },
    reqd: true,
    readOnlyOnEdit: true,
  },
  {
    fieldname: 'sale_price',
    label: 'Sale Price',
    type: 'number',
    reqd: true,
    help: "Cannot be below the unit's list price; a reduction goes in Discount Amount.",
  },
  {
    fieldname: 'discount_amount',
    label: 'Discount Amount',
    type: 'number',
    help: 'A discount approved on the quotation carries over. Anything more needs your own discount authority.',
  },
  { fieldname: 'agreement_date', label: 'Agreement Date', type: 'date', reqd: true },
]

// A hold is kept longer (or let go sooner) by moving the day it runs out.
const holdFields: FieldDef[] = [
  { fieldname: 'expiry_date', label: 'Hold until', type: 'date', reqd: true, help: 'The home goes back on sale by itself the day after.' },
]

const formConfig = {
  hold: { doctype: 'Reservation', label: 'Hold', fields: holdFields },
  visit: { doctype: 'Site Visit', label: 'Site Visit', fields: visitFields },
  quotation: { doctype: 'Property Quotation', label: 'Quotation', fields: quotationFields },
  reservation: { doctype: 'Reservation', label: 'Reservation', fields: reservationFields },
  agreement: { doctype: 'Sales Agreement', label: 'Sales Agreement', fields: agreementFields },
}
type FormKind = keyof typeof formConfig

const form = reactive<{ open: boolean; kind: FormKind; name: string | null; defaults: Record<string, any> }>({
  open: false,
  kind: 'reservation',
  name: null,
  defaults: {},
})
const currentForm = computed(() => formConfig[form.kind])

function openForm(kind: FormKind, name: string | null = null, defaults: Record<string, any> = {}) {
  form.kind = kind
  form.name = name
  form.defaults = defaults
  form.open = true
}

const newActions: Record<Exclude<Tab, 'holds' | 'offers'>, { kind: FormKind; label: string; defaults: () => Record<string, any> }> = {
  visits: { kind: 'visit', label: 'New Site Visit', defaults: () => ({ status: 'Scheduled' }) },
  quotations: { kind: 'quotation', label: 'New Quotation', defaults: () => ({ status: 'Draft', discount_amount: 0 }) },
  reservations: { kind: 'reservation', label: 'New Reservation', defaults: () => ({ reserved_on: today() }) },
  agreements: { kind: 'agreement', label: 'New Agreement', defaults: () => ({ agreement_date: today() }) },
}

// The Studio's "Book a viewing" lands here with the project and the home to show.
onMounted(() => {
  if (route.query.new !== 'visit') return
  const str = (v: unknown) => (typeof v === 'string' && v ? v : undefined)
  const defaults = { status: 'Scheduled', project: str(route.query.project), property_unit: str(route.query.unit) }
  tab.value = 'visits'
  router.replace({ query: {} })
  // Permissions arrive a moment after the page: open the form once they say it is allowed.
  let opened = false
  watch(
    () => can('Site Visit', 'create'),
    (ok) => {
      if (!ok || opened) return
      opened = true
      openForm('visit', null, defaults)
    },
    { immediate: true },
  )
})

let draftSeq = 0
async function draftAgreement(reservation: string) {
  // Start from the unit's list price and the discount already approved on the quotation.
  const mine = ++draftSeq
  let defaults: Record<string, any> = { reservation, agreement_date: today() }
  try {
    const d = await call('primeos.sales_pipeline.pipeline.agreement_defaults', { reservation })
    defaults = { ...defaults, sale_price: d.sale_price, discount_amount: d.discount_amount }
  } catch {
    // The form still opens; the server validates whatever is entered.
  }
  // Only the latest click opens a form, and not over one the user opened meanwhile.
  if (mine === draftSeq && !form.open) openForm('agreement', null, defaults)
}

async function onReservationPicked(fieldname: string, values: Record<string, any>) {
  if (form.kind !== 'agreement' || form.name || fieldname !== 'reservation' || !values.reservation) return
  try {
    const d = await call('primeos.sales_pipeline.pipeline.agreement_defaults', { reservation: values.reservation })
    if (values.reservation === d.reservation) {
      values.sale_price = d.sale_price
      values.discount_amount = d.discount_amount
    }
  } catch {
    // Leave the fields for the user to fill.
  }
}

function onSaved() {
  if (form.kind === 'visit') visits.reload()
  else reloadAll()
}

// ---- Record actions ----------------------------------------------------------------------

function decideDiscount(row: any, approve: boolean) {
  confirmAct({
    title: approve ? 'Approve discount' : 'Reject discount',
    message: `${row.name}: a discount of ${money(row.discount_amount)} on ${money(row.quoted_price)} for ${row.customer}, unit ${row.property_unit}.`,
    confirmLabel: approve ? 'Approve' : 'Reject',
    danger: !approve,
    done: approve ? 'Discount approved' : 'Discount rejected',
    // The figures shown above go with the request: the server refuses if the quotation has been
    // edited since this list was loaded, so nobody approves numbers they did not see.
    action: () =>
      runDocMethod('Property Quotation', row.name, approve ? 'approve_discount' : 'reject_discount', {
        expected_price: row.quoted_price,
        expected_discount: row.discount_amount,
      }),
    then: reloadAll,
  })
}

function cancelReservation(row: any) {
  confirmAct({
    title: 'Cancel reservation',
    message: `${row.name} for ${row.customer} will be cancelled and unit ${row.property_unit} goes back to Available.`,
    confirmLabel: 'Cancel reservation',
    danger: true,
    done: 'Reservation cancelled',
    action: () => runDocMethod('Reservation', row.name, 'cancel_reservation'),
    then: reloadAll,
  })
}

function cancelAgreement(row: any) {
  confirmAct({
    title: 'Cancel signed agreement',
    message:
      `${row.name} with ${row.customer} is cancelled for good. Unit ${row.property_unit} goes back to Reserved, ` +
      `its reservation is open again and the agent's commission is withdrawn.\n\nWhat the buyer has already paid stays in the accounts until it is refunded there.`,
    confirmLabel: 'Cancel agreement',
    danger: true,
    done: 'Agreement cancelled',
    action: () => call('frappe.client.cancel', { doctype: 'Sales Agreement', name: row.name }),
    then: reloadAll,
  })
}

const files = reactive({ open: false, name: '' })
function openFiles(row: any) {
  Object.assign(files, { open: true, name: row.name })
}
const limitsOpen = ref(false)

function signAgreement(row: any) {
  confirmAct({
    title: 'Sign agreement',
    message:
      `Signing ${row.name} marks unit ${row.property_unit} as Sold to ${row.customer}, closes the ` +
      `reservation and records the sales agent's commission.\n\nA signed agreement can no longer be edited.`,
    confirmLabel: 'Sign agreement',
    done: 'Agreement signed',
    action: () => submitDoc('Sales Agreement', row.name),
    then: reloadAll,
  })
}

function discardDraft(row: any) {
  confirmAct({
    title: 'Discard draft agreement',
    message: `${row.name} for ${row.customer} is an unsigned draft and will be deleted. The reservation stays Active.`,
    confirmLabel: 'Discard draft',
    danger: true,
    done: 'Draft discarded',
    action: () => runDocMethod('Sales Agreement', row.name, 'discard_draft'),
    then: reloadAll,
  })
}

const plan = reactive<{ open: boolean; agreement: any; template: string | null; busy: boolean }>({
  open: false,
  agreement: null,
  template: null,
  busy: false,
})

async function createPlan() {
  if (plan.busy || !plan.template) return
  plan.busy = true
  const ok = await act('Payment plan created', () =>
    runDocMethod('Sales Agreement', plan.agreement.name, 'create_payment_plan', { template: plan.template }),
  )
  plan.busy = false
  if (ok) {
    plan.open = false
    agreements.reload()
  }
}
</script>

<template>
  <AppShell>
    <h2 class="po-page-title">Sales Pipeline</h2>
    <p class="po-page-sub">
      {{ selling ? "From site visit to signed agreement. The unit's availability moves with each step." : 'Every viewing: the date, the home and the person who came.' }}
    </p>

    <div v-if="selling" class="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
      <div class="po-kpi po-tone-amber">
        <span class="po-kpi-icon"><span class="lucide-bookmark-check" aria-hidden="true" /></span>
        <div class="po-kpi-label">Active Reservations</div>
        <div class="po-kpi-value">{{ summary.data?.active_reservations ?? '—' }}</div>
      </div>
      <div class="po-kpi po-tone-amber">
        <span class="po-kpi-icon"><span class="lucide-badge-percent" aria-hidden="true" /></span>
        <div class="po-kpi-label">Discounts Awaiting Approval</div>
        <div class="po-kpi-value">{{ summary.data?.pending_discounts ?? '—' }}</div>
      </div>
      <div class="po-kpi po-tone-emerald">
        <span class="po-kpi-icon"><span class="lucide-file-signature" aria-hidden="true" /></span>
        <div class="po-kpi-label">Signed Agreements</div>
        <div class="po-kpi-value">{{ summary.data?.signed_agreements ?? '—' }}</div>
      </div>
      <div class="po-kpi po-tone-indigo">
        <span class="po-kpi-icon"><span class="lucide-banknote" aria-hidden="true" /></span>
        <div class="po-kpi-label">Signed Value (Net)</div>
        <div class="po-kpi-value po-kpi-money">{{ summary.data ? money(summary.data.signed_value) : '—' }}</div>
      </div>
    </div>

    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <div class="po-tabs" role="tablist" aria-label="Sales pipeline stages">
        <button
          v-for="t in tabs"
          :key="t.key"
          type="button"
          role="tab"
          :aria-selected="tab === t.key"
          class="po-tab"
          :class="tab === t.key ? 'po-tab-active' : ''"
          @click="show(t.key)"
        >
          {{ t.label }}<span v-if="t.key === 'holds' && holdsWait" class="po-tab-count">{{ holdsWait }}</span><span v-if="t.key === 'offers' && offersWait" class="po-tab-count">{{ offersWait }}</span>
        </button>
      </div>
      <button v-if="tab === 'quotations' && can('Discount Approval Threshold', 'write')" class="po-btn ml-auto" @click="limitsOpen = true">Discount limits</button>
      <button
        v-if="tab !== 'holds' && tab !== 'offers' && can(formConfig[newActions[tab].kind].doctype, 'create')"
        class="po-btn-primary"
        @click="openForm(newActions[tab].kind, null, newActions[tab].defaults())"
      >
        {{ newActions[tab].label }}
      </button>
    </div>

    <HoldRequests v-if="holding" v-show="tab === 'holds'" :shown="tab === 'holds'" @waiting="(n) => (holdsWait = n)" @reserved="reloadAll()" />
    <HomeOffers v-if="holding" v-show="tab === 'offers'" :key="`offers-${offersSeen}`" :shown="tab === 'offers'" @waiting="(n) => (offersWait = n)" />
    <MakeOffer v-if="offerFrom" :quotation="offerFrom" @close="offerFrom = ''" @made="offersSeen++" />
    <template v-if="tab === 'holds' || tab === 'offers'" />
    <div v-else-if="lists[tab].loading && !lists[tab].data" class="text-sm text-gray-500">Loading…</div>
    <div v-else-if="lists[tab].error" class="po-alert">
      Could not load: {{ lists[tab].error.messages?.[0] || lists[tab].error.message }}
    </div>

    <!-- Site visits -->
    <template v-else-if="tab === 'visits'">
      <div
        v-if="!visits.data?.length"
        class="po-empty"
      >
        No site visits recorded yet.
      </div>
      <table v-else class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Visit</th>
            <th class="px-4 py-2 font-medium">Lead</th>
            <th class="px-4 py-2 font-medium">Project</th>
            <th class="px-4 py-2 font-medium">Unit</th>
            <th class="px-4 py-2 font-medium">Scheduled</th>
            <th class="px-4 py-2 font-medium">Status</th>
            <th class="px-4 py-2"></th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in visits.data" :key="row.name">
            <td class="px-4 py-3 font-medium text-gray-900">{{ row.name }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.lead_name || row.lead }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.project_name || projectName(row.project) }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.property_unit || '—' }}</td>
            <td class="px-4 py-3 text-gray-600">{{ dateTime(row.scheduled_on) }}</td>
            <td class="px-4 py-3">
              <span class="po-pill" :class="visitStatusStyles[row.status] || 'bg-gray-100 text-gray-700'">{{ row.status }}</span>
              <div v-if="row.request_note" class="mt-1 max-w-60 whitespace-pre-line break-words text-xs text-gray-600" style="overflow-wrap: anywhere">{{ row.request_note }}</div>
            </td>
            <td class="whitespace-nowrap px-4 py-3 text-right">
              <button v-if="row.status === 'Requested' && can('Site Visit', 'write')" class="po-link mr-4" @click="confirmVisit(row)">Confirm</button>
              <button v-if="can('Site Visit', 'write')" class="po-link" @click="openForm('visit', row.name)">
                Update
              </button>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="visits.hasNextPage" class="mt-3 text-center">
        <button class="po-btn" :disabled="visits.list.loading" @click="visits.next()">
          {{ visits.list.loading ? 'Loading…' : 'Load more' }}
        </button>
      </div>
    </template>

    <!-- Quotations -->
    <template v-else-if="tab === 'quotations'">
      <div
        v-if="!quotations.data?.length"
        class="po-empty"
      >
        No quotations yet.
      </div>
      <table v-else class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Quotation</th>
            <th class="px-4 py-2 font-medium">Customer</th>
            <th class="px-4 py-2 font-medium">Unit</th>
            <th class="px-4 py-2 text-right font-medium">Quoted</th>
            <th class="px-4 py-2 text-right font-medium">Discount</th>
            <th class="px-4 py-2 text-right font-medium">Final</th>
            <th class="px-4 py-2 font-medium">Discount Approval</th>
            <th class="px-4 py-2 font-medium">Status</th>
            <th class="px-4 py-2"></th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in quotations.data" :key="row.name">
            <td class="px-4 py-3 font-medium text-gray-900">{{ row.name }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.customer }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.property_unit }}</td>
            <td class="px-4 py-3 text-right tabular-nums text-gray-600">{{ money(row.quoted_price) }}</td>
            <td class="px-4 py-3 text-right tabular-nums text-gray-600">{{ Number(row.discount_amount) ? money(row.discount_amount) : '—' }}</td>
            <td class="px-4 py-3 text-right tabular-nums font-medium text-gray-900">{{ money(row.final_price) }}<div v-if="row.price_is_demo" class="po-demo mt-1">Demo price</div></td>
            <td class="px-4 py-3">
              <span class="po-pill" :class="discountStatusStyles[row.discount_status] || 'bg-gray-100 text-gray-700'">{{ row.discount_status }}</span>
              <div v-if="row.discount_status === 'Approved' && row.discount_approved_by" class="mt-0.5 text-xs text-gray-400">by {{ row.discount_approved_by }}</div>
            </td>
            <td class="px-4 py-3 text-gray-600">{{ row.status }}</td>
            <td class="whitespace-nowrap px-4 py-3 text-right">
              <template v-if="row.discount_status === 'Pending Approval' && canDecide(row)">
                <button class="mr-3 po-link-success" @click="decideDiscount(row, true)">Approve</button>
                <button class="mr-3 po-link-danger" @click="decideDiscount(row, false)">Reject</button>
              </template>
              <button v-if="canOffer(row)" class="mr-3 po-link" @click="offerFrom = row.name">Offer page</button>
              <button v-if="can('Property Quotation', 'write')" class="po-link" @click="openForm('quotation', row.name)">
                Edit
              </button>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="quotations.hasNextPage" class="mt-3 text-center">
        <button class="po-btn" :disabled="quotations.list.loading" @click="quotations.next()">
          {{ quotations.list.loading ? 'Loading…' : 'Load more' }}
        </button>
      </div>
    </template>

    <!-- Reservations -->
    <template v-else-if="tab === 'reservations'">
      <div
        v-if="!reservations.data?.length"
        class="po-empty"
      >
        No reservations yet.
      </div>
      <table v-else class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Reservation</th>
            <th class="px-4 py-2 font-medium">Unit</th>
            <th class="px-4 py-2 font-medium">Customer</th>
            <th class="px-4 py-2 font-medium">Agent</th>
            <th class="px-4 py-2 font-medium">Reserved</th>
            <th class="px-4 py-2 font-medium">Expires</th>
            <th class="px-4 py-2 font-medium">Status</th>
            <th class="px-4 py-2"></th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in reservations.data" :key="row.name">
            <td class="whitespace-nowrap px-4 py-3 font-medium text-gray-900">{{ row.name }}</td>
            <td class="whitespace-nowrap px-4 py-3 text-gray-600">{{ row.property_unit }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.customer }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.agent_name || row.sales_agent || '—' }}</td>
            <td class="whitespace-nowrap px-4 py-3 text-gray-600">{{ row.reserved_on }}</td>
            <td class="whitespace-nowrap px-4 py-3 text-gray-600">{{ row.expiry_date }}</td>
            <td class="px-4 py-3">
              <span class="po-pill" :class="reservationStatusStyles[row.status] || 'bg-gray-100 text-gray-700'">{{ row.status }}</span>
            </td>
            <td class="whitespace-nowrap px-4 py-3 text-right">
              <template v-if="row.status === 'Active'">
                <button
                  v-if="can('Sales Agreement', 'create') && !reservationsWithAgreement.has(row.name)"
                  class="mr-3 po-link"
                  @click="draftAgreement(row.name)"
                >
                  Draw up agreement
                </button>
                <span v-if="reservationsWithAgreement.has(row.name)" class="inline-block max-w-[180px] whitespace-normal text-xs text-gray-500">
                  Agreement drafted — sign or discard it under Agreements
                </span>
                <template v-else-if="can('Reservation', 'write')">
                  <button class="mr-3 po-link" @click="openForm('hold', row.name)">Extend</button>
                  <button class="po-link-danger" @click="cancelReservation(row)">Cancel</button>
                </template>
              </template>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="reservations.hasNextPage" class="mt-3 text-center">
        <button class="po-btn" :disabled="reservations.list.loading" @click="reservations.next()">
          {{ reservations.list.loading ? 'Loading…' : 'Load more' }}
        </button>
      </div>
    </template>

    <!-- Agreements -->
    <template v-else>
      <div
        v-if="!agreements.data?.length"
        class="po-empty"
      >
        No sales agreements yet. An agreement is drawn up from an Active reservation.
      </div>
      <table v-else class="po-table">
        <thead class="po-thead">
          <tr>
            <th class="px-4 py-2 font-medium">Agreement</th>
            <th class="px-4 py-2 font-medium">Unit</th>
            <th class="px-4 py-2 font-medium">Customer</th>
            <th class="px-4 py-2 text-right font-medium">Sale Price</th>
            <th class="px-4 py-2 text-right font-medium">Discount</th>
            <th class="px-4 py-2 font-medium">Date</th>
            <th class="px-4 py-2 font-medium">Payment Plan</th>
            <th class="px-4 py-2 font-medium">Status</th>
            <th class="px-4 py-2"></th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-200">
          <tr v-for="row in agreements.data" :key="row.name">
            <td class="px-4 py-3 font-medium text-gray-900">{{ row.name }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.property_unit }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.customer }}</td>
            <td class="px-4 py-3 text-right tabular-nums text-gray-600">{{ money(row.sale_price) }}</td>
            <td class="px-4 py-3 text-right tabular-nums text-gray-600">{{ Number(row.discount_amount) ? money(row.discount_amount) : '—' }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.agreement_date }}</td>
            <td class="px-4 py-3 text-gray-600">{{ row.sale_payment_plan || '—' }}</td>
            <td class="px-4 py-3">
              <span class="po-pill" :class="agreementStatusStyles[row.docstatus] || 'bg-gray-100 text-gray-700'">{{ agreementStatusLabel[row.docstatus] || row.docstatus }}</span>
            </td>
            <td class="whitespace-nowrap px-4 py-3 text-right">
              <template v-if="row.docstatus === 0">
                <button v-if="can('Sales Agreement', 'write')" class="mr-3 po-link" @click="openForm('agreement', row.name)">Edit</button>
                <button v-if="can('Sales Agreement', 'submit')" class="mr-3 po-link-success" @click="signAgreement(row)">Sign</button>
                <button v-if="can('Sales Agreement', 'write')" class="po-link-danger" @click="discardDraft(row)">Discard</button>
              </template>
              <button
                v-else-if="row.docstatus === 1 && !row.sale_payment_plan && can('Sale Payment Plan', 'create')"
                class="po-link"
                @click="Object.assign(plan, { open: true, agreement: row, template: null, busy: false })"
              >
                Create payment plan
              </button>
              <button class="ml-3 po-link" @click="openFiles(row)">Files</button>
              <button v-if="row.docstatus === 1 && can('Sales Agreement', 'cancel')" class="ml-3 po-link-danger" @click="cancelAgreement(row)">Cancel</button>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="agreements.hasNextPage" class="mt-3 text-center">
        <button class="po-btn" :disabled="agreements.list.loading" @click="agreements.next()">
          {{ agreements.list.loading ? 'Loading…' : 'Load more' }}
        </button>
      </div>
    </template>

    <DocForm
      v-model="form.open"
      :title="`${form.name ? 'Edit' : 'New'} ${currentForm.label}`"
      :doctype="currentForm.doctype"
      :name="form.name"
      :fields="currentForm.fields"
      :defaults="form.defaults"
      :on-change="onReservationPicked"
      @saved="onSaved"
    />

    <FilesDialog v-model="files.open" doctype="Sales Agreement" :name="files.name" :may-add="can('Sales Agreement', 'write')" />
    <DiscountLimits v-model="limitsOpen" @saved="summary.reload()" />

    <Dialog v-model="plan.open" title="Create payment plan">
      <template #actions>
        <DialogActions
          confirm-label="Create"
          :busy="plan.busy"
          :disabled="!plan.template"
          @cancel="plan.open = false"
          @confirm="createPlan"
        />
      </template>
      <template #default>
        <p class="mb-3 text-sm text-gray-600">
          For {{ plan.agreement?.name }} — {{ plan.agreement?.customer }}, unit {{ plan.agreement?.property_unit }}, net
          {{ money((Number(plan.agreement?.sale_price) || 0) - (Number(plan.agreement?.discount_amount) || 0)) }}.
        </p>
        <label class="po-label" for="plan-template">Payment Plan Template</label>
        <LinkField v-model="plan.template" doctype="Payment Plan Template" input-id="plan-template" />
        <p class="mt-1 text-xs text-gray-400">
          Choose the template to copy. Its installments and due dates are filled in from the agreement date, and
          you can adjust the plan afterwards in Payment Plans.
        </p>
      </template>
    </Dialog>
  </AppShell>
</template>
