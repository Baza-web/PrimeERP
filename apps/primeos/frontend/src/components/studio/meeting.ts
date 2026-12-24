// The thinking behind the meeting guide (docs/playbook): the buyer's answers, how warm they are, and
// the homes on sale that suit them. Plain rules with their reasons, so a salesperson can explain them.

export const PURPOSES = ['A home to live in', 'Holiday home', 'Rental income', 'Long-term investment', 'For the family’s future'] as const
export const TIMELINES = ['Within a month', '1 to 3 months', '3 to 6 months', 'Later', 'Not sure yet'] as const
export const FUNDINGS = ['Own funds', 'Bank loan', 'A mix of both', 'Not sure yet'] as const
export const METHODS = ['Bank transfer', 'Funds from overseas', 'Cash', 'Not decided'] as const
export const PLANS = ['Full payment', 'Large first payment', 'Monthly instalments', 'By construction stage'] as const
export const DECIDERS = ['The buyer alone', 'With their spouse', 'With the family', 'With an adviser'] as const
export const FLOORS = ['Lower floors', 'Middle floors', 'Higher floors'] as const
export const PRIORITIES = ['The view', 'A high floor', 'Space', 'Privacy', 'Price', 'Facilities', 'Return'] as const
export const CONCERNS = ['Price', 'Leasehold', 'The country', 'Completion date', 'Selling later', 'Short-stay rental rules', 'Tax or visa', 'Needs time'] as const
export const TEMPERATURES = ['Hot', 'Warm', 'Cold'] as const
/** the eight stages, by the number kept with a meeting */
export const STAGE_NAMES = ['Prepare', 'Greet', 'Understand', 'Budget', 'Present', 'Questions', 'Close', 'Follow up'] as const
export type Temperature = (typeof TEMPERATURES)[number]

export interface Answers {
  purpose: string
  bedrooms: number
  view: string
  floors: string
  priorities: string[]
  timeline: string
  concerns: string[]
  deciders: string
  payment_plan: string
  payment_method: string
  funding: string
  /** the price range the buyer pointed at, in the project's own currency */
  budget_from: number | null
  budget_to: number | null
  next_step: string
  next_step_on: string
}
export interface Home {
  name: string
  code: string
  type: string
  bedrooms: number
  size: number | null
  price: number | null
  floor: number | null
  view: string
}
export interface Band {
  label: string
  from: number
  to: number
  homes: number
  bedrooms: string
}
export interface Fit {
  home: Home
  why: string[]
  /** what the buyer asked for that this home does not have */
  but: string[]
}

/** a round figure near a price, as people say it: two figures and then noughts */
function round(value: number) {
  const step = Math.pow(10, Math.max(0, Math.floor(Math.log10(value)) - 1))
  return Math.round(value / step) * step
}
const bedroomText = (homes: Home[]) => {
  const all = homes.map((h) => h.bedrooms).filter(Boolean)
  if (!all.length) return ''
  const [low, high] = [Math.min(...all), Math.max(...all)]
  return low === high ? `${low} bedroom${low > 1 ? 's' : ''}` : `${low} to ${high} bedrooms`
}

/** Three price ranges to show a buyer, cut from the homes that are really on sale: about half of them,
 *  most of the rest, and the dearest. A range with no home in it is left out. */
export function bandsOf(homes: Home[]): Band[] {
  const priced = homes.filter((h) => h.price).sort((a, b) => a.price! - b.price!)
  if (!priced.length) return []
  const low = priced[0].price!
  const high = priced[priced.length - 1].price!
  const at = (share: number) => round(priced[Math.min(priced.length - 1, Math.floor(priced.length * share))].price!)
  const cuts = [...new Set([at(0.5), at(0.9)])].filter((c) => c > low && c < high)
  const edges = [low, ...cuts, high]
  const names = edges.length === 4 ? ['Entry', 'Middle', 'Top'] : edges.length === 3 ? ['Entry', 'Top'] : ['All homes']
  return edges.slice(0, -1).map((from, i) => {
    const last = i === edges.length - 2
    const inside = priced.filter((h) => h.price! >= from && (last ? h.price! <= high : h.price! < edges[i + 1]))
    return { label: names[i], from, to: edges[i + 1], homes: inside.length, bedrooms: bedroomText(inside) }
  }).filter((b) => b.homes)
}

