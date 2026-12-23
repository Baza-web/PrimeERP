// Works out the prices in every currency but USD, LKR and INR, from the USD list and the rates in
// content/money.json, and writes content/prices.json. Run it only when a price or a rate is meant to change.
import { readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const at = (f) => fileURLToPath(new URL(`content/${f}`, import.meta.url))
const json = (f) => JSON.parse(readFileSync(at(f), 'utf8'))
const { date, currencies } = json('money.json')
const { plans } = json('plans.json')

// A figure somebody would have chosen: 27, 92, 235, 649, 4,700, 84,900. Never 4,689.41.
function tidy(n) {
  if (n < 4) return Math.round(n * 2) / 2
  if (n < 50) return Math.round(n)
  if (n < 100) return Math.floor(n)
  const by = 10 ** (Math.floor(Math.log10(n)) - 2) // so that three figures are left: 100 to 999
  const v = n / by
  const near = (list) => list.reduce((a, b) => (Math.abs(b - v) < Math.abs(a - v) ? b : a))
  const to = v < 500 ? Math.round(v / 5) * 5 : near([499, ...[5, 6, 7, 8, 9].flatMap((h) => [29, 49, 79, 99].map((e) => h * 100 + e))])
  return Math.round(to * by)
}

const priced = plans.filter((p) => p.price)
const own = (c) => priced.every((p) => p.price[c])
const prices = {}
for (const [c, { rate }] of Object.entries(currencies)) {
  if (!own(c) && !rate) throw new Error(`${c} needs a rate in money.json or its own list in plans.json`)
  prices[c] = Object.fromEntries(priced.map((p) => [p.key, own(c) ? { month: p.price[c], extra_user: p.extra_user[c] } : { month: tidy(p.price.USD * rate), extra_user: tidy(p.extra_user.USD * rate) }]))
}
const rows = Object.entries(prices).map(([c, p]) => `    "${c}": ${JSON.stringify(p)}`)
writeFileSync(at('prices.json'), `{\n  "note": "Written by prices.mjs from plans.json and money.json. Do not edit. By the month; a year costs ten months.",\n  "rates_of": "${date}",\n  "prices": {\n${rows.join(',\n')}\n  }\n}\n`)
console.log(Object.keys(prices).length, 'currencies')
