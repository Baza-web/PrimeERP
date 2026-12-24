// Finding the objection in what a buyer says (DECISIONS D46). The browser turns speech into words, and
// the words are compared here with the phrases kept beside each answer. Nothing said is sent to our
// server or kept, and no AI model is asked: the same words always bring the same answer.

export interface Answer {
  topic: string
  heard: string
  words: string[]
  say: string
  ask: string
  /** what has to be confirmed before anything is promised */
  confirm: string
  confirmed: boolean
  fact: string
  needs: boolean
  own: boolean
  added: boolean
  draft?: string
  confirmed_by?: string
  confirmed_on?: string
}

/** Lower case, no apostrophes, everything else that is not a letter or a figure is a space. */
export const plain = (text: string) =>
  ` ${text.toLowerCase().replace(/[’'`]/g, '').replace(/[^\p{L}\p{M}\p{N}]+/gu, ' ').trim()} `

// a short word is itself or its plural ("tax", not "taxi"); a longer one is also a beginning ("lease", "leasehold")
const pattern = (phrase: string) =>
  new RegExp(` ${plain(phrase).trim().split(' ').map((w) => (/^[a-z0-9]{1,4}$/.test(w) ? `${w}(?:s|es)?` : `${w}[\\p{L}\\p{M}]*`)).join(' ')} `, 'u')
const made = new Map<string, { parts: RegExp[]; weight: number } | null>()
function termOf(words: string) {
  if (!made.has(words)) {
    const parts = words.split('+').map((p) => p.trim()).filter((p) => plain(p).trim())
    made.set(words, parts.length ? { parts: parts.map(pattern), weight: parts.join(' ').split(/\s+/).length } : null)
  }
  return made.get(words)!
}

/** The answers that suit what was said, the closest first, at most `most` of them. */
export function match<T extends Pick<Answer, 'words'>>(text: string, answers: T[], most = 2): T[] {
  const said = plain(text)
  if (said.trim().length < 3) return []
  return answers
    .map((answer, at) => {
      const hits = answer.words.map(termOf).filter((t) => t && t.parts.every((p) => p.test(said))).map((t) => t!.weight)
      return { answer, at, score: hits.length ? Math.max(...hits) + 0.25 * (hits.length - 1) : 0 }
    })
    .filter((m) => m.score)
    .sort((a, b) => b.score - a.score || a.at - b.at)
    .slice(0, most)
    .map((m) => m.answer)
}

// ---- listening -------------------------------------------------------------------------------------
const maker = () => (typeof window === 'undefined' ? undefined : (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition)
export const canListen = () => !!maker()
const PROBLEMS: Record<string, string> = {
  'not-allowed': 'The microphone is blocked. Allow it for this page in the browser’s settings, or type what they said.',
  'service-not-allowed': 'This browser does not let a page listen. Type what they said instead.',
  'audio-capture': 'No microphone was found. Type what they said instead.',
  network: 'Listening needs an internet connection. Type what they said instead.',
  'language-not-supported': 'This browser cannot listen in English. Type what they said instead.',
}

/** Listens until told to stop: a browser ends by itself after a silence, so it is begun again. */
export function listener(on: { words: (text: string, segment: string) => void; stopped: (problem: string) => void }) {
  const Recognition = maker()
  const own = typeof navigator === 'undefined' ? '' : navigator.language
  const lang = own.startsWith('en') ? own : 'en-GB'
  let rec: any = null
  let wanted = false
  let round = 0
  let quick = 0
  let begun = 0

  function begin() {
    round++
    begun = Date.now()
    const mine = round
    rec = new Recognition()
    rec.lang = lang
    rec.continuous = true
    rec.interimResults = true
    if (local) rec.processLocally = true
    rec.onresult = (e: any) => {
      if (mine !== round || !wanted) return
      for (let i = e.resultIndex; i < e.results.length; i++) on.words(e.results[i][0].transcript.trim(), `${mine}.${i}`)
    }
    rec.onerror = (e: any) => {
      if (mine === round && wanted && PROBLEMS[e.error]) stop(PROBLEMS[e.error])
    }
    rec.onend = () => {
      if (mine !== round || !wanted) return
      // one that ends at once, again and again, is not going to work
      quick = Date.now() - begun < 1000 ? quick + 1 : 0
      if (quick > 4) return stop('Listening stopped. Try again, or type what they said.')
      setTimeout(() => wanted && mine === round && begin(), 250)
    }
    try {
      rec.start()
    } catch {
      stop('Listening could not start. Type what they said instead.')
    }
  }
  let local = false
  async function start() {
    if (wanted || !Recognition) return
    wanted = true
    quick = 0
    try {
      // where the browser can do it by itself, the sound does not leave the device
      local = (await Recognition.available?.({ langs: [lang], processLocally: true })) === 'available'
    } catch {
      local = false
    }
    if (wanted) begin()
  }
  function stop(problem = '') {
    if (!wanted) return
    wanted = false
    round++
    try {
      rec?.abort()
    } catch {
      // it had ended already
    }
    rec = null
    on.stopped(problem)
  }
  return { start, stop }
}
