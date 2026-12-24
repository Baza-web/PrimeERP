// The meeting guide's rules: price ranges, how warm a buyer is, and the homes offered.
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const vite = await createServer({ root: new URL('..', import.meta.url).pathname, configFile: false, appType: 'custom', logLevel: 'error', server: { middlewareMode: true, ws: false, watch: null }, optimizeDeps: { noDiscovery: true } })
const { bandsOf, temperatureOf, homesFor, inTheirWords, noAnswers } = await vite.ssrLoadModule('/src/components/studio/meeting.ts')

const homes = []
for (let floor = 1; floor <= 12; floor++) {
  for (const [type, bedrooms, size, view, base] of [['1A', 1, 600, 'Marina view', 90], ['2A', 2, 1000, 'Marina view', 150], ['2B', 2, 1100, 'Garden view', 140], ['3A', 3, 1600, 'Marina view', 260]]) {
    homes.push({ name: `${type}-${floor}`, code: `${type}-${floor}`, type, bedrooms, size, price: (base + floor) * 1e6, floor, view })
  }
}
const ask = (change) => ({ ...noAnswers(), ...change })

// every priced home is in one range, and the ranges meet
const bands = bandsOf(homes)
assert.equal(bands.length, 3)
assert.equal(bands.reduce((n, b) => n + b.homes, 0), homes.length)
assert.equal(bands[0].from, 91e6); assert.equal(bands[2].to, 272e6); assert.equal(bands[0].to, bands[1].from)
assert.deepEqual(bandsOf([]), []); assert.deepEqual(bandsOf([{ ...homes[0], price: null }]), [])
assert.equal(bandsOf([homes[0]]).length, 1, 'one home makes one range')

// what was asked for comes first, with its reasons
const two = homesFor(homes, ask({ bedrooms: 2, view: 'Marina view', floors: 'Higher floors', budget_from: 140e6, budget_to: 170e6 }))
assert.equal(two.best[0].home.type, '2A'); assert.ok(two.best[0].home.floor > 8)
assert.deepEqual(two.best[0].but, [])
assert.ok(two.best[0].why.includes('2 bedrooms, as asked'))
assert.ok(two.best.every((f) => f.home.bedrooms === 2) && two.best.length === 3)
assert.equal(new Set(two.best.map((f) => f.home.name)).size, 3)
// never over the price range, whatever else fits
const tight = homesFor(homes, ask({ bedrooms: 3, budget_to: 160e6 }))
assert.ok([...tight.best, ...(tight.backup ? [tight.backup] : [])].every((f) => f.home.price <= 160e6))
assert.ok(tight.best[0].but.some((t) => t.includes('not 3')), 'what is missing is said')
assert.deepEqual(homesFor(homes, ask({ budget_to: 5e6 })).best, [])
// with prices hidden nothing is said about them
const hidden = homesFor(homes, ask({ bedrooms: 2, budget_to: 1, priorities: ['Price'] }), false)
assert.equal(hidden.best.length, 3); assert.equal(hidden.backup, null); assert.ok(!hidden.best.some((f) => f.why.join().includes('price')))
// the one behind them costs less than the first choice
const big = homesFor(homes, ask({ bedrooms: 3 }))
assert.ok(!big.backup || big.backup.home.price < big.best[0].home.price)
assert.deepEqual(homesFor([], noAnswers()), { best: [], backup: null })

const warm = (change) => temperatureOf(ask(change))?.value
assert.equal(warm({}), undefined)
assert.equal(warm({ timeline: 'Within a month', funding: 'Own funds', budget_to: 1 }), 'Hot')
assert.equal(warm({ timeline: '1 to 3 months', funding: 'Bank loan' }), 'Warm')
assert.equal(warm({ timeline: 'Later' }), 'Cold')
assert.equal(warm({ timeline: 'Later', funding: 'Own funds', budget_to: 1, next_step_on: '2027-01-01' }), 'Warm')

assert.equal(
  inTheirWords(ask({ bedrooms: 2, view: 'Marina view', purpose: 'Rental income', payment_plan: 'Monthly instalments' }), 'up to USD 500,000'),
  'You want a 2-bedroom home with a marina view for rental income, up to USD 500,000, paid in monthly instalments. Is that right?',
)
console.log('meeting: ok')
await vite.close()
