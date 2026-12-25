<script setup lang="ts">
// One home, or the few a buyer likes, on their own phone: the page behind a link a salesperson sent, or
// behind the QR code of a home (then without a name or a price). No sign-in, no menu, nothing else. Everything on it comes from one call that takes the link's
// token (property/buyer_link.py); the price is there only where the salesperson chose to show it.
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { call } from 'frappe-ui'
import CutawayViewer, { type RoomPin } from '../components/studio/CutawayViewer.vue'
import StoreyBar from '../components/studio/StoreyBar.vue'
import { homeStoreys } from '../components/studio/storeys'
import { opensAcross } from '../components/studio/landmarks'
import HomeJourney from '../components/studio/HomeJourney.vue'
import { journeyOf, outlookLine } from '../components/studio/homeJourney'
import type { Around } from '../components/studio/around'
import LevelPlan from '../components/studio/LevelPlan.vue'
import ProjectAbout from '../components/studio/ProjectAbout.vue'
import SunCompass from '../components/studio/SunCompass.vue'
import SunStage from '../components/studio/SunStage.vue'
import SunTimes from '../components/studio/SunTimes.vue'
import HeartMark from '../components/studio/HeartMark.vue'
import AskVisit from '../components/studio/AskVisit.vue'
import AskHold from '../components/studio/AskHold.vue'
import FamilyTalk from '../components/studio/FamilyTalk.vue'
import { areaText, day, useBuyerPage, type BuyerPage } from '../components/studio/buyerPage'

import { SIGHTS_NOTE } from '../components/studio/plate'
const HomeView = defineAsyncComponent(() => import('../components/studio/HomeView.vue'))
const PanoramaViewer = defineAsyncComponent(() => import('../components/studio/PanoramaViewer.vue'))

const route = useRoute()
const router = useRouter()
const token = String(route.params.token || '')
/** which of the link's homes is on show, from 0; in the address so that Back works */
const n = computed(() => Math.max(0, (Number(route.query.home) || 1) - 1))
const page = ref<BuyerPage | null>(null)
/** with several homes on the page, each part says which home it is about */
const several = computed(() => (page.value?.homes?.length || 0) > 1)
const failed = ref(false)
const refused = ref(false)
let asking = 0
async function load() {
  const mine = ++asking
  failed.value = false
  try {
    const answer: BuyerPage = await call('primeos.property.buyer_link.home', { token, n: n.value })
    // a home chosen since has its own answer coming
    if (mine !== asking) return
    watching.value = false
    shown.value = null
    allRows.value = false
    cutawayPick.value = 0
    page.value = answer
    if (!answer.open) return
    look(answer)
    document.title = `${answer.home.code}, ${answer.project.name}`
    if (counted) return
    counted = true
    // the salesperson sees that it was opened; the page says so at its foot
    call('primeos.property.buyer_link.opened', { token }).catch(() => undefined)
  } catch (e) {
    if (mine !== asking) return
    // refused is for good; anything else is worth another try
    refused.value = (e as { status?: number })?.status === 403
    failed.value = !refused.value
  }
}
let counted = false
/** which home was on show, for the interest map: once for each home, and at a printed code once a day */
const shownHomes = new Set<string>()
function look(p: BuyerPage) {
  if (shownHomes.has(p.home.code)) return
  shownHomes.add(p.home.code)
  if (p.qr) {
    const mark = `po-seen-${p.home.code}`
    const today = new Date().toDateString()
    try {
      if (localStorage.getItem(mark) === today) return
      localStorage.setItem(mark, today)
    } catch {
      // without a memory it counts each time
    }
  }
  call('primeos.property.family.looked', { token, n: n.value }).catch(() => undefined)
}
onMounted(load)
const visits = ref<HTMLElement | null>(null)
const talk = ref<HTMLElement | null>(null)
const keepIt = ref<HTMLElement | null>(null)
/** one of the forms is on screen: the bar at the foot would cover it */
const atVisit = ref(false)
const forms = new Set<Element>()
const seen = new IntersectionObserver((all) => {
  for (const e of all) e.isIntersecting ? forms.add(e.target) : forms.delete(e.target)
  atVisit.value = forms.size > 0
})
watch([visits, talk, keepIt], (all) => {
  seen.disconnect()
  forms.clear()
  atVisit.value = false
  for (const el of all) if (el) seen.observe(el)
})
onBeforeUnmount(() => seen.disconnect())
watch(n, load)
function choose(i: number) {
  if (i !== n.value) router.push({ query: i ? { home: i + 1 } : {} })
  nextTick(() => goTo(top.value))
}

