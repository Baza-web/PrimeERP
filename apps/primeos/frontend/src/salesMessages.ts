// The beginning of a message to a buyer. The salesperson reads it, changes it and sends it from their
// own WhatsApp or mail: nothing is sent by the app. It says nothing that is not on record.
export interface About {
  kind: string
  buyer: string
  project?: string
  home?: string
  when?: string
  /** the address of a page made for them */
  link?: string
  /** a follow-up: which one, and what it is about */
  task?: { kind: string; about: string } | null
}
const stamp = (v: string) => new Date(v.replace(' ', 'T').slice(0, 19))
export const dayOf = (v: string) => new Date(`${v.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })
const timeOf = (v: string) => stamp(v).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })

export function draft(a: About, me: string) {
  const at = a.project ? ` about ${a.project}` : ''
  const place = a.project ? ` at ${a.project}` : ''
  const home = a.home ? `home ${a.home}${place}` : a.project || 'the home'
  const body =
    a.task?.kind === 'Thank-you' ? `Thank you for meeting me${at}. It was good to talk with you. If a question comes up, write to me here.`
    : a.task?.kind === 'Written answers' ? `Here are the answers I promised you${at}:\n\n${a.task.about.split('\n').filter((l) => l.trim()).map((l, i) => `${i + 1}. ${l.trim()}\n`).join('\n')}`
    : a.task?.kind === 'Weekly update' ? `A short update${at}: `
    : a.kind === 'visit_asked' && a.when ? `Thank you for asking to visit${place}. ${dayOf(a.when)} at ${timeOf(a.when)}: does that still suit you?`
    : a.kind === 'visit_passed' ? `Thank you for asking to visit${place}. I am sorry we did not confirm it in time. When would suit you now?`
    : a.kind === 'visit' && a.when ? `We look forward to showing you ${home} on ${dayOf(a.when)} at ${timeOf(a.when)}. Is there anything you would like to see first?`
    : a.kind === 'new' ? `Thank you for your enquiry${at}. I would be glad to help you. When is a good time to call you?`
    : a.kind === 'hold' && a.when ? `The reservation for ${home} is held for you until ${dayOf(a.when)}. Shall we go through the next step together?`
    : a.kind === 'offer' && a.when ? `Our quotation for ${home} is valid until ${dayOf(a.when)}. Do you have any questions I can answer?`
    : a.kind === 'offer_waits' ? `Thank you for your interest in ${home}. I am working on your quotation and will come back to you soon.`
    : a.kind === 'offer_draft' ? `I have your quotation for ${home} ready. Is there anything you would like to add before I send it?`
    : a.kind === 'opened' ? `I hope the page about ${home} is useful. Is there anything you would like to know, or would you like to see it in person?`
    : a.kind === 'loved' ? `I saw that ${home} caught your eye. An excellent choice. Would you like to see it in person, or shall I go through the figures with you?`
    : a.kind === 'hold_asked' ? `Thank you for asking us to hold ${home}. I am looking into it and will come back to you shortly.`
    : a.kind === 'hold_yes' && a.when ? `With pleasure: ${home} is held for you until ${dayOf(a.when)}. Shall we go through the next step together?`
    : a.kind === 'hold_no' ? `Thank you for asking us to hold ${home}. I am sorry, we cannot hold it at the moment. May I show you what else would suit you?`
    : a.kind === 'offer_sent' && a.when && a.link ? `It was a pleasure to talk with you${at}. Your offer for ${a.home ? `home ${a.home}` : 'the home'} is ready, on a page of your own. It stands until ${dayOf(a.when)}:\n\n${a.link}\n\nIf you have a question, ask me here or on the page.`
    : a.kind === 'offer_ending' && a.when ? `Your offer for ${home} stands until ${dayOf(a.when)}. Is there anything you would like to know before you decide?${a.link ? `\n\n${a.link}` : ''}`
    : a.kind === 'offer_asked' ? `Thank you for your question about your offer for ${home}. `
    : a.kind === 'family' ? `I am glad your family has had a look at ${home}. Would a short video call together be helpful, so that I can answer their questions?`
    : a.kind === 'offer_yes' ? `Thank you for saying yes to ${home}. I am confirming it now and will come back to you soon.`
    : a.kind === 'offer_signed' ? `Congratulations once more on ${home}. Is there anything I can help you with?`
    : a.kind === 'quiet' ? `I hope you are well. Are you still interested${a.project ? ` in ${a.project}` : ' in a home'}? I am happy to help whenever it suits you.`
    : ''
  return [`Hello ${a.buyer},`, body, me].filter(Boolean).join('\n\n')
}
export const whatsappTo = (mobile: string, text: string) => `https://wa.me/${mobile}?text=${encodeURIComponent(text)}`
export const mailTo = (email: string, subject: string, text: string) =>
  `mailto:${encodeURIComponent(email)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(text.replace(/\n/g, '\r\n'))}`
export const HOWS = ['WhatsApp', 'Email', 'Call', 'Video call', 'Met in person']
export const NEXT_STEPS = ['Second visit', 'Call with the family', 'Video call', 'Send written answers', 'Reserve the home', 'Call back']
/** today where the person is, as a date field wants it */
export const localToday = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)
