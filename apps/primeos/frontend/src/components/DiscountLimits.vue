<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { call, createResource, Dialog, toast } from 'frappe-ui'
import DialogActions from './DialogActions.vue'
import { errorMessage } from '../docActions'

// How large a discount each role may approve. Nobody may approve any until a limit is set.
const props = defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [open: boolean]; saved: [] }>()

const limits = createResource({ url: 'primeos.sales_pipeline.discount_approval.limits' })
const values = reactive<Record<string, number | ''>>({})
const busy = ref(false)
const error = ref('')

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return
    error.value = ''
    const rows = await limits.fetch().catch(() => [])
    for (const r of rows || []) values[r.role] = r.max_discount_percent || ''
  },
)

async function save() {
  busy.value = true
  error.value = ''
  try {
    await call('primeos.sales_pipeline.discount_approval.save_limits', {
      limits: Object.fromEntries(Object.entries(values).map(([role, v]) => [role, Number(v) || 0])),
    })
    toast.success('Discount limits saved')
    emit('update:modelValue', false)
    emit('saved')
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Dialog :model-value="modelValue" title="Discount limits" @update:model-value="emit('update:modelValue', $event)">
    <template #actions>
      <DialogActions confirm-label="Save limits" :busy="busy" :disabled="!limits.data" @cancel="emit('update:modelValue', false)" @confirm="save" />
    </template>
    <template #default>
      <p class="mb-4 text-sm text-gray-600">
        The largest discount each role may approve, as a share of the price. A larger one waits for someone with a higher limit. Left empty, that role can approve none.
      </p>
      <p v-if="limits.error" class="text-sm text-red-700">{{ errorMessage(limits.error) }}</p>
      <div v-for="r in limits.data || []" :key="r.role" class="mb-3 flex items-center justify-between gap-3">
        <label :for="`po-limit-${r.role}`" class="text-sm text-gray-900">{{ r.role }}</label>
        <span class="flex items-center gap-2 text-sm text-gray-500">
          <input :id="`po-limit-${r.role}`" v-model.number="values[r.role]" type="number" min="0" max="100" step="0.5" inputmode="decimal" class="po-input !w-24 text-right" placeholder="0" />
          %
        </span>
      </div>
      <p v-if="error" class="text-sm text-red-700" role="alert">{{ error }}</p>
    </template>
  </Dialog>
</template>
