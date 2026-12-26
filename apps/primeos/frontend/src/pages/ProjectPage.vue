<script setup lang="ts">
// A project's public page: its film, its building, its homes and views, and a private viewing to book. For
// anybody with the address, on any phone, without signing in. It never says a price or which homes are left
// (property/public_page.py). An advert's code in the address is kept from the first visit on.
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { call } from 'frappe-ui'
import '@fontsource/cormorant-garamond/latin-500.css'
import '@fontsource/cormorant-garamond/latin-600.css'
import './projectPage.css'
import BookViewing from '../components/studio/BookViewing.vue'
import CutawayViewer, { type RoomPin } from '../components/studio/CutawayViewer.vue'
import ProjectAbout from '../components/studio/ProjectAbout.vue'
import { paragraphs, sectionsOf, type Profile } from '../components/studio/profile'
import { areaText } from '../components/studio/buyerPage'

const PanoramaViewer = defineAsyncComponent(() => import('../components/studio/PanoramaViewer.vue'))
interface Media { row: string; title: string; url: string; night_url?: string; view_type: string; chapter?: string; ai_generated?: boolean; hotspots?: unknown[]; pdf?: boolean }
interface HomeKind { name: string; type_name: string; bedrooms: number | null; bathrooms: number | null; size_sqft: number | null; storeys: number; picture: string | null; night: string | null; ai: boolean }
interface Group { key: string; bedrooms: number | null; penthouse: boolean; types: HomeKind[]; size_from: number | null; size_to: number | null }
interface Page {
  open: boolean; business: string; sample: boolean; project: { name: string; media: Media[]; profile: Profile | null }; homes: Group[]
  views: { src: string; title: string; ai: boolean }[]; contact: { phone: string; whatsapp: string }; visit_days: { first: string; last: string }
}

const route = useRoute()
const key = String(route.params.key || '')
const page = ref<Page | null>(null)
const failed = ref(false)

// ---- the advert that brought them: the first one, for three months ----------------------------------------
const KEPT_DAYS = 90
const mark = `po-came-${key}`
function cameFrom() {
  const now = typeof route.query.from === 'string' ? route.query.from.slice(0, 20) : null
  try {
    const kept = JSON.parse(localStorage.getItem(mark) || 'null')
    if (kept?.code && Date.now() - kept.at < KEPT_DAYS * 86_400_000) return { first: kept.code as string, now }
    if (now) localStorage.setItem(mark, JSON.stringify({ code: now, at: Date.now() }))
  } catch {
    // without a memory, the address speaks
  }
  return { first: now, now }
}
const came = cameFrom()
/** each visitor is counted once a day for each advert */
function count() {
  const seen = `po-page-${key}-${came.now || ''}`
  const today = new Date().toDateString()
  try {
    if (localStorage.getItem(seen) === today) return
    localStorage.setItem(seen, today)
  } catch {
    // it counts each time then
  }
  call('primeos.property.public_page.opened', { key, code: came.now }).catch(() => undefined)
}

async function load() {
  failed.value = false
  try {
    page.value = await call('primeos.property.public_page.page', { key })
    if (!page.value?.open) return
    document.title = page.value.project.profile?.tagline ? `${page.value.project.name}: ${page.value.project.profile.tagline}` : page.value.project.name
    group.value = page.value.homes[0]?.key || ''
    chapter.value = chapters.value[0]?.name || ''
    count()
    nextTick(watchSections)
    if (group.value) pickType(page.value.homes[0].types[0])
  } catch {
    failed.value = true
  }
}
onMounted(load)

const profile = computed(() => page.value?.project.profile || null)
const of = (view: string) => page.value?.project.media.filter((m) => m.view_type === view) || []
const cover = computed(() => of('Photo')[0] || null)
const arrival = computed(() => of('Video')[0] || null)
const films = computed(() => of('Video'))
/** the project's own film rather than the short arrival, when it has both */
const film = computed(() => films.value[films.value.length - 1] || null)
const around = computed(() => of('Panorama')[0] || null)
const site = computed(() => of('Site Map')[0] || null)
const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
const saving = !!(navigator as { connection?: { saveData?: boolean } }).connection?.saveData
/** a moving picture behind the name only where there is room and a line for it */
const moving = !calm && !saving && window.innerWidth >= 900

