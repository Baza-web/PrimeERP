<script setup lang="ts">
// The search in the top bar (DECISIONS D48): finds a buyer, a home, a project or a paper, a screen of
// the menu too, and shows what is on record about it before going there.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { call } from 'frappe-ui'
import { activeCompany } from '../companyStore'
import { errorMessage } from '../docActions'
import { mailTo } from '../salesMessages'

const props = defineProps<{ screens: { label: string; to: string; icon: string; first?: boolean; text?: string }[] }>()

interface Row {
  doctype: string
  name: string
  title: string
  about: string
  to: string
  sample: boolean
}
interface Group {
  doctype: string
  heading: string
  more: number
  rows: Row[]
}
interface Card {
  facts: { label: string; value: string }[]
  mobile: string
  email: string
}
const ICON: Record<string, string> = {
  Lead: 'lucide-user-round', Customer: 'lucide-badge-check', 'Property Unit': 'lucide-house', Project: 'lucide-folder-kanban', 'Property Quotation': 'lucide-file-text',
  Reservation: 'lucide-hourglass', 'Sales Agreement': 'lucide-file-signature', 'Sales Agent': 'lucide-user-round-check', Supplier: 'lucide-truck', 'Land Parcel': 'lucide-land-plot',
  Issue: 'lucide-headset', Contract: 'lucide-scale', Employee: 'lucide-users-round',
}
const WITH_CARD = ['Lead', 'Customer', 'Property Unit']

const router = useRouter()
const open = ref(false)
const words = ref('')
const groups = ref<Group[]>([])
const state = ref<'idle' | 'busy' | 'done'>('idle')
const error = ref('')
const at = ref(-1)
const box = ref<HTMLElement | null>(null)
const input = ref<HTMLInputElement | null>(null)
const button = ref<HTMLElement | null>(null)
const mac = /Mac|iPhone|iPad/.test(navigator.userAgent)

const screens = computed(() => {
  const q = words.value.trim().toLowerCase()
  // before anything is typed: the way to a home by budget, bedrooms and view
  return q.length < 2 ? props.screens.filter((s) => s.first) : props.screens.filter((s) => s.label.toLowerCase().includes(q)).slice(0, 4)
})
type Hit = { key: string; row?: Row; to: string }
const hits = computed<Hit[]>(() => [
  ...groups.value.flatMap((g) => g.rows.map((row) => ({ key: `${row.doctype}/${row.name}`, row, to: `/prime-os/${row.to}` }))),
  ...screens.value.map((s) => ({ key: s.to, to: s.to })),
])
const indexOf = (key: string) => hits.value.findIndex((h) => h.key === key)

let asked = 0
let timer = 0
watch([words, activeCompany], ([value], [before]) => {
  window.clearTimeout(timer)
  const mine = ++asked
  at.value = -1
  shown.value = null
  error.value = ''
  // another company was chosen: what was found belongs to the one before
  if (value === before) groups.value = []
  const query = value.trim()
  if (query.length < 2) {
    groups.value = []
    state.value = 'idle'
    return
  }
  state.value = 'busy'
  timer = window.setTimeout(async () => {
    try {
      const got = await call('primeos.prime_os.search.find', { query, company: activeCompany.value || undefined })
      if (mine === asked) {
        // the one marked was of the results before
        at.value = -1
        groups.value = got
      }
    } catch (e) {
      if (mine === asked) {
        groups.value = []
        error.value = errorMessage(e)
      }
    }
    if (mine === asked) state.value = 'done'
  }, 220)
})

