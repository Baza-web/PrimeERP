<script setup lang="ts">
// The price list of a project as a file: take it, fill in the prices, send it back. Every line is
// checked and shown first; nothing is kept until the person says so, and then all of it or none.
import { computed, ref, watch } from 'vue'
import { call, createResource, Dialog, toast } from 'frappe-ui'
import { errorMessage } from '../docActions'
import { activeCompany } from '../companyStore'

const props = defineProps<{ modelValue: boolean; project?: string }>()
const emit = defineEmits<{ 'update:modelValue': [open: boolean]; saved: [] }>()

interface Checked {
  changes: number
  same: number
  empty: number
  not_listed: number
  problems: string[]
  kept: boolean
  examples: { home: string; from: number | null; demo: boolean; to: number }[]
}
const projects = createResource({ url: 'primeos.property.price_list.projects' })
const project = ref(props.project || '')
const chosen = computed(() => ((projects.data || []) as { name: string; project_name: string; homes: number; demo: number; demo_sales: number }[]).find((p) => p.name === project.value) || null)
const busy = ref<'' | 'get' | 'check' | 'keep' | 'clear'>('')
const sure = ref(false)
const error = ref('')
const sent = ref<{ name: string; content: string; seen: Checked } | null>(null)

async function open() {
  error.value = ''
  sent.value = null
  try {
    const list = await projects.fetch({ company: (!props.project && activeCompany.value) || undefined })
    if (!list.some((p: { name: string }) => p.name === project.value)) project.value = list[0]?.name || ''
  } catch (e) {
    error.value = errorMessage(e)
  }
}
watch(() => props.modelValue, (on) => on && open())
watch(project, () => {
  sure.value = false
  sent.value = null
  error.value = ''
})

// The homes shown as sold or reserved for a demo are all available again: the real sales take over.
async function clearDemo() {
  busy.value = 'clear'
  error.value = ''
  try {
    const done = await call('primeos.property.demo_sales.clear', { project: project.value })
    toast.success(`${homes(done.cleared)} available again`)
    emit('saved')
    await open()
  } catch (e) {
    error.value = errorMessage(e)
  }
  sure.value = false
  busy.value = ''
}

