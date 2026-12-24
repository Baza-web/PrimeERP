// A home on several floors: one home, the picture of all of it, then each floor from the lowest.
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const vite = await createServer({ root: new URL('..', import.meta.url).pathname, configFile: false, appType: 'custom', logLevel: 'error', server: { middlewareMode: true, ws: false, watch: null }, optimizeDeps: { noDiscovery: true } })
const { homeStoreys, storeyHolds } = await vite.ssrLoadModule('/src/components/studio/storeys.ts')

const pin = (label, target = 'photo') => ({ label, target })
const three = [
  { row: 'w', title: 'The whole home', hotspots: [pin('First floor', 'a'), pin('Second floor', 'b'), pin('Third floor', 'c')] },
  { row: 'a', title: 'Level 20', hotspots: [pin('Master bedroom 1'), pin('Bedroom 2'), pin('Living room'), pin("Maid's bedroom"), pin('Balcony and view', 'outlook')] },
  { row: 'b', title: 'Level 21', hotspots: [pin('Master bedroom 3'), pin('Bathroom')] },
  { row: 'c', title: 'Level 22', hotspots: [pin('Master bedroom 4')] },
]
const h = homeStoreys(three, 20)
assert.equal(h.whole, 0)
assert.deepEqual(h.storeys.map((s) => [s.name, s.level, s.index]), [['First floor', 20, 1], ['Second floor', 21, 2], ['Third floor', 22, 3]])
// it says where every bedroom is, and the maid's room is not one of them
assert.equal(h.bedrooms, 4)
assert.equal(h.line, 'One home on 3 floors, joined inside by its lift and stairs. 4 bedrooms: Master bedroom 1 and Bedroom 2 on the first floor (level 20); Master bedroom 3 on the second floor (level 21); Master bedroom 4 on the third floor (level 22).')
assert.equal(storeyHolds(h.storeys[0]), 'Level 20 · 2 bedrooms')
assert.equal(storeyHolds(h.storeys[1]), 'Level 21 · 1 bedroom')
// a floor without bedrooms is named by its rooms; without a picture of the whole there is none
const two = homeStoreys([three[1], { row: 'p', title: 'Pool level', hotspots: [pin('Pool deck'), pin('Bar counter'), pin('Powder room')] }], 20)
assert.equal(two.whole, -1)
assert.equal(storeyHolds(two.storeys[1]), 'Level 21 · pool deck, bar counter')
// a home on one floor is not this
assert.equal(homeStoreys([three[1]], 20), null)
assert.equal(homeStoreys([], null), null)

await vite.close()
console.log('storeys: ok')
