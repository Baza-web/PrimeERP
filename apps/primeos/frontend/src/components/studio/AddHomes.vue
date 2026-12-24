<script setup lang="ts">
// The homes of a project in one go: which homes stand on a floor, and from which floor to which.
// The server counts and names them first; nothing is entered until the person says so.
import { computed, reactive, ref, watch } from 'vue'
import { call, Dialog, toast } from 'frappe-ui'
import DialogActions from '../DialogActions.vue'
import { errorMessage } from '../../docActions'

const open = defineModel<boolean>({ required: true })
const props = defineProps<{ project: string; types: { name: string; type_name: string }[]; currency: string }>()
const emit = defineEmits<{ saved: [] }>()

interface Seen {
  homes: number
  each: number
  floors: number
  prefix: string
  already: number
  first: string
  last: string
}
interface Line {
  unit_type: string
  count: number | ''
  view: string
  price: number | ''
}
const line = (): Line => ({ unit_type: props.types.length === 1 ? props.types[0].name : '', count: '', view: '', price: '' })
const form = reactive({ tower: '', from: '' as number | '', to: '' as number | '', prefix: '', lines: [] as Line[] })
const seen = ref<Seen | null>(null)
const error = ref('')
const busy = ref(false)
watch(open, (is) => {
  if (!is) return
  Object.assign(form, { tower: '', from: '', to: '', prefix: '', lines: [line()] })
  seen.value = null
  error.value = ''
  busy.value = false
})
const asked = computed(() => ({
  project: props.project, tower: form.tower, floor_from: form.from, floor_to: form.to, prefix: form.prefix,
  lines: JSON.stringify(form.lines.filter((l) => l.unit_type && Number(l.count) > 0)),
}))
let seq = 0
let timer = 0
watch(asked, (what) => {
  window.clearTimeout(timer)
  const mine = ++seq
  // the count belongs to what was asked before
  seen.value = null
  if (!open.value) return
  timer = window.setTimeout(async () => {
    try {
      const got = (await call('primeos.property.add_homes.add', what)) as Seen
      if (mine === seq) {
        seen.value = got
        error.value = ''
      }
    } catch (e) {
      if (mine === seq) error.value = errorMessage(e)
    }
  }, 300)
})
const homes = (n: number) => `${n.toLocaleString()} ${n === 1 ? 'home' : 'homes'}`
async function save() {
  if (busy.value || !seen.value?.homes) return
  busy.value = true
  error.value = ''
  try {
    const done = (await call('primeos.property.add_homes.add', { ...asked.value, apply: 1 })) as Seen & { added: number }
    toast.success(`${homes(done.added)} added`)
    open.value = false
    emit('saved')
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = false
}
</script>

<template>
  <Dialog v-model="open" title="Add homes" size="3xl">
    <template #default>
      <p class="mb-4 text-sm text-gray-600">Say what stands on one floor, and the floors that are the same. Add each wing, or each group of floors, in turn.</p>
      <div class="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div class="col-span-2 sm:col-span-1"><label class="po-label" for="add-tower">Wing or tower</label><input id="add-tower" v-model="form.tower" class="po-input" maxlength="140" placeholder="Tower A" autocomplete="off" /></div>
        <div class="col-span-2 sm:col-span-1"><label class="po-label" for="add-prefix">Codes begin with</label><input id="add-prefix" v-model="form.prefix" class="po-input" maxlength="20" :placeholder="seen?.prefix || ''" autocomplete="off" /></div>
        <div><label class="po-label" for="add-from">From floor</label><input id="add-from" v-model.number="form.from" class="po-input" type="number" step="1" inputmode="numeric" /></div>
        <div><label class="po-label" for="add-to">To floor</label><input id="add-to" v-model.number="form.to" class="po-input" type="number" step="1" inputmode="numeric" /></div>
      </div>
      <p class="po-help">0 is the ground floor. Leave both floors empty for houses or plots.</p>
      <fieldset v-for="(l, i) in form.lines" :key="i" class="mt-4 rounded-xl border border-gray-200 p-3">
        <legend class="px-1 text-sm font-semibold text-gray-800">{{ form.from === '' && form.to === '' ? 'Homes' : 'On each floor' }}</legend>
        <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div class="col-span-2 sm:col-span-1"><label class="po-label" :for="`add-type-${i}`">Home type</label>
            <select :id="`add-type-${i}`" v-model="l.unit_type" class="po-input"><option value="" disabled>Choose</option><option v-for="t in types" :key="t.name" :value="t.name">{{ t.type_name }}</option></select></div>
          <div><label class="po-label" :for="`add-count-${i}`">How many</label><input :id="`add-count-${i}`" v-model.number="l.count" class="po-input" type="number" min="1" step="1" inputmode="numeric" /></div>
          <div><label class="po-label" :for="`add-view-${i}`">Looks out on</label><input :id="`add-view-${i}`" v-model="l.view" class="po-input" maxlength="140" placeholder="Optional" autocomplete="off" /></div>
          <div class="col-span-2 sm:col-span-1"><label class="po-label" :for="`add-price-${i}`">Price each{{ currency ? ` (${currency})` : '' }}</label><input :id="`add-price-${i}`" v-model.number="l.price" class="po-input" type="number" min="0" step="any" inputmode="decimal" placeholder="Can be added later" /></div>
        </div>
        <button v-if="form.lines.length > 1" type="button" class="po-link-danger mt-2 min-h-11" @click="form.lines.splice(i, 1)">Remove this line</button>
      </fieldset>
      <button type="button" class="po-btn mt-3 min-h-11" @click="form.lines.push(line())"><span class="lucide-plus size-4" aria-hidden="true" /> Another type</button>
      <div class="mt-4" role="status">
        <p v-if="error" class="po-alert">{{ error }}</p>
        <p v-else-if="seen?.homes" class="rounded-xl bg-indigo-50 p-3 text-sm text-gray-800"><strong>{{ homes(seen.homes) }}</strong>{{ seen.floors > 1 ? `: ${seen.each} on each of ${seen.floors} floors` : '' }}. Codes {{ seen.first }}{{ seen.homes > 1 ? ` to ${seen.last}` : '' }}.
          <span v-if="seen.already" class="mt-1 block font-semibold text-amber-800">There are already {{ homes(seen.already) }} here. These come on top of them.</span></p>
      </div>
    </template>
    <template #actions>
      <DialogActions :confirm-label="seen?.homes ? `Add ${homes(seen.homes)}` : 'Add homes'" :busy="busy" :disabled="!seen?.homes" @cancel="open = false" @confirm="save" />
    </template>
  </Dialog>
</template>
