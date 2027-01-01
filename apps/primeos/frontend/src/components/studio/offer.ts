// A home offered to one buyer (property/offer.py), and the words every place uses for what became of it.
import type { BuyerPage, Instalment } from './buyerPage'

export type OfferState = 'Open' | 'Accepted' | 'Declined' | 'Held' | 'Signed' | 'Taken' | 'Ended' | 'Withdrawn'
export interface Said {
  us: boolean
  name: string
  words: string
  on: string
}
export interface Offer {
  state: OfferState
  buyer: string
  offered_on: string
  valid_until: string
  days_left: number
  accepted_on: string | null
  /** reserved for them until this day */
  until: string | null
  reply: string
  talk: Said[]
  /** these only while the offer stands */
  price?: number
  list_price?: number
  currency?: string
  payments?: Instalment[]
  words?: string
}
export interface OfferAnswer {
  open: boolean
  /** a colleague's look at it: kept nowhere, sent to nobody */
  example?: boolean
  demo?: boolean
  offer: Offer
  /** the walk through the home, on its own page */
  walk: string | null
  page: BuyerPage
}
export const EXAMPLE_KEY = 'po-offer-example'
export const lastDay = (left: number) => (left < 0 ? 'Ended' : left === 0 ? 'Ends today' : left === 1 ? 'Ends tomorrow' : `${left} days left`)