/** Hot, warm or cold from what the buyer said about time, money, who decides and the next step.
 *  Never from who they are or where they come from. */
export function temperatureOf(a: Pick<Answers, 'timeline' | 'funding' | 'deciders' | 'next_step_on' | 'budget_to'>): { value: Temperature; why: string[] } | null {
  if (!a.timeline) return null
  let points = 0
  const why: string[] = []
  const add = (n: number, reason: string) => {
    points += n
    why.push(reason)
  }
  if (a.timeline === 'Within a month') add(2, 'wants to decide within a month')
  else if (a.timeline === '1 to 3 months') add(1, 'wants to decide in 1 to 3 months')
  else why.push('is in no hurry to decide')
  if (a.funding && a.funding !== 'Not sure yet') add(1, 'knows how they will pay')
  if (a.budget_to) add(1, 'chose a price range')
  if (a.next_step_on) add(1, 'agreed a next step')
  const soon = a.timeline === 'Within a month' || a.timeline === '1 to 3 months'
  return { value: points >= 4 && soon ? 'Hot' : points >= 2 ? 'Warm' : 'Cold', why }
}

const third = (homes: Home[]) => {
  const floors = homes.map((h) => h.floor).filter((f): f is number => f !== null)
  const low = Math.min(...floors)
  const step = (Math.max(...floors) - low) / 3
  return (floor: number) => (step <= 0 ? 1 : floor < low + step ? 0 : floor < low + step * 2 ? 1 : 2)
}

/** Up to three homes that suit the answers, best first, and one easier to pay for behind them.
 *  A home over the price range is never offered. Two homes alike but for the door number count as one. */