// ---- the card of the one looked at
const shown = ref<Row | null>(null)
const card = ref<Card | null>(null)
const cardError = ref('')
let looked = 0
async function look(row: Row) {
  shown.value = row
  card.value = null
  cardError.value = ''
  const mine = ++looked
  try {
    const got = await call('primeos.prime_os.search.card', { doctype: row.doctype, name: row.name })
    if (mine === looked) card.value = got
  } catch (e) {
    if (mine === looked) cardError.value = errorMessage(e)
  }
}
function choose(hit?: Hit) {
  if (!hit) return
  if (hit.row && WITH_CARD.includes(hit.row.doctype)) {
    look(hit.row)
    nextTick(() => box.value?.querySelector<HTMLElement>('.po-seek-back')?.focus())
  } else go(hit.to)
}
function go(to: string) {
  close()
  // asked for again on the screen that is open already: a new time makes it a new address
  router.push(to.includes('?') ? `${to}&t=${Date.now()}` : to)
}
function back() {
  shown.value = null
  nextTick(() => input.value?.focus())
}

function show() {
  open.value = true
  nextTick(() => {
    input.value?.focus()
    input.value?.select()
  })
}
function close(focus = false) {
  open.value = false
  shown.value = null
  if (focus) nextTick(() => button.value?.focus())
}
function keys(e: KeyboardEvent) {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    const n = hits.value.length
    if (n) at.value = (at.value + (e.key === 'ArrowDown' ? 1 : at.value < 0 ? 0 : -1) + n) % n
    nextTick(() => box.value?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' }))
  } else if (e.key === 'Enter') {
    e.preventDefault()
    // an answer still on its way belongs to other words
    if (state.value === 'done' || (state.value === 'idle' && at.value >= 0)) choose(hits.value[Math.max(0, at.value)])
  }
}
/** the search is over the page: Tab stays inside it */
function trap(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.stopPropagation()
    if (shown.value) back()
    else close(true)
  }
  if (e.key !== 'Tab') return
  const all = [...(box.value?.querySelectorAll<HTMLElement>('input, button, a[href]') || [])].filter((el) => el.offsetParent && el.tabIndex >= 0)
  if (!all.length) return
  const edge = e.shiftKey ? all[0] : all[all.length - 1]
  if (document.activeElement === edge) {
    e.preventDefault()
    ;(e.shiftKey ? all[all.length - 1] : all[0]).focus()
  }
}
function shortcut(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    if (open.value) close(true)
    else show()
  }
}
onMounted(() => window.addEventListener('keydown', shortcut))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', shortcut)
  window.clearTimeout(timer)
})
const found = computed(() => (state.value === 'done' ? (hits.value.length ? `${hits.value.length} found` : 'Nothing found') : ''))
</script>

