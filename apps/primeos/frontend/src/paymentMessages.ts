// A courteous reminder of an instalment (DECISIONS D63). The person reads it, changes it and sends it
// from their own WhatsApp or mail: nothing is sent by the app, and it says only what is on record.
import { dayOf } from './salesMessages'

export interface Owed {
  row_name: string
  installment_no: number
  label: string
  due_date: string
  amount: number
  paid_amount: number
  outstanding: number
  late: boolean
  /** the day the buyer gave for this one */
  promised_on: string | null
  /** and it is still to come */
  waits: boolean
}
export interface Reminder {
  plan: string
  customer: string
  name: string
  company: string
  currency: string
  home: string
  project: string
  mobile: string
  email: string
  rows: Owed[]
  late_days: number
  late_sum: number
  sum: number
  stage: 'broken' | 'late' | 'today' | 'soon'
  promised_on: string | null
  rests: { why: 'promised' | 'reminded' | 'no_answer'; until: string | null } | null
  before: { on: string; by: string; how: string; reached: boolean; promised_on: string | null; note: string }[]
  times: number
  sample: boolean
}

export const amountOf = (currency: string, n: number) => `${currency} ${n.toLocaleString('en-GB', { minimumFractionDigits: Number.isInteger(n) ? 0 : 2, maximumFractionDigits: 2 })}`

/** What the buyer is asked for: whatever is late or due today; only when nothing is, what comes next.
 * One they gave a later day for is left out: that day was agreed. */
export function askedFor(r: Pick<Reminder, 'rows'>, today: string): Owed[] {
  const open = r.rows.filter((o) => !o.waits)
  const now = open.filter((o) => o.due_date <= today)
  return now.length ? now : open.length ? open : r.rows
}
/** What a buyer already reminded is waited for: what they gave a day for, or what they were asked for. */
export const waitedFor = (r: Pick<Reminder, 'rows' | 'rests'>, today: string): Owed[] => (r.rests?.why === 'promised' ? r.rows.filter((o) => o.waits) : askedFor(r, today))
export const sumOf = (rows: Owed[]) => Math.round(rows.reduce((t, o) => t + o.outstanding, 0) * 100) / 100

/** the day in words, with its year when that is another one */
const day = (v: string, today: string) => dayOf(v) + (v.slice(0, 4) === today.slice(0, 4) ? '' : ` ${v.slice(0, 4)}`)

export function reminderText(r: Reminder, me: string, today: string) {
  const rows = askedFor(r, today)
  const home = [r.home && `home ${r.home}`, r.project].filter(Boolean).join(' at ') || 'your home'
  const paidPart = rows.length === 1 && rows[0].paid_amount > 0
  const total = amountOf(r.currency, sumOf(rows))
  const list = rows.map((o) => `• ${o.label}, due ${day(o.due_date, today)}: ${amountOf(r.currency, o.outstanding)}${o.paid_amount > 0 ? ' remaining' : ''}`).join('\n')
  const what = paidPart ? 'the rest of the instalment' : 'the instalment'
  const paid = 'If you have paid already, please accept my thanks, and kindly send me the receipt so that our records are right.'
  let body: string
  if (rows.length > 1) {
    const late = rows.some((o) => o.late)
    body = `${late ? `Our records show these instalments for ${home} as still open` : `A gentle note that these instalments for ${home} fall due shortly`}:\n\n${list}\n\nTogether that is ${total}. ${paid}${late ? ' Otherwise, may I ask which day would suit you?' : ''}`
  } else if (r.stage === 'broken' && r.promised_on) {
    body = `We had noted ${day(r.promised_on, today)} for ${what} for ${home}, and our records show ${total} as still open.\n\n${paid} Otherwise, may I ask which day would suit you now?`
  } else if (rows[0].late) {
    body = `Our records show ${what} for ${home}, due on ${day(rows[0].due_date, today)}, as still open: ${total}. It may simply have been overlooked.\n\n${paid} Otherwise, may I ask which day would suit you?`
  } else {
    body = `A gentle note that ${what} for ${home} falls due ${rows[0].due_date === today ? 'today' : `on ${day(rows[0].due_date, today)}`}: ${total}.\n\nIf it is already on its way, please accept my thanks. Should you need anything at all, simply write to me.`
  }
  return [`Dear ${r.name},`, `I hope you are well. ${body}`, ['With kind regards,', me, r.company].filter(Boolean).join('\n')].join('\n\n')
}
export const reminderSubject = (r: Pick<Reminder, 'home' | 'project'>) => ['Your instalment', [r.home, r.project].filter(Boolean).join(', ')].filter(Boolean).join(': ')