const about = computed(() => paragraphs(profile.value?.about || ''))
const place = computed(() => paragraphs(profile.value?.location || ''))
const figures = computed(() => sectionsOf(profile.value, 'Facts'))
const team = computed(() => sectionsOf(profile.value, 'Team').flatMap((s) => s.lines))
/** a map of the site says something once it has its marks */
const mapped = computed(() => !!site.value?.hotspots?.length)
const has = (part: 'Amenities' | 'Specification') => sectionsOf(profile.value, part).length > 0

// ---- the pictures, a chapter at a time ----------------------------------------------------------------------
const chapters = computed(() => {
  const map = new Map<string, Media[]>()
  for (const p of of('Photo')) map.set(p.chapter || 'The building', [...(map.get(p.chapter || 'The building') || []), p])
  return [...map].map(([name, pictures]) => ({ name, pictures }))
})
const chapter = ref('')
const pictures = computed(() => chapters.value.find((c) => c.name === chapter.value)?.pictures || [])
const strip = ref<HTMLElement | null>(null)
function openChapter(name: string) {
  chapter.value = name
  nextTick(() => strip.value?.scrollTo({ left: 0 }))
}
function slide(el: HTMLElement | null, by: number) {
  el?.scrollBy({ left: by * el.clientWidth * 0.86, behavior: calm ? 'auto' : 'smooth' })
}

// ---- the homes -------------------------------------------------------------------------------------------------
const group = ref('')
const shownGroup = computed(() => page.value?.homes.find((g) => g.key === group.value) || null)
const nameOf = (g: Group) => (g.penthouse ? 'Penthouses' : g.bedrooms ? `${g.bedrooms} bedroom${g.bedrooms > 1 ? 's' : ''}` : 'Homes')
const feet = (v: number) => Math.round(v).toLocaleString('en-US')
const sizes = (g: Group) => (g.size_from ? (g.size_from === g.size_to ? areaText(g.size_from) : `${feet(g.size_from)} to ${feet(g.size_to!)} ft²`) : '')
interface Kind extends HomeKind { open: boolean; features: string[]; media: Media[]; penthouse: boolean }
const kind = ref<Kind | null>(null)
const picked = ref('')
const kindFailed = ref(false)
const floor = ref(0)
const room = ref<Media | null>(null)
async function pickType(t: HomeKind) {
  picked.value = t.name
  kindFailed.value = false
  try {
    const got: Kind = await call('primeos.property.public_page.home_type', { key, name: t.name })
    if (picked.value !== t.name || !got.open) return
    kind.value = got
    floor.value = 0
    room.value = null
  } catch {
    if (picked.value === t.name) kindFailed.value = true
  }
}
function openGroup(g: Group) {
  group.value = g.key
  if (g.types[0]) pickType(g.types[0])
}
const inside = (view: string) => kind.value?.media.filter((m) => m.view_type === view) || []
const cutaways = computed(() => inside('Cutaway'))
const cutaway = computed(() => cutaways.value[floor.value] || cutaways.value[0] || null)
const rooms = computed(() => [...inside('Photo'), ...inside('Panorama')])
const walk = computed(() => inside('Fly-in')[0] || inside('Video')[0] || null)
const plans = computed(() => inside('Plan'))
const drawn = computed(() => plans.value.filter((p) => !p.pdf))
const pins = computed(() => (cutaway.value?.hotspots || []) as RoomPin[])
function openRoom(row: string) {
  const at = cutaways.value.findIndex((c) => c.row === row)
  if (at >= 0) return void (floor.value = at)
  const found = rooms.value.find((r) => r.row === row)
  if (found) return show(found, rooms.value)
  const moving = kind.value?.media.find((m) => m.row === row)
  if (moving) watchFilm(moving)
}
const kindName = computed(() => (kind.value ? (kind.value.penthouse ? kind.value.type_name : [kind.value.bedrooms ? `${kind.value.bedrooms} bedroom${kind.value.bedrooms > 1 ? 's' : ''}` : '', kind.value.type_name].filter(Boolean).join(', ')) : ''))
const asking = ref<{ name: string; label: string; group: string } | null>(null)
function askAbout() {
  if (!kind.value) return
  asking.value = { name: kind.value.name, label: kindName.value, group: kind.value.penthouse ? 'Penthouse' : String(kind.value.bedrooms || '') }
  goTo('book')
}
const choices = computed(() => (page.value?.homes || []).filter((g) => g.penthouse || g.bedrooms).map((g) => ({ key: g.key, label: nameOf(g) })))

