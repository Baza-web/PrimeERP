// The words and numbers of the Leave and HR screens (prime_os/leave.py, leave_desk.py; D64).

export interface Balance { type: string; from_date: string; to_date: string; given: number; taken: number; waiting: number; left: number }
export interface Request { name: string; type: string; from_date: string; to_date: string; half_day: number; days: number; status: string; docstatus: number; note: string | null; answer: string | null; answered_by: string | null; can_withdraw: boolean }
export interface Waiting { name: string; person: string; company: string; department: string | null; type: string; from_date: string; to_date: string; half_day: number; days: number; note: string | null; asked_on: string; left: number | null; away: string[]; answers: string | null; sample: boolean }
export interface Away { employee: string; name: string; department: string | null; company: string; from_date: string; to_date: string; half_day: number; sample: boolean; request?: string }
export interface Mine {
  today: string; to_answer: Waiting[]; answers: boolean; hr: boolean; away: Away[]
  person: { name: string; company: string } | null
  approver?: string | null; balances?: Balance[]; unpaid?: string[]; requests?: Request[]; first?: string; last?: string
  holidays?: { day: string; what: string }[]; month?: Record<string, number>
}
export interface Seen { days: number; left: number | null; problem: string; off: { day: string; what: string }[]; away: string[] }

const at = (day: string) => new Date(`${day.slice(0, 10)}T00:00:00`)
export const dayText = (day: string, weekday = false) => at(day).toLocaleDateString('en-GB', { weekday: weekday ? 'short' : undefined, day: 'numeric', month: 'short' }).replace(',', '')
/** "28 Dec – 2 Jan", or one day by itself */
export const span = (from: string, to: string) => (from.slice(0, 10) === to.slice(0, 10) ? dayText(from, true) : `${dayText(from)} – ${dayText(to)}`)
export const daysText = (n: number) => (n === 0.5 ? 'half a day' : `${n} day${n === 1 ? '' : 's'}`)
export const between = (from: string, to: string) => Math.round((at(to).getTime() - at(from).getTime()) / 86_400_000)
export const plus = (day: string, n: number) => {
  const d = at(day)
  d.setDate(d.getDate() + n)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** where a stretch of leave lies on a strip of `length` days that begins at `start`, in columns from 1 */
export function onStrip(start: string, length: number, from: string, to: string) {
  const first = Math.max(0, between(start, from))
  const last = Math.min(length - 1, between(start, to))
  return { gridColumn: `${first + 1} / ${last + 2}` }
}

/** one line under the form, before it is sent */
export function countText(seen: Seen, type: string) {
  const off = seen.off.length
  const named = seen.off.filter((d) => d.what).map((d) => d.what)
  const why = off ? ` ${off === 1 ? 'One day' : `${off} days`} in between ${off === 1 ? 'is' : 'are'} off already${named.length ? ` (${named.join(', ')})` : ''}.` : ''
  const left = seen.left === null ? '' : ` ${daysText(seen.left).replace(/^h/, 'H')} of ${type} left after that.`
  return `This takes ${daysText(seen.days)}.${why}${left}`
}
