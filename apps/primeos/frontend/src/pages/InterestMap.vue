<script setup lang="ts">
// Which homes buyers look at, love and ask for, on the face of each tower (DECISIONS D61). Every number
// is buyers, not clicks. The example is made up on this device, says so, and is kept nowhere.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { call } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import { activeCompany } from '../companyStore'
import { errorMessage } from '../docActions'
import { example, faces, forSale, kinds, shade, SIGNS, steps, type Home, type Sign } from '../interestMap'

const route = useRoute()
const projects = ref<{ name: string; project_name: string }[]>([])
const project = ref('')
const PERIODS = [{ is: 7, label: '7 days' }, { is: 30, label: '30 days' }, { is: 90, label: '3 months' }, { is: 0, label: 'All time' }]
const days = ref(30)
const sign = ref<Sign>('all')
const onlyFree = ref(false)
const asList = ref(false)
const data = ref<{ project: string; project_name: string; homes: Home[]; buyers: number; sample: boolean; scans: number } | null>(null)
const showing = ref(false)
const error = ref('')
const loading = ref(true)

async function loadProjects() {
  error.value = ''
  loading.value = true
  try {
    projects.value = await call('primeos.sales_pipeline.answers.projects', { company: activeCompany.value || undefined })
    const wanted = String(route.query.project || '')
    if (!projects.value.some((p) => p.name === project.value)) project.value = projects.value.find((p) => p.name === wanted)?.name || projects.value[0]?.name || ''
    if (project.value) await load()
    else data.value = null
  } catch (e) {
    error.value = errorMessage(e)
  }
  loading.value = false
}
let asked = 0
async function load() {
  if (!project.value) return
  const mine = ++asked
  loading.value = true
  error.value = ''
  try {
    const got: any = await call('primeos.property.interest.report', { project: project.value, days: days.value })
    if (mine !== asked) return
    data.value = got
    if (got.buyers) showing.value = false
  } catch (e) {
    if (mine === asked) error.value = errorMessage(e)
  }
  if (mine === asked) loading.value = false
}
watch(activeCompany, loadProjects, { immediate: true })
watch([project, days], () => {
  picked.value = null
  load()
})

const homes = computed(() => (data.value ? (showing.value ? example(data.value.homes) : data.value.homes) : []))
const towers = computed(() => faces(homes.value))
const most = computed(() => Math.max(0, ...homes.value.map((h) => h[sign.value])))
const scale = computed(() => steps(most.value))
const signed = computed(() => SIGNS.find((s) => s.is === sign.value)!)
const shown = (h: Home) => !onlyFree.value || forSale(h)
const ranked = computed(() => homes.value.filter((h) => h[sign.value] && shown(h)).sort((a, b) => b[sign.value] - a[sign.value] || b.all - a.all || b.loved - a.loved))
const LONGEST = 40
const whole = ref(false)
/** what a sales manager can act on: loved by several, and still there to sell */
const chances = computed(() => homes.value.filter((h) => forSale(h) && h.loved > 0).sort((a, b) => b.loved - a.loved || b.all - a.all).slice(0, 5))
const looked = computed(() => homes.value.filter((h) => h.all).length)
const nobody = computed(() => !!data.value && !data.value.buyers && !showing.value)

type By = 'type' | 'bedrooms' | 'view' | 'floors'
const BY: { is: By; label: string }[] = [{ is: 'type', label: 'Home type' }, { is: 'bedrooms', label: 'Bedrooms' }, { is: 'view', label: 'View' }, { is: 'floors', label: 'Floors' }]
const by = ref<By>('bedrooms')
const groups = computed(() => kinds(homes.value, sign.value, by.value).filter((k) => k.interest || k.free))
const widest = computed(() => Math.max(1, ...groups.value.flatMap((k) => [k.share, k.stock])))

const floorName = (f: number | null) => (f === null ? '' : f === 0 ? 'G' : String(f))
const buyers = (n: number) => `${n} buyer${n === 1 ? '' : 's'}`
const label = (h: Home) => `${h.code}${h.type ? `, ${h.type}` : ''}${h.floor === null ? '' : `, level ${floorName(h.floor)}`}, ${h.status}: ${h[sign.value] ? `${buyers(h[sign.value])} ${signed.value.said}` : 'no interest yet'}`

