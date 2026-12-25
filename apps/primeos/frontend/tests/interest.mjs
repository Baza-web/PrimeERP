// The interest map: every home has its own place on the tower, and the shares are of the whole.
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const vite = await createServer({ root: new URL('..', import.meta.url).pathname, configFile: false, appType: 'custom', logLevel: 'error', server: { middlewareMode: true, ws: false, watch: null }, optimizeDeps: { noDiscovery: true } })
const { faces, steps, shade, kinds, example } = await vite.ssrLoadModule('/src/interestMap.ts')
const home = (place, floor, change = {}) => ({ name: `${place}-${floor}`, code: `${place}-${floor}`, tower: 'A', floor, place, status: 'Available', type: '2A', bedrooms: 2, view: 'Marina side', all: 0, looked: 0, loved: 0, meeting: 0, visit: 0, hold: 0, scans: 0, ...change })
const apart = (face) => face.floors.forEach((f) => {
  const taken = new Set()
  f.cells.forEach((c) => { for (let i = c.from; i < c.from + c.span; i++) { assert.ok(!taken.has(i) && i >= 1 && i <= face.columns, `${c.home.code} at ${i}`); taken.add(i) } })
})

const homes = [
  ...[1, 2, 4, 5, 14, 15, 16, 17].map((n) => home(`TA${n}`, 3)),
  home('TA1A2', 18), home('TA5', 18), home('TA15A16', 18),
  home('PH1', 20), home('PH2', 20), home('PH3', 20), home('TA1A2', 20),
]
const [face] = faces(homes)
apart(face)
assert.equal(face.columns, 17)
assert.deepEqual(face.floors.map((f) => f.floor), [20, 18, 3])
assert.deepEqual(face.floors[1].cells.map((c) => [c.from, c.span]), [[1, 2], [5, 1], [15, 2]])
// no TA13 and no TA3: the place stays empty
assert.ok(!face.floors[2].cells.some((c) => c.from === 3))
assert.deepEqual(face.floors[0].cells.map((c) => [c.home.place, c.from, c.span]), [['TA1A2', 1, 2], ['PH1', 3, 5], ['PH2', 8, 5], ['PH3', 13, 5]])
// a project whose homes name no place, or name the same one twice, still shows every home
for (const odd of [[home('', 1), home('', 1), home('', null)], [home('TA1', 1), home('TA1', 1), home('TA2', 1)], [home('A101', 1), home('A102', 1)]]) {
  const got = faces(odd)[0]
  apart(got)
  assert.equal(got.floors.flatMap((f) => f.cells).length, odd.length)
}
assert.deepEqual(faces([]), [])

assert.deepEqual(steps(0), [])
assert.deepEqual(steps(3).map((s) => s.from), [1, 2, 3])
for (let most = 1; most < 60; most++) {
  const scale = steps(most)
  assert.ok(scale.length <= 5 && scale[0].from === 1 && scale.at(-1).to === most)
  let before = 0
  for (let n = 1; n <= most; n++) {
    const s = shade(n, scale)
    assert.ok(s >= 1 && s <= 5 && s >= before, `${n} of ${most}`)
    before = s
  }
  if (most > 1) assert.equal(shade(most, scale), 5)
}
assert.equal(shade(0, steps(4)), 0)

const by = kinds([home('TA1', 1, { all: 3 }), home('TA2', 9, { all: 1, status: 'Sold' }), home('TA3', 9, { type: '3B', bedrooms: 3 })], 'all', 'type')
assert.deepEqual(by.map((k) => [k.label, k.interest, k.share, k.homes, k.free, k.stock]), [['2A', 4, 100, 2, 1, 50], ['3B', 0, 0, 1, 1, 50]])
assert.deepEqual(kinds([home('TA1', 1), home('TA2', 9)], 'all', 'floors').map((k) => k.label).sort(), ['Higher floors', 'Lower floors'])

const made = example(homes)
assert.deepEqual(made, example(homes))
assert.ok(made.every((h) => h.loved <= h.looked && h.hold <= h.visit && h.all === h.looked))
assert.ok(homes.every((h) => h.all === 0), 'the real homes stay as they were')
await vite.close()
console.log('interest ok')
