// The pages work without any of this: it adds the light, the model, the moving picture and the form's reply.
import { aurora } from './aurora.js'

const $ = (s, r = document) => r.querySelector(s)
const $$ = (s, r = document) => [...r.querySelectorAll(s)]
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
document.documentElement.classList.add('js')

// ---- the menu on a phone closes when you use it ----
const menu = $('.menu')
if (menu) {
  menu.addEventListener('click', (e) => e.target.closest('a') && (menu.open = false))
  addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !menu.open) return
    menu.open = false
    $('summary', menu).focus()
  })
  document.addEventListener('click', (e) => menu.open && !menu.contains(e.target) && (menu.open = false))
}

// ---- the light behind the top of every page ----
const growth = $('#growth')
$$('canvas.light').forEach((c) => {
  const light = aurora(c, { calm, power: Number(c.dataset.power) || 0.6 })
  if (light) c.classList.add('lit')
  if (growth?.contains(c)) growth.light = light
})

if (growth) grow()
function grow() {
  const steps = $$('.step', growth)
  const stops = $$('.sizes button', growth)
  // the same night, four hours of it: top of the sky, foot of the sky, strength of the light
  const NIGHT = [
    [[0.03, 0.08, 0.16], [0.17, 0.2, 0.3], 0.34],
    [[0.02, 0.07, 0.14], [0.06, 0.2, 0.28], 0.5],
    [[0.02, 0.055, 0.13], [0.05, 0.16, 0.26], 0.66],
    [[0.015, 0.035, 0.1], [0.04, 0.12, 0.22], 0.9],
  ]
  const between = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t)
  const ease = (t) => t * t * (3 - 2 * t)
  let model = null
  let shown = -1
  function follow() {
    const r = growth.getBoundingClientRect()
    const each = (r.height - innerHeight) / 3
    const raw = Math.min(3, Math.max(0, -r.top / each))
    // rest a little at each size, so the words can be read
    const i = Math.min(2, Math.floor(raw))
    const at = i + ease(Math.min(1, Math.max(0, (raw - i - 0.2) / 0.6)))
    const t = at - i
    const [a, b] = [NIGHT[i], NIGHT[i + 1]]
    growth.light?.set({ top: between(a[0], b[0], t), low: between(a[1], b[1], t), power: a[2] + (b[2] - a[2]) * t })
    model?.setSize(at)
    const now = Math.round(at)
    if (now !== shown) {
      shown = now
      growth.dataset.at = now
      steps.forEach((s, n) => {
        s.classList.toggle('on', n === now)
        s.inert = n !== now
      })
      stops.forEach((s, n) => (n === now ? s.setAttribute('aria-current', 'step') : s.removeAttribute('aria-current')))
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
  stops.forEach((s, n) =>
    s.addEventListener('click', () => {
      const r = growth.getBoundingClientRect()
      scrollTo({ top: scrollY + r.top + ((r.height - innerHeight) / 3) * n, behavior: calm ? 'auto' : 'smooth' })
    }),
  )
  follow()

  const tip = $('.tip', growth)
  const words = { available: 'Available', reserved: 'Reserved', taken: 'Taken' }
  import('./scene.js')
    .then(({ start }) => {
      model = start($('canvas.model', growth), {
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
}

// ---- one home followed through: the picture beside the words changes with them ----
const journey = $('.journey')
if (journey) {
  const frames = $$('.frames figure', journey)
  const steps = $$('.legs > li', journey)
  const show = (n) => {
    frames.forEach((f, i) => f.classList.toggle('on', i === n))
    steps.forEach((s, i) => s.classList.toggle('on', i <= n))
  }
  const watch = new IntersectionObserver((es) => es.forEach((e) => e.isIntersecting && show(steps.indexOf(e.target))), { rootMargin: '-45% 0px -45% 0px' })
  steps.forEach((s) => watch.observe(s))
  show(0)
}

// ---- a link can carry the plan to the form ----
$$('[data-plan]').forEach((a) => a.addEventListener('click', () => ($('#f-plan').value = a.dataset.plan)))

// ---- the form ----
const form = $('#enquiry')
if (form) {
  const reply = $('.reply', form)
  form.addEventListener('submit', async (e) => {
    e.preventDefault()
    const button = $('button[type=submit]', form)
    button.disabled = true
    button.textContent = 'Sending…'
    reply.className = 'full reply'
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
}