export function homesFor(homes: Home[], a: Answers, usePrices = true): { best: Fit[]; backup: Fit | null } {
  const none = { best: [], backup: null }
  if (!homes.length) return none
  const height = third(homes)
  const wantsHeight = a.floors ? FLOORS.indexOf(a.floors as (typeof FLOORS)[number]) : a.priorities.includes('A high floor') ? 2 : -1
  const most = usePrices ? a.budget_to : null
  const within = homes.filter((h) => most === null || (h.price !== null && h.price <= most))
  const perBedroom = (h: Home) => (h.price && h.bedrooms ? h.price / h.bedrooms : Infinity)
  const cheapPer = within.map(perBedroom).sort((x, y) => x - y)[Math.floor(within.length / 4)] ?? Infinity
  const sizes = within.map((h) => h.size || 0).sort((x, y) => y - x)
  const large = sizes[Math.floor(within.length / 4)] || Infinity
  const income = a.purpose === 'Rental income' || a.purpose === 'Long-term investment'

  const scored = within.map((home) => {
    let points = 0
    const why: string[] = []
    const but: string[] = []
    if (a.bedrooms) {
      const off = Math.abs(home.bedrooms - a.bedrooms)
      if (!off) {
        points += 6
        why.push(`${home.bedrooms} bedroom${home.bedrooms > 1 ? 's' : ''}, as asked`)
      } else {
        points -= 4 * off
        but.push(`${home.bedrooms || 'no'} bedroom${home.bedrooms === 1 ? '' : 's'}, not ${a.bedrooms}`)
      }
    }
    if (a.view) {
      if (home.view === a.view) {
        points += a.priorities.includes('The view') ? 5 : 3
        why.push(home.view)
      } else but.push(home.view ? `${home.view}, not ${a.view}` : `no ${a.view}`)
    }
    if (wantsHeight >= 0 && home.floor !== null) {
      const off = Math.abs(height(home.floor) - wantsHeight)
      if (!off) {
        points += a.priorities.includes('A high floor') ? 4 : 2
        why.push(`${FLOORS[wantsHeight].slice(0, -1).toLowerCase()}, as asked`)
      } else {
        points -= off
        but.push(`not on the ${FLOORS[wantsHeight].toLowerCase()}`)
      }
    }
    if (most !== null && a.budget_from !== null && home.price! >= a.budget_from) {
      points += 2
      why.push('inside the price range')
    } else if (most !== null) why.push('below the price range')
    if (usePrices && (income || a.priorities.includes('Price')) && perBedroom(home) <= cheapPer) {
      points += 2
      why.push('one of the lower prices per bedroom')
    }
    if ((a.priorities.includes('Space') || a.purpose === 'A home to live in' || a.purpose === 'For the family’s future') && home.size && home.size >= large) {
      points += a.priorities.includes('Space') ? 3 : 1
      why.push('one of the larger homes')
    }
    return { home, why, but, points }
  })
  // the same home by the same measure: the higher one, or the cheaper one where price matters
  const priceFirst = usePrices && (income || a.priorities.includes('Price'))
  scored.sort((x, y) =>
    y.points - x.points
    || (priceFirst ? (x.home.price ?? Infinity) - (y.home.price ?? Infinity) : (y.home.floor ?? 0) - (x.home.floor ?? 0))
    || x.home.code.localeCompare(y.home.code, undefined, { numeric: true }))
  const best: typeof scored = []
  const kinds = new Set<string>()
  for (const s of scored) {
    // another kind of home is worth showing only while it still suits the buyer about as well
    if (s.points < scored[0].points - 4) break
    const kind = `${s.home.type}|${s.home.view}`
    if (kinds.has(kind)) continue
    kinds.add(kind)
    best.push(s)
    if (best.length === 3) break
  }
  // few kinds fit: the next best homes, on another floor
  for (const s of scored) {
    if (best.length === 3) break
    if (!best.includes(s) && !best.some((b) => b.home.floor === s.home.floor && b.home.type === s.home.type)) best.push(s)
  }
  const out = ({ home, why, but }: (typeof scored)[number]): Fit => ({ home, why, but })
  let backup: Fit | null = null
  if (usePrices && best.length && best[0].home.price) {
    const first = best[0].home
    const easier = scored.find((s) => !best.includes(s) && s.home.price && s.home.price <= first.price! * 0.92 && (!a.bedrooms || s.home.bedrooms === first.bedrooms))
      || scored.find((s) => !best.includes(s) && s.home.price && s.home.price <= first.price! * 0.92)
    if (easier) backup = { home: easier.home, why: ['a lower price than the first choice', ...easier.why], but: easier.but }
  }
  return { best: best.map(out), backup }
}

/** What the buyer wants, said back to them in one sentence at the close. */
export function inTheirWords(a: Answers, range: string) {
  const parts: string[] = []
  parts.push(a.bedrooms ? `a ${a.bedrooms}-bedroom home` : 'a home')
  if (a.view) parts.push(`with ${/^[aeiou]/i.test(a.view) ? 'an' : 'a'} ${a.view.charAt(0).toLowerCase()}${a.view.slice(1)}`)
  if (a.floors) parts.push(`on the ${a.floors.toLowerCase()}`)
  const purpose: Record<string, string> = {
    'A home to live in': 'to live in', 'Holiday home': 'for your holidays', 'Rental income': 'for rental income',
    'Long-term investment': 'as a long-term investment', 'For the family’s future': 'for your family’s future',
  }
  if (purpose[a.purpose]) parts.push(purpose[a.purpose])
  let text = `You want ${parts.join(' ')}`
  if (range) text += `, ${range}`
  const plan: Record<string, string> = {
    'Full payment': 'paid in full', 'Large first payment': 'with a large first payment', 'Monthly instalments': 'paid in monthly instalments',
    'By construction stage': 'paid as each stage of the building is finished',
  }
  if (plan[a.payment_plan]) text += `, ${plan[a.payment_plan]}`
  return `${text}. Is that right?`
}

export const noAnswers = (): Answers => ({
  purpose: '', bedrooms: 0, view: '', floors: '', priorities: [], timeline: '', concerns: [], deciders: '', payment_plan: '', payment_method: '',
  funding: '', budget_from: null, budget_to: null, next_step: '', next_step_on: '',
})
