<script setup lang="ts">
// The buyer's own brochure: A4 pages of one home with their name on the front, printed or saved as a
// PDF by the browser. It is made from the private link, so it says what that link says and no more:
// no price unless the salesperson chose to show one, and nothing of another home.
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { call } from 'frappe-ui'
import BrochureHome from '../components/studio/BrochureHome.vue'
import { pagesOf, paragraphs, piecesOf, pieceSize, sectionsOf, type ProfileLine } from '../components/studio/profile'
import { day, useBuyerPage, type BuyerPage } from '../components/studio/buyerPage'

const token = String(useRoute().params.token || '')
/** a page for each home of the link; what is said once comes from the first */
const pages = ref<BuyerPage[]>([])
const page = ref<BuyerPage | null>(null)
const failed = ref(false)
const refused = ref(false)
const code = ref('')
const drawn = ref(false)
const sheets = ref<HTMLElement | null>(null)
const { home, project, contact, building, siteMap, inProject, ofHome } = useBuyerPage(page)

async function load() {
  failed.value = false
  try {
    const [answer, square]: [BuyerPage, { svg?: string }] = await Promise.all([
      call('primeos.property.buyer_link.home', { token }),
      // the booklet is whole without its square code
      call('primeos.property.buyer_link.code', { token }).catch(() => ({})),
    ])
    if (answer.open) {
      const others: BuyerPage[] = await Promise.all(answer.homes.slice(1).map((_, i) => call('primeos.property.buyer_link.home', { token, n: i + 1 })))
      pages.value = [answer, ...others.filter((p) => p.open)]
    }
    page.value = answer
    if (!answer.open) return
    code.value = square.svg ? `data:image/svg+xml;utf8,${encodeURIComponent(square.svg)}` : ''
    // the name the saved file gets
    document.title = [answer.homes.length ? `${answer.homes.length} homes` : answer.home.code, answer.project.name, answer.buyer && `for ${answer.buyer}`].filter(Boolean).join(', ')
    await nextTick()
    // a page printed before its pictures are there comes out empty; one that cannot load does not hold it up
    await Promise.all([...(sheets.value?.querySelectorAll('img') || [])].map((i) => i.decode().catch(() => undefined)))
    drawn.value = true
  } catch (e) {
    refused.value = (e as { status?: number })?.status === 403
    failed.value = !refused.value
  }
}
const print = () => window.print()

const cover = computed(() => inProject('Photo'))
const back = computed(() => ofHome('Photo').slice(-1)[0] || cover.value)

// six pictures to a page, two pages at most
const amenities = computed(() => {
  const all = building.value.flatMap((g) => g.pictures).slice(0, 12)
  return [all.slice(0, 6), all.slice(6)].filter((g) => g.length)
})
// what is said about the project, each part on its own page
const profile = computed(() => project.value.profile || null)
// what is written about it, over as many pages as it takes: paragraphs, then figures, then people
type Told = { text: string } | { name: string; rows: [string, string][] }
const told = computed(() => {
  const p = profile.value
  if (!p) return []
  const said = (l: ProfileLine): [string, string] => (l.part === 'Team' ? [l.section, l.title] : [l.detail, l.title])
  const people: [string, string][] = [...(p.developer ? [['Developer', p.developer] as [string, string]] : []), ...sectionsOf(p, 'Team').flatMap((s) => s.lines.map(said))]
  const blocks: Told[] = [
    ...[...paragraphs(p.about), ...paragraphs(p.location)].map((text) => ({ text })),
    ...sectionsOf(p, 'Facts').map((s) => ({ name: s.name, rows: s.lines.map(said) })),
    ...(people.length ? [{ name: 'The people behind it', rows: people }] : []),
  ]
  return pagesOf(blocks, (b) => ('text' in b ? Math.ceil(b.text.length / 88) + 0.6 : 2.5 + Math.ceil(b.rows.length / 3) * 2.8), 48)
})
const marks = computed(() => ((siteMap.value?.hotspots || []) as { x: number; y: number; number: number; label: string }[]).filter((m) => m.number))
const lists = computed(() =>
  ([['Amenities', 'What it offers'], ['Specification', 'What it is built with']] as const).map(([part, title]) => ({ part, title, sections: sectionsOf(profile.value, part) }))
    .flatMap((l) => pagesOf(piecesOf(l.sections), (s) => pieceSize(s), 92).map((sections, i) => ({ ...l, sections, more: i > 0 }))),
)
const today = new Date().toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })

// the size and margins of the paper belong to this page only, not to the reports printed elsewhere
const paper = document.createElement('style')
paper.textContent = '@page { size: A4 portrait; margin: 0 }'
// the sheet is 210 mm wide, about 794 pixels
const zoom = ref(1)
const fit = () => (zoom.value = Math.min(1, (document.documentElement.clientWidth - 24) / 794))
onMounted(() => {
  fit()
  window.addEventListener('resize', fit)
  document.head.append(paper)
  load()
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', fit)
  paper.remove()
})
</script>

<template>
  <div class="po-bro">
    <div v-if="failed || refused || !page || !page.open" class="po-buyer-note">
      <template v-if="failed">
        <h1>This page did not load</h1>
        <p>Check your connection and try again.</p>
        <button type="button" class="po-btn-gold mt-6" @click="load">Try again</button>
      </template>
      <p v-else-if="!page && !refused" role="status">Making the brochure…</p>
      <template v-else>
        <h1>{{ page?.sold ? 'This home has been sold' : 'This link no longer opens' }}</h1>
        <p v-if="page?.sold">Ask our sales team which homes are still available.</p>
        <p v-else-if="token.startsWith('q.')">This code is not in use at the moment. Ask our sales team about the home.</p>
        <p v-else>Private links work for a limited time. Ask the person who sent it to you for a new one.</p>
      </template>
    </div>

    <template v-else>
      <div class="po-bro-bar">
        <router-link :to="`/prime-os/home/${encodeURIComponent(token)}`" class="po-btn-glass">Back</router-link>
        <p class="hidden min-w-0 flex-1 text-sm sm:block">To keep it as a file, choose “Save as PDF” where the printer is chosen.</p>
        <button type="button" class="po-btn-gold" :disabled="!drawn" @click="print">
          <span class="lucide-printer size-4" aria-hidden="true" /> {{ drawn ? 'Print or save as PDF' : 'Getting the pictures…' }}
        </button>
      </div>

      <div ref="sheets" class="po-bro-sheets" :style="{ '--po-bro-zoom': zoom }">
        <section class="po-bro-page po-bro-cover">
          <img v-if="cover" :src="cover.url" alt="" class="po-bro-fill" />
          <div class="po-bro-shade" aria-hidden="true" />
          <header><strong>{{ page.business }}</strong><span v-if="cover?.ai_generated">AI concept visual</span></header>
          <div class="po-bro-title">
            <template v-if="page.buyer">
              <p>Prepared for</p>
              <h1>{{ page.buyer }}</h1>
              <hr />
            </template>
            <h2>{{ page.homes.length ? `${page.homes.length} homes at ${project.name}` : home.code }}</h2>
            <p>{{ page.homes.length ? page.homes.map((h) => h.code).join(' · ') : project.name }}</p>
          </div>
        </section>

        <BrochureHome v-for="p in pages" :key="p.home.code" :page="p" :today="today" />

        <section v-for="(blocks, t) in told" :key="`told-${t}`" class="po-bro-page">
          <div class="po-bro-text">
            <p class="po-bro-eye">{{ project.name }}</p>
            <h2>{{ t ? 'More about the project' : profile?.tagline || 'The project' }}</h2>
            <template v-for="(b, i) in blocks" :key="i">
              <p v-if="'text' in b" class="po-bro-para">{{ b.text }}</p>
              <template v-else>
                <p class="po-bro-eye">{{ b.name }}</p>
                <dl class="po-bro-facts po-bro-three"><div v-for="([what, says], j) in b.rows" :key="j"><dt>{{ what }}</dt><dd>{{ says }}</dd></div></dl>
              </template>
            </template>
          </div>
          <footer><span>{{ project.name }}</span><span>{{ page.business }}</span></footer>
        </section>
        <section v-for="(group, g) in amenities" :key="g" class="po-bro-page">
          <div class="po-bro-text">
            <p class="po-bro-eye">{{ project.name }}</p>
            <h2>{{ g ? 'More of the building' : 'The building and what it offers' }}</h2>
          </div>
          <div class="po-bro-rooms po-bro-amenities">
            <figure v-for="p in group" :key="p.row">
              <img :src="p.url" :alt="p.title" />
              <figcaption>{{ p.title }}<template v-if="p.ai_generated"> · AI concept visual</template></figcaption>
            </figure>
          </div>
          <footer><span>{{ project.name }}</span><span>{{ page.business }}</span></footer>
        </section>

        <section v-if="siteMap && marks.length" class="po-bro-page">
          <div class="po-bro-text">
            <p class="po-bro-eye">{{ project.name }}</p>
            <h2>The grounds</h2>
            <div class="po-bro-map"><img :src="siteMap.url" :alt="siteMap.title" /><i v-for="m in marks" :key="m.number" :style="{ left: `${m.x}%`, top: `${m.y}%` }">{{ m.number }}</i></div>
            <ol class="po-bro-marks"><li v-for="m in marks" :key="m.number"><b>{{ m.number }}</b> {{ m.label }}</li></ol>
          </div>
          <footer><span>{{ project.name }}</span><span>{{ page.business }}</span></footer>
        </section>
        <section v-for="(l, n) in lists" :key="`${l.part}-${n}`" class="po-bro-page">
          <div class="po-bro-text">
            <p class="po-bro-eye">{{ project.name }}</p>
            <h2>{{ l.title }}<template v-if="l.more">, continued</template></h2>
            <div class="po-bro-lists">
              <div v-for="s in l.sections" :key="`${s.name}-${s.lines[0]?.title}`">
                <h3>{{ s.name }}</h3>
                <p v-for="(x, i) in s.lines" :key="i"><template v-if="l.part === 'Specification' && x.detail"><b>{{ x.title }}.</b> {{ x.detail }}</template><template v-else>{{ x.title }}</template></p>
              </div>
            </div>
          </div>
          <footer><span>{{ project.name }}</span><span>{{ page.business }}</span></footer>
        </section>

        <section class="po-bro-page po-bro-cover po-bro-back">
          <img v-if="back" :src="back.url" alt="" class="po-bro-fill" />
          <div class="po-bro-shade" aria-hidden="true" />
          <header><strong>{{ page.business }}</strong><span v-if="back?.ai_generated">AI concept visual</span></header>
          <div class="po-bro-title">
            <h2>Come and see it</h2>
            <p v-if="contact.name || contact.phone">{{ contact.name }}<template v-if="contact.phone"><br />+{{ contact.phone }}</template></p>
            <div v-if="code" class="po-bro-code">
              <img :src="code" alt="Square code that opens this home on a phone" />
              <p><strong>Walk through it on your phone</strong><br />Point the camera here.<template v-if="page.expires_on"> The page works until {{ day(page.expires_on) }}.</template></p>
            </div>
            <p class="po-bro-small">{{ profile?.picture_note || 'Pictures marked “AI concept visual” show the idea of the home, not a photograph of it.' }}<template v-if="home.sample"> The home shown is sample data.</template> Made on {{ today }}.</p>
          </div>
        </section>
      </div>
    </template>
  </div>
</template>
