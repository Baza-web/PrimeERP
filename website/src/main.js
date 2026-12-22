// The page works without any of this: it only adds the model, the floor picker and the form's reply.
const $ = (s, r = document) => r.querySelector(s)
const $$ = (s, r = document) => [...r.querySelectorAll(s)]
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
document.documentElement.classList.add('js')

// ---- the model and the sky behind it ----
const growth = $('#growth')
const steps = $$('.step', growth)
const stops = $$('.sizes button', growth)
const sky = $('.sky', growth)
// morning, noon, dusk, night: top and bottom of the sky
const SKY = [
  [[255, 214, 178], [255, 241, 224]],
  [[150, 200, 240], [226, 241, 252]],
  [[186, 170, 226], [255, 205, 168]],
  [[20, 23, 62], [52, 50, 120]],
]
const between = (a, b, t) => `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join(' ')})`
const ease = (t) => t * t * (3 - 2 * t)
let model = null
let shown = -1
function follow() {
  const r = growth.getBoundingClientRect()
  const each = (r.height - innerHeight) / 3
  const raw = Math.min(3, Math.max(0, -r.top / each))
  // rest a little at each size, so the words can be read
  const i = Math.min(2, Math.floor(raw))
  const f = raw - i
  const at = i + ease(Math.min(1, Math.max(0, (f - 0.2) / 0.6)))
  const t = at - i
  sky.style.setProperty('--sky-top', between(SKY[i][0], SKY[i + 1][0], t))
  sky.style.setProperty('--sky-low', between(SKY[i][1], SKY[i + 1][1], t))
  model?.setSize(at)
  const now = Math.round(at)
  if (now !== shown) {
    shown = now
    growth.dataset.at = now
    steps.forEach((s, n) => {
      s.classList.toggle('on', n === now)
      s.inert = n !== now
    })
    stops.forEach((b, n) => (n === now ? b.setAttribute('aria-current', 'step') : b.removeAttribute('aria-current')))
  }
}
let queued = false
const ask = () => {
  if (queued) return
  queued = true
  requestAnimationFrame(() => {
    queued = false
    follow()
  })
}
addEventListener('scroll', ask, { passive: true })
addEventListener('resize', ask)
stops.forEach((b, n) =>
  b.addEventListener('click', () => {
    const r = growth.getBoundingClientRect()
    scrollTo({ top: scrollY + r.top + ((r.height - innerHeight) / 3) * n, behavior: calm ? 'auto' : 'smooth' })
  }),
)
follow()

const tip = $('.tip', growth)
const words = { available: 'Available', reserved: 'Reserved', taken: 'Taken' }
import('./scene.js')
  .then(({ start }) => {
    model = start($('canvas', growth), {
      calm,
      onCount(n) {
        for (const k in n) $(`[data-count="${k}"]`, growth).textContent = n[k]
      },
      onPoint(h) {
        tip.hidden = !h
        if (!h) return
        const where = h.floor === 0 ? 'Ground floor' : `Floor ${h.floor}`
        tip.textContent = `${where}, ${h.house ? 'room' : 'home'} ${h.home}: ${words[h.status]}`
        tip.style.left = Math.min(innerWidth - 230, h.x + 16) + 'px'
        tip.style.top = h.y - 44 + 'px'
      },
    })
    if (!model) throw new Error('no 3D here')
    growth.classList.add('live')
    window.model = model
    follow()
  })
  .catch(() => growth.classList.add('still'))

// ---- the floors ----
const floors = $$('.floor')
floors.forEach((f) =>
  $('button', f).addEventListener('click', () => {
    const wide = matchMedia('(min-width: 900px)').matches
    const open = f.classList.contains('open')
    floors.forEach((o) => {
      const on = o === f && (wide || !open)
      o.classList.toggle('open', on)
      $('button', o).setAttribute('aria-expanded', on)
    })
  }),
)

// ---- plans lead to the form with the plan filled in ----
$$('[data-plan]').forEach((a) =>
  a.addEventListener('click', () => {
    $('#f-plan').value = a.dataset.plan
  }),
)

// ---- the form ----
const form = $('#enquiry')
const reply = $('.reply', form)
form.addEventListener('submit', async (e) => {
  e.preventDefault()
  const button = $('button[type=submit]', form)
  button.disabled = true
  button.textContent = 'Sending…'
  reply.className = 'reply'
  reply.textContent = ''
  let wrong = ''
  try {
    const r = await fetch(form.action, {
      method: 'POST',
      credentials: 'omit',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(Object.fromEntries(new FormData(form))),
    })
    if (!r.ok) {
      const d = await r.json().catch(() => ({}))
      try {
        wrong = JSON.parse(JSON.parse(d._server_messages)[0]).message
      } catch {
        wrong = 'Your message did not go through. Please try again in a few minutes.'
      }
    }
  } catch {
    wrong = 'We could not reach the server. Check your connection and send it again.'
  }
  button.disabled = false
  button.textContent = 'Send'
  if (wrong) {
    reply.classList.add('bad')
    reply.textContent = wrong
    return
  }
  form.classList.add('sent')
  reply.textContent = 'Thank you, we have your message. We will answer by email.'
  reply.focus()
})
