<script setup lang="ts">
// What a new project needs before it can be shown, step by step, with what is done already.
import { computed, ref } from 'vue'
import DocForm, { type FieldDef } from '../DocForm.vue'
import PriceList from '../PriceList.vue'
import AddHomes from './AddHomes.vue'
import { can, loadPermissions } from '../../permissions'

const props = defineProps<{
  data: {
    project: { name: string; project_name: string; currency: string; profile?: unknown }
    can_manage: { project: boolean; unit_type: boolean; unit: boolean; profile?: boolean }
    media: unknown[]
    unit_types: Record<string, { name: string; type_name: string; media: unknown[] }>
    units: { list_price: number | null }[]
  }
}>()
const emit = defineEmits<{ profile: []; media: [doctype: 'Project' | 'Unit Type', name: string]; changed: []; close: [] }>()
loadPermissions(['Unit Type', 'Property Unit'])

const typeForm = ref(false)
const homesForm = ref(false)
const prices = ref(false)
const types = computed(() => Object.values(props.data.unit_types))
const priced = computed(() => props.data.units.filter((u) => u.list_price).length)
const typeFields: FieldDef[] = [
  { fieldname: 'type_name', label: 'Name', type: 'text', reqd: true, help: 'Such as Type A, or 2 bedroom corner.' },
  { fieldname: 'kind', label: 'Kind', type: 'select', options: ['Apartment', 'House'], reqd: true },
  { fieldname: 'size_sqft', label: 'Size (sqft)', type: 'number', reqd: true },
  { fieldname: 'bedrooms', label: 'Bedrooms', type: 'number' },
  { fieldname: 'bathrooms', label: 'Bathrooms', type: 'number' },
  { fieldname: 'residence_class', label: 'Class', type: 'select', options: ['Standard', 'Sky Residence', 'Duplex', 'Penthouse'] },
]
const withProject = (doc: Record<string, any>) => ({ ...doc, project: props.data.project.name, unit_count: 1 })
const n = (count: number, one: string, many: string) => `${count.toLocaleString()} ${count === 1 ? one : many}`
interface Step {
  key: string
  title: string
  text: string
  done: boolean
  label: string
  may: boolean
  run: () => void
}
const steps = computed<Step[]>(() => {
  const d = props.data
  return [
    { key: 'profile', title: 'Describe the project', text: d.project.profile ? 'Written' : 'Tagline, developer, place, amenities and specification.', done: !!d.project.profile, label: d.project.profile ? 'Edit' : 'Write', may: !!d.can_manage.profile, run: () => emit('profile') },
    { key: 'types', title: 'Add the home types', text: types.value.length ? n(types.value.length, 'type', 'types') : 'Each layout once: its size, bedrooms and bathrooms.', done: !!types.value.length, label: types.value.length ? 'Add another' : 'Add', may: can('Unit Type', 'create'), run: () => (typeForm.value = true) },
    { key: 'homes', title: 'Add the homes', text: d.units.length ? n(d.units.length, 'home', 'homes') : 'Floor by floor, in one go. The building draws itself from them.', done: !!d.units.length, label: d.units.length ? 'Add more' : 'Add', may: can('Property Unit', 'create') && !!types.value.length, run: () => (homesForm.value = true) },
    { key: 'media', title: 'Upload pictures, plans and films', text: d.media.length ? n(d.media.length, 'file', 'files') : 'Renders, photos, the master plan, floor layouts, films and a 3D model.', done: !!d.media.length, label: d.media.length ? 'Manage' : 'Upload', may: d.can_manage.project, run: () => emit('media', 'Project', d.project.name) },
    { key: 'prices', title: 'Set the prices', text: d.units.length ? `${priced.value.toLocaleString()} of ${n(d.units.length, 'home', 'homes')} priced` : 'With the homes, or later from a price list in Excel.', done: !!d.units.length && priced.value === d.units.length, label: 'Price list', may: d.can_manage.unit && !!d.units.length, run: () => (prices.value = true) },
  ]
})
const done = computed(() => steps.value.filter((s) => s.done).length)
</script>

<template>
  <section class="po-card p-5" aria-labelledby="po-setup-title">
    <div class="flex flex-wrap items-start justify-between gap-2">
      <div>
        <h3 id="po-setup-title" class="text-lg font-extrabold text-gray-900">Set up {{ data.project.project_name }}</h3>
        <p class="text-sm text-gray-600">{{ done === steps.length ? 'Everything is in place.' : `${done} of ${steps.length} done. Take them in any order you like; homes need a type first.` }}</p>
      </div>
      <button v-if="data.units.length" type="button" class="po-btn min-h-11" @click="emit('close')"><span class="lucide-x size-4" aria-hidden="true" /> Close</button>
    </div>
    <ol class="mt-4 divide-y divide-gray-100">
      <li v-for="(s, i) in steps" :key="s.key" class="flex flex-wrap items-center gap-3 py-3">
        <span class="po-setup-mark" :class="s.done ? 'po-setup-done' : ''"><span v-if="s.done" class="lucide-check size-4" role="img" aria-label="Done" /><template v-else>{{ i + 1 }}</template></span>
        <span class="min-w-0 flex-1 basis-40"><strong class="block text-gray-900">{{ s.title }}</strong><span class="block text-sm text-gray-600">{{ s.text }}</span></span>
        <button v-if="s.may" type="button" class="min-h-11" :class="s.done ? 'po-btn' : 'po-btn-primary'" :aria-label="`${s.label}: ${s.title}`" @click="s.run()">{{ s.label }}</button>
        <span v-else-if="!s.done" class="text-sm text-gray-600">{{ s.key === 'homes' && !types.length ? 'After a home type' : s.key === 'prices' && !data.units.length ? 'After the homes' : 'Done by a sales manager or an administrator' }}</span>
      </li>
    </ol>
    <div v-if="types.length && data.can_manage.unit_type" class="mt-2 border-t border-gray-100 pt-4">
      <h4 class="text-sm font-bold text-gray-900">Pictures and plans of each home type</h4>
      <div class="mt-2 flex flex-wrap gap-2">
        <button v-for="t in types" :key="t.name" type="button" class="po-chip min-h-11" @click="emit('media', 'Unit Type', t.name)">{{ t.type_name }} · {{ t.media.length ? n(t.media.length, 'file', 'files') : 'none yet' }}</button>
      </div>
    </div>
    <DocForm v-model="typeForm" title="New home type" doctype="Unit Type" :fields="typeFields" :defaults="{ kind: 'Apartment' }" :before-insert="withProject" @saved="emit('changed')" />
    <AddHomes v-model="homesForm" :project="data.project.name" :types="types" :currency="data.project.currency" @saved="emit('changed')" />
    <PriceList v-model="prices" :project="data.project.name" @saved="emit('changed')" />
  </section>
</template>
