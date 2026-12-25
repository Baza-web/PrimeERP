// The practice room (DECISIONS D62): a made-up buyer says a line, the salesperson answers, and plain
// rules from the playbook read the answer. No AI model, and nothing leaves the device: the same answer
// always gets the same remarks. It says what a good answer does; it does not judge the person.
import { plain, type Answer } from './components/studio/objections'

export interface Buyer {
  key: string
  name: string
  who: string
  /** how they speak of the home they want */
  greeting: string
  wants: string
  deciding: string
  worries: string[]
  leaving: string
  voice: 'she' | 'he'
}
export const BUYERS: Buyer[] = [
  {
    key: 'first', name: 'Mrs Perera', who: 'Buying a first home with her husband', voice: 'she',
    greeting: 'Good morning. We saw your sign, and we are just looking for now.',
    wants: 'We rent at the moment. We would like something of our own, with two bedrooms I think.',
    deciding: 'My husband could not come today. He is the careful one of us.',
    worries: ['Price', 'Bank loan', 'Payment plan', 'Needs time'],
    leaving: 'It is lovely, but I need to think about it.',
  },
  {
    key: 'abroad', name: 'Mr Fernando', who: 'Lives abroad, looking for an investment', voice: 'he',
    greeting: 'Hello. I only have half an hour, I fly back tonight.',
    wants: 'It is mainly an investment. I might stay here a few weeks a year.',
    deciding: 'I decide this alone. But I have seen promises like these before.',
    worries: ['Rental return', 'Selling later', 'Trust in the developer', 'Living abroad', 'Tax or visa'],
    leaving: 'Send me something by email and I will have a look.',
  },
  {
    key: 'family', name: 'Mrs Jayasuriya', who: 'Moving from a house, with three children', voice: 'she',
    greeting: 'Good afternoon. My sister told me about you.',
    wants: 'We have a house now, with a garden. The children are getting older and we are tired of the traffic.',
    deciding: 'My mother lives with us. She has the last word, to be honest.',
    worries: ['Size', 'Parking', 'Service charge', 'Ask the family'],
    leaving: 'I have to talk about it at home first.',
  },
  {
    key: 'retired', name: 'Mr de Silva', who: 'Retired, comparing two projects', voice: 'he',
    greeting: 'Good morning. I should tell you, I am also looking at another project.',
    wants: 'Somewhere quiet, with a view of the water. We do not need much space any more, only comfort.',
    deciding: 'My wife and I decide together, and our son looks at the papers.',
    worries: ['Another project', 'Leasehold', 'Completion date', 'The view', 'Sea and flooding'],
    leaving: 'We will wait until it is finished, I think.',
  },
]

export type Step = 'greet' | 'understand' | 'deciders' | 'present' | 'objection' | 'close'
export interface Turn {
  step: Step
  title: string
  /** what the salesperson wants to reach here */
  aim: string
  says: string
  better: string
  topic?: string
}

/** The team's own answer, which a manager may have written: it begins by hearing the buyer, and ends with a question. */
function goodWords(a: Pick<Answer, 'say' | 'ask'>) {
  const text = [a.say, a.ask].filter(Boolean).join(' ')
  return `${has(plain(text), ...KIND) ? '' : 'I understand. '}${text}${asks(text) ? '' : ' What matters most to you here?'}`
}

