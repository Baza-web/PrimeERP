<script setup lang="ts">
// One home, for one buyer, on their own phone: the page behind a link a salesperson sent. No sign-in,
// no menu, nothing of any other home. Everything on it comes from one call that takes the link's
// token (property/buyer_link.py); the price is there only where the salesperson chose to show it.
import { computed, defineAsyncComponent, nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { call } from 'frappe-ui'
import CutawayViewer, { type RoomPin } from '../components/studio/CutawayViewer.vue'
import HomeJourney from '../components/studio/HomeJourney.vue'
import { journeyOf, levelLabel, type JourneyPicture } from '../components/studio/homeJourney'
import type { Around } from '../components/studio/around'
import SunStage from '../components/studio/SunStage.vue'
import SunTimes from '../components/studio/SunTimes.vue'
import { useSunHome, type SunSite } from '../components/studio/sun'

const PanoramaViewer = defineAsyncComponent(() => import('../components/studio/PanoramaViewer.vue'))

interface Page {
  open: boolean
  business: string
  buyer: string
  expires_on: string
  contact: { name: string; phone: string }
  project: { name: string; homes: number; storeys: number; media: JourneyPicture[] }
  home: {
    code: string
    tower: string
    floor: number | null
    view: string | null
    status: string
    sample: boolean
    size_sqft: number | null
    type_name: string | null
    bedrooms: number | null
    residence_class: string | null
    place: number
    sun: null | (SunSite & { faces: number })
    homes_on_level: number
    media: (JourneyPicture & { night_url?: string })[]
  }
  price: null | {
    currency: string
    amount: number
    plan: null | { rows: { label: string; percent: number; amount: number; due: string | null; on_stage: boolean }[] }
  }
}
const token = String(useRoute().params.token || '')
const page = ref<Page | null>(null)
const failed = ref(false)
const refused = ref(false)
async function load() {
  failed.value = false
  try {
    const answer: Page = await call('primeos.property.buyer_link.home', { token })
    page.value = answer
    if (!answer.open) return
    document.title = `${answer.home.code}, ${answer.project.name}`
    // the salesperson sees that it was opened; the page says so at its foot
    call('primeos.property.buyer_link.opened', { token }).catch(() => undefined)
  } catch (e) {
    // refused is for good; anything else is worth another try
    refused.value = (e as { status?: number })?.status === 403
    failed.value = !refused.value
  }
}
onMounted(load)

const home = computed(() => page.value!.home)
const project = computed(() => page.value!.project)
const span = computed(() => (home.value.residence_class === 'Duplex' ? 2 : 1))
const inProject = (kind: string) => project.value.media.find((m) => m.view_type === kind) || null
const ofHome = (kind: string) => home.value.media.filter((m) => m.view_type === kind)
const cover = computed(() => inProject('Photo'))
const photos = computed(() => ofHome('Photo'))
const views = computed(() => ofHome('Panorama'))
const drawings = computed(() => ofHome('Plan'))
const cutaway = computed(() => ofHome('Cutaway')[0] || null)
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

const number = (v: number) => new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(v)
const money = (v: number) => `${page.value!.price?.currency || ''} ${number(v)}`.trim()
const day = (v: string | null) => (v ? new Date(`${v}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : '')
const size = computed(() => (home.value.size_sqft ? `${number(home.value.size_sqft)} ft² (${number(home.value.size_sqft * 0.09290304)} m²)` : null))
const bedrooms = computed(() => (home.value.bedrooms ? `${home.value.bedrooms} bedroom${home.value.bedrooms > 1 ? 's' : ''}` : ''))
const where = computed(() => [home.value.tower, home.value.floor != null ? levelLabel(home.value.floor, span.value) : ''].filter(Boolean).join(', '))
const status = computed(() => ({ Available: 'Available', Reserved: 'Reserved' })[home.value.status] || 'No longer available')
const facts = computed(() =>
  [
    { label: 'Size', value: size.value },
    { label: 'Bedrooms', value: home.value.bedrooms },
    { label: 'Where', value: where.value },
    { label: 'Looks out on', value: home.value.view },
  ].filter((f) => f.value),
)

// ---- the walkthrough, only fetched when they ask for it: the films are large on a phone ---------
const watching = ref(false)
const walk = ref<HTMLElement | null>(null)
const inside = ref<HTMLElement | null>(null)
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
  shown.value = row
  goTo(inside.value)
}

// ---- sunlight ---------------------------------------------------------------------------------------
const light = useSunHome(() => {
  const h = page.value?.open ? page.value.home : null
  if (!h?.sun || h.bedrooms == null) return null
  const unit = { name: h.code, unit_code: h.code, status: h.status, size: h.size_sqft, label: h.type_name || '', bedrooms: h.bedrooms, view: h.view }
  // its place in its row, so the rooms stand the way they do in the Studio; the others are only a number
  const neighbours = h.place ? Array.from({ length: h.homes_on_level }, (_, i) => (i === h.place - 1 ? unit : { ...unit, name: `${i}`, unit_code: '' })) : []
  return { unit, neighbours, site: h.sun, faces: h.sun.faces }
})

// ---- answering the salesperson --------------------------------------------------------------------
const contact = computed(() => page.value!.contact)
const first = computed(() => contact.value.name || 'us')
const write = (text: string) => `https://wa.me/${contact.value.phone}?text=${encodeURIComponent(text)}`
const ask = computed(() => write(`Hello${contact.value.name ? ` ${contact.value.name}` : ''}, I have been looking at ${home.value.code} at ${project.value.name}.`))
const visit = computed(() => write(`Hello${contact.value.name ? ` ${contact.value.name}` : ''}, I would like to visit ${home.value.code} at ${project.value.name}.`))
const allRows = ref(false)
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
      <p v-else-if="!page && !refused" role="status">Opening your home…</p>
      <template v-else>
        <h1>This link no longer opens</h1>
        <p>Private links work for a limited time. Ask the person who sent it to you for a new one.</p>
      </template>
    </div>

    <template v-else>
      <header class="po-buyer-hero">
        <img v-if="cover" :src="cover.url" alt="" class="po-kenburns" />
        <div class="po-buyer-shade" aria-hidden="true" />
        <div class="po-buyer-top">
          <span class="font-bold">{{ page.business }}</span>
          <span v-if="cover?.ai_generated" class="po-buyer-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> AI concept visual</span>
        </div>
        <div class="po-buyer-words">
          <p class="po-buyer-for">Prepared for</p>
          <h1>{{ page.buyer }}</h1>
          <p class="po-buyer-line">{{ home.code }} at {{ project.name }}</p>
          <p class="po-buyer-sub">{{ [bedrooms, where, home.view].filter(Boolean).join(' · ') }}</p>
          <div class="mt-6 flex flex-wrap gap-3">
            <button v-if="canWalk" type="button" class="po-btn-gold" @click="play"><span class="lucide-play size-4" aria-hidden="true" /> Walk through your home</button>
            <button v-if="cutaway || rooms.length" type="button" class="po-btn-glass" @click="goTo(inside)">Look around the rooms</button>
          </div>
        </div>
      </header>

      <main class="po-buyer-main">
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
              :can-book="false"
              :building="journey.building"
              :floor="journey.floor"
              :cutaway="journey.cutaway"
              :fly-in="flyIn ? { src: flyIn.url, ai: !!flyIn.ai_generated } : null"
              :media="journey.media"
              :arrival="arrival"
              :around="around"
              :sample="home.sample"
              @explore="goTo(inside)"
            />
          </div>
        </section>

        <section v-if="cutaway || rooms.length" ref="inside" class="scroll-mt-4">
          <h2>Look inside</h2>
          <p v-if="cutaway && !room" class="po-buyer-hint">Tap a room to step into it.</p>
          <div class="po-stage po-stage-dark">
            <button v-if="room && cutaway" type="button" class="po-stage-back" @click="shown = null"><span class="lucide-arrow-left size-4" aria-hidden="true" /> The whole home</button>
            <CutawayViewer
              v-if="cutaway && !room"
              :src="cutaway.url"
              :title="cutaway.title"
              :pins="(cutaway.hotspots || []) as RoomPin[]"
              :night-src="cutaway.night_url || null"
              :targets="rooms"
              :around="around"
              :view="home.view"
              compact
              @open="openRoom"
            />
            <template v-else-if="room">
              <PanoramaViewer v-if="room.view_type === 'Panorama'" :key="room.row" :src="room.url" :title="room.title" />
              <video v-else-if="room.view_type === 'Video'" :key="room.row" :src="room.url" class="size-full object-contain" controls playsinline autoplay muted />
              <img v-else :key="room.row" :src="room.url" :alt="room.title" class="size-full object-cover" />
              <div v-if="room.view_type !== 'Video'" class="po-stage-caption">{{ room.title }}</div>
            </template>
            <span v-if="(room || cutaway)?.ai_generated" class="po-ai-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> AI concept visual</span>
          </div>
          <div class="po-buyer-rooms" role="group" aria-label="Rooms">
            <button v-for="r in rooms" :key="r.row" type="button" :aria-pressed="room?.row === r.row" @click="openRoom(r.row)">
              <img v-if="r.view_type !== 'Video'" :src="r.url" alt="" loading="lazy" />
              <span v-else class="po-buyer-film"><span class="lucide-play size-6" aria-hidden="true" /></span>
              <span>{{ r.title }}</span>
            </button>
          </div>
        </section>

        <section v-if="light.ready">
          <h2>Sunlight in your home</h2>
          <div class="po-stage po-stage-dark"><SunStage :light="light" /></div>
          <SunTimes :light="light" class="mt-4" />
        </section>

        <section>
          <h2>Your home</h2>
          <p class="po-buyer-hint">{{ [home.type_name, status].filter(Boolean).join(' · ') }} <span v-if="home.sample" class="po-sample-tag ml-1">Sample data</span></p>
          <dl class="po-buyer-facts">
            <div v-for="f in facts" :key="f.label"><dt>{{ f.label }}</dt><dd>{{ f.value }}</dd></div>
          </dl>
          <div v-for="d in drawings" :key="d.row" class="mt-4">
            <a v-if="/\.pdf($|\?)/i.test(d.url)" :href="d.url" target="_blank" rel="noopener" class="po-btn min-h-11">Open {{ d.title }}</a>
            <img v-else :src="d.url" :alt="d.title" class="w-full rounded-2xl bg-white" loading="lazy" />
          </div>
        </section>

        <section v-if="page.price">
          <h2>Price</h2>
          <p class="po-buyer-price">{{ money(page.price.amount) }}</p>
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
          <p class="mt-2 text-xs text-gray-600">The list price today, with dates as if signed today. It is not an offer; your written quotation is.</p>
        </section>

        <section v-if="contact.phone" class="po-buyer-contact">
          <h2>Come and see it</h2>
          <p>{{ contact.name ? `${contact.name} is` : 'We are' }} happy to show you around and answer anything.</p>
          <a :href="visit" target="_blank" rel="noopener" class="po-btn-whatsapp mt-5">Ask for a visit</a>
          <a :href="`tel:+${contact.phone}`" class="po-btn-glass mt-3 justify-center">Call +{{ contact.phone }}</a>
        </section>

        <footer>
          <p>{{ page.business }}. This private page works until {{ day(page.expires_on) }}. {{ contact.name || 'The person who sent it' }} can see when it is opened.</p>
        </footer>
      </main>

      <a v-if="contact.phone" :href="ask" target="_blank" rel="noopener" class="po-btn-whatsapp po-buyer-bar">
        <span class="lucide-message-circle size-5" aria-hidden="true" /> Message {{ first }}
      </a>
    </template>
  </div>
</template>