// ---- the homes they love: a heart the salesperson sees too --------------------------------------------
const hearting = ref<string[]>([])
const heartNote = ref('')
const loves = (code: string) => !!page.value?.favourites?.includes(code)
async function heart(i: number, code: string) {
  if (!page.value?.favourites || hearting.value.includes(code)) return
  const on = !loves(code)
  hearting.value.push(code)
  heartNote.value = ''
  // it answers the finger at once, and goes back if it was not kept
  const set = (now: boolean) => (page.value!.favourites = now ? [...new Set([...page.value!.favourites!, code])] : page.value!.favourites!.filter((c) => c !== code))
  set(on)
  try {
    const got = await call('primeos.property.buyer_link.favourite', { token, n: i, on: on ? 1 : 0 })
    if (!got.open) throw new Error()
    if (!got.kept) {
      set(!on)
      heartNote.value = 'You are signed in as a colleague: only the buyer’s own hearts are kept.'
    }
  } catch {
    set(!on)
    heartNote.value = 'That was not kept. Please try again.'
  }
  hearting.value = hearting.value.filter((c) => c !== code)
}

const { home, project, contact, building, span, onPlate, levelHomes, siteMap, inProject, ofHome, money, size, bedrooms, where, status, facts, light } = useBuyerPage(page)
const cover = computed(() => inProject('Photo'))
const photos = computed(() => ofHome('Photo'))
const views = computed(() => ofHome('Panorama'))
const drawings = computed(() => ofHome('Plan'))
const cutaways = computed(() => ofHome('Cutaway'))
const cutawayPick = ref(0)
const cutaway = computed(() => cutaways.value[cutawayPick.value] || cutaways.value[0] || null)
const manyFloors = computed(() => homeStoreys(cutaways.value, home.value.floor))
const outlook = computed(() => home.value.outlook || null)
const sights = computed(() => home.value.sights || [])
const hasView = computed(() => !!outlook.value || sights.value.length > 0)
const drawnPick = ref(false)
/** the drawn view is open, not one of the photographic pictures */
const drawnView = computed(() => drawnPick.value || !sights.value.length)
const roomPins = computed(() => ((cutaway.value?.hotspots || []) as RoomPin[]).filter((p) => p.target !== 'outlook' || hasView.value))
const sees = ref<HTMLElement | null>(null)
const flyIn = computed(() => ofHome('Fly-in')[0] || null)
const around = computed<Around | null>(() => {
  const m = inProject('Panorama')
  if (!m) return null
  const sides = ((m.hotspots || []) as { x: number; label?: string; view?: string }[]).filter((s) => typeof s.x === 'number' && s.label)
  return { src: m.url, title: m.title, ai: m.ai_generated, sides: sides as Around['sides'] }
})
const arrival = computed(() => {
  const m = inProject('Video')
  return m ? { src: m.url, title: m.title, ai: !!m.ai_generated } : null
})
const journey = computed(() =>
  journeyOf(
    { tower: home.value.tower, floor: home.value.floor, span: span.value, place: home.value.place, homesOnLevel: home.value.homes_on_level, media: home.value.media },
    { photo: cover.value, floorCutaway: inProject('Floor Cutaway'), storeys: project.value.storeys, homes: project.value.homes },
  ),
)
const canWalk = computed(() => !!(cutaway.value || photos.value.length || views.value.length || ofHome('Video').length))

