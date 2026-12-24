<script setup lang="ts">
// Material taken from a store for the work: the store first, then how much of what it holds.
import { computed, reactive, ref, watch } from 'vue'
import { Dialog, call, toast } from 'frappe-ui'
import DialogActions from './DialogActions.vue'
import LinkField from './LinkField.vue'
import { errorMessage } from '../docActions'
import { localToday } from '../salesMessages'
import { projectName } from '../projectNames'

export interface Held {
  item: string
  item_name: string
  qty: number
  unit: string
  value: number
  store: string
  store_name: string
  company: string
  project: string | null
}
const props = defineProps<{ open: boolean; held: Held[] }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const stores = computed(() => [...new Map(props.held.filter((h) => h.qty > 0).map((h) => [h.store, h])).values()])
const store = ref('')
const project = ref('')
const day = ref('')
const note = ref('')
const taken = reactive<Record<string, number | string>>({})
const saving = ref(false)
const error = ref('')
let asked = 0

const place = computed(() => stores.value.find((s) => s.store === store.value))
const items = computed(() => props.held.filter((h) => h.store === store.value && h.qty > 0))

watch(
  () => props.open,
  (open) => {
    asked++
    if (!open) return
    store.value = stores.value.length === 1 ? stores.value[0].store : ''
    project.value = note.value = error.value = ''
    day.value = localToday()
    saving.value = false
    for (const k of Object.keys(taken)) delete taken[k]
  },
  { immediate: true },
)
watch(store, () => {
  for (const k of Object.keys(taken)) delete taken[k]
  project.value = error.value = ''
})

async function save() {
  if (saving.value) return
  const lines = items.value.filter((h) => Number(taken[h.item] || 0) !== 0).map((h) => ({ item: h.item, qty: Number(taken[h.item]) }))
  const over = items.value.find((h) => Number(taken[h.item] || 0) > h.qty || Number(taken[h.item] || 0) < 0)
  error.value = !store.value ? 'Choose a store.' : over ? `${over.item_name}: between 0 and ${over.qty} ${over.unit}.` : !lines.length ? 'Enter at least one quantity.' : ''
  if (error.value) return
  const mine = asked
  saving.value = true
  try {
    await call('primeos.prime_os.stores.issue', { store: store.value, lines, used_on: day.value, project: project.value || null, note: note.value })
    toast.success('Material use recorded')
    emit('saved')
    if (mine === asked) emit('close')
  } catch (e) {
    if (mine === asked) error.value = errorMessage(e)
    else toast.error(errorMessage(e))
  } finally {
    if (mine === asked) saving.value = false
  }
}
</script>

<template>
  <Dialog :model-value="open" title="Material used on site" size="2xl" @update:model-value="(v: boolean) => !v && emit('close')">
    <template #default>
      <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
        <div>
          <label for="u-store" class="po-label">From store <span class="text-red-500" aria-hidden="true">*</span></label>
          <select id="u-store" v-model="store" class="po-input">
            <option value="" disabled>Choose a store</option>
            <option v-for="s in stores" :key="s.store" :value="s.store">{{ s.store }}</option>
          </select>
        </div>
        <div>
          <label for="u-day" class="po-label">Used on</label>
          <input id="u-day" v-model="day" type="date" :max="localToday()" class="po-input" />
        </div>
        <p v-if="place?.project" class="text-sm text-gray-600 sm:col-span-full">For <strong class="text-gray-900">{{ projectName(place.project) }}</strong>, the project of this store.</p>
        <div v-else-if="place" class="sm:col-span-full">
          <label for="u-project" class="po-label">For project</label>
          <LinkField v-model="project" input-id="u-project" doctype="Project" :filters="{ company: place.company }" />
        </div>
        <ul v-if="items.length" class="po-moves sm:col-span-full">
          <li v-for="h in items" :key="h.item">
            <label :for="`u-${h.item}`">
              <strong>{{ h.item_name }}</strong>
              <span>{{ h.qty.toLocaleString() }} {{ h.unit }} in store</span>
            </label>
            <input :id="`u-${h.item}`" v-model="taken[h.item]" type="number" step="any" min="0" :max="h.qty" placeholder="0" inputmode="decimal" class="po-input" />
          </li>
        </ul>
        <div class="sm:col-span-full">
          <label for="u-note" class="po-label">What for</label>
          <input id="u-note" v-model="note" type="text" maxlength="500" placeholder="Slab of level 3" class="po-input" />
        </div>
        <p v-if="error" role="alert" class="po-alert sm:col-span-full">{{ error }}</p>
        <button type="submit" class="hidden" :disabled="saving" />
      </form>
    </template>
    <template #actions>
      <DialogActions confirm-label="Record use" :busy="saving" :disabled="!store" @cancel="emit('close')" @confirm="save" />
    </template>
  </Dialog>
</template>
