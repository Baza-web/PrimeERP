// The page is written in US dollars. This asks our own server which currency the visitor's country
// uses and changes every price to it, once, before any price is seen. If there is no answer a second
// after the page is ready to read, it stays in dollars.
;(() => {
  const PRICES = {} // build.mjs puts content/prices.json here
  const root = document.documentElement
  root.classList.add('pricing')
  const ready = (f) => (document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', f) : f())
  let settled = false
  const settle = (currency) => {
    if (settled) return
    settled = true
    const list = Object.hasOwn(PRICES, currency) && PRICES[currency]
    ready(() => {
      if (list) for (const e of document.querySelectorAll('[data-price]')) e.textContent = list[e.dataset.price] || e.textContent
      root.classList.remove('pricing')
    })
  }
  ready(() => setTimeout(settle, 1000, ''))
  fetch('/place', { credentials: 'omit', cache: 'no-store' })
    .then((r) => (r.ok ? r.json() : {}))
    .then((d) => settle(String(d.currency)))
    .catch(() => settle(''))
})()
