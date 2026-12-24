// The names over the skyline, and the way a view opens.
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const vite = await createServer({ root: new URL('..', import.meta.url).pathname, configFile: false, appType: 'custom', logLevel: 'error', server: { middlewareMode: true, ws: false, watch: null }, optimizeDeps: { noDiscovery: true } })
const { between, opensAcross, opensAt, rowsOf } = await vite.ssrLoadModule('/src/components/studio/landmarks.ts')
const { asSeen, photosLead } = await vite.ssrLoadModule('/src/components/studio/plate.ts')

assert.equal(between(155, 100), -55)
assert.equal(between(350, 10), 20)
assert.equal(between(10, 350), -20)
assert.equal(opensAt({ faces: 155 }), 0)
assert.equal(opensAt({ faces: 155, opens: 103 }), -52)
assert.equal(opensAt({ faces: 335, opens: 48 }), 73)
assert.equal(opensAcross({ faces: 155, span: 170 }), 50)
assert.equal(opensAcross({ faces: 155, span: 170, opens: 104 }), 20)
// two names that would touch stand in two rows; one further on is low again, whatever order they come in
assert.deepEqual(rowsOf([{ x: 100, width: 80 }, { x: 140, width: 80 }, { x: 260, width: 80 }]), [0, 1, 0])
assert.deepEqual(rowsOf([{ x: 260, width: 80 }, { x: 140, width: 80 }, { x: 100, width: 80 }]), [0, 1, 0])
assert.deepEqual(rowsOf([]), [])
// a picture that looks like a photograph leads wherever there is one: the home's own view when it is one
const ai = [{ ai: true }]
assert.equal(photosLead(ai, null), true)
assert.equal(photosLead(ai, { day: '', marks: [] }), true)
assert.equal(photosLead([{ ai: false }], { day: '', marks: [{ label: 'Lotus Tower', bearing: 93, top: 8 }] }), true)
assert.equal(photosLead([], { day: '' }), false)
assert.equal(photosLead([{ ai: false }], { day: '', concept: true }), false)
assert.equal(photosLead([], { day: '', concept: true }), false)
// a room has the home's own side behind the glass: the nearest view it was made with, else the picture as it is
const rooms = { rooms: { '/a': { 2: '/a-2', 5: '/a-5' } } }
const media = [{ view_type: 'Photo', url: '/a' }, { view_type: 'Photo', url: '/b' }, { view_type: 'Cutaway', url: '/a' }]
assert.deepEqual(asSeen(media, rooms, [3, 5, 2]).map((m) => m.url), ['/a-5', '/b', '/a'])
assert.deepEqual(asSeen(media, rooms, [3]).map((m) => m.url), ['/a', '/b', '/a'])
assert.equal(asSeen(media, rooms, []), media)
assert.equal(asSeen(media, null, [2]), media)
assert.equal(media[0].url, '/a')
const { outlookLine } = await vite.ssrLoadModule('/src/components/studio/homeJourney.ts')
assert.equal(outlookLine({ floor: 11, night_floor: 7, concept: true }, 'Drawn.'), 'What this side of the building sees from about level 11. The evening picture is from about level 7. An AI concept visual made from the plans of the building, not a photograph. What stands around may change.')
assert.equal(outlookLine({ floor: 0 }, 'Drawn.'), 'What this side of the building sees from about ground floor. Drawn.')
await vite.close()
console.log('landmarks: the way a view opens, the names over the skyline and which picture leads')