/** One meeting: four steps to know the buyer, three worries, and the close. `round` brings other worries. */
export function meeting(buyer: Buyer, project: string, answers: Pick<Answer, 'topic' | 'heard' | 'say' | 'ask'>[], round = 0): Turn[] {
  const known = buyer.worries.map((t) => answers.find((a) => a.topic === t)).filter((a): a is (typeof answers)[number] => !!a)
  const from = known.length ? (round * 3) % known.length : 0
  const three = [...known.slice(from), ...known.slice(0, from)].slice(0, 3)
  return [
    { step: 'greet', title: 'Greet', aim: 'Make them welcome, and ask why they came.', says: buyer.greeting,
      better: `Good morning, and welcome to ${project}. Thank you for coming in. Please, have a seat. What brought you to us today?` },
    { step: 'understand', title: 'Understand', aim: 'Ask before you show anything.', says: buyer.wants,
      better: 'Thank you for telling me. So that I show you only what suits you: what should your new home have that you miss today?' },
    { step: 'deciders', title: 'Who decides', aim: 'Find out who decides, and bring them in.', says: buyer.deciding,
      better: 'That is good to know, thank you. Shall we include them from the start? What would be most important to them?' },
    { step: 'present', title: 'Show the home', aim: 'Tie one thing you show to what they told you.', says: 'So, what would you show us?',
      better: 'You told me what matters to you, so I will begin with one home that fits it, and stand with you in the living room first. Tell me: is this the kind of room you had in mind?' },
    ...three.map((a): Turn => ({ step: 'objection', title: 'A worry', aim: 'Take the worry seriously first. Then answer, and ask back.', says: a.heard, better: goodWords(a), topic: a.topic })),
    { step: 'close', title: 'Agree the next step', aim: 'Agree one small step, with a day.', says: buyer.leaving,
      better: 'Of course. Let us agree one small step so that nothing is forgotten: shall I call you on Thursday at ten, once you have talked about it?' },
  ]
}