// ---- the walkthrough, only fetched when they ask for it: the films are large on a phone ---------
const watching = ref(false)
const walk = ref<HTMLElement | null>(null)
const inside = ref<HTMLElement | null>(null)
const top = ref<HTMLElement | null>(null)
/** the page of the buyer it was made for: not a printed code, and not their family's */
const own = computed(() => !page.value?.qr && !page.value?.family)
const free = computed(() => home.value.status === 'Available')
const gone = computed(() => !['Available', 'Reserved'].includes(home.value.status))
const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
const goTo = (el: HTMLElement | null) => el?.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' })
function play() {
  watching.value = true
  nextTick(() => goTo(walk.value))
}

// ---- looking inside ------------------------------------------------------------------------------
const rooms = computed(() => [...photos.value, ...views.value, ...ofHome('Video')])
const shown = ref<string | null>(null)
const room = computed(() => rooms.value.find((r) => r.row === shown.value) || (cutaway.value ? null : rooms.value[0]) || null)
function openRoom(row: string | null) {
  if (row === 'outlook') return goTo(sees.value)
  const floor = cutaways.value.findIndex((c) => c.row === row)
  if (floor >= 0) return void (cutawayPick.value = floor)   // a floor of the home
  shown.value = row
  goTo(inside.value)
}

// ---- answering the salesperson --------------------------------------------------------------------
const first = computed(() => contact.value.name || 'us')
const write = (text: string) => `https://wa.me/${contact.value.phone}?text=${encodeURIComponent(text)}`
const ask = computed(() => write(`Hello${contact.value.name ? ` ${contact.value.name}` : ''}, I have been looking at ${home.value.code} at ${project.value.name}.`))
const allRows = ref(false)
const told = computed(() => {
  const p = project.value.profile
  if (!p) return []
  const has = (part: string) => p.lines.some((l) => l.part === part)
  return [
    { part: 'about' as const, title: 'About the project', on: !!(p.about || p.location || has('Facts') || has('Team')) },
    { part: 'amenities' as const, title: 'Amenities', on: has('Amenities') || !!siteMap.value },
    { part: 'specification' as const, title: 'What it is built with', on: has('Specification') },
  ].filter((x) => x.on)
})
const FEW = 5
const instalments = computed(() => (allRows.value ? page.value!.price?.plan?.rows : page.value!.price?.plan?.rows.slice(0, FEW)) || [])
</script>

