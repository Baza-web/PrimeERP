// The big screen in the sales gallery, led from the salesperson's phone (primeos/property/big_screen.py,
// DECISIONS D58). One browser is the screen and waits with a code; another is the phone and shows on it what
// its own Studio shows. The guide, the notes, the finder and the prices stay on the phone: the server lets
// only the fields below through, and prices are on the screen only when the phone says so.
import { onBeforeUnmount, onMounted, reactive, ref, watch, type Ref } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../../docActions'

export interface OnScreen {
  project: string
  stage: 'opening' | 'building'
  view: string
  tower: string | null
  floor: number | null
  home: string | null
  tab: string
  photo: number
  wide: number
  cutaway: number
  plan: number
  drawn: boolean
  tour: string | null
  chapter: number
  film: string | null
  hour: number
  lit: string[] | null
  liked: string[]
  side_by_side: boolean
  welcome: string | null
  prices: boolean
  currency: string | null
  area: 'ft' | 'm'
  again: number
}
type Live = Record<string, number | string>

export const big = reactive({
  role: '' as '' | 'phone' | 'screen',
  code: '',
  /** the code as a square to scan */
  svg: '',
  /** who leads this screen */
  by: '',
  /** the other side answers */
  here: true,
  /** the screen stays as it is while the phone looks at something else */
  held: false,
  /** prices are on the screen */
  prices: false,
  /** the phone lets go: said to the server until it has heard it */
  leaving: false,
  busy: false,
  error: '',
})
/** where the camera of the open picture looks, by name (see LIVE in big_screen.py) */
const live = reactive<Live>({})
/** what the phone shows, on the screen */
export const shown = ref<OnScreen | null>(null)
const arrived = ref(0)

// a page that is loaded again goes on being what it was
const KEPT = 'po-big-screen'
const keep = () => (big.role ? sessionStorage.setItem(KEPT, JSON.stringify({ role: big.role, code: big.code, svg: big.svg, held: big.held })) : sessionStorage.removeItem(KEPT))
const api = (method: string, args: Record<string, unknown> = {}) => call(`primeos.property.big_screen.${method}`, args)

// ---- the phone -------------------------------------------------------------------------------------
let next: OnScreen | null = null
let sent = ''
let sending = false
let timer: number | undefined
const PACE = 220 // milliseconds between two pictures of the phone
const PING = 5000

export async function join(code: string) {
  if (big.busy) return false
  big.busy = true
  big.error = ''
  let joined = false
  try {
    const got = await api('join', { code })
    Object.assign(big, { role: 'phone', code: got.code, here: got.here, held: false, prices: false, leaving: false })
    sent = ''
    joined = true
    keep()
    phoneLoop(0)
  } catch (e) {
    big.error = errorMessage(e)
  }
  big.busy = false
  return joined
}
/** What the phone shows now; it goes out at the next beat. */
export function put(state: OnScreen | null) {
  next = state
  if (big.role === 'phone') phoneLoop(PACE)
}
let due = Infinity
function phoneLoop(wait: number) {
  // a beat that is coming is never put off: what moves all the time is shown while it moves
  const at = performance.now() + wait
  if (at >= due) return
  window.clearTimeout(timer)
  due = at
  timer = window.setTimeout(beat, wait)
}
async function beat() {
  due = Infinity
  if (big.role !== 'phone' || big.leaving) return
  // one at a time: a slow line never lets an older picture arrive after a newer one
  if (sending) return phoneLoop(PACE)
  const words = next && !big.held ? JSON.stringify({ ...next, prices: big.prices, live }) : ''
  const fresh = !!words && words !== sent
  sending = true
  try {
    const got = await api('show', { code: big.code, state: fresh ? words : undefined })
    if (got.gone) end()
    else {
      if (fresh) sent = words
      big.here = got.here
      big.error = ''
    }
  } catch {
    big.here = false
  }
  sending = false
  if (big.role !== 'phone' || big.leaving) return
  const now = next && !big.held ? JSON.stringify({ ...next, prices: big.prices, live }) : ''
  phoneLoop(now && now !== sent && big.here ? PACE : PING)
}
watch([live, () => big.held, () => big.prices], () => big.role === 'phone' && !sending && phoneLoop(PACE), { deep: true })
watch(() => big.held, () => big.role && keep())