async function download() {
  busy.value = 'get'
  error.value = ''
  try {
    const got = await call('primeos.property.price_list.download', { project: project.value })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([got.content], { type: 'text/csv;charset=utf-8' }))
    a.download = got.file_name
    a.click()
    window.setTimeout(() => URL.revokeObjectURL(a.href), 4000)
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = ''
}
async function check(files: FileList | null) {
  const file = files?.[0]
  if (!file) return
  error.value = ''
  sent.value = null
  if (/\.(xlsx?|numbers|ods)$/i.test(file.name)) {
    error.value = 'Save the sheet as CSV first: File, Save as, CSV. Then choose that file.'
    return
  }
  busy.value = 'check'
  try {
    const content = await file.text()
    const seen: Checked = await call('primeos.property.price_list.upload', { project: project.value, content })
    sent.value = { name: file.name, content, seen }
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = ''
}
async function keep() {
  if (!sent.value) return
  busy.value = 'keep'
  error.value = ''
  try {
    const seen: Checked = await call('primeos.property.price_list.upload', { project: project.value, content: sent.value.content, apply: 1 })
    if (seen.kept) {
      toast.success(`${homes(seen.changes)} priced`)
      emit('saved')
      emit('update:modelValue', false)
    } else sent.value = { ...sent.value, seen }
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = ''
}
const homes = (n: number) => `${n.toLocaleString()} home${n === 1 ? '' : 's'}`
const money = (v: number) => v.toLocaleString('en-US', { maximumFractionDigits: 2 })
</script>

<template>
  <Dialog :model-value="modelValue" title="Price list" @update:model-value="emit('update:modelValue', $event)">
    <template #default>
      <p v-if="projects.loading && !projects.data" class="text-sm text-gray-500">Loading…</p>
      <template v-else-if="projects.data?.length">
        <label class="po-label" for="price-project">Project</label>
        <select id="price-project" v-model="project" class="po-input" :disabled="!!props.project">
          <option v-for="p in projects.data" :key="p.name" :value="p.name">{{ p.project_name }} ({{ homes(p.homes) }})</option>
        </select>
        <p v-if="chosen?.demo" class="mt-2 text-sm text-gray-700"><span class="po-demo">Demo price</span> {{ homes(chosen.demo) }} still {{ chosen.demo === 1 ? 'has' : 'have' }} a demo price. The prices you send here take their place.</p>
        <div v-if="chosen?.demo_sales" class="mt-2 text-sm text-gray-700">
          <span class="po-demo">Demo sales</span> {{ homes(chosen.demo_sales) }} {{ chosen.demo_sales === 1 ? 'is' : 'are' }} shown as sold or reserved, with no sale behind {{ chosen.demo_sales === 1 ? 'it' : 'them' }}.
          <button v-if="!sure" type="button" class="po-btn mt-2 min-h-11" :disabled="!!busy" @click="sure = true">Clear the demo sales</button>
          <span v-else class="mt-2 flex flex-wrap gap-2">
            <button type="button" class="po-btn-primary min-h-11" :disabled="!!busy" @click="clearDemo">{{ busy === 'clear' ? 'Clearing…' : 'Yes, make them available' }}</button>
            <button type="button" class="po-btn min-h-11" :disabled="!!busy" @click="sure = false">Not yet</button>
          </span>
        </div>

        <ol class="mt-5 space-y-4 text-sm text-gray-700">
          <li>
            <strong class="block text-gray-900">1. Take the list</strong>
            Every home with its size, level and price now. It opens in Excel or Google Sheets.
            <button type="button" class="po-btn mt-2 min-h-11" :disabled="!!busy || !project" @click="download"><span class="lucide-download size-4" aria-hidden="true" /> {{ busy === 'get' ? 'Preparing…' : 'Download the list' }}</button>
          </li>
          <li>
            <strong class="block text-gray-900">2. Fill in “New price”</strong>
            Leave it empty where the price stays as it is. Save the file as CSV.
          </li>
          <li>
            <strong class="block text-gray-900">3. Send it back</strong>
            It is checked first, and you see what would change.
            <label class="po-btn mt-2 min-h-11 cursor-pointer focus-within:ring-2 focus-within:ring-indigo-500">
              <input type="file" accept=".csv,text/csv,.xlsx,.xls" class="sr-only" :disabled="!!busy || !project" @change="(check(($event.target as HTMLInputElement).files), (($event.target as HTMLInputElement).value = ''))" />
              <span class="lucide-upload size-4" aria-hidden="true" /> {{ busy === 'check' ? 'Checking…' : 'Choose the file' }}
            </label>
          </li>
        </ol>

        <div v-if="sent" class="mt-5 rounded-xl border border-gray-200 bg-gray-50 p-4 text-sm" role="status">
          <div class="break-all font-semibold text-gray-900">{{ sent.name }}</div>
          <template v-if="sent.seen.problems.length">
            <p class="mt-1 text-red-700">Nothing was changed. Put these lines right and send the file again.</p>
            <ul class="mt-2 max-h-48 list-disc space-y-1 overflow-auto pl-5 text-red-800"><li v-for="p in sent.seen.problems" :key="p">{{ p }}</li></ul>
          </template>
          <template v-else-if="sent.seen.changes">
            <p class="mt-1 text-gray-700">{{ homes(sent.seen.changes) }} would get a new price.<template v-if="sent.seen.empty || sent.seen.same"> {{ homes(sent.seen.empty + sent.seen.same) }} in the list stay{{ sent.seen.empty + sent.seen.same === 1 ? 's' : '' }} as {{ sent.seen.empty + sent.seen.same === 1 ? 'it is' : 'they are' }}.</template><template v-if="sent.seen.not_listed"> {{ homes(sent.seen.not_listed) }} {{ sent.seen.not_listed === 1 ? 'is' : 'are' }} not in the list.</template></p>
            <ul class="mt-2 space-y-1">
              <li v-for="x in sent.seen.examples" :key="x.home" class="flex flex-wrap justify-between gap-x-3 tabular-nums"><span class="font-medium text-gray-900">{{ x.home }}</span><span>{{ x.from ? money(x.from) : 'no price' }}{{ x.demo ? ' (demo)' : '' }} → <strong>{{ money(x.to) }}</strong></span></li>
            </ul>
          </template>
          <p v-else class="mt-1 text-gray-700">There is no new price in this file. Fill in the “New price” column.</p>
        </div>
      </template>
      <p v-else-if="projects.data" class="text-sm text-gray-600">There are no homes in a project yet.</p>
      <p v-if="error" class="mt-3 text-sm text-red-700" role="alert">{{ error }}</p>
      <div v-if="sent?.seen.changes && !sent.seen.problems.length" class="mt-5 flex justify-end gap-2">
        <button type="button" class="po-btn min-h-11" :disabled="!!busy" @click="sent = null">Not yet</button>
        <button type="button" class="po-btn-primary min-h-11" :disabled="!!busy" @click="keep">{{ busy === 'keep' ? 'Saving…' : `Set ${homes(sent.seen.changes)}` }}</button>
      </div>
    </template>
  </Dialog>
</template>