// ---- one picture or film, large -----------------------------------------------------------------------------------
const large = ref<{ items: { url: string; title: string; ai?: boolean; film?: boolean }[]; at: number } | null>(null)
watch(large, (now) => (document.documentElement.style.overflow = now ? 'hidden' : ''))
const box = ref<HTMLElement | null>(null)
let opener: HTMLElement | null = null
function open(items: { url: string; title: string; ai?: boolean; film?: boolean }[], at = 0) {
  opener = document.activeElement as HTMLElement | null
  large.value = { items, at }
  nextTick(() => box.value?.focus())
}
const show = (m: Media, all: Media[]) => open(all.map((x) => ({ url: x.url, title: x.title, ai: x.ai_generated })), all.indexOf(m))
const watchFilm = (m: Media) => open([{ url: m.url, title: m.title, ai: m.ai_generated, film: true }])
function close() {
  large.value = null
  nextTick(() => opener?.focus?.())
}
const step = (by: number) => large.value && (large.value.at = (large.value.at + by + large.value.items.length) % large.value.items.length)
function keys(e: KeyboardEvent) {
  if (e.key === 'Escape') return close()
  if (e.key === 'ArrowRight') return step(1)
  if (e.key === 'ArrowLeft') return step(-1)
  if (e.key !== 'Tab' || !box.value) return
  const all = [...box.value.querySelectorAll<HTMLElement>('button, video')]
  const [a, z] = [all[0], all[all.length - 1]]
  if (e.shiftKey ? [a, box.value].includes(document.activeElement as HTMLElement) : document.activeElement === z) {
    e.preventDefault()
    ;(e.shiftKey ? z : a).focus()
  }
}

// ---- going down the page ---------------------------------------------------------------------------------------------
const goTo = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' })
const parts = computed(() => [
  { id: 'building', label: 'The building', on: chapters.value.length > 0 },
  { id: 'homes', label: 'The homes', on: !!page.value?.homes.length },
  { id: 'views', label: 'The views', on: !!page.value?.views.length },
  { id: 'living', label: 'The life', on: has('Amenities') || has('Specification') || mapped.value },
  { id: 'place', label: 'The place', on: place.value.length > 0 || team.value.length > 0 || figures.value.length > 0 },
].filter((p) => p.on))
const past = ref(false)
const atForm = ref(false)
const seen = new IntersectionObserver((all) => {
  for (const e of all) (e.target.id === 'book' ? (atForm.value = e.isIntersecting) : (past.value = !e.isIntersecting))
}, { threshold: 0.12 })
function watchSections() {
  for (const id of ['top', 'book']) {
    const el = document.getElementById(id)
    if (el) seen.observe(el)
  }
}
onBeforeUnmount(() => {
  seen.disconnect()
  document.documentElement.style.overflow = ''
})
const phone = computed(() => page.value?.contact.phone.replace(/[^+\d]/g, '') || '')
const message = computed(() => page.value?.contact.whatsapp ? `https://wa.me/${page.value.contact.whatsapp}?text=${encodeURIComponent(`Hello, I have been looking at ${page.value.project.name}.`)}` : '')
const viewStrip = ref<HTMLElement | null>(null)
</script>