<template>
  <div class="po-buyer">
    <div v-if="failed || refused || !page || !page.open" class="po-buyer-note">
      <template v-if="failed">
        <h1>This page did not load</h1>
        <p>Check your connection and try again.</p>
        <button type="button" class="po-btn-gold mt-6" @click="load">Try again</button>
      </template>
      <p v-else-if="!page && !refused" role="status">Opening the home…</p>
      <template v-else>
        <h1>{{ page?.sold ? 'This home has been sold' : 'This link no longer opens' }}</h1>
        <p v-if="page?.sold">Ask our sales team which homes are still available.</p>
        <p v-else-if="token.startsWith('q.')">This code is not in use at the moment. Ask our sales team about the home.</p>
        <p v-else>Private links work for a limited time. Ask the person who sent it to you for a new one.</p>
      </template>
    </div>

    <template v-else>
      <header class="po-buyer-hero">
        <img v-if="cover" :src="cover.url" alt="" class="po-kenburns" />
        <div class="po-buyer-shade" aria-hidden="true" />
        <div class="po-buyer-top">
          <span class="font-bold">{{ page.business }}</span>
          <span v-if="cover?.ai_generated" class="po-buyer-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>
        </div>
        <div class="po-buyer-words">
          <p v-if="page.buyer" class="po-buyer-for">{{ page.family ? `${page.buyer} asks` : 'Prepared for' }}</p>
          <h1>{{ page.family ? 'What do you think?' : page.buyer || home.code }}</h1>
          <p class="po-buyer-line">{{ page.homes.length ? `${page.homes.length} homes` : page.buyer ? home.code : home.type_name || 'A home' }} at {{ project.name }}</p>
          <p class="po-buyer-sub">{{ page.homes.length ? page.homes.map((h) => h.code).join(' · ') : [bedrooms, where, home.view].filter(Boolean).join(' · ') }}</p>
          <div class="mt-6 flex flex-wrap gap-3">
            <button v-if="canWalk" type="button" class="po-btn-gold" @click="play"><span class="lucide-play size-4" aria-hidden="true" /> {{ own ? 'Walk through your home' : 'Walk through this home' }}</button>
            <button v-if="page.homes.length" type="button" class="po-btn-glass" @click="goTo(top)">See all {{ page.homes.length }}</button>
            <button v-else-if="cutaway || rooms.length" type="button" class="po-btn-glass" @click="goTo(inside)">Look around the rooms</button>
            <button v-if="page.favourites && !page.homes.length && (loves(home.code) || status !== 'No longer available')" type="button" class="po-btn-glass" :aria-pressed="loves(home.code)" @click="heart(0, home.code)"><HeartMark :on="loves(home.code)" /> {{ loves(home.code) ? 'You love this home' : 'I love this home' }}</button>
            <button v-if="page.family" type="button" class="po-btn-glass" @click="goTo(talk)"><span class="lucide-message-circle size-4" aria-hidden="true" /> Give your opinion</button>
            <button v-else type="button" class="po-btn-glass" @click="goTo(visits)"><span class="lucide-calendar-check size-4" aria-hidden="true" /> Book a visit</button>
          </div>
        </div>
      </header>

      <main class="po-buyer-main">
        <p v-if="heartNote" class="po-buyer-said" role="status">{{ heartNote }}</p>
        <section v-if="page.homes.length" ref="top" class="scroll-mt-4">
          <h2>{{ own ? 'Your' : 'The' }} {{ page.homes.length }} homes</h2>
          <p v-if="page.family" class="po-buyer-hint">Choose one to walk through it, and say what you think of each.</p>
          <p v-else class="po-buyer-hint">Choose one to walk through it. Tap the heart on the ones you love, and {{ contact.name || 'we' }} will know.</p>
          <div class="po-buyer-homes">
            <div v-for="(h, i) in page.homes" :key="h.code" class="po-buyer-card">
            <button type="button" :aria-pressed="h.code === home.code" @click="choose(i)">
              <span class="po-buyer-homepic"><img v-if="h.picture" :src="h.picture" alt="" /><i v-if="h.ai">Concept</i></span>
              <span class="p-4">
                <strong>{{ h.code }}</strong>
                <span>{{ [h.bedrooms ? `${h.bedrooms} bedroom${h.bedrooms > 1 ? 's' : ''}` : h.type_name, h.floor != null ? `Level ${h.floor}` : '', h.view].filter(Boolean).join(' · ') }}</span>
                <span>{{ areaText(h.size_sqft) }}</span>
                <b v-if="h.price">{{ money(h.price) }} <span v-if="h.price_is_demo" class="po-demo">Demo price</span></b>
                <b v-if="!['Available', 'Reserved'].includes(h.status)">No longer available</b>
              </span>
            </button>
            <button v-if="page.favourites && (loves(h.code) || ['Available', 'Reserved'].includes(h.status))" type="button" class="po-buyer-love" :aria-pressed="loves(h.code)" :aria-label="`I love ${h.code}`" @click="heart(i, h.code)"><HeartMark :on="loves(h.code)" /></button>
            </div>
          </div>
        </section>

        <section v-if="watching" ref="walk" class="scroll-mt-4" aria-label="Walkthrough">
          <div class="po-stage po-stage-dark">
            <HomeJourney
              :project="project.name"
              :code="home.code"
              :line="[home.type_name, size].filter(Boolean).join(' · ')"
              :where="journey.where"
              :view="home.view"
              :status="status"
              :price="page.price ? money(page.price.amount) : null"
              :demo-price="!!page.price?.demo"
              :can-book="false"
              :building="journey.building"
              :floor="journey.floor"
              :cutaway="journey.cutaway"
              :fly-in="flyIn ? { src: flyIn.url, ai: !!flyIn.ai_generated } : null"
              :media="journey.media"
              :arrival="arrival"
              :around="around"
              :sights="sights"
              :outlook="outlook ? { day: outlook.day, night: outlook.night, concept: outlook.concept, marks: outlook.marks, x: opensAcross(outlook), note: 'From its own side, near its floor · illustration' } : null"
              :sample="home.sample"
              @explore="goTo(inside)"
            />
          </div>
        </section>

        <section v-if="cutaway || rooms.length" ref="inside" class="scroll-mt-4">
          <h2>{{ several ? `Look inside ${home.code}` : 'Look inside' }}</h2>
          <p v-if="cutaway && !room" class="po-buyer-hint">Tap a room to step into it.</p>
          <StoreyBar v-if="manyFloors && !room" class="mb-3" :home="manyFloors" :pick="cutawayPick" @pick="cutawayPick = $event" />
          <div class="po-stage po-stage-dark">
            <button v-if="room && cutaway" type="button" class="po-stage-back" @click="shown = null"><span class="lucide-arrow-left size-4" aria-hidden="true" /> The whole home</button>
            <CutawayViewer
              v-if="cutaway && !room"
              :src="cutaway.url"
              :title="cutaway.title"
              :pins="roomPins"
              :night-src="cutaway.night_url || null"
              :targets="rooms"
              own-sheet
              :view="home.view"
              compact
              :square="!!manyFloors && cutawayPick === manyFloors.whole"
              @open="openRoom"
            />
            <template v-else-if="room">
              <PanoramaViewer v-if="room.view_type === 'Panorama'" :key="room.row" :src="room.url" :title="room.title" />
              <video v-else-if="room.view_type === 'Video'" :key="room.row" :src="room.url" class="size-full object-contain" controls playsinline autoplay muted />
              <img v-else :key="room.row" :src="room.url" :alt="room.title" class="size-full object-cover" />
              <div v-if="room.view_type !== 'Video'" class="po-stage-caption">{{ room.title }}</div>
            </template>
            <span v-if="(room || cutaway)?.ai_generated" class="po-ai-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>
          </div>
          <p v-if="manyFloors && !room" class="po-storey-line">{{ manyFloors.line }}<template v-if="cutawayPick === manyFloors.whole"> Tap a floor to open it.</template></p>
          <div v-else-if="cutaways.length > 1 && !room" class="mt-3 flex flex-wrap gap-2" role="group" aria-label="Levels">
            <button v-for="(c, i) in cutaways" :key="c.row" type="button" class="po-chip" :aria-pressed="cutawayPick === i" @click="cutawayPick = i">{{ c.title }}</button>
          </div>
          <p v-if="cutaway && !room && outlook?.note" class="po-buyer-hint mt-3">{{ outlook.note }}</p>
          <div class="po-buyer-rooms" role="group" aria-label="Rooms">
            <button v-for="r in rooms" :key="r.row" type="button" :aria-pressed="room?.row === r.row" @click="openRoom(r.row)">
              <img v-if="r.view_type !== 'Video'" :src="r.url" alt="" loading="lazy" />
              <span v-else class="po-buyer-film"><span class="lucide-play size-6" aria-hidden="true" /></span>
              <span>{{ r.title }}</span>
            </button>
          </div>
        </section>

        <section v-if="hasView" ref="sees" class="scroll-mt-4">
          <h2>{{ several ? `The view from ${home.code}` : own ? 'The view from your home' : 'The view from this home' }}</h2>
          <p v-if="drawnView" class="po-buyer-hint">Drag to look round. Slide to see the evening.</p>
          <div class="po-stage po-stage-dark"><HomeView :sights="sights" :outlook="outlook" :label="home.view" @drawn="drawnPick = $event" /></div>
          <p v-if="!drawnView" class="po-buyer-hint mt-3">{{ SIGHTS_NOTE }}</p>
          <p v-else-if="outlook" class="po-buyer-hint mt-3">{{ outlookLine(outlook, outlook.note) }}</p>
        </section>

        <section v-if="building.length || inProject('Panorama')">
          <h2>{{ project.name }}</h2>
          <figure v-if="inProject('Panorama')" class="po-stage po-stage-dark">
            <PanoramaViewer :src="inProject('Panorama')!.url" :title="inProject('Panorama')!.title" />
            <span v-if="inProject('Panorama')!.ai_generated" class="po-ai-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>
          </figure>
          <div v-for="g in building" :key="g.name" class="mt-5">
            <h3>{{ g.name }}</h3>
            <div class="po-buyer-amenities">
              <figure v-for="p in g.pictures" :key="p.row"><img :src="p.url" :alt="p.title" loading="lazy" /><figcaption>{{ p.title }}<template v-if="p.ai_generated"> · Concept</template></figcaption></figure>
            </div>
          </div>
        </section>

        <section v-for="t in told" :key="t.part">
          <details class="po-buyer-more" :open="t.part === 'about'">
            <summary>{{ t.title }}</summary>
            <ProjectAbout :profile="project.profile!" :part="t.part" :site="siteMap" />
          </details>
        </section>

        <section v-if="light.ready">
          <h2>{{ several ? `Sunlight in ${home.code}` : own ? 'Sunlight in your home' : 'Sunlight in this home' }}</h2>
          <div class="po-stage po-stage-dark"><SunCompass v-if="onPlate" :light="light" :shape="onPlate.home" :up="onPlate.up" :picture="drawings.find((d) => !/\.pdf($|\?)/i.test(d.url))?.url" /><SunStage v-else :light="light" /></div>
          <SunTimes :light="light" class="mt-4" />
        </section>

        <section>
          <h2>{{ several ? `Home ${home.code}` : own ? 'Your home' : 'This home' }}</h2>
          <p class="po-buyer-hint">{{ [home.type_name, status].filter(Boolean).join(' · ') }} <span v-if="home.sample" class="po-sample-tag ml-1">Sample data</span></p>
          <dl class="po-buyer-facts">
            <div v-for="f in facts" :key="f.label"><dt>{{ f.label }}</dt><dd>{{ f.value }}</dd></div>
          </dl>
          <ul v-if="home.features?.length" class="po-has"><li v-for="f in home.features" :key="f">{{ f }}</li></ul>
          <router-link :to="`/prime-os/home/${encodeURIComponent(token)}/brochure`" class="po-btn mt-4 min-h-11"><span class="lucide-book-open size-4" aria-hidden="true" /> {{ own ? 'Your brochure' : 'A brochure' }}, to print or keep</router-link>
          <div v-for="d in drawings" :key="d.row" class="mt-4">
            <a v-if="/\.pdf($|\?)/i.test(d.url)" :href="d.url" target="_blank" rel="noopener" class="po-btn min-h-11">Open {{ d.title }}</a>
            <figure v-else class="rounded-2xl bg-white p-3"><img :src="d.url" :alt="d.title" class="mx-auto max-h-[80vh]" loading="lazy" /><figcaption v-if="drawings.length > 1" class="pt-2 text-center text-sm text-gray-700">{{ d.title }}</figcaption></figure>
          </div>
          <div v-if="onPlate" class="po-where mt-4">
            <LevelPlan :homes="levelHomes" :structure="onPlate.structure" :up="onPlate.up" :mark="onPlate.position" />
            <p><strong>{{ where }}</strong><br />Where the home is on its floor. Some homes are the mirror of the plan shown.</p>
          </div>
        </section>

        <section v-if="page.price">
          <h2>{{ several ? `Price of ${home.code}` : 'Price' }}</h2>
          <p class="po-buyer-price">{{ money(page.price.amount) }} <span v-if="page.price.demo" class="po-demo align-middle">Demo price</span></p>
          <template v-if="page.price.plan">
            <p class="po-buyer-hint">How it could be paid</p>
            <ol class="po-buyer-plan">
              <li v-for="(r, i) in instalments" :key="i">
                <span class="min-w-0"><strong>{{ r.label }}</strong><br /><small>{{ r.on_stage ? 'When the stage is done' : day(r.due) }} · {{ r.percent }}%</small></span>
                <strong class="flex-none tabular-nums">{{ money(r.amount) }}</strong>
              </li>
            </ol>
            <button v-if="page.price.plan.rows.length > FEW" type="button" class="po-link mt-2 min-h-11" @click="allRows = !allRows">{{ allRows ? 'Show fewer' : `Show all ${page.price.plan.rows.length} payments` }}</button>
          </template>
          <p v-if="page.price.demo" class="mt-2 text-xs text-gray-600">This is a demo price, not the price of the home. Ask us for the real one.</p>
          <p v-else class="mt-2 text-xs text-gray-600">The list price today, with dates as if signed today. It is not an offer; your written quotation is.</p>
        </section>

        <section v-if="page.holds && (free || page.holds.some((h) => h.code === home.code))" ref="keepIt" class="scroll-mt-4">
          <h2>{{ several ? `Hold ${home.code}` : 'Hold this home' }}</h2>
          <AskHold :token="token" :n="n" :code="home.code" :free="free" :holds="page.holds" :needs-phone="!page.knows_phone" :who="contact.name" @asked="(h) => (page!.holds = h)" />
        </section>

        <section v-if="!page.qr" ref="talk" class="scroll-mt-4">
          <h2>{{ page.family ? 'Your opinion' : 'What does your family think?' }}</h2>
          <FamilyTalk :token="token" :n="n" :code="home.code" :codes="page.homes.length ? page.homes.map((h) => h.code) : [home.code]" :buyer="page.buyer" :contact="contact.name" :project="project.name" :family="!!page.family" :gone="gone" />
        </section>

        <section v-if="page.family && contact.phone" class="po-buyer-contact scroll-mt-4">
          <h2>A question about the home?</h2>
          <p class="mb-5">{{ contact.name || 'We' }} will gladly answer it.</p>
          <a :href="`tel:+${contact.phone}`" class="po-btn-glass justify-center">Call +{{ contact.phone }}</a>
        </section>
        <section v-else-if="!page.family" ref="visits" class="po-buyer-contact scroll-mt-4">
          <h2>Come and see it</h2>
          <p class="mb-5">{{ contact.name ? `${contact.name} is` : 'We are' }} happy to show you around and answer anything.</p>
          <AskVisit
            :key="home.code"
            :token="token"
            :n="n"
            :code="home.code"
            :homes="page.homes.length || 1"
            :asked="page.visit"
            :first="page.visit_days.first"
            :last="page.visit_days.last"
            :needs-name="!page.buyer"
            :needs-phone="!page.knows_phone"
            :who="contact.name || 'Our sales team'"
            @asked="(v) => (page!.visit = v)"
          />
          <a v-if="contact.phone" :href="`tel:+${contact.phone}`" class="po-btn-glass mt-3 justify-center">Call +{{ contact.phone }}</a>
        </section>

        <footer>
          <p v-if="project.profile?.picture_note" class="mb-3">{{ project.profile.picture_note }}</p>
          <p v-if="page.qr">{{ page.business }}. {{ home.sample ? 'The home shown is sample data. ' : '' }}Ask us for the price and the payment plans.</p>
          <p v-else-if="page.family">{{ page.business }}. {{ page.buyer }} opened this page for their family. It works until {{ day(page.expires_on) }}. Which homes are looked at is counted, not by whom.</p>
          <p v-else>{{ page.business }}. This private page works until {{ day(page.expires_on) }}. {{ contact.name || 'The person who sent it' }} can see when it is opened, which homes are looked at, where you put a heart and what your family writes.</p>
        </footer>
      </main>

      <button v-if="page.qr && !atVisit" type="button" class="po-btn-gold po-buyer-bar" @click="goTo(visits)"><span class="lucide-calendar-check size-5" aria-hidden="true" /> Book a visit</button>
      <button v-else-if="page.family && !atVisit && !gone" type="button" class="po-btn-gold po-buyer-bar" @click="goTo(talk)"><span class="lucide-message-circle size-5" aria-hidden="true" /> Give your opinion</button>
      <a v-else-if="contact.phone && !atVisit && !page.family" :href="ask" target="_blank" rel="noopener" class="po-btn-whatsapp po-buyer-bar">
        <span class="lucide-message-circle size-5" aria-hidden="true" /> Message {{ first }}
      </a>
    </template>
  </div>
</template>
