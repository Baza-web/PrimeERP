<script setup lang="ts">
// The QR codes of a project's homes on A4 cards, eight to a sheet, for the doors, the model and the
// sales desk. Sold homes are left out: their pages are closed.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { call } from 'frappe-ui'
import { errorMessage } from '../docActions'

interface Card {
  name: string
  unit_code: string
  tower: string | null
  floor: number | null
  type_name: string | null
  gone: boolean
  qr_off: number
  svg: string
}
const project = String(useRoute().params.project || '')
const title = ref('')
const homes = ref<Card[]>([])
const towers = ref<string[]>([])
const tower = ref('')
const loading = ref(true)
const tooMany = ref(false)
// levels that fit on one printing, when a tower or a project has too many homes for one
const parts = ref<{ from: number | 'none'; to: number | 'none'; homes: number }[]>([])
const part = ref('')
const error = ref('')
const PER = 8
const cards = computed(() => homes.value.filter((h) => !h.gone && !h.qr_off))
const sheets = computed(() => Array.from({ length: Math.ceil(cards.value.length / PER) }, (_, i) => cards.value.slice(i * PER, (i + 1) * PER)))
let asking = 0
async function load(wing = '', levels?: { from: number | 'none'; to: number | 'none' }) {
  const mine = ++asking
  tower.value = wing
  part.value = levels ? `${levels.from}-${levels.to}` : ''
  loading.value = true
  error.value = ''
  try {
    const answer = await call('primeos.property.buyer_link.qr_codes', { project, tower: wing || undefined, floor_from: levels?.from, floor_to: levels?.to })
    if (mine !== asking) return
    homes.value = answer.homes
    towers.value = answer.towers
    tooMany.value = answer.too_many
    if (!levels) parts.value = answer.parts || []
  } catch (e) {
    if (mine !== asking) return
    error.value = errorMessage(e)
  }
  loading.value = false
}
const print = () => window.print()
const paper = document.createElement('style')
paper.textContent = '@page { size: A4 portrait; margin: 0 }'
const zoom = ref(1)
const fit = () => (zoom.value = Math.min(1, (document.documentElement.clientWidth - 24) / 794))
onMounted(() => {
  fit()
  window.addEventListener('resize', fit)
  document.head.append(paper)
  load()
  call('frappe.client.get_value', { doctype: 'Project', filters: { name: project }, fieldname: 'project_name' })
    .then((p: { project_name?: string }) => (title.value = p?.project_name || ''))
    .catch(() => undefined)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', fit)
  paper.remove()
})
</script>

<template>
  <div class="po-bro">
    <div class="po-bro-bar flex-wrap">
      <router-link to="/prime-os/studio" class="po-btn-glass">Back</router-link>
      <div v-if="towers.length > 1" class="flex flex-1 flex-wrap gap-2" role="group" aria-label="Part of the project">
        <button v-if="!tooMany" type="button" class="po-btn-glass" :aria-pressed="!tower" @click="load()">All</button>
        <button v-for="t in towers" :key="t" type="button" class="po-btn-glass" :aria-pressed="tower === t" @click="load(t)">{{ t }}</button>
      </div>
      <button type="button" class="po-btn-gold" :disabled="loading || !cards.length" @click="print"><span class="lucide-printer size-4" aria-hidden="true" /> {{ loading ? 'Drawing the codes…' : `Print ${cards.length} codes` }}</button>
    </div>
    <p v-if="error" class="po-qr-note" role="alert">{{ error }}</p>
    <p v-else-if="!loading && tooMany && !tower && towers.length > 1" class="po-qr-note">This project has many homes. Choose one of its parts above to print.</p>
    <div v-else-if="parts.length && (tooMany || part)" class="po-qr-note">
      <p>There are too many homes here for one printing. Choose the levels to print.</p>
      <div class="mt-3 flex flex-wrap justify-center gap-2" role="group" aria-label="Levels">
        <button v-for="p in parts" :key="p.from" type="button" class="po-btn-glass" :aria-pressed="part === `${p.from}-${p.to}`" @click="load(tower, p)">
          {{ p.from === 'none' ? 'Homes with no level' : p.from === p.to ? (p.from ? `Level ${p.from}` : 'Ground floor') : `${p.from ? `Levels ${p.from}` : 'Ground floor'} to ${p.to}` }} ({{ p.homes }})
        </button>
      </div>
    </div>
    <p v-else-if="!loading && !cards.length" class="po-qr-note">There are no homes on sale here.</p>
    <div class="po-bro-sheets" :style="{ '--po-bro-zoom': zoom }">
      <section v-for="(sheet, i) in sheets" :key="i" class="po-bro-page po-qr-sheet">
        <article v-for="h in sheet" :key="h.name">
          <div v-html="h.svg" />
          <div>
            <p>{{ title }}</p>
            <h2>{{ h.unit_code }}</h2>
            <p>{{ h.type_name }}</p>
            <p>{{ [h.tower, h.floor != null ? `Level ${h.floor}` : ''].filter(Boolean).join(', ') }}</p>
            <strong>Scan to walk through it and book a visit</strong>
          </div>
        </article>
      </section>
    </div>
  </div>
</template>
