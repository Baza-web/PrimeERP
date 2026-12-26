<script setup lang="ts">
// A project's public page and the adverts that lead to it (DECISIONS D66): open or close the page, make a
// link and QR code for each advert, and see what each one brought, from the click to the sale.
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { call, Dialog, toast } from 'frappe-ui'
import AppShell from '../components/AppShell.vue'
import DialogActions from '../components/DialogActions.vue'
import LinkField from '../components/LinkField.vue'
import { activeCompany } from '../companyStore'
import { errorMessage } from '../docActions'
import { saveQr } from '../qrImage'

interface Link { name: string; title: string; kind: string; channel: string; spent: number; archived: boolean; opens: number; plain: boolean; path: string | null; address: string | null; leads: number; viewings: number; reserved: number; sold: number; value: number }
interface Board {
  page: { project: string; on: boolean; path: string | null; address: string | null; search: boolean; phone: string; whatsapp: string; enquiries_to: string | null; enquiries_name: string; hidden: boolean; sample: boolean; may_change: boolean }
  rows: Link[]; totals: Record<string, number>; currency: string; put_away: number; may_add: boolean
}
const KINDS = ['Advert', 'Post', 'Print', 'Event']
const CHANNELS = ['Facebook', 'Instagram', 'TikTok', 'YouTube', 'LinkedIn', 'Google', 'WhatsApp', 'Email', 'Newspaper', 'Billboard', 'Leaflet', 'Exhibition', 'Website', 'Other']
const STEPS = [
  { is: 'opens', label: 'Opened' }, { is: 'leads', label: 'Enquiries' }, { is: 'viewings', label: 'Viewings' }, { is: 'reserved', label: 'Reserved' }, { is: 'sold', label: 'Sold' },
] as const

const route = useRoute()
const projects = ref<{ name: string; project_name: string }[]>([])
const project = ref('')
const board = ref<Board | null>(null)
const error = ref('')
const loading = ref(true)
const withArchived = ref(false)

async function loadProjects() {
  error.value = ''
  loading.value = true
  try {
    projects.value = await call('primeos.sales_pipeline.answers.projects', { company: activeCompany.value || undefined })
    const wanted = String(route.query.project || '')
    if (!projects.value.some((p) => p.name === project.value)) project.value = projects.value.find((p) => p.name === wanted)?.name || projects.value[0]?.name || ''
    if (project.value) await load()
    else board.value = null
  } catch (e) {
    error.value = errorMessage(e)
  }
  loading.value = false
}
let asked = 0
async function load() {
  const mine = ++asked
  try {
    const got: any = await call('primeos.sales_pipeline.marketing.board', { project: project.value, archived: withArchived.value ? 1 : 0 })
    if (mine === asked) (board.value = got), (error.value = '')
  } catch (e) {
    if (mine === asked) error.value = errorMessage(e)
  }
}
watch(activeCompany, loadProjects, { immediate: true })
watch(withArchived, () => project.value && load())
watch(project, () => {
  // what is on the screen is always the chosen project's: its buttons change that one
  board.value = null
  if (project.value) load()
})

const projectName = computed(() => projects.value.find((p) => p.name === project.value)?.project_name || '')
const page = computed(() => board.value?.page || null)
const totals = computed(() => STEPS.map((s) => ({ ...s, n: board.value?.totals[s.is] || 0 })))
const nothing = computed(() => totals.value.every((t) => !t.n))
const whole = (v: number) => Number(v || 0).toLocaleString('en-US', { maximumFractionDigits: 0 })
const money = (v: number) => `${board.value?.currency || ''} ${whole(v)}`.trim()
const where = (r: Link) => (r.plain ? 'Typed the address, or found it another way' : [r.kind, r.channel].filter(Boolean).join(', '))

