<script setup lang="ts">
// What came of an order: every line still to come, with the full quantity filled in, ready to correct.
import { computed, ref, watch } from 'vue'
import { Dialog, call, toast } from 'frappe-ui'
import DialogActions from './DialogActions.vue'
import { errorMessage } from '../docActions'
import { localToday } from '../salesMessages'

interface Line {
  line: string
  item_name: string
  unit: string
  ordered: number
  received: number
  left: number
  store: string | null
  qty: number | string
}
const props = defineProps<{ order: string | null }>()
const emit = defineEmits<{ close: []; saved: [] }>()

const supplier = ref('')
const lines = ref<Line[]>([])
const day = ref('')
const note = ref('')
const state = ref<'loading' | 'ready' | 'failed'>('loading')
const saving = ref(false)
const error = ref('')
let asked = 0

watch(
  () => props.order,
  async (order) => {
    const mine = ++asked
    if (!order) return
    state.value = 'loading'
    saving.value = false
    error.value = ''
    note.value = ''
    day.value = localToday()
    try {
      const got = await call('primeos.prime_os.stores.to_receive', { order })
      if (mine !== asked) return
      supplier.value = got.supplier
      lines.value = got.lines.map((l: Line) => ({ ...l, qty: l.left }))
      state.value = 'ready'
    } catch (e) {
      if (mine !== asked) return
      error.value = errorMessage(e)
      state.value = 'failed'
    }
  },
  { immediate: true },
)
const short = computed(() => lines.value.filter((l) => Number(l.qty || 0) < l.left).length)

async function save() {
  if (saving.value || state.value !== 'ready') return
  const over = lines.value.find((l) => Number(l.qty || 0) > l.left || Number(l.qty || 0) < 0)
  if (over) {
    error.value = `${over.item_name}: between 0 and ${over.left} ${over.unit}.`
    return
  }
  const mine = asked
  saving.value = true
  error.value = ''
  try {
    await call('primeos.prime_os.stores.receive', {
      order: props.order,
      lines: lines.value.map((l) => ({ line: l.line, qty: Number(l.qty || 0) })),
      received_on: day.value,
      delivery_note: note.value,
    })
    toast.success('Delivery recorded')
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
  <Dialog :model-value="!!order" title="Record a delivery" size="2xl" @update:model-value="(v: boolean) => !v && emit('close')">
    <template #default>
      <div v-if="state === 'loading'" class="py-6 text-center text-sm text-gray-500">Loading…</div>
      <p v-else-if="state === 'failed'" role="alert" class="po-alert">{{ error }}</p>
      <form v-else class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
        <p class="text-sm text-gray-600 sm:col-span-full">
          From <strong class="text-gray-900">{{ supplier }}</strong>, order {{ order }}. Change a quantity if less came: the rest stays on the order.
        </p>
        <ul class="po-moves sm:col-span-full">
          <li v-for="l in lines" :key="l.line">
            <label :for="`r-${l.line}`">
              <strong>{{ l.item_name }}</strong>
              <span>{{ l.left }} {{ l.unit }} to come<template v-if="l.received">, {{ l.received }} already here</template><template v-if="l.store"> · {{ l.store }}</template></span>
            </label>
            <input :id="`r-${l.line}`" v-model="l.qty" type="number" step="any" min="0" :max="l.left" inputmode="decimal" class="po-input" />
          </li>
        </ul>
        <div>
          <label for="r-day" class="po-label">Received on</label>
          <input id="r-day" v-model="day" type="date" :max="localToday()" class="po-input" />
        </div>
        <div>
          <label for="r-note" class="po-label">Supplier's delivery note no.</label>
          <input id="r-note" v-model="note" type="text" maxlength="140" class="po-input" />
        </div>
        <p v-if="error" role="alert" class="po-alert sm:col-span-full">{{ error }}</p>
        <p v-else-if="short" class="po-help sm:col-span-full" aria-live="polite">{{ short }} {{ short === 1 ? 'line stays' : 'lines stay' }} open on the order.</p>
        <button type="submit" class="hidden" :disabled="saving" />
      </form>
    </template>
    <template #actions>
      <DialogActions
        :cancel-label="state === 'failed' ? 'Close' : 'Cancel'"
        confirm-label="Record delivery"
        :busy="saving"
        :disabled="state !== 'ready'"
        :hide-confirm="state === 'failed'"
        @cancel="emit('close')"
        @confirm="save"
      />
    </template>
  </Dialog>
</template>
