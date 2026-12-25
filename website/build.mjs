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
const mark = '<svg viewBox="0 0 26 30" aria-hidden="true"><path fill="currentColor" d="M0 30V11L13 0l13 11v19z"/><path fill="#e0a94a" d="M5 14h6v6H5zM15 14h6v6h-6z"/><path fill="#e8788f" d="M15 23h6v7h-6z"/><path fill="#5f86b8" d="M5 23h6v4H5z"/></svg>'
const brand = `<a class="brand" href="/">${mark}RealtyOS</a>`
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
const evening = `<figure class="dusk"><picture><source media="(max-width: 699px)" srcset="${asset('views/evening-phone.webp')}" width="860" height="796"><img src="${asset('views/evening.webp')}" srcset="${asset('views/evening-m.webp')} 1440w, ${asset('views/evening.webp')} 2400w" sizes="100vw" alt="An illustrated seaside lane at dusk: red-roofed houses with lit windows, palm trees, street lamps, a bicycle by a garden wall and a sailing boat on calm water." width="2400" height="1000" loading="lazy" decoding="async"></picture></figure>`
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
<section class="day"><div class="in cols"><h2>Fair questions</h2><div class="asks">${k.faq.map(ask).join('')}</div></div></section>`,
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