// ---- the page itself ------------------------------------------------------------------------------------
const busy = ref(false)
async function change(values: Record<string, unknown>, said?: string) {
  busy.value = true
  let ok = false
  try {
    await call('primeos.property.public_page.save_settings', { project: project.value, ...values })
    await load()
    if (said) toast.success(said)
    ok = true
  } catch (e) {
    toast.error(errorMessage(e))
  }
  busy.value = false
  return ok
}
const contact = reactive({ open: false, phone: '', whatsapp: '', to: null as string | null, search: false })
function editContact() {
  Object.assign(contact, { open: true, phone: page.value!.phone, whatsapp: page.value!.whatsapp ? `+${page.value!.whatsapp}` : '', to: page.value!.enquiries_to, search: page.value!.search })
}
async function saveContact() {
  if (await change({ phone: contact.phone, whatsapp: contact.whatsapp, enquiries_to: contact.to || '', search: contact.search ? 1 : 0 }, 'Saved.')) contact.open = false
}
async function copy(address: string | null) {
  if (!address) return
  try {
    await navigator.clipboard.writeText(address)
    toast.success('Link copied.')
  } catch {
    window.prompt('Copy this link', address)
  }
}

// ---- a link -----------------------------------------------------------------------------------------------
const form = reactive({ open: false, name: '', title: '', kind: 'Advert', channel: 'Facebook', spent: null as number | null, busy: false, error: '' })
function edit(r?: Link) {
  Object.assign(form, { open: true, busy: false, error: '', name: r?.name || '', title: r?.title || '', kind: r?.kind || 'Advert', channel: r ? r.channel : 'Facebook', spent: r?.spent || null })
}
async function save() {
  form.busy = true
  form.error = ''
  try {
    const got: any = await call('primeos.sales_pipeline.marketing.save', { project: project.value, name: form.name || null, title: form.title, kind: form.kind, channel: form.channel, spent: form.spent || 0 })
    const fresh = !form.name
    form.open = false
    await load()
    const made = board.value?.rows.find((r) => r.name === got.name)
    if (fresh && made) showCode(made)
    else toast.success('Saved.')
  } catch (e) {
    form.error = errorMessage(e)
  }
  form.busy = false
}
async function putAway(r: Link) {
  try {
    await call('primeos.sales_pipeline.marketing.save', { name: r.name, archived: r.archived ? 0 : 1 })
    form.open = false
    await load()
    toast.success(r.archived ? 'Back on the list.' : 'Put away. Its link still works and still counts.')
  } catch (e) {
    toast.error(errorMessage(e))
  }
}
const edited = computed(() => board.value?.rows.find((r) => r.name === form.name) || null)
const code = ref<{ open: boolean; title: string; address: string; svg: string }>({ open: false, title: '', address: '', svg: '' })
async function showCode(r: Link) {
  try {
    const got: any = await call('primeos.sales_pipeline.marketing.code', { name: r.name })
    code.value = { ...got, open: true }
  } catch (e) {
    toast.error(errorMessage(e))
  }
}
const share = (address: string) => `https://wa.me/?text=${encodeURIComponent(`${projectName.value}: see the film, the homes and the views.\n${address}`)}`
</script>

