// The words of the Leave screens.
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const vite = await createServer({ root: new URL('..', import.meta.url).pathname, configFile: false, appType: 'custom', logLevel: 'error', server: { middlewareMode: true, ws: false, watch: null }, optimizeDeps: { noDiscovery: true } })
const { countText, daysText, span, onStrip, plus, between } = await vite.ssrLoadModule('/src/leave.ts')
assert.equal(daysText(1), '1 day')
assert.equal(daysText(0.5), 'half a day')
assert.equal(daysText(2.5), '2.5 days')
assert.equal(span('2026-12-28', '2027-01-02'), '28 Dec – 2 Jan')
assert.equal(span('2026-12-28', '2026-12-28'), 'Mon 28 Dec')
assert.equal(plus('2026-12-31', 1), '2027-01-01')
assert.equal(between('2026-12-28', '2027-01-02'), 5)
assert.deepEqual(onStrip('2026-12-25', 30, '2026-12-20', '2026-12-26'), { gridColumn: '1 / 3' })
assert.deepEqual(onStrip('2026-12-25', 30, '2027-01-20', '2027-02-20'), { gridColumn: '27 / 31' })
assert.equal(
  countText({ days: 4, left: 1, problem: '', off: [{ day: '2027-01-05', what: 'Poya Day' }, { day: '2027-01-09', what: '' }], away: [] }, 'Annual Leave'),
  'This takes 4 days. 2 days in between are off already (Poya Day). 1 day of Annual Leave left after that.',
)
assert.equal(countText({ days: 0.5, left: null, problem: '', off: [], away: [] }, 'Leave Without Pay'), 'This takes half a day.')
await vite.close()
console.log('leave: ok')
