// The thank-you after a meeting, written from what is on record (sales_pipeline/meeting.py, thanks):
// the homes they liked, what those cost today and the next step agreed. The salesperson reads it,
// changes it and sends it from their own WhatsApp or mail. It says nothing that was not kept.
import { levelLabel } from './components/studio/homeJourney'

export interface ThankedHome {
  name: string
  code: string
  type_name: string
  bedrooms: number | null
  floor: number | null
  storeys: number
  view: string
  size_sqft: number | null
  gone: boolean
  price: number | null
  price_is_demo: boolean
}
export interface Thanks {
  meeting: string
  buyer_name: string
  project: string | null
  project_name: string
  held_on: string
  currency: string | null
  mobile: string
  email: string
  not_to_contact: boolean
  liked: ThankedHome[]
  looked_at: ThankedHome[]
  questions: boolean
  next_step: string
  next_step_on: string
  /** the way to their private page, when one is open */
  page: string | null
  can_share: boolean
  me: string
  /** the follow-up this answers, while it is open */
  task: string | null
}
const figure = (v: number) => new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(v)
const dayOf = (v: string) => new Date(`${v.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })
const NEXT: Record<string, string> = {
  'Second visit': 'your second visit',
  'Call with the family': 'a call together with your family',
  'Video call': 'our video call',
  'Reserve the home': 'reserving your home',
  'Call back': 'a call from me',
  'Send written answers': 'my written answers to your questions',
}
/** The homes the message is about: the ones they liked that are still open, or else what they saw. */
export function thankedHomes(t: Thanks) {
  const open = (homes: ThankedHome[]) => homes.filter((h) => !h.gone)
  const liked = open(t.liked)
  return liked.length ? { liked: true, homes: liked } : { liked: false, homes: open(t.looked_at).slice(-4) }
}
export function homeLine(h: ThankedHome, currency: string | null, price: boolean) {
  const about = [
    h.type_name && !h.code.includes(h.type_name) ? h.type_name : '',
    h.bedrooms ? `${h.bedrooms} bedroom${h.bedrooms > 1 ? 's' : ''}` : '',
    h.floor === null ? '' : levelLabel(h.floor, h.storeys),
    h.size_sqft ? `${figure(h.size_sqft)} sq ft` : '',
    h.view,
  ].filter(Boolean).join(', ')
  const cost = price && h.price ? `\n  ${[currency, figure(h.price)].filter(Boolean).join(' ')}${h.price_is_demo ? ' (demo price)' : ''}` : ''
  return `• ${h.code}${about ? `: ${about}` : ''}${cost}`
}
export const pageLine = (page: string) => `I have prepared a private page for you, where you can walk through again at your leisure and keep the brochure:\n${page}`

export function thankYou(t: Thanks, with_: { prices: boolean; page: string; today: string; me: string }) {
  const at = t.project_name
  const { liked, homes } = thankedHomes(t)
  const when = t.held_on.slice(0, 10) === with_.today ? 'today' : `on ${dayOf(t.held_on)}`
  const many = homes.length > 1
  const priced = with_.prices && homes.some((h) => h.price)
  const list = homes.length
    ? `${liked ? (many ? 'These are the homes you liked' : 'This is the home you liked') : many ? 'These are the homes we looked at' : 'This is the home we looked at'}${priced ? (homes.some((h) => h.price && h.price_is_demo) ? ', with demo prices' : ', at today’s list price') : ''}:\n\n${homes.map((h) => homeLine(h, t.currency, with_.prices)).join('\n')}`
    : ''
  // a day that has passed is no longer the next step
  const next = t.next_step_on && t.next_step_on >= with_.today
  const answers = next && t.next_step === 'Send written answers'
  return [
    `Dear ${t.buyer_name},`,
    `Thank you for your time ${when}. It was a pleasure to ${at ? `show you ${at}` : 'meet you'}.`,
    list,
    with_.page ? pageLine(with_.page) : '',
    t.questions && !answers ? 'I have noted the questions you left with me, and will send you the answers in writing.' : '',
    next ? `Our next step is ${NEXT[t.next_step] || (t.next_step ? t.next_step.charAt(0).toLowerCase() + t.next_step.slice(1) : 'a call from me')}, on ${dayOf(t.next_step_on)}.` : '',
    `If anything comes to mind${next ? ' before then' : ''}, simply write to me here. I am always happy to help.`,
    `With kind regards,\n${with_.me}`.trim(),
  ].filter(Boolean).join('\n\n')
}
/** Puts the page into words that were changed by hand: before the goodbye, and only once. */
export function addPage(text: string, page: string) {
  if (text.includes(page)) return text
  const parts = text.trimEnd().split('\n\n')
  const bye = parts.findIndex((p) => /^(with )?kind regards/i.test(p.trim()))
  parts.splice(bye < 0 ? parts.length : bye, 0, pageLine(page))
  return parts.join('\n\n')
}