<template>
  <div class="pp">
    <div v-if="!page || !page.open" class="pp-note">
      <template v-if="failed"><h1>This page did not load</h1><p>Check your connection and try again.</p><button type="button" class="pp-gold" @click="load">Try again</button></template>
      <p v-else-if="!page" role="status">One moment…</p>
      <template v-else><h1>This page is not open</h1><p>Please ask the person who sent it to you.</p></template>
    </div>
    <template v-else>
      <nav class="pp-nav" :class="{ 'is-solid': past }" aria-label="On this page">
        <button type="button" class="pp-name" @click="goTo('top')">{{ page.project.name }}</button>
        <div><button v-for="p in parts" :key="p.id" type="button" @click="goTo(p.id)">{{ p.label }}</button></div>
        <button type="button" class="pp-gold" @click="goTo('book')">Book a viewing</button>
      </nav>

      <header id="top" class="pp-hero">
        <video v-if="arrival && moving" :src="arrival.url" :poster="cover?.url" autoplay muted loop playsinline aria-hidden="true" tabindex="-1" />
        <img v-else-if="cover" :src="cover.url" alt="" class="po-kenburns" />
        <div class="pp-shade" aria-hidden="true" />
        <span v-if="moving && arrival ? arrival.ai_generated : cover?.ai_generated" class="pp-tag">Concept</span>
        <div class="pp-hero-words">
          <p class="pp-over">{{ page.business }}</p>
          <h1>{{ page.project.name }}</h1>
          <p v-if="profile?.tagline" class="pp-tagline">{{ profile.tagline }}</p>
          <div class="pp-actions">
            <button type="button" class="pp-gold" @click="goTo('book')">Book a private viewing</button>
            <button v-if="film" type="button" class="pp-glass" @click="watchFilm(film)"><span class="lucide-play size-4" aria-hidden="true" /> Watch the film</button>
          </div>
        </div>
      </header>

      <main>
        <section v-if="about.length" class="pp-intro">
          <p v-for="(p, i) in about" :key="i" :class="{ 'is-first': !i }">{{ p }}</p>
        </section>

        <section v-if="chapters.length" id="building" class="pp-dark">
          <div class="pp-wrap">
            <h2>The building</h2>
            <div v-if="chapters.length > 1" class="pp-tabs" role="group" aria-label="Pictures"><button v-for="c in chapters" :key="c.name" type="button" :aria-pressed="chapter === c.name" @click="openChapter(c.name)">{{ c.name }}</button></div>
          </div>
          <div class="pp-stripbox">
            <div ref="strip" class="pp-strip" tabindex="0" role="group" :aria-label="chapter">
              <figure v-for="p in pictures" :key="p.row">
                <button type="button" :aria-label="`Open ${p.title}`" @click="show(p, pictures)"><img :src="p.url" :alt="p.title" loading="lazy" /></button>
                <figcaption>{{ p.title }}<i v-if="p.ai_generated">Concept</i></figcaption>
              </figure>
            </div>
            <template v-if="pictures.length > 1"><button type="button" class="pp-arrow is-left" aria-label="Back" @click="slide(strip, -1)"><span class="lucide-chevron-left size-6" aria-hidden="true" /></button>
              <button type="button" class="pp-arrow is-right" aria-label="On" @click="slide(strip, 1)"><span class="lucide-chevron-right size-6" aria-hidden="true" /></button></template>
          </div>
        </section>

        <section v-if="page.homes.length" id="homes" class="pp-wrap pp-homes">
          <h2>The homes</h2>
          <p class="pp-lead">Choose a size, and look inside.</p>
          <div class="pp-groups" role="group" aria-label="Kinds of home">
            <button v-for="g in page.homes" :key="g.key" type="button" :aria-pressed="group === g.key" @click="openGroup(g)">
              <strong>{{ nameOf(g) }}</strong><span>{{ sizes(g) }}</span>
            </button>
          </div>
          <div v-if="shownGroup && shownGroup.types.length > 1" class="pp-types" role="group" aria-label="Layouts">
            <button v-for="t in shownGroup.types" :key="t.name" type="button" :aria-pressed="picked === t.name" @click="pickType(t)">{{ t.type_name }}<small v-if="t.size_sqft">{{ areaText(t.size_sqft) }}</small></button>
          </div>
          <p v-if="kindFailed" class="pp-error" role="alert">This home did not load. Choose it again.</p>
          <div v-if="kind" class="pp-home" :aria-busy="picked !== kind.name">
            <div class="pp-home-stage">
              <div v-if="cutaway" class="pp-stage">
                <CutawayViewer :key="cutaway.row" :src="cutaway.url" :title="cutaway.title" :pins="pins" :night-src="cutaway.night_url || null" :targets="kind.media" own-sheet compact @open="openRoom" />
                <span v-if="cutaway.ai_generated" class="pp-tag is-low">Concept</span>
              </div>
              <div v-if="cutaways.length > 1" class="pp-types" role="group" aria-label="Floors"><button v-for="(c, i) in cutaways" :key="c.row" type="button" :aria-pressed="floor === i" @click="floor = i">{{ c.title }}</button></div>
            </div>
            <div class="pp-home-words">
              <h3>{{ kindName }}</h3>
              <dl>
                <div v-if="kind.size_sqft"><dt>Size</dt><dd>{{ areaText(kind.size_sqft) }}</dd></div>
                <div v-if="kind.bedrooms"><dt>Bedrooms</dt><dd>{{ kind.bedrooms }}</dd></div>
                <div v-if="kind.bathrooms"><dt>Bathrooms</dt><dd>{{ kind.bathrooms }}</dd></div>
                <div v-if="kind.storeys > 1"><dt>Floors</dt><dd>{{ kind.storeys }}</dd></div>
              </dl>
              <ul v-if="kind.features.length"><li v-for="f in kind.features" :key="f">{{ f }}</li></ul>
              <button type="button" class="pp-gold" @click="askAbout">Ask about this home</button>
              <button v-if="walk" type="button" class="pp-line" @click="watchFilm(walk)"><span class="lucide-play size-4" aria-hidden="true" /> Watch its film</button>
              <template v-for="p in plans" :key="p.row">
                <a v-if="p.pdf" :href="p.url" target="_blank" rel="noopener" class="pp-line"><span class="lucide-ruler size-4" aria-hidden="true" /> {{ plans.length > 1 ? p.title : 'See the floor plan' }}</a>
                <button v-else type="button" class="pp-line" @click="show(p, drawn)"><span class="lucide-ruler size-4" aria-hidden="true" /> {{ plans.length > 1 ? p.title : 'See the floor plan' }}</button>
              </template>
            </div>
          </div>
          <div v-if="rooms.length" class="pp-rooms" role="group" aria-label="Rooms">
            <button v-for="r in rooms" :key="r.row" type="button" @click="show(r, rooms)"><img :src="r.url" alt="" loading="lazy" /><span>{{ r.title }}<i v-if="r.ai_generated">Concept</i></span></button>
          </div>
        </section>

        <section v-if="page.views.length" id="views" class="pp-dark">
          <div class="pp-wrap"><h2>The views</h2><p class="pp-lead">What you will wake up to.</p></div>
          <div class="pp-stripbox">
            <div ref="viewStrip" class="pp-strip" tabindex="0" role="group" aria-label="The views">
              <figure v-for="(v, i) in page.views" :key="v.src">
                <button type="button" :aria-label="`Open ${v.title}`" @click="open(page.views.map((x) => ({ url: x.src, title: x.title, ai: x.ai })), i)"><img :src="v.src" :alt="v.title" loading="lazy" /></button>
                <figcaption>{{ v.title }}<i v-if="v.ai">Concept</i></figcaption>
              </figure>
            </div>
            <template v-if="page.views.length > 1"><button type="button" class="pp-arrow is-left" aria-label="Back" @click="slide(viewStrip, -1)"><span class="lucide-chevron-left size-6" aria-hidden="true" /></button>
              <button type="button" class="pp-arrow is-right" aria-label="On" @click="slide(viewStrip, 1)"><span class="lucide-chevron-right size-6" aria-hidden="true" /></button></template>
          </div>
          <div v-if="around" class="pp-wrap">
            <h3 class="pp-h3">Look all round</h3>
            <div class="pp-stage"><PanoramaViewer :src="around.url" :title="around.title" /><span v-if="around.ai_generated" class="pp-tag is-low">Concept</span></div>
          </div>
          <p class="pp-wrap pp-small">What each home sees depends on its side and its floor. We will show you the view of the very home you like.</p>
        </section>

        <section v-if="profile && (has('Amenities') || has('Specification') || mapped)" id="living" class="pp-navy">
          <div class="pp-wrap"><h2>The life</h2><ProjectAbout v-if="has('Amenities') || mapped" :profile="profile" part="amenities" :site="site" />
            <details v-if="has('Specification')" class="pp-more"><summary>What it is built with</summary><ProjectAbout :profile="profile" part="specification" /></details></div>
        </section>

        <section v-if="place.length || team.length || figures.length" id="place" class="pp-wrap pp-place">
          <h2>The place</h2>
          <p v-for="(p, i) in place" :key="i">{{ p }}</p>
          <template v-for="f in figures" :key="f.name"><h3 v-if="f.name" class="pp-h3">{{ f.name }}</h3>
            <dl class="pp-figures"><div v-for="(l, i) in f.lines" :key="i"><dd>{{ l.title }}</dd><dt>{{ l.detail }}</dt></div></dl></template>
          <template v-if="team.length"><h3 class="pp-h3">The people behind it</h3>
            <dl class="pp-team"><div v-for="(l, i) in team" :key="i"><dt>{{ l.section }}</dt><dd>{{ l.title }}<small v-if="l.detail">{{ l.detail }}</small></dd></div></dl></template>
        </section>

        <section id="book" class="pp-book">
          <div class="pp-wrap">
            <div class="pp-book-words">
              <h2>Come and see it</h2>
              <p>A private viewing, at a time that suits you. We will show you the home, its view and its plan, and answer everything.</p>
              <p v-if="phone || message" class="pp-actions">
                <a v-if="phone" :href="`tel:${phone}`" class="pp-glass"><span class="lucide-phone size-4" aria-hidden="true" /> {{ page.contact.phone }}</a>
                <a v-if="message" :href="message" target="_blank" rel="noopener" class="pp-glass"><span class="lucide-message-circle size-4" aria-hidden="true" /> WhatsApp</a>
              </p>
            </div>
            <BookViewing :page-key="key" :code="came.first" :choices="choices" :about="asking" :first="page.visit_days.first" :last="page.visit_days.last" @drop-about="asking = null" />
          </div>
        </section>
      </main>

      <footer class="pp-foot"><div class="pp-wrap">
        <strong>{{ page.project.name }}</strong>
        <p v-if="profile?.developer">{{ profile.developer }}<template v-if="profile.address">, {{ profile.address }}</template></p>
        <p v-if="page.sample">The project shown here is sample data.</p>
        <p v-if="profile?.picture_note">{{ profile.picture_note }} Pictures marked Concept are made by computer.</p>
        <p>Sizes and details may change, and nothing here is an offer. Ask us for the price and the payment plan. We count how often this page is opened, not who opens it.</p>
      </div></footer>

      <div v-if="past && !atForm && !large" class="pp-bar">
        <button type="button" class="pp-gold" @click="goTo('book')">Book a private viewing</button>
        <a v-if="message" :href="message" target="_blank" rel="noopener" class="pp-round" aria-label="Write to us on WhatsApp"><span class="lucide-message-circle size-5" aria-hidden="true" /></a>
        <a v-else-if="phone" :href="`tel:${phone}`" class="pp-round" aria-label="Call us"><span class="lucide-phone size-5" aria-hidden="true" /></a>
      </div>

      <div v-if="large" ref="box" class="pp-large" role="dialog" aria-modal="true" :aria-label="large.items[large.at].title" tabindex="-1" @keydown="keys" @click.self="close">
        <video v-if="large.items[large.at].film" :src="large.items[large.at].url" controls autoplay playsinline />
        <img v-else :key="large.items[large.at].url" :src="large.items[large.at].url" :alt="large.items[large.at].title" @click="step(1)" />
        <p>{{ large.items[large.at].title }}<i v-if="large.items[large.at].ai">Concept</i></p>
        <button type="button" class="pp-close" aria-label="Close" @click="close"><span class="lucide-x size-6" aria-hidden="true" /></button>
        <template v-if="large.items.length > 1"><button type="button" class="pp-arrow is-left" aria-label="Back" @click="step(-1)"><span class="lucide-chevron-left size-6" aria-hidden="true" /></button>
          <button type="button" class="pp-arrow is-right" aria-label="On" @click="step(1)"><span class="lucide-chevron-right size-6" aria-hidden="true" /></button></template>
      </div>
    </template>
  </div>
</template>