<template>
  <button ref="button" type="button" class="po-seek-open" aria-haspopup="dialog" aria-label="Search" @click="show">
    <span class="lucide-search size-[18px]" aria-hidden="true" /><span class="po-seek-hint">Search<kbd>{{ mac ? '⌘' : 'Ctrl' }} K</kbd></span>
  </button>
  <Teleport to="body">
    <div v-if="open" class="po-seek-shade" @pointerdown.self="close(true)">
      <div ref="box" class="po-seek" role="dialog" aria-modal="true" aria-label="Search" @keydown="trap">
        <div class="po-seek-top">
          <span class="lucide-search size-5 flex-none text-gray-500" aria-hidden="true" />
          <input
            ref="input" v-model="words" type="text" inputmode="search" enterkeyhint="search" autocomplete="off" spellcheck="false" maxlength="80" role="combobox" aria-expanded="true" aria-controls="po-seek-list"
            aria-autocomplete="list" :aria-activedescendant="at >= 0 && !shown ? `po-seek-${at}` : undefined" aria-label="Name, home, phone number or paper" placeholder="Name, home, phone number…" @keydown="keys"
          />
          <button type="button" class="po-seek-x" aria-label="Close search" @click="close(true)"><span class="lucide-x size-5" aria-hidden="true" /></button>
        </div>
        <p class="sr-only" role="status">{{ found }}</p>

        <div v-if="shown" class="po-seek-card">
          <button type="button" class="po-seek-back" @click="back"><span class="lucide-arrow-left size-4" aria-hidden="true" /> Back to the results</button>
          <h2>{{ shown.title }} <span v-if="shown.sample" class="po-pill bg-amber-100 text-amber-900">Sample</span></h2>
          <p v-if="cardError" class="po-alert mt-3" role="alert">{{ cardError }} <button type="button" class="po-link min-h-11" @click="look(shown)">Try again</button></p>
          <p v-else-if="!card" class="mt-3 text-sm text-gray-600">Loading…</p>
          <dl v-else><div v-for="(f, i) in card.facts" :key="i"><dt>{{ f.label }}</dt><dd>{{ f.value }}</dd></div></dl>
          <div class="mt-4 flex flex-wrap gap-2">
            <template v-if="card?.mobile">
              <a class="po-btn min-h-11" :href="`tel:+${card.mobile}`"><span class="lucide-phone size-4" aria-hidden="true" /> Call</a>
              <a class="po-btn min-h-11" :href="`https://wa.me/${card.mobile}`" target="_blank" rel="noopener"><span class="lucide-message-circle size-4" aria-hidden="true" /> WhatsApp</a>
            </template>
            <a v-if="card?.email" class="po-btn min-h-11" :href="mailTo(card.email, '', '')"><span class="lucide-mail size-4" aria-hidden="true" /> Email</a>
            <button type="button" class="po-btn-primary min-h-11" @click="go(`/prime-os/${shown.to}`)">Open <span class="lucide-arrow-right size-4" aria-hidden="true" /></button>
          </div>
        </div>

        <div v-show="!shown" id="po-seek-list" class="po-seek-list" role="listbox" aria-label="Results">
          <p v-if="error" class="po-alert m-3" role="alert">{{ error }}</p>
          <p v-else-if="state === 'idle'" class="po-seek-say">Type a buyer’s name, a home, a phone number, a project or a reservation number.</p>
          <p v-else-if="state === 'busy' && !hits.length" class="po-seek-say">Looking…</p>
          <p v-else-if="!hits.length" class="po-seek-say">Nothing found for “{{ words.trim() }}”{{ activeCompany ? ` in ${activeCompany}` : '' }}. Try fewer letters{{ activeCompany ? ', or all companies' : '' }}.</p>
          <div v-for="g in groups" :key="g.doctype" role="group" :aria-label="g.heading">
            <h3 aria-hidden="true">{{ g.heading }}</h3>
            <button
              v-for="row in g.rows" :id="`po-seek-${indexOf(`${row.doctype}/${row.name}`)}`" :key="row.name" type="button" role="option" tabindex="-1" class="po-seek-row"
              :aria-selected="at === indexOf(`${row.doctype}/${row.name}`)" @click="choose({ key: '', row, to: `/prime-os/${row.to}` })"
            >
              <span :class="ICON[row.doctype]" class="po-seek-icon" aria-hidden="true" />
              <span class="min-w-0 flex-1"><strong>{{ row.title }}</strong><small v-if="row.about">{{ row.about }}</small></span>
              <span v-if="row.sample" class="po-pill bg-amber-100 text-amber-900">Sample</span>
            </button>
            <p v-if="g.more" class="po-seek-more">{{ g.more }} more. Type a little more to narrow it down.</p>
          </div>
          <div v-if="screens.length" role="group" aria-label="Screens">
            <h3 aria-hidden="true">{{ state === 'idle' ? 'Go to' : 'Screens' }}</h3>
            <button v-for="s in screens" :id="`po-seek-${indexOf(s.to)}`" :key="s.to" type="button" role="option" tabindex="-1" class="po-seek-row" :aria-selected="at === indexOf(s.to)" @click="go(s.to)">
              <span :class="s.icon" class="po-seek-icon" aria-hidden="true" /><span class="min-w-0 flex-1"><strong>{{ s.label }}</strong><small v-if="s.text">{{ s.text }}</small></span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>