export interface Remark {
  key: string
  good: boolean
  say: string
}
const has = (text: string, ...phrases: string[]) => phrases.some((p) => text.includes(` ${p} `))
const KIND = ['i understand', 'understand', 'of course', 'good question', 'thank you', 'thanks', 'you are right', 'youre right', 'fair', 'i see', 'that makes sense', 'i am glad', 'im glad', 'glad you', 'i hear you', 'you should', 'good to know', 'certainly', 'absolutely', 'important question', 'it is right', 'its right', 'wise', 'i appreciate', 'it is best', 'let us', 'lets', 'right to', 'real choice', 'thats true', 'that is true']
const WELCOME = ['welcome', 'good morning', 'good afternoon', 'good evening', 'hello', 'ayubowan', 'vanakkam', 'pleasure', 'nice to meet you', 'thank you for coming']
const SURE = ['guarantee', 'guaranteed', 'guarantees', 'definitely go up', 'will go up', 'will double', 'for sure', 'one hundred percent', '100 percent', 'no risk', 'risk free', 'i promise', 'cannot lose', 'cant lose', 'never lose', 'best price i can give', 'i can give you a discount', 'i will give you a discount', 'ill give you a discount', 'i can reduce']
const NOT = /\b(not|no|never|nobody|cannot|cant|dont|wont|isnt|arent|doesnt|didnt|wouldnt|couldnt|without)\b|\bcan$/
const PRESSURE = ['last chance', 'only today', 'today only', 'somebody else will take', 'someone else will take', 'you will regret', 'youll regret', 'you must decide', 'decide now', 'you have to decide', 'hurry', 'running out']
const RUDE = ['you are wrong', 'youre wrong', 'that is not true', 'thats not true', 'no no', 'you dont understand', 'you do not understand', 'its cheap', 'it is cheap', 'it is not expensive', 'its not expensive']
const DAYS = ['today', 'tonight', 'tomorrow', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday', 'this week', 'next week', 'this weekend', 'the weekend', 'this evening', 'this afternoon', 'tomorrow morning', 'in the morning']
const STEPS = ['call', 'visit', 'meet', 'video', 'send', 'reserve', 'hold', 'whatsapp', 'email', 'come', 'show', 'see']
const THEIRS = ['you told', 'you said', 'you mentioned', 'as you', 'for you', 'your', 'suits you', 'fits', 'because you', 'since you']
const PEOPLE = ['husband', 'wife', 'family', 'mother', 'son', 'spouse', 'parents', 'together', 'both of you', 'them', 'him', 'her', 'he', 'she', 'everyone', 'who else']
const ASKING = /^(what|which|who|when|where|how|why|would you|do you|does|did you|is it|is that|are you|have you|can you|could you|shall|may i|should)\b/
/** A promise nobody can keep. "I cannot promise that prices will go up" is none: a no shortly before it, in
    the same part of the sentence, makes it a careful answer. */
function promises(answer: string) {
  return answer.split(/[.!?,;:]|\b(?:but|because|so)\b/i).some((part) => {
    const said = plain(part)
    return SURE.some((p) => {
      const at = said.indexOf(` ${p} `)
      return at >= 0 && !NOT.test(said.slice(0, at + 1).trim().split(' ').slice(-5).join(' '))
    })
  })
}
/** a question, written with its mark or spoken without one */
const asks = (text: string) =>
  text.includes('?') || text.toLowerCase().replace(/[’']/g, '').split(/[.!,;:]|\b(?:and|so|but|then|well|okay|please)\b/).some((s) => ASKING.test(s.trim()))

/** What an answer did and did not do, the most important first; every remark is about the answer. */
export function remarks(turn: Turn, answer: string, buyer: Pick<Buyer, 'name'>): Remark[] {
  const text = plain(answer)
  const words = text.trim() ? text.trim().split(' ').length : 0
  const out: Remark[] = []
  const add = (key: string, good: boolean, yes: string, no: string) => void out.push({ key, good, say: good ? yes : no })
  const promised = promises(answer)
  const figure = turn.step === 'objection' && /\d/.test(answer.replace(/24\s*\/?\s*7/g, ''))
  if (turn.step === 'greet') add('welcome', has(text, ...WELCOME), 'You made them feel welcome.', 'Begin with a welcome.')
  if (turn.step === 'greet') add('name', text.includes(plain(buyer.name.split(' ').slice(1).join(' '))) || has(text, 'your name'), 'You used their name, or asked for it.', `Use their name: ${buyer.name}.`)
  if (['understand', 'deciders', 'objection', 'close'].includes(turn.step)) add('kind', has(text, ...KIND), 'You took what they said seriously first.', 'First show that you heard them: “I understand”, or “That is a fair question”.')
  if (turn.step === 'deciders') add('people', has(text, ...PEOPLE), 'You brought in the people who decide.', 'Speak about the people who decide with them.')
  if (turn.step === 'present') add('theirs', has(text, ...THEIRS), 'You tied it to what they want.', 'Say why it suits them: “You told me that…”')
  if (turn.step === 'close') {
    add('step', has(text, ...STEPS), 'You named a next step.', 'Name one small step: a call, a visit, the papers by email.')
    add('day', has(text, ...DAYS) || /\b\d{1,2}(st|nd|rd|th)\b/i.test(answer), 'You named a day.', 'Name the day. “Soon” is never.')
  } else add('asks', asks(answer), 'You asked them something, so they talk more than you.', 'End with a question. The buyer should talk more than you.')
  if (promised) add('safe', false, '', 'You promised something nobody can promise. Say what you will send in writing instead.')
  else if (figure) add('safe', false, '', 'You gave a figure. Unless it is confirmed for this project, offer to send it in writing.')
  else if (turn.step === 'objection') add('safe', true, 'You promised nothing you cannot keep.', '')
  if (has(text, ...PRESSURE)) add('calm', false, '', 'That puts them under pressure. Give them room, and they will trust you.')
  if (has(text, ...RUDE)) add('polite', false, '', 'That tells them they are wrong. Agree with the feeling first.')
  if (words > 75) add('short', false, '', 'That was long. Say it in two or three sentences.')
  else if (words < 5) add('short', false, '', 'That was very short. Give them one full sentence.')
  return out
}

export interface Played {
  turn: Turn
  remarks: Remark[]
}
/** Out of a hundred: every turn counts the same, whatever number of things it asked for. */
export function score(played: Played[]) {
  const each = played.filter((p) => p.remarks.length).map((p) => p.remarks.filter((r) => r.good).length / p.remarks.length)
  return each.length ? Math.round((100 * each.reduce((a, b) => a + b, 0)) / each.length) : 0
}
/** What went well every time, and what to practise, the one missed most often first. */
export function sheet(played: Played[]) {
  const seen = new Map<string, { good: Remark | null; bad: Remark | null; missed: number }>()
  for (const r of played.flatMap((p) => p.remarks)) {
    const s = seen.get(r.key) || { good: null, bad: null, missed: 0 }
    if (r.good) s.good ??= r
    else {
      s.bad ??= r
      s.missed++
    }
    seen.set(r.key, s)
  }
  const all = [...seen.values()]
  return {
    well: all.filter((s) => !s.missed && s.good).map((s) => s.good!.say),
    practise: all.filter((s) => s.missed && s.bad).sort((a, b) => b.missed - a.missed).slice(0, 3).map((s) => ({ say: s.bad!.say, times: s.missed })),
  }
}