// ---- the screen ------------------------------------------------------------------------------------
let seen = ''
let changed = 0
export async function openScreen() {
  big.error = ''
  try {
    const got = await api('open_screen')
    Object.assign(big, { role: 'screen', code: got.code, svg: got.svg, by: '', here: true })
    seen = ''
    shown.value = null
    keep()
    screenLoop(0)
    return true
  } catch (e) {
    big.error = errorMessage(e)
    return false
  }
}
function screenLoop(wait: number) {
  window.clearTimeout(timer)
  timer = window.setTimeout(lookAgain, wait)
}
async function lookAgain() {
  if (big.role !== 'screen') return
  try {
    const got = await api('look', { code: big.code, n: seen || undefined })
    if (big.role !== 'screen') return
    // its code has run out: it asks for a new one and waits again
    if (got.gone) return void ((await openScreen()) || screenLoop(8000))
    big.here = true
    big.by = got.by
    if (got.state) {
      seen = got.n
      changed = Date.now()
      const { live: camera, ...state } = got.state
      for (const k of Object.keys(live)) if (!(k in camera)) delete live[k]
      Object.assign(live, camera)
      shown.value = state
    } else if (!got.n && seen) {
      // the phone let it go: nothing of the last buyer stays on it
      seen = ''
      for (const k of Object.keys(live)) delete live[k]
      shown.value = null
    }
  } catch {
    big.here = false
  }
  screenLoop(!big.here ? 3000 : !big.by ? 1500 : Date.now() - changed < 180000 ? 450 : 1200)
}
/** The Studio has drawn what arrived: the cameras of its pictures follow now. */
export const drawn = () => arrived.value++

// ---- both ------------------------------------------------------------------------------------------
function halt() {
  window.clearTimeout(timer)
  due = Infinity
}
function end() {
  halt()
  Object.assign(big, { role: '', code: '', svg: '', by: '', held: false, prices: false, leaving: false })
  shown.value = null
  next = null
  keep()
}
/** The bar stays until the screen is really let go: a lost line must not leave a buyer's homes on it. */
async function letGo(code: string) {
  halt()
  big.leaving = true
  while (big.role === 'phone' && big.code === code) {
    try {
      await api('leave', { code })
      return end()
    } catch {
      big.here = false
      await new Promise((done) => window.setTimeout(done, 2000))
    }
  }
}
export function stop() {
  const { role, code } = big
  if (role === 'phone') return void (big.leaving || letGo(code))
  end()
  if (role) api('close', { code }).catch(() => undefined)
}
export function carryOn() {
  if (big.role) return big.role === 'phone' ? phoneLoop(0) : screenLoop(0)
  try {
    const was = JSON.parse(sessionStorage.getItem(KEPT) || 'null')
    if (!was?.code || !['phone', 'screen'].includes(was.role)) return
    Object.assign(big, { role: was.role, code: was.code, svg: was.svg || '', held: !!was.held })
    if (was.role === 'phone') phoneLoop(0)
    else screenLoop(0)
  } catch {
    // nothing was kept
  }
}
/** The Studio is left: the screen keeps what it shows. */
export function rest() {
  halt()
  next = null
}

const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
/** A value inside a picture (how far it is turned, how late it is) that the screen takes from the phone.
 *  `glide` lets a number move over to its new value instead of jumping there. */
export function mirrored<T extends number | string | null>(key: string, value: Ref<T>, glide = false) {
  const mine = Symbol(key)
  let raf = 0
  watch(
    value,
    (v) => {
      if (big.role !== 'phone' || v === null) return
      owners.set(key, mine)
      live[key] = typeof v === 'number' ? Math.round(v * 1000) / 1000 : (v as string)
    },
    { immediate: true },
  )
  const take = (to?: number | string) => {
    if (big.role !== 'screen' || to === undefined) return
    cancelAnimationFrame(raf)
    const from = value.value
    if (!glide || calm || typeof to !== 'number' || typeof from !== 'number' || from === to) return void (value.value = to as T)
    const start = performance.now()
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / 480)
      value.value = (t < 1 ? from + (to - from) * t * (2 - t) : to) as T
      if (t < 1) raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
  }
  watch([() => live[key], arrived], ([to]) => take(to))
  // what was there already is taken over once the picture stands, so that it hears of it
  onMounted(() => take(live[key]))
  onBeforeUnmount(() => {
    cancelAnimationFrame(raf)
    // the picture that comes next may have taken the name over already
    if (big.role === 'phone' && owners.get(key) === mine) delete live[key]
  })
}
const owners = new Map<string, symbol>()
