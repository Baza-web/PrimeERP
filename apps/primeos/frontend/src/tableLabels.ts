// On a phone each table row is shown as a card (index.css, "Tables, one card per row"), so a
// cell needs its column's name beside it. This copies each header's text onto the cells
// under it as data-label, for every table on the page, and keeps it up to date as tables
// load and change. Header cells spanning columns and body cells spanning columns are
// followed by position, so labels land on the right cells.
function labelTable(table: HTMLTableElement) {
  const headRow = table.tHead?.rows[table.tHead.rows.length - 1]
  if (!headRow) return
  const names: string[] = []
  for (const th of Array.from(headRow.cells)) {
    const text = (th.textContent || '').replace(/\s+/g, ' ').trim()
    for (let i = 0; i < (th.colSpan || 1); i++) names.push(text)
  }
  for (const body of Array.from(table.tBodies)) {
    for (const row of Array.from(body.rows)) {
      let col = 0
      for (const cell of Array.from(row.cells)) {
        const label = cell.colSpan > 1 ? '' : names[col] || ''
        if (cell.getAttribute('data-label') !== label) cell.setAttribute('data-label', label)
        col += cell.colSpan || 1
      }
    }
  }
}

let queued = false
function labelAll() {
  queued = false
  document.querySelectorAll('table').forEach((t) => labelTable(t as HTMLTableElement))
}

// Labels are only shown under 640px, so the work is only done there.
const phone = window.matchMedia('(max-width: 639px)')

export function startTableLabels() {
  const schedule = () => {
    if (queued || !phone.matches) return
    queued = true
    requestAnimationFrame(labelAll)
  }
  // Only rows and cells being added or text changing matter; our own attribute writes are not
  // observed, so this never feeds itself.
  new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true, characterData: true })
  phone.addEventListener('change', schedule)
  schedule()
}
