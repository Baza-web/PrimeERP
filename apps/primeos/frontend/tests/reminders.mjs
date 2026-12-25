// The reminder of an instalment: courteous, exact, and nothing that is not on record.
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const vite = await createServer({ root: new URL('..', import.meta.url).pathname, configFile: false, appType: 'custom', logLevel: 'error', server: { middlewareMode: true, ws: false, watch: null }, optimizeDeps: { noDiscovery: true } })
const { reminderText, askedFor, waitedFor, sumOf, reminderSubject, amountOf } = await vite.ssrLoadModule('/src/paymentMessages.ts')
const today = '2026-12-25'
const owed = (due_date, outstanding = 3_000_000, change = {}) => ({ row_name: due_date, installment_no: 2, label: 'Month 2', due_date, amount: outstanding, paid_amount: 0, outstanding, late: due_date < today, ...change })
const buyer = (rows, change = {}) => ({ name: 'Mrs Fernando', company: 'Quay Homes Ltd', currency: 'LKR', home: 'A18-02', project: 'The Quay', rows, stage: 'late', promised_on: null, ...change })
const write = (rows, change) => reminderText(buyer(rows, change), 'Amal', today)

let text = write([owed('2027-01-01')], { stage: 'soon' })
assert.match(text, /^Dear Mrs Fernando,\n\nI hope you are well\. A gentle note that the instalment for home A18-02 at The Quay falls due on Friday,? 1 January 2027: LKR 3,000,000\./)
assert.match(text, /With kind regards,\nAmal\nQuay Homes Ltd$/)
assert.ok(!/open|overlooked/.test(text), 'nothing is late yet')
assert.match(write([owed(today)], { stage: 'today' }), /falls due today: LKR 3,000,000/)

text = write([owed('2026-12-03')])
assert.match(text, /due on Thursday,? 3 December, as still open: LKR 3,000,000/)
assert.match(text, /overlooked/)
assert.match(text, /which day would suit you\?/)

// part of it was paid: the rest is asked for, and called the rest
assert.match(write([owed('2026-12-03', 1250.5, { amount: 3000, paid_amount: 1749.5 })]), /the rest of the instalment .*LKR 1,250\.50/)

// several late ones make one message; what is not due yet is left out of it
const rows = [owed('2026-10-03'), owed('2026-11-03', 2_000_000), owed('2026-12-31')]
assert.deepEqual(askedFor({ rows }, today).map((o) => o.due_date), ['2026-10-03', '2026-11-03'])
text = write(rows)
assert.match(text, /• Month 2, due Saturday,? 3 October: LKR 3,000,000\n• Month 2, due Tuesday,? 3 November: LKR 2,000,000/)
assert.match(text, /Together that is LKR 5,000,000/)
assert.ok(!text.includes('December'))

text = write([owed('2026-12-03')], { stage: 'broken', promised_on: '2026-12-20' })
assert.match(text, /We had noted Sunday,? 20 December for the instalment for home A18-02 at The Quay, and our records show LKR 3,000,000 as still open/)

// one the buyer gave a later day for is not asked for again
const agreed = [owed('2026-12-03', 5_000_000, { waits: true, promised_on: '2027-01-10' }), owed('2026-12-24')]
text = write(agreed)
assert.ok(text.includes('LKR 3,000,000') && !text.includes('5,000,000'))
assert.deepEqual(waitedFor({ rows: agreed, rests: { why: 'promised' } }, today), [agreed[0]])
assert.deepEqual(waitedFor({ rows: agreed, rests: { why: 'reminded' } }, today), [agreed[1]])

assert.equal(sumOf([owed(today, 0.1), owed(today, 0.2)]), 0.3)
assert.equal(amountOf('USD', 1200), 'USD 1,200')
assert.equal(reminderSubject({ home: 'A18-02', project: 'The Quay' }), 'Your instalment: A18-02, The Quay')
assert.match(write([owed(today)], { stage: 'today', home: '', project: '' }), /for your home falls due/)
for (const stage of ['soon', 'today', 'late', 'broken']) assert.ok(!/undefined|null|NaN/.test(write([owed('2026-12-03')], { stage, promised_on: stage === 'broken' ? '2026-12-20' : null })))
await vite.close()
console.log('reminders: ok')
