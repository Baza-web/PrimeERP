<script setup lang="ts">
// A home offered to one buyer, on their own phone (DECISIONS D67): the home, its view, the price, the
// payments by date and the day until which it stands. They say yes, or ask something first. Saying yes
// sells nothing: it tells the sales team, and what the page says next is read from the records.
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { call } from 'frappe-ui'
import CutawayViewer from '../components/studio/CutawayViewer.vue'
import { errorMessage } from '../docActions'
import { day, number, useBuyerPage, type BuyerPage } from '../components/studio/buyerPage'
import { EXAMPLE_KEY, lastDay, type Offer, type OfferAnswer } from '../components/studio/offer'
import { SIGHTS_NOTE } from '../components/studio/plate'
const HomeView = defineAsyncComponent(() => import('../components/studio/HomeView.vue'))

const token = String(useRoute().params.token || '')
/** a colleague looks at what a buyer would see, before anything is made */
const trying = token === 'example'
const got = ref<OfferAnswer | null>(null)
const page = ref<BuyerPage | null>(null)
const offer = computed(() => got.value!.offer)
const failed = ref(false)
const refused = ref('')
async function load() {
  failed.value = false
  try {
    const answer: OfferAnswer = trying
      ? await call('primeos.property.offer.example', JSON.parse(localStorage.getItem(EXAMPLE_KEY) || '{}'))
      : await call('primeos.property.offer.read', { token })
    got.value = answer
    if (!answer.open) return
    page.value = answer.page
    document.title = `Your offer: ${answer.page.home.code}, ${answer.page.project.name}`
    if (!trying) call('primeos.property.offer.opened', { token }).catch(() => undefined)
  } catch (e) {
    if (trying || (e as { status?: number })?.status === 403) refused.value = trying ? errorMessage(e) : 'Ask the person who sent it to you for a new one.'
    else failed.value = true
  }
}
onMounted(load)

const { home, project, contact, inProject, ofHome, size, bedrooms, where, facts } = useBuyerPage(page)
const money = (v: number) => `${offer.value.currency || ''} ${number(v)}`.trim()
const who = computed(() => contact.value.name || 'our sales team')
const Who = computed(() => contact.value.name || 'Our sales team')
const sights = computed(() => home.value.sights || [])
const outlook = computed(() => home.value.outlook || null)
const photos = computed(() => ofHome('Photo'))
const cutaway = computed(() => ofHome('Cutaway')[0] || null)
/** the view they buy, as a picture; else a room of the home, else the building */
const cover = computed(() => {
  const s = sights.value[0]
  if (s) return { url: s.src, ai: s.ai }
  const p = photos.value[0] || inProject('Photo')
  return p ? { url: p.url, ai: !!p.ai_generated } : null
})
const stands = computed(() => offer.value.price != null)
const saved = computed(() => Math.max(0, (offer.value.list_price || 0) - (offer.value.price || 0)))
const inForce = computed(() => offer.value.state === 'Open' || (offer.value.state === 'Declined' && offer.value.days_left >= 0))
const told = computed(() => {
  const o = offer.value
  const code = home.value.code
  return {
    Open: null,
    Accepted: { icon: 'lucide-hourglass', title: 'Thank you. You said yes', text: `${Who.value} will confirm it with you. Until then the home is still on sale.` },
    Declined: { icon: 'lucide-message-circle', title: `We could not keep ${code} for you`, text: o.reply ? '' : `${Who.value} will gladly tell you more.` },
    Held: { icon: 'lucide-key-round', title: `${code} is kept for you${o.until ? ` until ${day(o.until)}` : ''}`, text: `Nobody else can reserve it${o.until ? ' until then' : ''}. ${Who.value} will go through the next step with you.` },
    Signed: { icon: 'lucide-badge-check', title: 'Your agreement is signed', text: `Congratulations on ${code}.` },
    Taken: { icon: 'lucide-house', title: `${code} is no longer on offer`, text: `Please speak to ${who.value}, who will tell you more, or show you what else would suit you.` },
    Ended: { icon: 'lucide-calendar-x', title: `This offer ended on ${day(o.valid_until)}`, text: `If you would still like ${code}, ask below and we will look at it again with you.` },
    Withdrawn: { icon: 'lucide-calendar-x', title: 'This offer no longer stands', text: `Please speak to ${who.value}.` },
  }[o.state]
})

