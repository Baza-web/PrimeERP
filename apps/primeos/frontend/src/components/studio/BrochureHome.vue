<script setup lang="ts">
// The brochure's pages about one home: its rooms, its drawings, and its price where it was chosen.
import { computed, toRef } from 'vue'
import { day, useBuyerPage, type BuyerPage, type Instalment } from './buyerPage'
import LevelPlan from './LevelPlan.vue'
import { clock, mainRoom, sunDay } from './sun'

const props = defineProps<{ page: BuyerPage; today: string }>()
const { home, project, ofHome, money, bedrooms, where, status, facts, light, onPlate, levelHomes } = useBuyerPage(toRef(props, 'page'))
const photos = computed(() => ofHome('Photo'))
const cutaway = computed(() => ofHome('Cutaway')[0] || null)
// a drawing kept as a PDF cannot be laid on the page
const drawings = computed(() => ofHome('Plan').filter((d) => !/\.pdf($|\?)/i.test(d.url)))
const main = computed(() => photos.value[0] || cutaway.value || drawings.value[0] || null)
const rest = computed(() => photos.value.slice(1, 5))
const inside = computed(() => (cutaway.value && main.value !== cutaway.value ? cutaway.value : null))

/** The sun in the living room (on the balcony side, where the rooms are not measured) through the year: a printed page is read on another day than today. */
const sunny = computed(() => {
  const ready = light.ready
  if (!ready || !ready.rooms.length) return []
  const year = light.days[0].key.slice(0, 4)
  return [['20 March', '03-20'], ['21 June', '06-21'], ['21 December', '12-21']].map(([label, date]) => {
    const times = sunDay(ready.real ? null : ready.home, `${year}-${date}`, ready.site, ready.faces).rooms
    const at = mainRoom(times)?.times || []
    return { label, times: at.map(([a, b]) => `${clock(a)} to ${clock(b)}`).join(' and ') || 'Daylight, no direct sun' }
  })
})

// a long plan goes on to another page rather than off the foot of this one
const FIRST = 22
const MORE = 26
/** lines a row takes: a long name goes on to a second one */
const lines = (r: Instalment) => Math.ceil(Math.max(1, r.label.length) / 38)
const payments = computed(() => {
  const rows = props.page.price?.plan?.rows || []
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
</script>

<template>
    <section class="po-bro-page">
      <figure v-if="main" class="po-bro-main">
        <img :src="main.url" :alt="main.title" />
        <figcaption>{{ main.title }}<template v-if="main.ai_generated"> · AI concept visual</template></figcaption>
      </figure>
      <div class="po-bro-text">
        <p class="po-bro-eye">{{ page.qr ? 'The home' : 'Your home' }}</p>
        <h2>{{ home.type_name || home.code }}</h2>
        <p class="po-bro-lead">{{ [home.code, bedrooms, where].filter(Boolean).join(' · ') }}</p>
        <dl class="po-bro-facts">
          <div v-for="f in facts" :key="f.label"><dt>{{ f.label }}</dt><dd>{{ f.value }}</dd></div>
        </dl>
        <p v-if="home.features?.length" class="po-bro-small">It has: {{ home.features.join(', ') }}.</p>
        <template v-if="sunny.length">
          <p class="po-bro-eye">{{ onPlate ? 'Sunlight on the balcony side' : 'Sunlight in the living room' }}</p>
          <dl class="po-bro-facts po-bro-three">
            <div v-for="s in sunny" :key="s.label"><dt>{{ s.label }}</dt><dd>{{ s.times }}</dd></div>
          </dl>
          <p class="po-bro-small">{{ onPlate ? 'Worked out from the sun\'s path and the way the home stands. Clouds, nearby buildings and the rest of the building are not counted.' : 'Worked out from the sun\'s path for a sample layout. Clouds, nearby buildings and the other wings are not counted.' }}</p>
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
      <div v-if="onPlate && d === drawings[0]" class="po-bro-where">
        <LevelPlan :homes="levelHomes" :structure="onPlate.structure" :up="onPlate.up" :mark="onPlate.position" />
        <p>Where the home is on its floor. Some homes are the mirror of the plan shown.</p>
      </div>
      <footer><span>{{ home.code }}</span><span>{{ project.name }}</span></footer>
    </section>

    <template v-if="page.price">
      <section v-for="(rows, n) in payments" :key="n" class="po-bro-page">
        <div class="po-bro-text">
          <p class="po-bro-eye">{{ n ? `How ${home.code} could be paid, continued` : `Price of ${home.code}` }}</p>
          <template v-if="!n">
            <h2 class="po-bro-price">{{ money(page.price.amount) }}</h2>
            <p class="po-bro-lead">{{ page.price.demo ? `A demo price on ${today}, not the price of this home.` : `The list price on ${today}.` }}</p>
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
</template>