// ---- one home
const picked = ref<Home | null>(null)
const people = ref<{ rows: { buyer: string; person: string; lead: string | null; signs: Sign[]; last: string | null }[]; hidden: number } | null>(null)
const peopleError = ref('')
const panel = ref<HTMLElement | null>(null)
let from: HTMLElement | null = null
async function pick(h: Home, e?: Event) {
  from = (e?.currentTarget as HTMLElement) || null
  picked.value = h
  tip.value = null
  people.value = null
  peopleError.value = ''
  await nextTick()
  panel.value?.focus({ preventScroll: true })
  if (window.innerWidth >= 1024) panel.value?.scrollIntoView({ block: 'nearest' })
  if (showing.value || !h.all) return
  try {
    const got: any = await call('primeos.property.interest.who', { property_unit: h.name, days: days.value })
    if (picked.value?.name === h.name) people.value = got
  } catch (err) {
    if (picked.value?.name === h.name) peopleError.value = errorMessage(err)
  }
}
function close() {
  picked.value = null
  from?.focus({ preventScroll: true })
  tip.value = null
}
const word = (s: Sign) => SIGNS.find((x) => x.is === s)!.label
const day = (v: string) => new Date(`${v.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })

// ---- what is under the pointer
const tip = ref<{ home: Home; x: number; y: number } | null>(null)
function over(h: Home, e: Event) {
  // a finger opens the home itself; the label is for a mouse, or for the keyboard
  if (e.type === 'focus' ? !(e.currentTarget as HTMLElement).matches(':focus-visible') : !window.matchMedia('(hover: hover)').matches) return
  const at = (e.currentTarget as HTMLElement).getBoundingClientRect()
  tip.value = { home: h, x: Math.min(Math.max(at.left + at.width / 2, 110), window.innerWidth - 110), y: at.top }
}
const noTip = () => void (tip.value = null)
onMounted(() => document.addEventListener('scroll', noTip, true))
onBeforeUnmount(() => document.removeEventListener('scroll', noTip, true))
// one stop for the keyboard in each tower; the arrows go from home to home
const stops = ref<Record<string, string>>({})
const stopOf = (t: { tower: string; floors: { cells: { home: Home }[] }[] }) => stops.value[t.tower] || t.floors[0]?.cells[0]?.home.name
function move(e: KeyboardEvent, tower: string) {
  const step = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] }[e.key]
  const face = towers.value.find((t) => t.tower === tower)
  if (!step || !face) return
  e.preventDefault()
  const name = (e.target as HTMLElement).dataset.home
  const row = face.floors.findIndex((f) => f.cells.some((c) => c.home.name === name))
  if (row < 0) return
  const cells = face.floors[row].cells
  const at = cells.findIndex((c) => c.home.name === name)
  const to = step[0]
    ? face.floors[row + step[0]]?.cells.reduce((best, c) => (Math.abs(c.from - cells[at].from) < Math.abs(best.from - cells[at].from) ? c : best))
    : cells[at + step[1]]
  if (!to) return
  stops.value = { ...stops.value, [tower]: to.home.name }
  document.querySelector<HTMLElement>(`[data-home="${CSS.escape(to.home.name)}"]`)?.focus()
}
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div><h1 class="po-page-title">Interest map</h1>
        <p class="po-page-sub">The homes buyers look at, love and ask for. Each buyer counts once.</p></div>
    </div>

    <div class="po-im-filters">
      <label v-if="projects.length > 1" class="po-im-project"><span class="sr-only">Project</span><select v-model="project" class="po-input"><option v-for="p in projects" :key="p.name" :value="p.name">{{ p.project_name }}</option></select></label>
      <div class="po-seg" role="group" aria-label="Period"><button v-for="p in PERIODS" :key="p.is" type="button" :aria-pressed="days === p.is" @click="days = p.is">{{ p.label }}</button></div>
      <div class="po-im-signs" role="group" aria-label="What to show"><button v-for="s in SIGNS" :key="s.is" type="button" class="po-chip" :aria-pressed="sign === s.is" @click="sign = s.is">{{ s.label }}</button></div>
    </div>

    <div v-if="error" class="po-alert" role="alert">{{ error }} <button type="button" class="po-link" @click="project ? load() : loadProjects()">Try again</button></div>
    <p v-else-if="!data && loading" class="po-card p-6 text-gray-600">Loading…</p>
    <div v-else-if="!data" class="po-card po-empty"><p class="font-semibold text-gray-900">No project with homes yet</p><router-link to="/prime-os/studio" class="po-btn-primary mt-3">Open the Studio</router-link></div>
    <template v-else>
      <p v-if="showing" class="po-im-example" role="status"><strong>Example, not real buyers.</strong> The homes are real, the numbers are made up. <button type="button" class="po-link min-h-11" @click="showing = false; picked = null">Back to the real map</button></p>
      <div v-if="nobody" class="po-card po-empty po-im-none">
        <p class="font-semibold text-gray-900">{{ days ? 'No buyer has shown interest in this period' : 'No buyer has shown interest yet' }}</p>
        <p>The map fills by itself when you send buyers their private page, hold meetings with the guide, and book visits.</p>
        <div class="mt-3 flex flex-wrap justify-center gap-2"><router-link to="/prime-os/studio" class="po-btn-primary min-h-11">Send a buyer a home</router-link><button type="button" class="po-btn min-h-11" @click="showing = true">Show an example</button></div>
      </div>

      <template v-else>
        <div class="po-im-tiles">
          <div v-if="!showing"><strong>{{ data.buyers }}</strong><span>{{ data.buyers === 1 ? 'buyer' : 'buyers' }} showed interest</span></div>
          <div><strong>{{ looked }}</strong><span>of {{ homes.length }} homes caught their eye</span></div>
          <div><strong>{{ chances.length ? chances[0].code : '—' }}</strong><span>loved most and still for sale</span></div>
          <div v-if="data.scans"><strong>{{ data.scans }}</strong><span>looks at printed codes, by people we do not know</span></div>
        </div>
        <span v-if="data.sample && !showing" class="po-demo">Includes sample data</span>

        <div class="po-im-body">
          <section class="po-card po-im-map" aria-label="Homes">
            <div class="po-im-bar">
              <div v-if="scale.length" class="po-im-legend"><b>{{ signed.label }}, buyers:</b><span><i data-shade="0" /> none</span>
                <span v-for="s in scale" :key="s.from"><i :data-shade="shade(s.from, scale)" /> {{ s.from === s.to ? s.from : `${s.from}–${s.to}` }}</span><em v-if="showing" class="po-demo">Example, not real buyers</em></div>
              <p v-else class="text-sm font-semibold text-gray-700">Nobody {{ signed.said }} in this period.</p>
              <div class="flex flex-wrap items-center gap-2">
                <button type="button" class="po-chip" :aria-pressed="onlyFree" @click="onlyFree = !onlyFree">Only homes for sale</button>
                <div class="po-seg" role="group" aria-label="Show as"><button type="button" :aria-pressed="!asList" @click="asList = false">Map</button><button type="button" :aria-pressed="asList" @click="asList = true">List</button></div>
              </div>
            </div>

            <div v-if="!asList" class="po-im-towers" @mouseleave="tip = null">
              <div v-for="t in towers" :key="t.tower" class="po-im-tower" :style="{ flexGrow: t.columns }">
                <h2>{{ t.tower || data.project_name }}</h2>
                <div class="po-im-scroll" @scroll="tip = null">
                  <div class="po-im-face" role="group" :aria-label="`${t.tower || data.project_name}. Use the arrow keys to go from home to home.`" :style="{ '--cols': t.columns }" @keydown="move($event, t.tower)">
                    <div v-for="f in t.floors" :key="String(f.floor)" class="po-im-floor">
                      <span class="po-im-level">{{ floorName(f.floor) }}</span>
                      <button v-for="c in f.cells" :key="c.home.name" type="button" :data-home="c.home.name" :data-shade="shade(c.home[sign], scale)" :data-off="!shown(c.home) || undefined" :aria-label="label(c.home)" :aria-pressed="picked?.name === c.home.name"
                        :tabindex="stopOf(t) === c.home.name ? 0 : -1" :style="{ gridColumn: `${c.from + 1} / span ${c.span}` }" @click="pick(c.home, $event)" @mouseenter="over(c.home, $event)" @focus="over(c.home, $event)" @blur="tip = null" />
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <div v-else class="overflow-x-auto">
              <p v-if="!ranked.length" class="p-4 text-gray-700">No home to list.</p>
              <table v-else class="po-table po-im-table"><thead><tr><th>Home</th><th>Type</th><th>Level</th><th v-for="s in SIGNS" :key="s.is" class="text-right">{{ s.label }}</th></tr></thead>
                <tbody><tr v-for="h in whole ? ranked : ranked.slice(0, LONGEST)" :key="h.name"><td><button type="button" class="po-link font-semibold" @click="pick(h, $event)">{{ h.code }}</button> <span v-if="!forSale(h)" class="text-xs text-gray-600">{{ h.status }}</span></td><td>{{ h.type || '—' }}</td><td>{{ floorName(h.floor) }}</td><td v-for="s in SIGNS" :key="s.is" class="text-right tabular-nums" :class="{ 'font-bold': s.is === sign, 'po-im-nil': !h[s.is] }">{{ h[s.is] || '–' }}</td></tr></tbody></table>
              <button v-if="ranked.length > LONGEST" type="button" class="po-btn m-3 min-h-11" @click="whole = !whole">{{ whole ? 'Show fewer' : `Show all ${ranked.length}` }}</button>
            </div>
          </section>

          <aside v-if="picked" ref="panel" class="po-card po-im-home" tabindex="-1" :aria-label="`Home ${picked.code}`" @keydown.esc="close">
            <button type="button" class="po-im-close" aria-label="Close" @click="close"><span class="lucide-x size-5" aria-hidden="true" /></button>
            <h2>{{ picked.code }}</h2>
            <p class="text-gray-700">{{ [picked.type, picked.bedrooms ? `${picked.bedrooms} bed` : '', picked.floor === null ? '' : `Level ${floorName(picked.floor)}`, picked.view].filter(Boolean).join(' · ') }}</p>
            <p class="mt-1 font-semibold" :class="forSale(picked) ? 'text-emerald-700' : 'text-gray-700'">{{ picked.status }}<span v-if="picked.demo_status" class="po-demo ml-2">Demo status</span></p>
            <dl><div v-for="s in SIGNS.slice(1)" :key="s.is"><dt>{{ s.label }}</dt><dd>{{ picked[s.is] }}</dd></div><div v-if="picked.scans"><dt>Looks at its printed code</dt><dd>{{ picked.scans }}</dd></div></dl>
            <p v-if="showing" class="text-sm text-gray-600">In the real map, the buyers are named here.</p>
            <p v-else-if="peopleError" class="text-sm font-semibold text-red-700" role="alert">{{ peopleError }}</p>
            <template v-else-if="people">
              <ul v-if="people.rows.length"><li v-for="(p, i) in people.rows" :key="i"><strong>{{ p.buyer }}</strong><small v-if="p.last">{{ day(p.last) }}</small><p>{{ p.signs.map(word).join(', ') }}{{ p.person ? `. With ${p.person}` : '' }}</p></li></ul>
              <p v-if="people.hidden" class="text-sm text-gray-600">{{ buyers(people.hidden) }} of colleagues you do not see.</p>
            </template>
            <p v-else-if="!picked.all" class="text-gray-700">No buyer has shown interest in this home {{ days ? 'in this period' : 'yet' }}.</p>
            <p v-else class="text-gray-600">Loading…</p>
            <router-link :to="{ path: '/prime-os/studio', query: { project: data.project, home: picked.name } }" class="po-btn-primary mt-3 min-h-11">Open in the Studio</router-link>
          </aside>
        </div>

        <div class="po-im-two">
          <section class="po-card p-4 sm:p-5">
            <h2 class="po-section-title">What buyers want, and what you have</h2>
            <div class="po-im-signs mb-3" role="group" aria-label="Group by"><button v-for="b in BY" :key="b.is" type="button" class="po-chip" :aria-pressed="by === b.is" @click="by = b.is">{{ b.label }}</button></div>
            <p class="po-im-key"><span><i /> Share of the interest</span><span><i class="is-stock" /> Share of the homes for sale</span></p>
            <ul class="po-im-kinds"><li v-for="k in groups" :key="k.label">
              <strong>{{ k.label }}</strong>
              <div :title="`${k.label}: ${k.share}% of the interest`"><i :style="{ '--w': k.share / widest }" /><span>{{ k.share }}%</span></div>
              <div :title="`${k.label}: ${k.free} homes for sale, ${k.stock}% of them all`"><i class="is-stock" :style="{ '--w': k.stock / widest }" /><span>{{ k.stock }}% <small>({{ k.free }} home{{ k.free === 1 ? '' : 's' }})</small></span></div>
            </li></ul>
          </section>
          <section class="po-card p-4 sm:p-5">
            <h2 class="po-section-title">Loved and still for sale</h2>
            <p v-if="!chances.length" class="text-gray-700">No home for sale has a heart yet.</p>
            <ol v-else class="po-im-chances"><li v-for="h in chances" :key="h.name"><button type="button" @click="pick(h, $event)"><strong>{{ h.code }}</strong><span>{{ [h.type, h.floor === null ? '' : `Level ${floorName(h.floor)}`, h.view].filter(Boolean).join(' · ') }}</span></button><b>{{ buyers(h.loved) }}</b></li></ol>
          </section>
        </div>
      </template>
    </template>
    <div v-if="tip" class="po-im-tip" :style="{ left: `${tip.x}px`, top: `${tip.y}px` }" aria-hidden="true"><strong>{{ tip.home.code }}</strong> {{ tip.home.type }}<br>{{ tip.home[sign] ? `${buyers(tip.home[sign])} ${signed.said}` : 'No interest yet' }}<br>{{ tip.home.status }}</div>
  </AppShell>
</template>
