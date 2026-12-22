// Writes public/index.html from content/*.json. Plain Node, nothing to install.
import { readFileSync, writeFileSync, copyFileSync, existsSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const read = (f) => JSON.parse(readFileSync(join(here, 'content', f), 'utf8'))
const esc = (s) => String(s).replace(/(\w)'/g, '$1’').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])
const { plans, sizes } = read('plans.json')
const { features } = JSON.parse(readFileSync(join(here, '../apps/primeos/primeos/plans.json'), 'utf8'))
const { floors } = read('floors.json')
const { faq } = read('faq.json')
const { updates } = read('updates.json')
const SITE = 'https://realtysaas.baza-boutique.com/'
const SAYS = 'One system for property businesses: homes, buyers, building work and money in one place, from a single rental to a group of companies.'

copyFileSync(join(here, 'src/style.css'), join(here, 'public/assets/style.css'))
// the address changes when the file does, so browsers may keep each one for good
const asset = (p) => `assets/${p}?v=${createHash('sha256').update(readFileSync(join(here, 'public/assets', p))).digest('hex').slice(0, 10)}`
const day = (d) => new Date(d + 'T00:00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
const mark = '<svg viewBox="0 0 26 30" aria-hidden="true"><path fill="currentColor" d="M0 30V11L13 0l13 11v19z"/><path fill="#ffc14d" d="M5 14h6v6H5zM15 14h6v6h-6z"/><path fill="#ff7d6b" d="M15 23h6v7h-6z"/><path fill="#8fb2d8" d="M5 23h6v4H5z"/></svg>'

const STEPS = [
  { tag: 'h1', head: 'From your first key to your fortieth floor.', text: 'RealtyOS is one system for property businesses. Homes, buyers, building work and money stay in the same place, whether you let one house or build a skyline.', acts: true },
  { who: plans[1].for, head: 'Then a street of them.', text: 'Several agents, many owners, one list. When someone reserves a home it is off the table for everyone else, at once.' },
  { who: plans[2].for, head: 'Then you start to build.', text: 'Sell the floors while the crane is still up. Buyers pay as each stage is finished, and everyone sees the same progress.' },
  { who: plans[3].for, head: 'Then it is a skyline.', text: 'Several companies, one view. See the group together, or open one company and leave the rest closed.', dark: true },
]
const step = (s, i) => `<div class="step${s.dark ? ' dark' : ''}${i ? '' : ' on'}">${s.who ? `<p class="who">${esc(s.who)}</p>` : ''}<${s.tag || 'h2'}>${esc(s.head)}</${s.tag || 'h2'}><p>${esc(s.text)}</p>${
  s.acts ? '<div class="acts"><a class="btn" href="#plans">See the plans</a><a class="btn line" href="#talk">Talk to us</a></div>' : `<div class="acts"><a class="btn${s.dark ? ' lamp' : ''}" href="#talk" data-plan="${esc(plans[i].key)}">Ask about ${esc(plans[i].key)}</a></div>`
}</div>`

const size = (f) => (existsSync(join(here, 'public/assets/shots', f + '.webp')) ? asset(`shots/${f}.webp`) : '')
const floor = (f, i) => `<li class="floor${i === 3 ? ' open' : ''}"><button type="button" aria-expanded="${i === 3}" aria-controls="room-${f.key}"><span class="lv">${esc(f.level)}</span><span class="nm">${esc(f.name)}</span><span class="panes" aria-hidden="true"><i></i><i></i><i></i><i></i></span></button>
<div class="room" id="room-${f.key}"><img class="shot" src="${size(f.shot)}" alt="${esc(f.alt)}" width="1600" height="1000" loading="lazy" decoding="async"><span class="sample">Real screen, sample data</span><p>${esc(f.text)}</p><ul class="has">${f.has.map((h) => `<li>${esc(h)}</li>`).join('')}</ul></div></li>`

const windows = (n) => {
  const rows = [0, 1, 3, 5][n]
  let out = ''
  for (let i = 0; i < rows * 8; i++) out += `<i${(i * 7 + n) % 5 < 2 ? ' class="on"' : (i * 5 + n) % 11 === 0 ? ' class="co"' : ''}></i>`
  return rows ? `<span class="win" aria-hidden="true">${out}</span>` : ''
}
const plan = (p, i) => `<li class="plan">${windows(i)}<h3>${esc(p.key)}</h3><p class="for">${esc(p.for)}</p><p>${esc(p.pitch)}</p><p class="adds">${i ? `Everything in ${esc(plans[i - 1].key)}, and:` : 'You get:'}</p><ul>${features.filter((f) => f.from === p.key).map((f) => `<li>${esc(f.name)}</li>`).join('')}</ul>${p.next ? `<p class="next">${esc(p.next)}</p>` : ''}<p class="price">${esc(p.price || 'Price on request')}</p><a class="btn${i === 3 ? ' lamp' : ''}" href="#talk" data-plan="${esc(p.key)}">Ask about ${esc(p.key)}</a></li>`
const rank = (key) => plans.findIndex((p) => p.key === key)
// a lit window is a feature you have
const compare = `<div class="compare" tabindex="0" role="region" aria-labelledby="compare-title"><table><caption id="compare-title">What each plan includes</caption><thead><tr><td></td>${plans.map((p) => `<th scope="col">${esc(p.key)}</th>`).join('')}</tr></thead><tbody>${features
  .map((f) => `<tr><th scope="row">${esc(f.name)}<small>${esc(f.text)}</small></th>${plans.map((_, i) => (i >= rank(f.from) ? '<td><i class="on"></i><span class="sr">Included</span></td>' : '<td><i></i><span class="sr">Not included</span></td>')).join('')}</tr>`)
  .join('')}</tbody></table></div>`
const news = (u) => `<li><time datetime="${esc(u.date)}">${day(u.date)}</time><h3>${esc(u.title)}</h3><p>${esc(u.text)}</p></li>`

const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>RealtyOS: one system for rentals, agencies, developers and builders</title>
<meta name="description" content="${SAYS}">
<link rel="canonical" href="${SITE}">
<meta property="og:type" content="website"><meta property="og:site_name" content="RealtyOS"><meta property="og:title" content="From your first key to your fortieth floor"><meta property="og:description" content="${SAYS}"><meta property="og:url" content="${SITE}"><meta property="og:image" content="${SITE}assets/share.jpg"><meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#ffd6b2">
<link rel="icon" href="${asset('icon.svg')}" type="image/svg+xml">
<link rel="preload" href="assets/fonts/big-shoulders.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="${asset('style.css')}">
<script type="module" src="${asset('main.js')}"></script>
</head>
<body>
<a class="skip" href="#inside">Skip to what it does</a>
<header class="top"><a class="brand" href="#growth">${mark}RealtyOS</a><nav aria-label="Main"><a href="#inside">What it does</a><a href="#plans">Plans</a><a href="#news">What’s new</a><a href="#questions">Questions</a></nav><a class="btn" href="#talk">Talk to us</a></header>
<main>
<section id="growth" data-at="0" aria-label="RealtyOS at four sizes of business"><div class="stage">
<div class="sky"><canvas aria-hidden="true"></canvas><img src="assets/share.jpg" alt="" loading="lazy"></div>
${STEPS.map(step).join('\n')}
<ul class="sizes" aria-label="Size of business">${plans.map((p) => `<li><button type="button" aria-label="${esc(p.key)}: ${esc(p.for)}">${esc(p.key)}</button></li>`).join('')}</ul>
<div class="key"><span><i class="a"></i>Available <b data-count="available"></b></span><span><i class="r"></i>Reserved <b data-count="reserved"></b></span><span><i class="t"></i>Taken <b data-count="taken"></b></span><small>A model, not a real project. Tap a window to change it.</small></div>
<div class="tip" hidden></div>
</div></section>

<section id="inside" class="band"><header><h2>One building. Every job has a floor.</h2><p>What happens on one floor shows on the others. Sign a sale and the home is marked sold, its payments are listed and the agent’s results move.</p></header>
<ul class="building">${floors.map(floor).join('\n')}</ul></section>

<section id="own" class="band"><div class="cols"><h2>Your own building, not a room in ours.</h2><dl>
<div><dt>A site for your business alone</dt><dd>Its own address, database and files. No other company is in there with you.</dd></div>
<div><dt>Your name on the door</dt><dd>Your team signs in to your business, under your name.</dd></div>
<div><dt>You decide who gets which key</dt><dd>Give each person the companies and screens their job needs, and take them back the same day.</dd></div></dl></div></section>

<section id="plans" class="band"><header><h2>Take the size you are now.</h2><p>Each plan opens the floors that size of business needs. When you outgrow one, the next opens and your data stays where it is.</p></header>
<ul class="plans">${plans.map(plan).join('\n')}</ul>
${compare}</section>

<section id="news" class="band"><header><h2>What’s new</h2><p>What has changed in RealtyOS lately, in plain words.</p></header>
<ul class="news">${updates.slice(0, 5).map(news).join('\n')}</ul>${updates.length > 5 ? `<details class="older"><summary>Earlier changes</summary><ul class="news">${updates.slice(5, 40).map(news).join('\n')}</ul></details>` : ''}</section>

<section id="questions" class="band"><h2>Fair questions</h2><div>${faq.map((f) => `<details><summary>${esc(f.q)}</summary><p>${esc(f.a)}</p></details>`).join('\n')}</div></section>

<section id="talk" class="band"><div class="side"><h2>Tell us what you run.</h2><p>A few homes or a few companies, we would like to hear how you work today. A person reads every message and answers by email.</p></div>
<form id="enquiry" action="enquiry" method="post">
<div><label for="f-person">Your name</label><input id="f-person" name="person" autocomplete="name" maxlength="100" required></div>
<div><label for="f-email">Email</label><input id="f-email" name="email" type="email" autocomplete="email" maxlength="140" required></div>
<div><label for="f-business">Business <span>(optional)</span></label><input id="f-business" name="business_name" autocomplete="organization" maxlength="120"></div>
<div><label for="f-phone">Phone <span>(optional)</span></label><input id="f-phone" name="phone" type="tel" autocomplete="tel" maxlength="40"></div>
<div><label for="f-plan">Closest plan</label><select id="f-plan" name="plan"><option value="">Not sure yet</option>${plans.map((p) => `<option value="${esc(p.key)}">${esc(p.key)}: ${esc(p.for)}</option>`).join('')}</select></div>
<div><label for="f-size">Homes you handle</label><select id="f-size" name="size"><option value="">Choose</option>${sizes.map((s) => `<option>${esc(s)}</option>`).join('')}</select></div>
<div class="full"><label for="f-message">What would you like to fix first? <span>(optional)</span></label><textarea id="f-message" name="message" maxlength="1500"></textarea></div>
<div class="trap" aria-hidden="true"><label for="f-website">Leave this empty</label><input id="f-website" name="website" tabindex="-1" autocomplete="off"></div>
<div class="full"><button class="btn lamp" type="submit">Send</button></div>
<p class="full fine">We use these details to answer you and for nothing else. Ask us and we will delete them.</p>
<p class="full reply" role="status" tabindex="-1"></p>
</form></section>
</main>
<footer><a class="brand" href="#growth">${mark}RealtyOS</a><span>Software for property businesses. Last updated ${day(updates[0].date)}.</span></footer>
</body>
</html>
`
writeFileSync(join(here, 'public/index.html'), html.replace(/^\s*\n/gm, ''))
console.log('public/index.html', html.length, 'bytes')
