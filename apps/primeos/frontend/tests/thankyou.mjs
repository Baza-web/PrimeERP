// The thank-you after a meeting: only what is on record, and never a price that is not real unsaid.
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const vite = await createServer({ root: new URL('..', import.meta.url).pathname, configFile: false, appType: 'custom', logLevel: 'error', server: { middlewareMode: true, ws: false, watch: null }, optimizeDeps: { noDiscovery: true } })
const { thankYou, thankedHomes, addPage } = await vite.ssrLoadModule('/src/thankYou.ts')
const home = (code, change = {}) => ({ name: code, code, type_name: 'Residence 3A', bedrooms: 3, floor: 18, storeys: 1, view: 'Marina side', size_sqft: 1650, gone: false, price: 120e6, price_is_demo: false, ...change })
const sheet = (change = {}) => ({
  meeting: 'M1', buyer_name: 'Mrs Fernando', project: 'P1', project_name: 'The Quay', held_on: '2026-12-25 10:00:00', currency: 'LKR', mobile: '', email: '', not_to_contact: false,
  liked: [home('A18-02')], looked_at: [home('B4-01')], questions: false, next_step: 'Second visit', next_step_on: '2027-01-02', page: null, can_share: true, me: 'Amal', task: 'T1', ...change,
})
const write = (t, w = {}) => thankYou(t, { prices: true, page: '', today: '2026-12-25', me: 'Amal', ...w })

let text = write(sheet())
assert.match(text, /^Dear Mrs Fernando,\n\nThank you for your time today\. It was a pleasure to show you The Quay\./)
assert.match(text, /This is the home you liked, at today’s list price:\n\n• A18-02: Residence 3A, 3 bedrooms, Level 18, 1,650 sq ft, Marina side\n {2}LKR 120,000,000\n/)
assert.match(text, /Our next step is your second visit, on Saturday,? 2 January\./)
assert.match(text, /before then, simply write/)
assert.match(text, /With kind regards,\nAmal$/)
assert.ok(!text.includes('B4-01'), 'what they only looked at is not said to be liked')
assert.ok(!/undefined|null|NaN/.test(text))

// no prices asked for: no figure and no word of one; a demo price is called one
text = write(sheet(), { prices: false })
assert.ok(!/LKR|price/.test(text))
assert.match(write(sheet({ liked: [home('A1', { price_is_demo: true })] })), /LKR 120,000,000 \(demo price/)
assert.ok(!/list price/.test(write(sheet({ liked: [home('A1', { price: null })] }))))

assert.ok(!/list price/.test(write(sheet({ liked: [home('A1', { price_is_demo: true })] }))))

// a home that has gone since is left out; with none liked it speaks of what they looked at
assert.deepEqual(thankedHomes(sheet({ liked: [home('A1', { gone: true }), home('A2')] })).homes.map((h) => h.code), ['A2'])
text = write(sheet({ liked: [home('A1', { gone: true })], looked_at: [home('B1'), home('B2', { floor: 20, storeys: 3 })] }))
assert.match(text, /These are the homes we looked at/)
assert.match(text, /Levels 20–22/)
assert.ok(!text.includes('A1'))
text = write(sheet({ liked: [], looked_at: [], next_step_on: '', next_step: '', project_name: '' }))
assert.match(text, /It was a pleasure to meet you\.\n\nIf anything comes to mind, simply write/)

// sent later: the day is named, and a step that has passed is not promised again
text = write(sheet({ held_on: '2026-12-20 09:00:00', next_step_on: '2026-12-22' }))
assert.match(text, /your time on Sunday,? 20 December/)
assert.ok(!text.includes('next step'))

// written answers are promised once
text = write(sheet({ questions: true, next_step: 'Send written answers' }))
assert.equal((text.match(/written answers|in writing/g) || []).length, 1)
assert.match(write(sheet({ questions: true })), /answers in writing/)

// their page, also put into words changed by hand, once and before the goodbye
const page = 'https://x.invalid/prime-os/home/abc'
assert.ok(write(sheet(), { page }).includes(page))
const mine = addPage('Hello,\n\nMy own words.\n\nWith kind regards,\nAmal', page)
assert.ok(mine.indexOf(page) < mine.indexOf('With kind regards') && mine.indexOf(page) > mine.indexOf('My own'))
assert.equal(addPage(mine, page), mine)
assert.ok(addPage('Only this', page).endsWith(page))
await vite.close()
console.log('thankyou ok')
