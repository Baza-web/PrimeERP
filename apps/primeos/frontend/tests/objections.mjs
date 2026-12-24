// What a buyer says brings the right answer, and small talk brings none.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createServer } from 'vite'

const vite = await createServer({ root: new URL('..', import.meta.url).pathname, configFile: false, appType: 'custom', logLevel: 'error', server: { middlewareMode: true, ws: false, watch: null }, optimizeDeps: { noDiscovery: true } })
const { match, listener, news } = await vite.ssrLoadModule('/src/components/studio/objections.ts')
const { CONCERNS } = await vite.ssrLoadModule('/src/components/studio/meeting.ts')
const { answers } = JSON.parse(readFileSync(new URL('../../primeos/sales_pipeline/objections.json', import.meta.url)))

const topics = answers.map((a) => a.topic)
assert.equal(new Set(topics).size, topics.length)
for (const a of answers) {
  assert.ok(a.heard && a.say && a.words.length, a.topic)
  assert.ok(a.topic.length <= 60 && a.say.length <= 1000, a.topic)
  // its own example is heard as itself
  assert.equal(match(a.heard, answers)[0]?.topic, a.topic, a.heard)
  // what is said at once promises no figure
  assert.ok(!/\d/.test(a.say + a.ask), a.topic)
}
for (const c of CONCERNS) assert.ok(topics.includes(c), `${c} has an answer`)

const said = {
  'honestly that is way too expensive for a two bedroom': 'Price',
  'the price is quite high compared to Colombo seven': 'Price',
  'we can’t afford that': 'Price',
  'what is your best price if I pay in cash': 'Discount',
  'is there any discount for full payment': 'Discount',
  'so I would never own the land': 'Leasehold',
  'how many years is the lease': 'Leasehold',
  'I am worried about the economic crisis here': 'The country',
  'what guarantee do we have that you complete the project': 'Trust in the developer',
  'when will the building be completed': 'Completion date',
  'what if there is a delay': 'Completion date',
  'if I want to sell it in five years who will buy it': 'Selling later',
  'what kind of rental yield can I expect': 'Rental return',
  'can we put it on air bnb': 'Short-stay rental rules',
  'do I pay any tax as a foreigner': 'Tax or visa',
  'do I get a residency visa': 'Tax or visa',
  'what happens if the rupee falls again': 'Currency',
  'the monthly payment is too high': 'Payment plan',
  'will the bank give me a loan': 'Bank loan',
  'what are the maintenance fees every month': 'Service charge',
  'do I get my deposit back': 'Deposit and refund',
  'but there are no shops or schools there': 'The location',
  'we are also looking at another apartment in Colombo three': 'Another project',
  'the bedrooms are too small for us': 'Size',
  'what if somebody builds and they block the view': 'The view',
  'is it going to look like the picture': 'Quality',
  'what about a tsunami': 'Sea and flooding',
  'we have two cars where do we park': 'Parking',
  'we live overseas so who will look after it': 'Living abroad',
  'I must speak to my wife first': 'Ask the family',
  'I think we will wait and see': 'Waiting for later',
  'let me think about it and get back to you': 'Needs time',
}
for (const [text, topic] of Object.entries(said)) assert.ok(match(text, answers).some((a) => a.topic === topic), `${text} -> ${match(text, answers).map((a) => a.topic)}`)
for (const text of ['', 'good morning nice to meet you', 'we came by taxi from the hotel', 'my daughter loves the pool', 'I work for the government as a doctor', 'we would like two bedrooms on a high floor', 'I love this location', 'the coffee is lovely thank you', 'we are planning to travel next year', 'I live in Dubai with my family', 'which residence do you like', 'I trust you'])
  assert.deepEqual(match(text, answers).map((a) => a.topic), [], text)
// a manager's own words, and words that mean nothing to a pattern
assert.equal(match('can I bring my dog', [{ words: ['', '+', 'dog + (', 'dog'] }]).length, 1)
assert.equal(match('මෙය මිල වැඩියි', [{ words: ['මිල වැඩි'] }]).length, 1)

// listening begins again after a silence, stops for good when told, and says what went wrong
const all = []
globalThis.window = { SpeechRecognition: class { constructor() { all.push(this) } start() {} abort() { this.gone = true } } }
const heard = []
const stops = []
const ear = listener({ words: (t, s) => heard.push([t, s]), stopped: (p) => stops.push(p) })
await ear.start(); await ear.start()
assert.equal(all.length, 1)
all[0].onresult({ resultIndex: 0, results: [[{ transcript: ' too expensive ' }]] })
assert.deepEqual(heard, [['too expensive', '1.0']])
all[0].onerror({ error: 'no-speech' }); all[0].onend()
await new Promise((r) => setTimeout(r, 300))
assert.equal(all.length, 2)
ear.stop()
all[1].onresult({ resultIndex: 0, results: [[{ transcript: 'late' }]] }); all[1].onend()
await new Promise((r) => setTimeout(r, 300))
assert.deepEqual([heard.length, all.length, stops, all[1].gone], [1, 2, [''], true])
await ear.start()
all[2].onerror({ error: 'not-allowed' })
assert.match(stops[1], /microphone is blocked/)
// the same words are news once, and again when they come back later
const fresh = news(15000)
assert.deepEqual(fresh('1.0', ['Price'], 0), ['Price'])
assert.deepEqual(fresh('1.0', ['Price', 'Leasehold'], 60000), ['Leasehold']) // one long sentence, still in sight
assert.deepEqual(fresh('1.1', ['Price'], 61000), []) // the same words in a new piece
assert.deepEqual(fresh('1.0', [], 62000), [])
assert.deepEqual(fresh('1.0', ['Price'], 90000), ['Price'])
// a kind of English the browser does not know, and a phone that sounds at every start
all.length = 0
Object.defineProperty(globalThis, 'navigator', { value: { language: 'en-LK', userAgent: 'Android' }, configurable: true })
const other = listener({ words() {}, stopped: (p) => stops.push(p) })
await other.start()
all[0].onerror({ error: 'language-not-supported' })
assert.deepEqual(all.map((r) => r.lang), ['en-LK', 'en-GB'])
all[1].onend()
assert.deepEqual([all.length, stops.at(-1)], [2, ''])
// stopped and begun again while the browser is still being asked: one listens, not two
all.length = 0
window.SpeechRecognition.available = () => new Promise((r) => setTimeout(() => r('available'), 20))
const twice = [other.start(), other.stop(), other.start()]
await Promise.all(twice)
assert.deepEqual([all.length, all[0].processLocally], [1, true])
await vite.close()
console.log('objections: ok')
