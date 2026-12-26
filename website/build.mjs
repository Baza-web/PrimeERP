// Writes every page in public/ from content/. Plain Node, nothing to install.
import { readFileSync, writeFileSync, copyFileSync, existsSync, readdirSync, mkdirSync, rmSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { dirname, join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const json = (f) => JSON.parse(readFileSync(join(here, f), 'utf8'))
const folder = (d) => readdirSync(join(here, 'content', d)).filter((f) => f.endsWith('.json')).map((f) => ({ slug: f.slice(0, -5), ...json(`content/${d}/${f}`) }))
const esc = (s) => String(s).replace(/(\w)'/g, '$1’').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])

// ---- content ----
const app = join(here, '../apps/primeos/primeos/plans.json')
if (existsSync(app)) {
  const { features, plans } = JSON.parse(readFileSync(app, 'utf8'))
  const kept = { note: 'Written by build.mjs from apps/primeos/primeos/plans.json. Do not edit.', plans, features: features.map(({ key, from, name, text }) => ({ key, from, name, text })) }
  writeFileSync(join(here, 'content/included.json'), JSON.stringify(kept, null, 2) + '\n')
}
const { features: parts } = json('content/included.json')
const { plans, sizes, terms } = json('content/plans.json')
const { prices } = json('content/prices.json')
const { faq } = json('content/faq.json')
const { updates } = json('content/updates.json')
const journey = json('content/journey.json')
const features = folder('features').sort((a, b) => a.order - b.order)
const kinds = folder('for').sort((a, b) => a.order - b.order)
const guides = folder('guides').sort((a, b) => b.date.localeCompare(a.date) || a.name.localeCompare(b.name))
const GROUPS = [['Sell', 'From first call to signature'], ['Collect', 'After they sign'], ['Build', 'Land and building work'], ['Run', 'The business behind it']]
const feature = (slug) => features.find((f) => f.slug === slug) || (() => { throw new Error(`no feature page called ${slug}`) })()
const rank = (key) => plans.findIndex((p) => p.key === key)
// a page is in a plan when the plan has everything the page describes
const from = (f) => Math.max(...f.includes.map((k) => rank((parts.find((p) => p.key === k) || (() => { throw new Error(`${f.slug}: plans.json has no ${k}`) })()).from)))
const list = (a) => (a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} and ${a.at(-1)}`)
const inPlans = (n) => (n === 0 ? 'In every plan' : n === 3 ? 'Only in Skyline' : `In ${list(plans.slice(n).map((p) => p.key))}`)

// ---- small pieces ----
const SITE = 'https://realtysaas.baza-boutique.com/'
const SAYS = 'One system for property businesses: homes, buyers, building work and money in one place, from a single rental to a group of companies.'
copyFileSync(join(here, 'src/style.css'), join(here, 'public/assets/style.css'))
// ---- prices: written in USD, changed by place.js to the currency of the visitor's country ----
const fils = { KWD: 3, OMR: 3, BHD: 3 }
const money = (cur, n) => `${cur} ${n.toLocaleString(cur === 'INR' ? 'en-IN' : 'en-GB', Number.isInteger(n) ? {} : { minimumFractionDigits: fils[cur] || 2 })}`
const figures = (cur) => Object.fromEntries(Object.entries(prices[cur]).flatMap(([plan, p]) => [[`${plan} month`, p.month], [`${plan} year`, p.month * 10], [`${plan} extra`, p.extra_user]].map(([k, n]) => [k, money(cur, n)])))
const usd = figures('USD')
const figure = (k) => `<span data-price="${k}">${usd[k]}</span>`
{
  const src = readFileSync(join(here, 'src/place.js'), 'utf8')
  const all = Object.fromEntries(Object.keys(prices).filter((c) => c !== 'USD').map((c) => [c, figures(c)]))
  if (!src.includes('const PRICES = {}')) throw new Error('src/place.js has no place for the prices')
  writeFileSync(join(here, 'public/assets/place.js'), src.replace(/const PRICES = \{\}.*/, () => `const PRICES = ${JSON.stringify(all)}`))
}
// the address changes when the file does, so browsers may keep each one for good
const asset = (p) => `/assets/${p}?v=${createHash('sha256').update(readFileSync(join(here, 'public/assets', p))).digest('hex').slice(0, 10)}`
const day = (d) => new Date(d + 'T00:00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
const sizeOf = (p) => { const b = readFileSync(join(here, 'public/assets', p)); return [b.readUInt16LE(26) & 0x3fff, b.readUInt16LE(28) & 0x3fff] }
const shot = (file, alt, { first = false, sizes: s = '(min-width: 900px) 60vw, 125vw' } = {}) => {
  const [w, h] = sizeOf(`shots/${file}.webp`)
  const [sw] = sizeOf(`shots/${file}-s.webp`)
  return `<img src="${asset(`shots/${file}.webp`)}" srcset="${asset(`shots/${file}-s.webp`)} ${sw}w, ${asset(`shots/${file}.webp`)} ${w}w" sizes="${s}" alt="${esc(alt)}" width="${w}" height="${h}" ${first ? 'fetchpriority="high"' : 'loading="lazy"'} decoding="async">`
}
const screen = (file, alt, o) => `<figure class="screen${file.startsWith('studio') ? ' whole' : ''}">${shot(file, alt, o)}<figcaption>Real screen, sample data</figcaption></figure>`
// a corner of the real screen (style.css says which one for the shots that need it), for a link that already says in words where it goes
const peek = (f) => { const [w, h] = sizeOf(`shots/${f.shot}-s.webp`); return `<span class="peek at-${f.shot}"><img src="${asset(`shots/${f.shot}-s.webp`)}" alt="" width="${w}" height="${h}" loading="lazy" decoding="async"></span>` }
const near = (slugs) => `<ul class="near pics">${slugs.map(feature).map((r) => `<li><a href="/features/${r.slug}/">${peek(r)}<b>${esc(r.name)}</b><span>${esc(r.headline)}</span></a></li>`).join('')}</ul><p class="legend">Real screens, sample data</p>`
// The logo: a house cut like a gem, one of the group's family of signs. The lettering is drawn, so no font loads for it.
const mark = '<svg class="sign" viewBox="0 0 48 48" aria-hidden="true"><path d="M24 4L4.5 19L16.5 19Z" fill="#f5cb7a" stroke="#f5cb7a" stroke-width=".35" stroke-linejoin="round"/><path d="M24 4L16.5 19L31.5 19Z" fill="#fbedd0" stroke="#fbedd0" stroke-width=".35" stroke-linejoin="round"/><path d="M24 4L31.5 19L43.5 19Z" fill="#a57a27" stroke="#a57a27" stroke-width=".35" stroke-linejoin="round"/><path d="M9.5 19L20.2 19L9.5 33Z" fill="#f1b94b" stroke="#f1b94b" stroke-width=".35" stroke-linejoin="round"/><path d="M20.2 19L20.2 33L9.5 33Z" fill="#d09b35" stroke="#d09b35" stroke-width=".35" stroke-linejoin="round"/><path d="M20.2 19L27.8 19L27.8 23.4L20.2 23.4Z" fill="#f1b94b" stroke="#f1b94b" stroke-width=".35" stroke-linejoin="round"/><path d="M27.8 19L38.5 19L38.5 33Z" fill="#a57a27" stroke="#a57a27" stroke-width=".35" stroke-linejoin="round"/><path d="M27.8 19L38.5 33L27.8 33Z" fill="#78591c" stroke="#78591c" stroke-width=".35" stroke-linejoin="round"/><path d="M3 37.5h42" stroke="#f5cb7a" stroke-width="3.2" stroke-linecap="round"/><path d="M15 42.5h18" stroke="#a57a27" stroke-width="2.4" stroke-linecap="round"/></svg><svg class="name" viewBox="0 0 565 84" aria-hidden="true"><path d="M53 66Q52 66 48 62Q45 58 40 51Q35 44 30 34L39 32Q47 44 52 51Q58 58 62 62Q67 65 71 65Q71 65 71 65Q71 66 71 66Q64 66 59 66Q55 66 53 66ZM32 3Q41 3 46 7Q51 10 51 16Q51 22 47 26Q44 31 39 33Q34 36 28 36Q27 36 25 36Q24 36 22 36V58Q22 61 23 62Q24 64 25 64Q26 65 30 65Q30 65 30 65Q30 66 30 66Q27 66 24 66Q21 66 17 66Q13 66 10 66Q7 66 4 66Q4 66 4 65Q4 65 4 65Q7 65 9 64Q10 64 11 62Q11 61 11 58V12Q11 9 11 7Q10 6 9 5Q7 5 4 5Q4 5 4 4Q4 4 4 4Q7 4 10 4Q13 4 17 4Q20 4 24 3Q28 3 32 3ZM39 20Q39 14 38 11Q37 8 35 6Q33 5 30 5Q26 5 24 7Q22 8 22 12V33Q24 33 26 33Q27 33 28 33Q34 33 37 30Q39 27 39 20ZM122 66H78Q78 66 78 65Q78 65 78 65Q81 65 82 64Q84 64 84 62Q85 61 85 58V12Q85 9 84 7Q84 6 82 5Q81 5 78 5Q78 5 78 4Q78 4 78 4H120Q121 4 121 4L122 18Q122 18 121 18Q120 18 120 18Q119 12 115 9Q111 6 105 6H102Q100 6 99 7Q97 8 97 9Q96 10 96 12V58Q96 59 97 61Q97 62 98 63Q99 63 101 63H104Q112 63 116 60Q121 57 123 50Q124 50 124 50Q125 50 125 50Q124 53 124 57Q124 61 124 64Q124 66 122 66ZM116 44Q116 40 113 37Q110 35 104 35H91V32H104Q110 32 113 30Q116 28 116 24Q116 24 117 24Q118 24 118 24Q118 28 117 30Q117 32 117 34Q117 36 118 38Q118 41 118 44Q118 44 117 44Q116 44 116 44ZM150 43 152 40H180L181 43ZM205 65Q205 65 205 65Q205 66 205 66Q202 66 198 66Q195 66 192 66Q189 66 186 66Q184 66 181 66Q180 66 180 65Q180 65 181 65Q185 65 185 63Q186 62 184 57L163 16L168 8L148 52Q146 58 148 61Q151 65 156 65Q157 65 157 65Q157 66 156 66Q153 66 151 66Q148 66 145 66Q141 66 138 66Q136 66 133 66Q132 66 132 65Q132 65 133 65Q135 65 137 64Q139 62 141 59Q143 56 146 51L167 3Q167 3 168 3Q169 3 169 3L194 52Q196 57 198 60Q200 62 202 64Q203 65 205 65ZM230 12V58Q230 60 230 61Q231 62 232 63Q233 63 236 63H239Q247 63 253 59Q258 55 260 48Q260 48 261 48Q261 48 261 48Q261 51 261 56Q260 61 260 64Q260 66 259 66H212Q211 66 211 65Q211 65 212 65Q215 65 216 64Q218 64 218 62Q219 61 219 58V12Q219 9 218 7Q218 6 216 5Q215 5 212 5Q211 5 211 4Q211 4 212 4Q214 4 217 4Q221 4 224 4Q228 4 231 4Q235 4 237 4Q237 4 237 4Q237 5 237 5Q234 5 232 5Q231 6 230 7Q230 9 230 12ZM289 6Q283 6 279 10Q275 14 272 21Q272 22 272 22Q271 22 271 21Q271 20 272 17Q272 15 272 12Q272 9 272 6Q272 3 272 1Q272 1 273 1Q274 1 274 1Q274 2 275 3Q276 3 277 3Q278 4 279 4Q288 4 299 4Q306 4 311 4Q315 4 319 4Q322 4 324 3Q326 3 326 1Q327 1 327 1Q328 1 328 1Q328 3 327 5Q327 8 327 11Q327 15 327 17Q327 20 327 21Q327 22 326 22Q326 22 326 21Q324 13 320 10Q316 6 310 6Q308 6 307 6Q306 7 305 8Q305 10 305 12V58Q305 61 306 62Q306 64 308 64Q310 65 313 65Q314 65 314 65Q314 66 313 66Q311 66 307 66Q304 66 299 66Q295 66 292 66Q288 66 286 66Q285 66 285 65Q285 65 286 65Q289 65 291 64Q293 64 293 62Q294 61 294 58V12Q294 9 294 8Q293 7 292 6Q291 6 289 6ZM367 38 380 17Q383 12 382 8Q381 5 377 5Q376 5 376 4Q376 4 377 4Q380 4 383 4Q385 4 390 4Q393 4 394 4Q396 4 398 4Q398 4 398 4Q398 5 398 5Q396 5 393 6Q390 8 388 11Q385 14 382 18L369 40ZM361 39 346 15Q342 9 340 7Q338 5 336 5Q336 5 336 4Q336 4 336 4Q337 4 339 4Q341 4 342 4Q345 4 348 4Q351 4 354 4Q357 4 359 4Q359 4 359 4Q359 5 359 5Q356 5 355 7Q355 9 357 11L371 34ZM361 35 372 34V58Q372 61 372 62Q373 64 374 64Q376 65 379 65Q379 65 379 65Q379 66 379 66Q376 66 373 66Q370 66 366 66Q363 66 359 66Q356 66 354 66Q353 66 353 65Q353 65 354 65Q357 65 358 64Q360 64 360 62Q361 61 361 58Z" fill="currentColor"/><path d="M465 67Q458 67 452 65Q446 62 442 58Q438 53 436 47Q434 41 434 35Q434 27 437 21Q440 14 445 10Q450 6 457 4Q463 2 469 2Q476 2 482 5Q488 8 492 12Q496 17 498 22Q500 28 500 34Q500 41 498 47Q495 53 490 58Q485 62 479 65Q472 67 465 67ZM469 65Q474 65 479 62Q483 58 486 52Q488 46 488 37Q488 28 485 21Q483 13 477 9Q472 5 465 5Q456 5 451 12Q446 19 446 31Q446 38 448 45Q449 51 452 55Q455 60 460 62Q464 65 469 65ZM527 14Q527 17 529 20Q531 23 534 25Q537 28 540 30Q544 32 548 35Q551 38 553 41Q556 45 556 49Q556 55 553 59Q550 63 545 65Q540 67 534 67Q531 67 528 67Q525 66 522 65Q519 64 518 63Q518 63 517 63Q517 62 517 61L517 45Q517 45 517 45Q518 45 518 45Q519 48 521 52Q523 55 525 58Q527 61 530 63Q533 65 537 65Q539 65 541 64Q543 63 544 61Q546 59 546 55Q546 50 544 47Q542 44 538 41Q535 39 531 36Q528 34 525 32Q522 29 520 26Q518 23 518 18Q518 13 521 9Q524 6 529 4Q534 2 539 2Q542 2 546 3Q549 4 551 5Q552 5 553 6Q553 6 553 7V21Q553 22 552 22Q552 22 552 22Q551 20 550 18Q549 15 547 12Q545 9 543 7Q540 5 536 5Q533 5 531 6Q529 7 528 9Q527 10 527 14Z" fill="#f5cb7a"/></svg>'
const brand = `<a class="brand" href="/" aria-label="RealtyOS">${mark}</a>`
// four windows, one for each plan: lit where the plan has it
const lit = (n) => `<span class="lit" aria-hidden="true">${plans.map((_, i) => `<i${i >= n ? ' class="on"' : ''}></i>`).join('')}</span>`
const ask = (q) => `<details><summary>${esc(q.q)}</summary><p>${esc(q.a)}</p></details>`

const NAV = [['/features/', 'Features'], ['/for/', 'Who it’s for'], ['/#plans', 'Prices'], ['/guides/', 'Guides'], ['/#news', 'What’s new']]
const here_ = (path, to) => (to !== '/' && !to.includes('#') && path.startsWith(to) ? ' aria-current="true"' : '')
const header = (path) => `<header class="top">${brand}<nav class="wide" aria-label="Main">${NAV.map(([to, t]) => `<a href="${to}"${here_(path, to)}>${t}</a>`).join('')}</nav><a class="btn" href="#talk">Talk to us</a><details class="menu"><summary aria-label="Menu"><i></i><i></i></summary><nav aria-label="Menu">${NAV.map(([to, t]) => `<a href="${to}"${here_(path, to)}>${t}</a>`).join('')}<a href="#talk">Talk to us</a></nav></details></header>`

const talk = (plan = '') => `<section id="talk" class="night talk"><div class="glow" aria-hidden="true"></div><div class="in"><div class="side"><h2>Tell us what you run.</h2><p>A few homes or a few companies, we would like to hear how you work today. A person reads every message and answers by email.</p></div>
<form id="enquiry" action="/enquiry" method="post">
<div><label for="f-person">Your name</label><input id="f-person" name="person" autocomplete="name" maxlength="100" required></div>
<div><label for="f-email">Email</label><input id="f-email" name="email" type="email" autocomplete="email" maxlength="140" required></div>
<div><label for="f-business">Business <span>(optional)</span></label><input id="f-business" name="business_name" autocomplete="organization" maxlength="120"></div>
<div><label for="f-phone">Phone <span>(optional)</span></label><input id="f-phone" name="phone" type="tel" autocomplete="tel" maxlength="40"></div>
<div class="full"><label for="f-plan">Closest plan</label><select id="f-plan" name="plan"><option value="">Not sure yet</option>${plans.map((p) => `<option value="${esc(p.key)}"${p.key === plan ? ' selected' : ''}>${esc(p.key)}: ${esc(p.for)}</option>`).join('')}</select></div>
<div class="full"><label for="f-size">Homes you handle</label><select id="f-size" name="size"><option value="">Choose</option>${sizes.map((s) => `<option>${esc(s)}</option>`).join('')}</select></div>
<div class="full"><label for="f-message">What would you like to fix first? <span>(optional)</span></label><textarea id="f-message" name="message" maxlength="1500"></textarea></div>
<div class="trap" aria-hidden="true"><label for="f-website">Leave this empty</label><input id="f-website" name="website" tabindex="-1" autocomplete="off"></div>
<div class="full"><button class="btn" type="submit">Send</button></div>
<p class="full fine">We use these details to answer you and for nothing else. Ask us and we will delete them.</p>
<p class="full reply" role="status" tabindex="-1"></p>
</form></div></section>`

const footer = `<footer class="night foot"><div class="in">${brand}<nav aria-label="All pages">${GROUPS.map(([g]) => `<div><h2>${g}</h2>${features.filter((f) => f.group === g).map((f) => `<a href="/features/${f.slug}/">${esc(f.name)}</a>`).join('')}</div>`).join('')}<div><h2>Who it’s for</h2>${kinds.map((k) => `<a href="/for/${k.slug}/">${esc(k.name)}</a>`).join('')}${guides.length ? `<h2>Guides</h2>${guides.slice(0, 5).map((g) => `<a href="/guides/${g.slug}/">${esc(g.name)}</a>`).join('')}` : ''}</div></nav><p>Software for property businesses. Last updated ${day(updates[0].date)}.</p></div></footer>`

// ---- a page ----
const made = []
function page(path, { title, description, body, data = [], share = title, lastmod, plan }) {
  const url = SITE + path.slice(1)
  const trail = path.split('/').filter(Boolean)
  const names = { features: 'Features', for: 'Who it’s for', guides: 'Guides' }
  const graph = [...data]
  if (trail.length) graph.push({ '@type': 'BreadcrumbList', itemListElement: [{ '@type': 'ListItem', position: 1, name: 'RealtyOS', item: SITE }, { '@type': 'ListItem', position: 2, name: names[trail[0]], item: `${SITE}${trail[0]}/` }, ...(trail[1] ? [{ '@type': 'ListItem', position: 3, name: share, item: url }] : [])] })
  const html = `<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>${esc(title)}</title>
<meta name="description" content="${esc(description)}">
<link rel="canonical" href="${url}">
<meta property="og:type" content="website"><meta property="og:site_name" content="RealtyOS"><meta property="og:title" content="${esc(share)}"><meta property="og:description" content="${esc(description)}"><meta property="og:url" content="${url}"><meta property="og:image" content="${SITE}assets/share.jpg"><meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#06121d">
<link rel="icon" href="${asset('icon.svg')}" type="image/svg+xml">
<link rel="preload" href="/assets/fonts/mona-sans.woff2" as="font" type="font/woff2" crossorigin>
<script src="${asset('place.js')}"></script>
<link rel="stylesheet" href="${asset('style.css')}">
<script type="module" src="${asset('main.js')}"></script>
${graph.length ? `<script type="application/ld+json">${JSON.stringify({ '@context': 'https://schema.org', '@graph': graph }).replace(/</g, '\\u003c')}</script>` : ''}
</head>
<body>
<a class="skip" href="#main">Skip to the page</a>
${header(path)}
<main id="main">
${body}
${talk(plan)}
</main>
${footer}
</body>
</html>
`
  const dir = join(here, 'public', path)
  mkdirSync(dir, { recursive: true })
  writeFileSync(join(dir, 'index.html'), html.replace(/^\s*\n/gm, ''))
  made.push([url, lastmod])
}
for (const d of ['features', 'for', 'guides']) rmSync(join(here, 'public', d), { recursive: true, force: true })
const questions = (qs) => ({ '@type': 'FAQPage', mainEntity: qs.map((q) => ({ '@type': 'Question', name: q.q, acceptedAnswer: { '@type': 'Answer', text: q.a } })) })
const crumbs = (to, t) => `<p class="crumbs"><a href="${to}">${t}</a></p>`
const hero = (inside, { power = 0.6, low = '' } = {}) => `<section class="night hero"><canvas class="light" data-power="${power}" aria-hidden="true"></canvas><div class="in">${inside}</div>${low}</section>`

// ---- prices ----
const priced = plans.some((p) => p.price)
const price = (p) => (p.price ? `<p class="price"><span class="p" data-per="month"><b>${figure(`${p.key} month`)}</b> a month</span><span class="p" data-per="year"><b>${figure(`${p.key} year`)}</b> a year</span></p><p class="people"><span>${p.users} people included</span><span>One more: ${figure(`${p.key} extra`)} a month</span></p>` : '<p class="price"><b>Price on request</b></p>')
const switches = priced ? `<div class="switches"><fieldset><legend class="sr">Pay by the month or the year</legend><input type="radio" name="per" id="per-month" checked><label for="per-month">Monthly</label><input type="radio" name="per" id="per-year"><label for="per-year">Yearly</label></fieldset></div>` : ''
const planCol = (p, i) => `<li class="plan${i === 3 ? ' top-plan' : ''}"><h3>${esc(p.key)}</h3><p class="for">${esc(p.for)}</p>${price(p)}<a class="btn${i === 3 ? '' : ' dark'}" href="#talk" data-plan="${esc(p.key)}">Ask about ${esc(p.key)}</a><p class="adds">${i ? `Everything in ${esc(plans[i - 1].key)}, and:` : 'You get:'}</p><ul>${parts.filter((f) => f.from === p.key).map((f) => `<li>${esc(f.name)}</li>`).join('')}</ul>${p.next ? `<p class="soon">${esc(p.next)}</p>` : ''}<p class="more"><a href="/for/${p.page}/">See a day with ${esc(p.key)}</a></p></li>`
const compare = `<details class="compare-all"><summary>Compare everything in each plan</summary><div class="compare" tabindex="0" role="region" aria-labelledby="compare-title"><table><caption id="compare-title" class="sr">What each plan includes</caption><thead><tr><td></td>${plans.map((p) => `<th scope="col">${esc(p.key)}</th>`).join('')}</tr></thead><tbody>${parts
  .map((f) => `<tr data-part="${f.key}"><th scope="row">${esc(f.name)}<small>${esc(f.text)}</small></th>${plans.map((_, i) => (i >= rank(f.from) ? '<td><i class="on"></i><span class="sr">Included</span></td>' : '<td><i></i><span class="sr">Not included</span></td>')).join('')}</tr>`)
  .join('')}</tbody></table></div></details>`

// ---- the front page ----
const STEPS = [
  { head: 'From your first key to your fortieth floor.', text: 'RealtyOS keeps homes, buyers, building work and money in one place, whether you let one house or raise a skyline.' },
  { who: 0, head: 'Then a street of them.', text: 'Several agents, many owners, one list. When someone reserves a home, it is off the table for everyone else.' },
  { who: 1, head: 'Then you begin to build.', text: 'Sell the floors while the crane is still up. Payments follow the stages, and everyone sees the same progress.' },
  { who: 2, head: 'Then it is a skyline.', text: 'Several companies, one view. Look at the group together, or open one company and leave the rest closed.' },
]
const step = (s, i) => {
  const k = kinds[i]
  return `<div class="step${i ? '' : ' on'}">${i ? `<p class="who">${esc(k.name)}</p>` : ''}<h${i ? 2 : 1}>${esc(s.head)}</h${i ? 2 : 1}><p>${esc(s.text)}</p><div class="acts">${i ? `<a class="btn" href="/for/${k.slug}/">A day with ${esc(k.plan)}</a>` : '<a class="btn" href="#plans">See the prices</a><a class="btn line" href="#journey">How it works</a>'}</div></div>`
}
const news = (u) => `<li><time datetime="${esc(u.date)}">${day(u.date)}</time><h3>${esc(u.title)}</h3><p>${esc(u.text)}</p></li>`
const index = GROUPS.map(([g, says]) => `<section class="group"><h3>${g}<small>${says}</small></h3><ul>${features.filter((f) => f.group === g).map((f) => `<li><a href="/features/${f.slug}/"><b>${esc(f.name)}</b><span>${esc(f.headline)}</span>${lit(from(f))}<span class="sr">${inPlans(from(f))}</span></a></li>`).join('')}</ul></section>`).join('\n')
const gallery = GROUPS.map(([g, says]) => `<section class="wall"><h2>${g}<small>${says}</small></h2><ul class="pics">${features.filter((f) => f.group === g).map((f) => `<li><a href="/features/${f.slug}/">${peek(f)}<b>${esc(f.name)}</b><span>${esc(f.headline)}</span>${lit(from(f))}<span class="sr">${inPlans(from(f))}</span></a></li>`).join('')}</ul></section>`).join('\n')
const legend = `<p class="legend">${lit(1)}<span>Lit windows show the plans that have it: ${list(plans.map((p) => p.key))}.</span></p>`
const kindRows = `<ul class="kinds">${kinds.map((k, i) => `<li><a href="/for/${k.slug}/"><span class="tall" aria-hidden="true">${'<i></i>'.repeat([2, 6, 12, 20][i] || 6)}</span><b>${esc(k.name)}</b><span>${esc(k.headline)}</span><em>${esc(k.plan)}</em></a></li>`).join('')}</ul>`
// an illustration: only the Lotus Tower is real, so never call it a project
// The front page ends in the evening, and the dark contact form follows it.
const dusk = (name, tall, alt, high = 1000) => `<figure class="dusk${high > 1000 ? ' high' : ''}"><picture><source media="(max-width: 699px)" srcset="${asset(`views/${name}-phone.webp`)}" width="860" height="${tall}"><img src="${asset(`views/${name}.webp`)}" srcset="${asset(`views/${name}-m.webp`)} 1440w, ${asset(`views/${name}.webp`)} 2400w" sizes="100vw" alt="${alt}" width="2400" height="${high}" loading="lazy" decoding="async"></picture></figure>`
const evening = dusk('evening', 796, 'An illustrated seaside lane at dusk: red-roofed houses with lit windows, palm trees, street lamps, a bicycle by a garden wall and a sailing boat on calm water.')
// The developers' page ends the same way, at their own scale. The building is invented.
const tower = dusk('tower', 1075, 'An illustrated apartment tower by the sea at dusk, a few homes lit, with palm trees and a calm evening sky.', 1200)
const seafront = `<picture><source media="(max-width: 699px)" srcset="${asset('views/seafront-phone.webp')}" width="860" height="1075"><img src="${asset('views/seafront.webp')}" srcset="${asset('views/seafront-m.webp')} 1440w, ${asset('views/seafront.webp')} 2400w" sizes="100vw" alt="An illustrated Colombo seafront at sunset: red-roofed houses on the left rising to tall towers on the right, with the Lotus Tower, palm trees and a sailing boat." width="2400" height="1350" loading="lazy" decoding="async"></picture>`
const studio = feature('ai-studio')

const offers = plans.filter((p) => p.price).map((p) => ({ '@type': 'Offer', name: `${p.key}, by the month`, category: p.for, url: `${SITE}#plans`, price: String(p.price.USD), priceCurrency: 'USD' }))
page('/', {
  title: 'RealtyOS: one system for landlords, agencies and developers',
  description: SAYS,
  share: 'From your first key to your fortieth floor',
  lastmod: updates[0].date,
  data: [
    { '@type': 'Organization', '@id': `${SITE}#org`, name: 'RealtyOS', url: SITE, logo: `${SITE}assets/icon.svg` },
    { '@type': 'WebSite', name: 'RealtyOS', url: SITE, publisher: { '@id': `${SITE}#org` }, inLanguage: 'en-GB' },
    { '@type': 'SoftwareApplication', name: 'RealtyOS', applicationCategory: 'BusinessApplication', operatingSystem: 'Web browser', description: SAYS, url: SITE, ...(offers.length ? { offers } : {}) },
    questions(faq),
  ],
  body: `<section id="growth" class="night" data-at="0" aria-label="RealtyOS at four sizes of business"><div class="stage">
<canvas class="light" data-power="0.34" aria-hidden="true"></canvas><canvas class="model" aria-hidden="true"></canvas><img class="instead" src="/assets/share.jpg" alt="" loading="lazy" width="1200" height="630"><div class="shade" aria-hidden="true"></div>
${STEPS.map(step).join('\n')}
<ul class="sizes" aria-label="Size of business">${plans.map((p) => `<li><button type="button" aria-label="${esc(p.key)}: ${esc(p.for)}"><span>${esc(p.key)}</span></button></li>`).join('')}</ul>
<div class="key"><span><i class="a"></i>Available <b data-count="available"></b></span><span><i class="r"></i>Reserved <b data-count="reserved"></b></span><span><i class="t"></i>Taken <b data-count="taken"></b></span><small>A model, not a real project. Tap a window to change it.</small></div>
<div class="tip" hidden></div>
</div></section>

<section id="journey" class="day journey"><div class="in"><header class="say"><h2>Follow one home all the way through.</h2><p>This is ${esc(journey.home)}, a made-up flat in a made-up building. Watch what happens to it, and notice that nobody types anything twice.</p></header>
<div class="walk"><ol class="legs">${journey.steps.map((s) => `<li><h3>${esc(s.title)}</h3><p>${esc(s.text)}</p><p class="more"><a href="/features/${feature(s.feature).slug}/">${esc(s.link)}</a></p>${screen(s.shot, s.alt, { sizes: '125vw' })}</li>`).join('\n')}</ol>
<div class="frames">${journey.steps.map((s) => screen(s.shot, s.alt, { sizes: '56vw' })).join('\n')}</div></div></div></section>

<section class="night present"><div class="glow" aria-hidden="true"></div><div class="in"><div><h2>${esc(studio.name)}. ${esc(studio.headline)}</h2><p>${esc(studio.lead)}</p><p class="only">${inPlans(from(studio))}.</p><a class="btn" href="/features/ai-studio/">Look inside AI Studio</a></div>${screen(studio.shot, studio.alt)}</div></section>

<section id="inside" class="day"><div class="in"><header class="say"><h2>Everything a property business does, joined up.</h2><p>What happens in one place shows in the others. Sign a sale and the home is marked sold, the commission is recorded and the agent’s results move.</p></header>
<div class="index">${index}</div>${legend}</div></section>

<section id="who" class="day shore"><div class="view">${seafront}<header class="say in"><h2>Start at the size you are.</h2><p>Four plans for four kinds of business. Move from one to the next and your data stays where it is.</p></header></div><div class="in">${kindRows}<p class="note">The seafront here and the evening lane further down are illustrations, not real projects.</p></div></section>

<section id="plans" class="day prices"><div class="in"><header class="say"><h2>One system instead of several. One price for the whole team.</h2><p>${esc(priced ? terms : 'Tell us roughly how many homes you handle and we will come back with a price.')}</p></header>
${switches}<ul class="plans">${plans.map(planCol).join('\n')}</ul>
${compare}</div></section>

<section id="own" class="day tint"><div class="in cols"><h2>Your own building, not a room in ours.</h2><dl>
<div><dt>A site for your business alone</dt><dd>Its own address, database and files. No other company is in there with you.</dd></div>
<div><dt>Your name on the door</dt><dd>Your team signs in to your business, under your name.</dd></div>
<div><dt>You decide who holds which key</dt><dd>Give each person the screens their job needs, and take them back the same day.</dd></div></dl></div></section>

<section id="news" class="day"><div class="in cols"><header><h2>What’s new</h2><p>What has changed in RealtyOS lately, in plain words.</p></header><div>
<ul class="news">${updates.slice(0, 4).map(news).join('\n')}</ul>${updates.length > 4 ? `<details class="older"><summary>Earlier changes</summary><ul class="news">${updates.slice(4, 40).map(news).join('\n')}</ul></details>` : ''}</div></div></section>

<section id="questions" class="day"><div class="in cols"><h2>Fair questions</h2><div class="asks">${faq.map(ask).join('\n')}</div></div></section>

${evening}`,
})

// ---- features ----
page('/features/', {
  title: 'Everything in RealtyOS, from first call to keys | RealtyOS',
  description: `All ${features.length} parts of RealtyOS: CRM, visits, quotations, reservations, agreements, payments, construction, land, finance and more, with the plans that include each.`,
  share: 'Everything in RealtyOS',
  body: `${hero(`<h1>Everything a property business does.</h1><p class="lead">Each part has a page: the trouble it saves you, how it works, and a picture of the real screen.</p>`, { power: 0.5 })}
<section class="day"><div class="in">${gallery}${legend}<p class="legend">Real screens, sample data</p></div></section>`,
})
features.forEach((f, n) => {
  const min = from(f)
  const next = features[(n + 1) % features.length]
  page(`/features/${f.slug}/`, {
    title: f.title,
    description: f.description,
    share: f.name,
    plan: plans[min].key,
    data: f.faq?.length ? [questions(f.faq)] : [],
    body: `${hero(`${crumbs('/features/', 'Features')}<p class="name">${esc(f.name)}</p><h1>${esc(f.headline)}</h1><p class="lead">${esc(f.lead)}</p><p class="in-plans" data-from="${plans[min].key}">${lit(min)}<span>${inPlans(min)}</span></p>`, { low: `<div class="in over">${screen(f.shot, f.alt, { first: true, sizes: '(min-width: 1200px) 1100px, 125vw' })}</div>` })}
<section class="day after"><div class="in problem"><h2>${esc(f.problem.head)}</h2><p>${esc(f.problem.text)}</p></div></section>
<section class="day"><div class="in"><h2 class="sec">How it works</h2><ol class="how">${f.steps.map((s) => `<li${s.shot ? ' class="pic"' : ''}><div><h3>${esc(s.title)}</h3><p>${esc(s.text)}</p></div>${s.shot ? screen(s.shot, s.alt) : ''}</li>`).join('\n')}</ol></div></section>
${f.table ? `<section class="day"><div class="in cols"><div><h2>${esc(f.table.head)}</h2><p>${esc(f.table.text)}</p></div><dl class="stages">${f.table.rows.map(([a, b]) => `<div><dt>${esc(a)}</dt><dd>${esc(b)}</dd></div>`).join('')}</dl></div></section>` : ''}
<section class="day tint"><div class="in cols"><h2>${esc(f.rules.head)}</h2><dl>${f.rules.items.map((r) => `<div><dt>${esc(r.title)}</dt><dd>${esc(r.text)}</dd></div>`).join('')}</dl></div></section>
${f.phone ? `<section class="day"><div class="in hand"><div><h2>${esc(f.phone.head)}</h2><p>${esc(f.phone.text)}</p></div><figure class="screen phone">${shot(f.phone.shot, f.phone.alt, { sizes: '300px' })}<figcaption>Real screen, sample data</figcaption></figure></div></section>` : ''}
<section class="day"><div class="in cols"><div><h2>Which plans have it</h2></div><div class="which"><p>${lit(min)}<b>${inPlans(min)}.</b></p>${f.next ? `<p class="soon">${esc(f.next)}</p>` : ''}<p>${plans[min].price ? `<span class="tag"><b>${figure(`${plans[min].key} month`)}</b> a month</span> for the whole business on ${plans[min].key}, with ${plans[min].users} people included. Taxes are added where they apply.` : `Ask us for the price of ${plans[min].key}.`}</p><p class="more"><a href="/#plans">See all the prices</a><a href="/for/${plans[min].page}/">${esc(kinds.find((k) => k.slug === plans[min].page).name)}</a></p></div></div></section>
${f.faq?.length ? `<section class="day"><div class="in cols"><h2>Fair questions</h2><div class="asks">${f.faq.map(ask).join('')}</div></div></section>` : ''}
<section class="day onward"><div class="in"><h2 class="sec">It works with</h2>${near(f.related)}<p class="more"><a href="/features/${next.slug}/">Next: ${esc(next.name)}</a><a href="/features/">All features</a></p></div></section>`,
  })
})

// ---- kinds of customer ----
page('/for/', {
  title: 'Landlords, agencies, developers and groups | RealtyOS',
  description: 'RealtyOS for four kinds of property business: landlords and rentals, sales agencies, developers with a project, and builder groups with many companies.',
  share: 'Who RealtyOS is for',
  body: `${hero('<h1>Whatever size you are today.</h1><p class="lead">One rented flat or a group of companies. Find the page that sounds like your week.</p>', { power: 0.5 })}
<section class="day"><div class="in">${kindRows}</div></section>`,
})
kinds.forEach((k) => {
  const p = plans[rank(k.plan)]
  const own = features.filter((f) => from(f) <= rank(k.plan))
  page(`/for/${k.slug}/`, {
    title: k.title,
    description: k.description,
    share: k.name,
    plan: k.plan,
    data: [questions(k.faq)],
    body: `${hero(`${crumbs('/for/', 'Who it’s for')}<p class="name">${esc(k.name)}</p><h1>${esc(k.headline)}</h1><p class="lead">${esc(k.lead)}</p><div class="acts"><a class="btn" href="#talk">Ask about ${esc(k.plan)}</a><a class="btn line" href="#cost">See the price</a></div>`, { power: 0.5 + rank(k.plan) * 0.12, low: `<div class="in over">${screen(k.shot, k.alt, { first: true, sizes: '(min-width: 1200px) 1100px, 125vw' })}</div>` })}
<section class="day after"><div class="in problem"><h2>${esc(k.problem.head)}</h2><p>${esc(k.problem.text)}</p></div></section>
<section class="day"><div class="in cols"><h2>A day with ${esc(k.plan)}</h2><ol class="hours">${k.day.map((d) => `<li><h3>${esc(d.title)}</h3><p>${esc(d.text)}</p><p class="more"><a href="/features/${feature(d.feature).slug}/">${esc(feature(d.feature).name)}</a></p></li>`).join('')}</ol></div></section>
${k.next ? `<section class="day tint"><div class="in cols"><h2>${esc(k.next.head)}</h2><p class="big">${esc(k.next.text)}</p></div></section>` : ''}
<section id="cost" class="day prices"><div class="in cols"><div><h2>${esc(k.plan)}</h2><p>${esc(p.pitch)}</p></div><div class="one">${switches}${price(p)}<p class="fine">${esc(terms)}</p><p class="more"><a href="/#plans">Compare the four plans</a></p></div></div></section>
<section class="day"><div class="in cols"><h2>What is inside</h2><ul class="own">${own.map((f) => `<li><a href="/features/${f.slug}/">${esc(f.name)}</a></li>`).join('')}</ul></div></section>
<section class="day"><div class="in cols"><h2>Fair questions</h2><div class="asks">${k.faq.map(ask).join('')}</div></div></section>${k.slug === 'developers' ? tower : ''}`,
  })
})

// ---- guides ----
if (guides.length) {
  page('/guides/', {
    title: 'Plain guides for property businesses | RealtyOS',
    description: 'Short, practical guides for landlords, agents and developers: selling homes, taking payments and running the building work, in plain English.',
    share: 'Guides from RealtyOS',
    lastmod: guides[0].date,
    body: `${hero('<h1>Plain guides for property people.</h1><p class="lead">Useful whether or not you ever use RealtyOS.</p>', { power: 0.5 })}
<section class="day"><div class="in"><ul class="near wide-near">${guides.map((g) => `<li><a href="/guides/${g.slug}/"><b>${esc(g.name)}</b><span>${esc(g.lead)}</span></a></li>`).join('')}</ul></div></section>`,
  })
  guides.forEach((g) =>
    page(`/guides/${g.slug}/`, {
      title: g.title,
      description: g.description,
      share: g.name,
      lastmod: g.date,
      data: [{ '@type': 'Article', headline: g.headline, description: g.description, datePublished: g.date, inLanguage: 'en-GB', author: { '@type': 'Organization', name: 'RealtyOS' }, publisher: { '@type': 'Organization', name: 'RealtyOS' }, mainEntityOfPage: `${SITE}guides/${g.slug}/` }],
      body: `${hero(`${crumbs('/guides/', 'Guides')}<h1>${esc(g.headline)}</h1><p class="lead">${esc(g.lead)}</p><p class="in-plans"><time datetime="${g.date}">${day(g.date)}</time></p>`, { power: 0.45 })}
<section class="day"><article class="in prose">${g.sections.map((s) => `<h2>${esc(s.head)}</h2>${s.text.map((t) => `<p>${esc(t)}</p>`).join('')}${s.list ? `<ul>${s.list.map((l) => `<li>${esc(l)}</li>`).join('')}</ul>` : ''}`).join('\n')}</article></section>
<section class="day onward"><div class="in"><h2 class="sec">In RealtyOS</h2>${near(g.related)}</div></section>`,
    }),
  )
}

writeFileSync(join(here, 'public/sitemap.xml'), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${made.map(([u, d]) => `<url><loc>${u}</loc>${d ? `<lastmod>${d}</lastmod>` : ''}</url>`).join('\n')}\n</urlset>\n`)
writeFileSync(join(here, 'public/robots.txt'), `User-agent: *\nAllow: /\n\nSitemap: ${SITE}sitemap.xml\n`)

// so that check.py can tell when public/ no longer matches what it was made from
const files = (d) => readdirSync(join(here, d), { recursive: true, withFileTypes: true }).filter((f) => f.isFile()).map((f) => relative(here, join(f.parentPath, f.name)).split(sep).join('/'))
const sum = (d) => createHash('sha256').update(d).digest('hex')
const order = (a, b) => (a < b ? -1 : 1)
const fingerprint = (list) => sum([...list].sort(order).map((f) => `${f}\n${sum(readFileSync(join(here, f)))}\n`).join(''))
const scripts = files('src').filter((f) => f.endsWith('.js') && f !== 'src/place.js')
const before = existsSync(join(here, 'built.json')) ? json('built.json') : {}
writeFileSync(join(here, 'built.json'), JSON.stringify({ note: 'Written by build.mjs, read by check.py. Do not edit.', from: fingerprint([...files('content'), ...files('src'), 'build.mjs']), made: fingerprint(files('public')), scripts: process.argv.includes('--bundled') ? fingerprint(scripts) : before.scripts }, null, 2) + '\n')
console.log(made.length, 'pages')
