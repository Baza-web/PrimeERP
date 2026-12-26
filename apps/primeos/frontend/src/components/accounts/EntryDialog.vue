<script setup lang="ts">
import { computed } from 'vue'
import { Dialog } from 'frappe-ui'
import { useRouter } from 'vue-router'
import {
  KINDS,
  STATUS_STYLE,
  amount,
  ask,
  changed,
  day,
  journalForm,
  ledgerLink,
  money,
  openEntry,
  tell,
  opened,
  range,
  short,
  useReport,
} from '../../accounts'
import { confirmAct } from '../../confirm'
import { deskUrl } from '../../docActions'
import Papers from './Papers.vue'
import ReportState from './ReportState.vue'

// One document in the ledger: both its sides, what it is, and what may be done with it here.
const router = useRouter()
const report = useReport('entries.entry', () =>
  opened.value ? { voucher_type: opened.value.type, voucher_no: opened.value.no } : null,
)
const show = computed({ get: () => !!opened.value, set: (v) => !v && (opened.value = null) })
const e = computed(() => report.data)
const total = computed(() => (e.value?.lines || []).reduce((sum: number, l: any) => sum + Number(l.debit || 0), 0))
const ours = computed(() => ['Journal Entry', 'Payment Entry'].includes(e.value?.voucher_type))

// The question opens in the app's own dialog, which sits under this one: close this one first.
function post() {
  const { voucher_type, voucher_no } = e.value
  opened.value = null
  confirmAct({
    title: `Post ${voucher_no}?`,
    message: 'It goes into the ledger and counts in every figure from then on.',
    confirmLabel: 'Post',
    done: `${voucher_no} is posted.`,
    action: () => ask('entries.submit_entry', { voucher_type, voucher_no }).then(tell),
    then: () => changed.value++,
  })
}
function cancel() {
  const { voucher_type, voucher_no, source } = e.value
  opened.value = null
  confirmAct({
    title: `Cancel ${voucher_no}?`,
    message:
      'It is taken out of the ledger. The record stays, marked cancelled, and cannot be brought back.' +
      (source ? '\nIt was received in Collections, so the instalment it paid becomes due again.' : ''),
    confirmLabel: 'Cancel the entry',
    danger: true,
    done: `${voucher_no} is cancelled.`,
    action: () => ask('entries.cancel_entry', { voucher_type, voucher_no }),
    then: () => changed.value++,
  })
}
function remove() {
  const { voucher_type, voucher_no } = e.value
  opened.value = null
  confirmAct({
    title: `Delete the draft ${voucher_no}?`,
    message: 'It was never posted, so no figure changes.',
    confirmLabel: 'Delete',
    danger: true,
    done: `${voucher_no} is deleted.`,
    action: () => ask('entries.delete_draft', { voucher_type, voucher_no }),
    then: () => changed.value++,
  })
}
function write(copy: boolean) {
  journalForm.value = { name: e.value.voucher_no, copy }
  opened.value = null
}
function ledger(account: string) {
  opened.value = null
  router.push(ledgerLink({ account, from: range.from, to: range.to }))
}
</script>