<template>
  <AppShell>
    <div class="po-page-head">
      <div><h1 class="po-page-title">Marketing</h1><p class="po-page-sub">The public page of your project, and what each advert brings.</p></div>
      <button v-if="board?.may_add && page?.on" type="button" class="po-btn-primary min-h-11" @click="edit()"><span class="lucide-plus size-4" aria-hidden="true" /> New advert link</button>
    </div>
    <label v-if="projects.length > 1" class="po-im-project mb-4 block"><span class="sr-only">Project</span><select v-model="project" class="po-input"><option v-for="p in projects" :key="p.name" :value="p.name">{{ p.project_name }}</option></select></label>

    <div v-if="error" class="po-alert" role="alert">{{ error }} <button type="button" class="po-link" @click="project ? load() : loadProjects()">Try again</button></div>
    <p v-else-if="!board && loading" class="po-card p-6 text-gray-600">Loading…</p>
    <div v-else-if="!board || !page" class="po-card po-empty"><p class="font-semibold text-gray-900">No project yet</p><router-link to="/prime-os/studio" class="po-btn-primary mt-3">Open the Studio</router-link></div>
    <template v-else>
      <section class="po-card po-mk-page">
        <div class="min-w-0">
          <h2>{{ projectName }} public page <span class="po-pill" :class="page.on ? 'bg-emerald-100 text-emerald-800' : 'bg-gray-100 text-gray-700'">{{ page.on ? 'Open' : 'Closed' }}</span></h2>
          <p v-if="page.on" class="po-mk-address"><a :href="page.path!" target="_blank" rel="noopener">{{ page.address }}</a></p>
          <p v-else class="text-gray-700">The film, the building, the homes and the views, with a form to book a viewing. It never shows a price, nor which homes are sold.</p>
          <p v-if="page.on" class="po-mk-facts">
            <span>{{ page.phone ? `Phone ${page.phone}` : 'No phone number' }}</span><span>{{ page.whatsapp ? `WhatsApp +${page.whatsapp}` : 'No WhatsApp number yet' }}</span>
            <span>Enquiries go to {{ page.enquiries_name || 'the sales managers' }}</span><span>{{ page.search ? 'Google may list it' : 'Not on Google' }}</span>
          </p>
          <p v-if="page.hidden" class="mt-2 font-semibold text-amber-800">This project is hidden, so its page cannot open.</p>
        </div>
        <div class="po-mk-does">
          <template v-if="page.on">
            <a :href="page.path!" target="_blank" rel="noopener" class="po-btn-primary min-h-11"><span class="lucide-external-link size-4" aria-hidden="true" /> See the page</a>
            <button type="button" class="po-btn min-h-11" @click="copy(page.address)"><span class="lucide-copy size-4" aria-hidden="true" /> Copy its link</button>
            <button v-if="page.may_change" type="button" class="po-btn min-h-11" @click="editContact"><span class="lucide-settings-2 size-4" aria-hidden="true" /> Contact and settings</button>
            <button v-if="page.may_change" type="button" class="po-link min-h-11" :disabled="busy" @click="change({ on: 0 }, 'The page is closed.')">Close the page</button>
          </template>
          <button v-else-if="page.may_change" type="button" class="po-btn-primary min-h-11" :disabled="busy || page.hidden" @click="change({ on: 1 }, 'The page is open.')">Open the page</button>
          <p v-else class="text-gray-700">A sales manager can open it.</p>
        </div>
      </section>

      <template v-if="page.on || board.rows.length">
        <div class="po-mk-steps" aria-label="From the click to the sale">
          <div v-for="(t, i) in totals" :key="t.is"><strong>{{ whole(t.n) }}</strong><span>{{ t.label }}</span><i v-if="i" class="lucide-chevron-right size-5" aria-hidden="true" /></div>
        </div>
        <section class="po-card overflow-x-auto">
          <table class="po-table po-mk-table">
            <thead><tr><th>Where they came from</th><th v-for="s in STEPS" :key="s.is" class="text-right">{{ s.label }}</th><th class="text-right">Spent</th><th class="text-right">For each enquiry</th><th><span class="sr-only">Actions</span></th></tr></thead>
            <tbody>
              <tr v-for="r in board.rows" :key="r.name" :class="{ 'opacity-70': r.archived }">
                <td><div><strong>{{ r.title }}</strong><small>{{ where(r) }}<template v-if="r.archived">, put away</template></small></div></td>
                <td v-for="s in STEPS" :key="s.is" class="text-right tabular-nums">{{ whole(r[s.is]) }}</td>
                <td class="text-right tabular-nums">{{ r.spent ? money(r.spent) : '–' }}</td>
                <td class="text-right tabular-nums">{{ r.spent && r.leads ? money(r.spent / r.leads) : '–' }}</td>
                <td data-label=""><div class="po-mk-acts">
                  <button type="button" :aria-label="`Copy the link of ${r.title}`" title="Copy the link" @click="copy(r.address)"><span class="lucide-copy size-4.5" aria-hidden="true" /></button>
                  <button type="button" :aria-label="`QR code of ${r.title}`" title="QR code" @click="showCode(r)"><span class="lucide-qr-code size-4.5" aria-hidden="true" /></button>
                  <button v-if="!r.plain && board.may_add" type="button" :aria-label="`Change ${r.title}`" title="Change" @click="edit(r)"><span class="lucide-pencil size-4.5" aria-hidden="true" /></button>
                </div></td>
              </tr>
            </tbody>
          </table>
        </section>
        <p v-if="nothing" class="mt-3 text-gray-700">Nobody has come yet. Make a link for each advert and put it in the advert: from then on, everybody who comes is counted here.</p>
        <p class="po-mk-foot">Each buyer counts once, for the first advert that brought them. Somebody you already knew is not counted for an advert. A viewing counts once you have agreed it.
          <button v-if="board.put_away" type="button" class="po-link min-h-11" @click="withArchived = !withArchived">{{ withArchived ? 'Hide those put away' : `Show ${board.put_away} put away` }}</button></p>
      </template>
    </template>

    <Dialog v-model="form.open" :title="form.name ? 'Change the link' : 'New advert link'">
      <template #actions><DialogActions :confirm-label="form.name ? 'Save' : 'Make the link'" :busy="form.busy" :disabled="!form.title.trim()" @cancel="form.open = false" @confirm="save" /></template>
      <template #default>
        <div class="grid gap-4">
          <div><label class="po-label" for="mk-title">Its name, for you to know it by</label><input id="mk-title" v-model="form.title" class="po-input" maxlength="100" placeholder="Sunset film, January" /></div>
          <div class="grid gap-4 sm:grid-cols-2">
            <div><label class="po-label" for="mk-channel">Where people see it</label><select id="mk-channel" v-model="form.channel" class="po-input"><option v-for="c in CHANNELS" :key="c">{{ c }}</option></select></div>
            <div><label class="po-label" for="mk-kind">What it is</label><select id="mk-kind" v-model="form.kind" class="po-input"><option v-for="k in KINDS" :key="k">{{ k }}</option></select></div>
          </div>
          <div><label class="po-label" for="mk-spent">What it cost, in {{ board?.currency }} (you can add it later)</label><input id="mk-spent" v-model.number="form.spent" type="number" min="0" inputmode="decimal" class="po-input" /></div>
          <button v-if="edited" type="button" class="po-link min-h-11 justify-self-start" @click="putAway(edited)">{{ edited.archived ? 'Put it back on the list' : 'Put it away' }}</button>
          <p v-if="form.error" class="po-alert" role="alert">{{ form.error }}</p>
        </div>
      </template>
    </Dialog>

    <Dialog v-model="contact.open" title="Contact and settings">
      <template #actions><DialogActions confirm-label="Save" :busy="busy" @cancel="contact.open = false" @confirm="saveContact" /></template>
      <template #default>
        <div class="grid gap-4">
          <div><label class="po-label" for="mk-phone">Phone number on the page</label><input id="mk-phone" v-model="contact.phone" type="tel" class="po-input" placeholder="+94 77 123 4567" /></div>
          <div><label class="po-label" for="mk-wa">WhatsApp number on the page</label><input id="mk-wa" v-model="contact.whatsapp" type="tel" class="po-input" placeholder="+94 77 123 4567" /></div>
          <div><label class="po-label" for="mk-to">Who looks after new enquiries</label><LinkField v-model="contact.to" input-id="mk-to" doctype="User" :filters="{ enabled: 1, user_type: 'System User' }" placeholder="Every sales manager hears of it" /></div>
          <label class="flex min-h-11 items-center gap-3"><input v-model="contact.search" type="checkbox" class="size-5" :disabled="page?.sample" /> <span>Google and other search engines may list the page</span></label>
          <p class="text-sm text-gray-600">Switch this on once the details of the project are the real ones.</p>
        </div>
      </template>
    </Dialog>

    <Dialog v-model="code.open" :title="code.title">
      <template #default>
        <div class="po-mk-code">
          <!-- eslint-disable-next-line vue/no-v-html -- drawn by our own server from the address alone -->
          <div v-html="code.svg" />
          <p>{{ code.address }}</p>
          <div class="flex flex-wrap justify-center gap-2">
            <button type="button" class="po-btn-primary min-h-11" @click="copy(code.address)"><span class="lucide-copy size-4" aria-hidden="true" /> Copy the link</button>
            <button type="button" class="po-btn min-h-11" @click="saveQr(code.svg, `${projectName} ${code.title}`)"><span class="lucide-download size-4" aria-hidden="true" /> Save the QR code</button>
            <a :href="share(code.address)" target="_blank" rel="noopener" class="po-btn min-h-11"><span class="lucide-message-circle size-4" aria-hidden="true" /> Send on WhatsApp</a>
          </div>
        </div>
      </template>
    </Dialog>
  </AppShell>
</template>
