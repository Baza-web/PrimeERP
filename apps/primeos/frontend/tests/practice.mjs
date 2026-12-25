// The practice room: a good answer is praised, and a promise nobody can keep never is.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createServer } from 'vite'

const vite = await createServer({ root: new URL('..', import.meta.url).pathname, configFile: false, appType: 'custom', logLevel: 'error', server: { middlewareMode: true, ws: false, watch: null }, optimizeDeps: { noDiscovery: true } })
const { BUYERS, meeting, remarks, score, sheet } = await vite.ssrLoadModule('/src/practice.ts')
const { answers } = JSON.parse(readFileSync(new URL('../../primeos/sales_pipeline/objections.json', import.meta.url)))
const topics = new Set(answers.map((a) => a.topic))

for (const b of BUYERS) {
  assert.ok(b.worries.every((w) => topics.has(w)), `${b.key}: ${b.worries.filter((w) => !topics.has(w))}`)
  for (const round of [0, 1, 2]) {
    const turns = meeting(b, 'The Quay', answers, round)
    assert.equal(turns.length, 8)
    assert.equal(new Set(turns.map((t) => t.says)).size, 8)
    // the answer we offer passes our own rules
    for (const t of turns) {
      const bad = remarks(t, t.better.replace('Good morning', `Good morning ${b.name}`), b).filter((r) => !r.good)
      assert.deepEqual(bad.map((r) => r.key), [], `${b.key} ${t.title} ${t.topic || ''}: ${t.better}`)
    }
  }
}
assert.equal(meeting(BUYERS[0], 'X', []).length, 5)

const [buyer] = BUYERS
const turns = meeting(buyer, 'The Quay', answers)
const worry = turns.find((t) => t.topic === 'Price')
const close = turns.at(-1)
const missed = (turn, text) => remarks(turn, text, buyer).filter((r) => !r.good).map((r) => r.key)
assert.deepEqual(missed(worry, 'I understand, it is a lot of money. What price did you have in mind?'), [])
assert.deepEqual(missed(worry, 'I understand it is a lot of money and what price did you have in mind'), [], 'spoken words carry no question mark')
assert.ok(missed(worry, 'It is not expensive, prices will go up for sure').includes('safe'))
assert.ok(missed(worry, 'It is not expensive at all, look at it').includes('polite'))
assert.ok(missed(worry, 'I understand. You will get 8% rent a year. Is that good?').includes('safe'))
assert.deepEqual(missed(worry, 'I understand. I cannot promise you a price for later, nobody can. What would feel right?'), [])
for (const careful of [
  'I understand. The rental return is not guaranteed, but may I send you the figures in writing?',
  'Of course. I can’t give you a guarantee. May I send you what we have in writing?',
  'I understand. We do not promise that prices will go up. What would feel right to you?',
  'Good question. What can I promise? Only what is in the papers.',
]) assert.ok(!missed(worry, careful).includes('safe'), careful)
for (const bold of ['I understand. This is not expensive, it will go up for sure, okay?', 'I promise you will be happy. Do you agree?', 'Of course, a good return is guaranteed. Shall we sign?'])
  assert.ok(missed(worry, bold).includes('safe'), bold)
assert.ok(missed(worry, 'I understand, but this is the last chance, you must decide now, okay?').includes('calm'))
assert.ok(missed(worry, 'Yes.').includes('short'))
assert.ok(missed(worry, `I understand. ${'It is a very good home. '.repeat(20)}What do you think?`).includes('short'))
assert.deepEqual(missed(close, 'Of course. Shall I call you on Thursday at ten?'), [])
assert.deepEqual(missed(close, 'Of course, I will call you soon'), ['day'])
assert.deepEqual(missed(turns[0], 'Good morning Mrs Perera, what brought you here?'), [])
assert.ok(missed(turns[0], 'Good morning, what brought you here?').includes('name'))

assert.equal(score([]), 0)
const played = [{ turn: worry, remarks: remarks(worry, 'I understand. What price felt right to you?', buyer) }, { turn: close, remarks: remarks(close, 'I will call you soon then', buyer) }]
assert.ok(score(played) > 50 && score(played) < 100)
const s = sheet(played)
assert.ok(s.practise.some((p) => /day/.test(p.say)) && s.well.length)
assert.ok(!s.well.some((w) => s.practise.some((p) => p.say === w)))
await vite.close()
console.log('practice ok')
