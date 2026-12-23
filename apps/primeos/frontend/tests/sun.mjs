// The sun's times shown to buyers, against places and dates whose sunrise and sunset are known.
// Run with: npm test
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const vite = await createServer({ root: new URL('..', import.meta.url).pathname, configFile: false, appType: 'custom', logLevel: 'error', server: { middlewareMode: true, ws: false, watch: null }, optimizeDeps: { noDiscovery: true } })
const sun = await vite.ssrLoadModule('/src/components/studio/sun.ts')
const { homeAlone } = await vite.ssrLoadModule('/src/components/studio/homePlan.ts')
const home = (view, size = 1200) => ({ name: 'a', unit_code: 'A', status: 'Available', size, label: '', bedrooms: 2, view })
const COLOMBO = { latitude: 6.93, longitude: 79.85, time_zone: 'Asia/Colombo' }
const near = (got, want, what) => assert.ok(Math.abs(got - want) <= 0.15, `${what}: ${sun.clock(got)}, expected about ${sun.clock(want)}`)
const day = (site, date, faces) => sun.sunDay(homeAlone(home('v'), []), date, site, faces)
const living = (d) => d.rooms.find((r) => r.key === 'living').times

const c = day(COLOMBO, '2026-12-21', 90)
near(c.rise, 6 + 18 / 60, 'Colombo sunrise'); near(c.set, 17 + 59 / 60, 'Colombo sunset')
const ny = day({ latitude: 40.71, longitude: -74.01, time_zone: 'America/New_York' }, '2026-06-21', 180)
near(ny.rise, 5 + 25 / 60, 'New York sunrise'); near(ny.set, 20 + 31 / 60, 'New York sunset')
const la = day({ latitude: 34.05, longitude: -118.24, time_zone: 'America/Los_Angeles' }, '2026-12-21', 180)
near(la.rise, 6 + 55 / 60, 'Los Angeles sunrise')

const east = living(day(COLOMBO, '2026-03-20', 90))
const west = living(day(COLOMBO, '2026-03-20', 270))
assert.ok(east.length && east.every(([, b]) => b <= 12.3), 'an east window has the morning sun')
assert.ok(west.length && west.every(([a]) => a >= 12), 'a west window has the afternoon sun')
assert.equal(living(day({ latitude: 51.5, longitude: -0.12, time_zone: 'Europe/London' }, '2026-12-21', 0)).length, 0, 'a north window in London has no winter sun')
assert.equal(sun.windOf(359), 'north')
console.log('sun: all checks passed')
await vite.close()