// ---- saying yes, thinking again, and asking --------------------------------------------------------
const sure = ref(false)
const busy = ref('')
/** what went wrong, said beside the button it belongs to */
const error = ref('')
const errorAt = ref('')
const question = ref('')
const top = ref<HTMLElement | null>(null)
async function run(what: 'accept' | 'take_back' | 'ask', more: Record<string, unknown> = {}) {
  if (busy.value) return false
  error.value = ''
  errorAt.value = what
  if (trying) {
    error.value = 'This is an example: nothing is sent.'
    return false
  }
  busy.value = what
  let kept = false
  try {
    const now: { open: boolean; kept?: boolean; offer: Offer } = await call(`primeos.property.offer.${what}`, { token, ...more })
    if (!now.open) error.value = 'This page has closed. Please call us about the home.'
    else {
      const was = offer.value.state
      got.value!.offer = now.offer
      kept = !!now.kept
      if (!kept && was === now.offer.state) error.value = 'You are signed in as a colleague: only the buyer can answer.'
    }
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = ''
  return kept
}
async function yes() {
  const was = offer.value.state
  await run('accept')
  // the home may have gone meanwhile: the top of the page says what is so now
  if (offer.value.state === was) return
  sure.value = false
  nextTick(() => goTo(top.value))
}
async function send() {
  if (!question.value.trim()) {
    errorAt.value = 'ask'
    error.value = 'Write your question.'
    return
  }
  if (await run('ask', { words: question.value.trim() })) question.value = ''
}
const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
const goTo = (el: HTMLElement | null) => el?.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' })

const answerAt = ref<HTMLElement | null>(null)
const askAt = ref<HTMLElement | null>(null)
/** the bar at the foot steps aside where the offer, its own button or the question is on screen */
const near = ref(false)
const close = new Set<Element>()
const eye = new IntersectionObserver((all) => {
  for (const e of all) e.isIntersecting ? close.add(e.target) : close.delete(e.target)
  near.value = close.size > 0
})
watch([top, answerAt, askAt], (all) => {
  eye.disconnect()
  close.clear()
  for (const el of all) if (el) eye.observe(el)
})
onBeforeUnmount(() => eye.disconnect())
const write = computed(() => `https://wa.me/${contact.value.phone}?text=${encodeURIComponent(`Hello${contact.value.name ? ` ${contact.value.name}` : ''}, I have read your offer of ${home.value.code} at ${project.value.name}.`)}`)
const at = (v: string) => new Date(v.replace(' ', 'T')).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const FEW = 6
const whole = ref(false)
const payments = computed(() => offer.value.payments || [])
const rows = computed(() => (whole.value ? payments.value : payments.value.slice(0, FEW)))
</script>

<template>
  <div class="po-buyer">
    <div v-if="failed || refused || !got || !got.open" class="po-buyer-note">
      <template v-if="failed"><h1>This page did not load</h1><p>Check your connection and try again.</p><button type="button" class="po-btn-gold mt-6" @click="load">Try again</button></template>
      <template v-else-if="refused"><h1>{{ trying ? 'No example to show' : 'This offer no longer opens' }}</h1><p>{{ refused }}</p></template>
      <p v-else-if="!got" role="status">Opening your offer…</p>
      <template v-else><h1>This offer no longer opens</h1><p>Ask the person who sent it to you for a new one.</p></template>
    </div>

    <template v-else-if="page">
      <p v-if="got.example" class="po-offer-try" role="note"><strong>Example, not an offer.</strong> Kept nowhere, sent to nobody.<template v-if="got.demo"> The price is a demo price: put in the real one before you offer this home.</template></p>
      <header class="po-buyer-hero">
        <img v-if="cover" :src="cover.url" alt="" class="po-kenburns" />
        <div class="po-buyer-shade" aria-hidden="true" />
        <div class="po-buyer-top">
          <span class="font-bold">{{ page.business }}</span>
          <span v-if="cover?.ai" class="po-buyer-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>
        </div>
        <div class="po-buyer-words">
          <p class="po-buyer-for">An offer prepared for</p>
          <h1>{{ offer.buyer }}</h1>
          <p class="po-buyer-line">{{ home.code }} at {{ project.name }}</p>
          <p class="po-buyer-sub">{{ [bedrooms, where, home.view].filter(Boolean).join(' · ') }}</p>
        </div>
      </header>

      <main class="po-buyer-main po-offer">
        <section ref="top" class="po-offer-card scroll-mt-4" :data-state="offer.state">
          <div v-if="told" class="po-offer-now" role="status">
            <span :class="told.icon" class="size-7 flex-none" aria-hidden="true" />
            <div class="min-w-0">
              <p class="text-lg font-bold">{{ told.title }}</p>
              <p v-if="told.text">{{ told.text }}</p>
              <p v-if="offer.reply" class="mt-1 break-words">“{{ offer.reply }}”</p>
              <button v-if="offer.state === 'Accepted'" type="button" class="po-family-link" :disabled="!!busy" @click="run('take_back')">I would like to think again</button>
              <p v-if="error && errorAt === 'take_back'" class="po-family-error mt-2" role="alert">{{ error }}</p>
            </div>
          </div>
          <template v-if="stands">
            <p class="po-offer-label">{{ home.code }}, offered to you at</p>
            <p class="po-offer-price">{{ money(offer.price!) }}</p>
            <p v-if="saved" class="po-offer-list">List price {{ money(offer.list_price!) }}. You save {{ money(saved) }}.</p>
            <p v-if="inForce" class="po-offer-until"><span class="lucide-calendar-clock size-5" aria-hidden="true" /> <span>Valid until <strong>{{ day(offer.valid_until) }}</strong></span> <b :data-soon="offer.days_left <= 2 || null">{{ lastDay(offer.days_left) }}</b></p>
          </template>
          <p v-if="offer.words" class="po-offer-words">“{{ offer.words }}”<span v-if="contact.name">{{ contact.name }}</span></p>
          <div class="po-offer-acts">
            <button v-if="inForce" type="button" class="po-btn-gold min-h-12" @click="goTo(answerAt)">{{ offer.state === 'Declined' ? 'Ask for it again' : 'I would like this home' }}</button>
            <button type="button" class="po-btn min-h-12" @click="goTo(askAt)"><span class="lucide-message-circle size-4" aria-hidden="true" /> Ask a question</button>
            <a v-if="got.walk && stands" :href="got.walk" class="po-btn min-h-12"><span class="lucide-play size-4" aria-hidden="true" /> Walk through your home</a>
          </div>
        </section>

        <section v-if="sights.length || outlook">
          <h2>The view from your home</h2>
          <p class="po-buyer-hint">{{ home.view }}</p>
          <div class="po-stage po-stage-dark"><HomeView :sights="sights" :outlook="outlook" :label="home.view" /></div>
          <p v-if="sights.length" class="po-buyer-hint mt-3">{{ SIGHTS_NOTE }}</p>
        </section>

        <section>
          <h2>Your home</h2>
          <p class="po-buyer-hint">{{ [home.type_name, size].filter(Boolean).join(' · ') }}</p>
          <div v-if="cutaway" class="po-stage po-stage-dark mb-4">
            <CutawayViewer :src="cutaway.url" :title="cutaway.title" :pins="[]" :night-src="cutaway.night_url || null" :targets="[]" own-sheet :view="home.view" compact />
            <span v-if="cutaway.ai_generated" class="po-ai-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>
          </div>
          <dl class="po-buyer-facts"><div v-for="f in facts" :key="f.label"><dt>{{ f.label }}</dt><dd>{{ f.value }}</dd></div></dl>
          <div v-if="photos.length" class="po-buyer-amenities mt-5">
            <figure v-for="p in photos.slice(0, 6)" :key="p.row"><img :src="p.url" :alt="p.title" loading="lazy" /><figcaption>{{ p.title }}<template v-if="p.ai_generated"> · Concept</template></figcaption></figure>
          </div>
        </section>

        <section v-if="stands && payments.length">
          <h2>How you pay</h2>
          <p class="po-buyer-hint">{{ payments.length }} payment{{ payments.length > 1 ? 's' : '' }}, each with its date</p>
          <ol class="po-offer-pay">
            <li v-for="(r, i) in rows" :key="i">
              <i aria-hidden="true">{{ i + 1 }}</i>
              <span class="min-w-0"><strong>{{ r.label }}</strong><small>{{ r.on_stage ? `When the stage is done${r.due ? `, planned ${day(r.due)}` : ''}` : day(r.due) }} · {{ r.percent }}%</small></span>
              <b>{{ money(r.amount) }}</b>
            </li>
          </ol>
          <button v-if="payments.length > FEW" type="button" class="po-link mt-2 min-h-11" @click="whole = !whole">{{ whole ? 'Show fewer' : `Show all ${payments.length} payments` }}</button>
          <p class="mt-3 text-sm text-gray-700">The dates are as if you had signed on {{ day(offer.offered_on) }}. Your agreement sets the final ones.</p>
        </section>

        <section v-if="inForce" ref="answerAt" class="po-offer-yes scroll-mt-4">
          <h2>Is this the one?</h2>
          <template v-if="!sure">
            <p>Say yes, and {{ who }} will take it from there.</p>
            <button type="button" class="po-btn-gold min-h-12" @click="sure = true"><span class="lucide-check size-5" aria-hidden="true" /> I would like this home</button>
          </template>
          <template v-else>
            <ul>
              <li><span class="lucide-pen-line size-5" aria-hidden="true" /> You sign nothing and pay nothing on this page.</li>
              <li><span class="lucide-bell-ring size-5" aria-hidden="true" /> {{ Who }} hears at once that you would like {{ home.code }} at {{ money(offer.price!) }}.</li>
              <li><span class="lucide-key-round size-5" aria-hidden="true" /> The home stays on sale until they confirm it is kept for you. You will see it here.</li>
            </ul>
            <div class="flex flex-wrap gap-3">
              <button type="button" class="po-btn-gold min-h-12" :disabled="!!busy" @click="yes">{{ busy === 'accept' ? 'Sending…' : 'Yes, tell them' }}</button>
              <button type="button" class="po-btn-glass min-h-12" @click="sure = false">Not yet</button>
            </div>
          </template>
          <p v-if="error && errorAt === 'accept'" class="po-family-error" role="alert">{{ error }}</p>
        </section>

        <section ref="askAt" class="scroll-mt-4">
          <h2>Ask {{ contact.name || 'us' }} anything</h2>
          <p class="po-buyer-hint">About the home, the payments or the papers. The answer comes here, or by phone.</p>
          <ol v-if="offer.talk.length" class="po-offer-talk">
            <li v-for="(t, i) in offer.talk" :key="i" :data-us="t.us || null"><p class="whitespace-pre-line break-words">{{ t.words }}</p><small>{{ t.us ? t.name : 'You' }}, {{ at(t.on) }}</small></li>
          </ol>
          <form class="po-family-form mt-4" novalidate @submit.prevent="send">
            <label>Your question <textarea v-model="question" class="po-input" rows="3" maxlength="500" placeholder="Is a parking space included?" /></label>
            <div class="flex flex-wrap gap-2">
              <button type="submit" class="po-btn-primary min-h-12" :disabled="!!busy">{{ busy === 'ask' ? 'Sending…' : 'Send it' }}</button>
              <a v-if="contact.phone" :href="write" target="_blank" rel="noopener" class="po-btn-whatsapp min-h-12">WhatsApp</a>
              <a v-if="contact.phone" :href="`tel:+${contact.phone}`" class="po-btn min-h-12">Call</a>
            </div>
          </form>
          <p v-if="error && errorAt === 'ask'" class="po-family-error mt-3" role="alert">{{ error }}</p>
        </section>

        <footer>
          <p v-if="project.profile?.picture_note" class="mb-3">{{ project.profile.picture_note }}</p>
          <p>{{ page.business }}. This private page is for {{ offer.buyer }}. {{ Who }} can see when it is opened. The home is yours once the agreement is signed.</p>
        </footer>
      </main>
      <button v-if="inForce && !near" type="button" class="po-btn-gold po-buyer-bar" @click="goTo(answerAt)"><span class="lucide-check size-5" aria-hidden="true" /> I would like this home</button>
    </template>
  </div>
</template>
