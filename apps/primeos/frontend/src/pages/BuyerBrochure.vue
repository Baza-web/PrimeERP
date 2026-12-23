<script setup lang="ts">
// The buyer's own brochure: A4 pages of one home with their name on the front, printed or saved as a
// PDF by the browser. It is made from the private link, so it says what that link says and no more:
// no price unless the salesperson chose to show one, and nothing of another home.
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { call } from 'frappe-ui'
import { day, useBuyerPage, type BuyerPage, type Instalment } from '../components/studio/buyerPage'
import { clock, sunDay } from '../components/studio/sun'

const token = String(useRoute().params.token || '')
const page = ref<BuyerPage | null>(null)
const failed = ref(false)
const refused = ref(false)
const code = ref('')
const drawn = ref(false)
const sheets = ref<HTMLElement | null>(null)
const { home, project, contact, inProject, ofHome, money, bedrooms, where, status, facts, light } = useBuyerPage(page)

async function load() {
  failed.value = false
  try {
    const [answer, square]: [BuyerPage, { svg?: string }] = await Promise.all([
      call('primeos.property.buyer_link.home', { token }),
      // the booklet is whole without its square code
      call('primeos.property.buyer_link.code', { token }).catch(() => ({})),
    ])
    page.value = answer
    if (!answer.open) return
    code.value = square.svg ? `data:image/svg+xml;utf8,${encodeURIComponent(square.svg)}` : ''
    // the name the saved file gets
    document.title = `${answer.home.code}, ${answer.project.name}, for ${answer.buyer}`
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
const photos = computed(() => ofHome('Photo'))
const cutaway = computed(() => ofHome('Cutaway')[0] || null)
// a drawing kept as a PDF cannot be laid on the page
const drawings = computed(() => ofHome('Plan').filter((d) => !/\.pdf($|\?)/i.test(d.url)))
const main = computed(() => photos.value[0] || cutaway.value || drawings.value[0] || null)
const rest = computed(() => photos.value.slice(1, 5))
const inside = computed(() => (cutaway.value && main.value !== cutaway.value ? cutaway.value : null))
const back = computed(() => photos.value[photos.value.length - 1] || cover.value)

/** The sun in the living room through the year: a printed page is read on another day than today. */
const sunny = computed(() => {
  const ready = light.ready
  const living = ready?.rooms.find((r) => r.key === 'living')
  if (!ready || !living) return []
  const year = light.days[0].key.slice(0, 4)
  return [['20 March', '03-20'], ['21 June', '06-21'], ['21 December', '12-21']].map(([label, date]) => {
    const times = sunDay(ready.home, `${year}-${date}`, ready.site, ready.faces).rooms.find((r) => r.key === 'living')?.times || []
    return { label, times: times.map(([a, b]) => `${clock(a)} to ${clock(b)}`).join(' and ') || 'Daylight, no direct sun' }
  })
})

// a long plan goes on to another page rather than off the foot of this one
const FIRST = 22
const MORE = 26
/** lines a row takes: a long name goes on to a second one */
const lines = (r: Instalment) => Math.ceil(Math.max(1, r.label.length) / 38)
const payments = computed(() => {
  const rows = page.value?.price?.plan?.rows || []
  const out: Instalment[][] = [[]]
  let left = FIRST
  for (const r of rows) {
    if (lines(r) > left) {
      out.push([])
      left = MORE
    }
    out[out.length - 1].push(r)
    left -= lines(r)
  }
  return out
})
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
      <p v-else-if="!page && !refused" role="status">Making your brochure…</p>
      <template v-else>
        <h1>This link no longer opens</h1>
        <p>Private links work for a limited time. Ask the person who sent it to you for a new one.</p>
      </template>
    </div>

    <template v-else>
      <div class="po-bro-bar">
        <router-link :to="`/prime-os/home/${token}`" class="po-btn-glass">Back</router-link>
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
            <p>Prepared for</p>
            <h1>{{ page.buyer }}</h1>
            <hr />
            <h2>{{ home.code }}</h2>
            <p>{{ project.name }}</p>
          </div>
        </section>

        <section class="po-bro-page">
          <figure v-if="main" class="po-bro-main">
            <img :src="main.url" :alt="main.title" />
            <figcaption>{{ main.title }}<template v-if="main.ai_generated"> · AI concept visual</template></figcaption>
          </figure>
          <div class="po-bro-text">
            <p class="po-bro-eye">Your home</p>
            <h2>{{ home.type_name || home.code }}</h2>
            <p class="po-bro-lead">{{ [home.code, bedrooms, where].filter(Boolean).join(' · ') }}</p>
            <dl class="po-bro-facts">
              <div v-for="f in facts" :key="f.label"><dt>{{ f.label }}</dt><dd>{{ f.value }}</dd></div>
            </dl>
            <template v-if="sunny.length">
              <p class="po-bro-eye">Sunlight in the living room</p>
              <dl class="po-bro-facts po-bro-three">
                <div v-for="s in sunny" :key="s.label"><dt>{{ s.label }}</dt><dd>{{ s.times }}</dd></div>
              </dl>
              <p class="po-bro-small">Worked out from the sun's path for a sample layout. Clouds, nearby buildings and the other wings are not counted.</p>
            </template>
          </div>
          <footer><span>{{ home.code }}</span><span>{{ status }} on {{ today }}<template v-if="home.sample"> · Sample data</template></span></footer>
        </section>

        <section v-if="inside || rest.length" class="po-bro-page">
          <div class="po-bro-text">
            <p class="po-bro-eye">Look inside</p>
            <h2>{{ inside ? 'The whole home at once' : 'The rooms' }}</h2>
          </div>
          <figure v-if="inside" class="po-bro-inside">
            <img :src="inside.url" :alt="inside.title" />
            <figcaption>{{ inside.title }}<template v-if="inside.ai_generated"> · AI concept visual</template></figcaption>
          </figure>
          <div v-if="rest.length" class="po-bro-rooms" :class="{ 'po-bro-tall': !inside }">
            <figure v-for="p in rest" :key="p.row">
              <img :src="p.url" :alt="p.title" />
              <figcaption>{{ p.title }}<template v-if="p.ai_generated"> · AI concept visual</template></figcaption>
            </figure>
          </div>
          <footer><span>{{ home.code }}</span><span>{{ project.name }}</span></footer>
        </section>

        <section v-for="d in drawings.filter((x) => x !== main)" :key="d.row" class="po-bro-page">
          <div class="po-bro-text">
            <p class="po-bro-eye">Plan</p>
            <h2>{{ d.title }}</h2>
          </div>
          <figure class="po-bro-plan"><img :src="d.url" :alt="d.title" /></figure>
          <footer><span>{{ home.code }}</span><span>{{ project.name }}</span></footer>
        </section>

        <template v-if="page.price">
          <section v-for="(rows, n) in payments" :key="n" class="po-bro-page">
            <div class="po-bro-text">
              <p class="po-bro-eye">{{ n ? 'How it could be paid, continued' : 'Price' }}</p>
              <template v-if="!n">
                <h2 class="po-bro-price">{{ money(page.price.amount) }}</h2>
                <p class="po-bro-lead">The list price on {{ today }}.</p>
              </template>
              <table v-if="rows.length" class="po-keep-table po-bro-pay">
                <thead><tr><th scope="col">Payment</th><th scope="col">When</th><th scope="col">Share</th><th scope="col">Amount</th></tr></thead>
                <tbody>
                  <tr v-for="(r, i) in rows" :key="i">
                    <td>{{ r.label }}</td>
                    <td>{{ r.on_stage ? 'When the stage is done' : day(r.due) }}</td>
                    <td>{{ r.percent }}%</td>
                    <td>{{ money(r.amount) }}</td>
                  </tr>
                </tbody>
              </table>
              <p class="po-bro-small">Dates are as if signed on {{ today }}. This is not an offer; your written quotation is.</p>
            </div>
            <footer><span>{{ home.code }}</span><span>{{ project.name }}</span></footer>
          </section>
        </template>

        <section class="po-bro-page po-bro-cover po-bro-back">
          <img v-if="back" :src="back.url" alt="" class="po-bro-fill" />
          <div class="po-bro-shade" aria-hidden="true" />
          <header><strong>{{ page.business }}</strong><span v-if="back?.ai_generated">AI concept visual</span></header>
          <div class="po-bro-title">
            <h2>Come and see it</h2>
            <p v-if="contact.name || contact.phone">{{ contact.name }}<template v-if="contact.phone"><br />+{{ contact.phone }}</template></p>
            <div v-if="code" class="po-bro-code">
              <img :src="code" alt="Square code that opens this home on a phone" />
              <p><strong>Walk through it on your phone</strong><br />Point the camera here. The page works until {{ day(page.expires_on) }}.</p>
            </div>
            <p class="po-bro-small">Pictures marked “AI concept visual” show the idea of the home, not a photograph of it.<template v-if="home.sample"> The home shown is sample data.</template> Made on {{ today }}.</p>
          </div>
        </section>
      </div>
    </template>
  </div>
</template>