<template>
  <Dialog v-model="show" :title="opened?.no" size="2xl">
    <template #default>
      <ReportState :report="report">
        <div class="mb-4 flex flex-wrap items-center gap-2 text-sm" style="color: var(--po-ink-2)">
          <span class="font-semibold">{{ KINDS[e.kind] || e.kind || e.voucher_type }}</span>
          <span v-if="e.status" class="po-pill" :class="STATUS_STYLE[e.status]">{{ e.status }}</span>
          <span v-if="e.source" class="po-pill bg-blue-100 text-blue-700">{{ e.source.label }}</span>
          <span class="w-full text-[13px]" style="color: var(--po-muted)"
            >{{ day(e.date) }} · {{ e.company }}<template v-if="e.by"> · by {{ e.by }}</template></span
          >
          <p v-if="e.remarks" class="w-full whitespace-pre-line text-[13.5px]">{{ e.remarks }}</p>
        </div>

        <div class="overflow-hidden rounded-xl border" style="border-color: var(--po-line)">
          <table class="acc-sheet po-keep-table">
            <thead>
              <tr>
                <th scope="col">Account</th>
                <th scope="col">Debit</th>
                <th scope="col">Credit</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(l, i) in e.lines" :key="i">
                <td class="!py-1">
                  <button type="button" class="acc-open !min-h-0 py-1 font-medium" @click="ledger(l.account)">{{ short(l.account) }}</button>
                  <div v-if="l.party" class="pb-1 text-xs" style="color: var(--po-muted)">{{ l.party }}</div>
                </td>
                <td>{{ amount(l.debit) }}</td>
                <td>{{ amount(l.credit) }}</td>
              </tr>
              <tr v-if="e.lines.length" class="acc-total">
                <td>Total ({{ e.currency }})</td>
                <td>{{ money(total) }}</td>
                <td>{{ money(e.lines.reduce((s: number, l: any) => s + Number(l.credit || 0), 0)) }}</td>
              </tr>
              <tr v-else>
                <td colspan="3" class="!text-left">
                  {{ e.status === 'Draft' ? 'Not posted yet, so the ledger has nothing for it.' : 'The ledger has nothing for it.' }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <dl v-if="e.facts.length" class="mt-4 space-y-1 text-sm">
          <div v-for="(f, i) in e.facts" :key="i" class="flex flex-wrap items-center justify-between gap-x-4">
            <dt style="color: var(--po-muted)">{{ f.label }}</dt>
            <dd class="text-right font-medium" style="color: var(--po-ink)">
              <button v-if="f.voucher_no" type="button" class="po-link min-h-9" @click="openEntry(f.voucher_type, f.voucher_no)">
                {{ f.text }}
              </button>
              <span v-else-if="f.text">{{ f.text }}</span>
              <span v-if="f.money !== undefined" class="ml-2 tabular-nums">{{ money(f.money) }}{{ f.currency ? ` ${f.currency}` : '' }}</span>
              <span v-if="f.date">{{ day(f.date) }}</span>
            </dd>
          </div>
        </dl>
        <Papers
          v-if="e.readable && (e.files.length || e.can.attach)"
          :key="e.voucher_no"
          :type="e.voucher_type"
          :no="e.voucher_no"
          :files="e.files"
          :may-add="!!e.can.attach"
        />
        <p v-if="!ours && e.readable" class="mt-4 text-[13px]" style="color: var(--po-muted)">
          This was not made in Accounts, so it is changed where it was made.
          <a class="po-link" :href="deskUrl(e.voucher_type, e.voucher_no)" target="_blank" rel="noopener">Open the document</a>
        </p>
        <p v-if="!e.readable" class="mt-4 text-[13px]" style="color: var(--po-muted)">
          You see its lines in the ledger. The document itself is not open to you.
        </p>
      </ReportState>
    </template>
    <template #actions>
      <div class="flex flex-wrap justify-end gap-2">
        <button v-if="e?.can?.delete" type="button" class="po-btn po-btn-text-danger" @click="remove">Delete draft</button>
        <button v-if="e?.can?.cancel" type="button" class="po-btn po-btn-text-danger" @click="cancel">Cancel entry</button>
        <button v-if="e?.voucher_type === 'Journal Entry' && e.readable" type="button" class="po-btn" @click="write(true)">Copy</button>
        <button v-if="e?.can?.edit" type="button" class="po-btn" @click="write(false)">Edit</button>
        <button v-if="e?.can?.submit" type="button" class="po-btn-primary" @click="post">Post</button>
        <button v-else type="button" class="po-btn" @click="opened = null">Close</button>
      </div>
    </template>
  </Dialog>
</template>
