// Days a visit can be asked for, as buttons. "Tomorrow" is the business's own tomorrow, which the page was
// told: the visitor may be in another time zone.
export const TIMES = Array.from({ length: 9 }, (_, i) => `${String(i + 9).padStart(2, '0')}:00`)
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
/** the next six days, the first being `first` (yyyy-mm-dd) */
export function nextDays(first: string) {
  const [y, m, d] = first.split('-').map(Number)
  return Array.from({ length: 6 }, (_, i) => new Date(y, m - 1, d + i)).map((day) => ({
    key: iso(day), week: day.toLocaleDateString('en-GB', { weekday: 'short' }), date: day.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }),
  }))
}
/** "Tuesday, 6 January at 15:00", of the server's "2027-01-06 15:00:00" */
export function whenOf(at: string) {
  const d = new Date(at.replace(' ', 'T').slice(0, 19))
  return `${d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })} at ${d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`
}
