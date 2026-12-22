<script setup lang="ts">
import { nextTick, reactive, ref, watch } from 'vue'
import { Dialog, toast } from 'frappe-ui'
import DialogActions from './DialogActions.vue'
import LinkField from './LinkField.vue'
import { errorMessage, getDoc, insertDoc, setValues } from '../docActions'

// One schema-driven create/edit dialog for every PRIME OS screen. It writes through Frappe's
// own insert / set_value, so the doctype's validation and permissions always apply.
export interface FieldDef {
  fieldname: string
  label: string
  type: 'text' | 'textarea' | 'number' | 'date' | 'datetime' | 'select' | 'link' | 'check'
  options?: string[] // select
  doctype?: string // link
  filters?: Record<string, any> | ((values: Record<string, any>) => Record<string, any>)
  reqd?: boolean
  help?: string
  readOnlyOnEdit?: boolean
  /** Cleared whenever one of these fields changes (a project picked under another company). */
  clearOn?: string[]
}

const props = defineProps<{
  modelValue: boolean
  title: string
  doctype: string
  name?: string | null // set = edit that record; unset = create
  fields: FieldDef[]
  defaults?: Record<string, any>
  submitLabel?: string
  /** Called after the user changes a field; may fill other fields in `values`. */
  onChange?: (fieldname: string, values: Record<string, any>) => void
}>()
const emit = defineEmits<{ 'update:modelValue': [open: boolean]; saved: [doc: any] }>()

const values = reactive<Record<string, any>>({})
// What the record held when it was loaded, so an edit sends only what the user changed.
let original: Record<string, any> = {}
const state = ref<'loading' | 'ready' | 'failed'>('ready')
const saving = ref(false)
const error = ref('')
let filling = false
let openSeq = 0

function blank(field: FieldDef) {
  return field.type === 'check' ? 0 : field.type === 'number' ? null : ''
}

// <input type="datetime-local"> speaks "YYYY-MM-DDTHH:mm"; Frappe speaks "YYYY-MM-DD HH:mm:ss".
function toInput(field: FieldDef, value: any) {
  if (value === null || value === undefined) return blank(field)
  if (field.type === 'datetime') return String(value).replace(' ', 'T').slice(0, 16)
  return value
}
function toServer(field: FieldDef, value: any) {
  if (value === '' || value === undefined) return null
  if (field.type === 'datetime') return `${String(value).replace('T', ' ')}:00`.slice(0, 19)
  return value
}

watch(
  () => props.modelValue,
  async (open) => {
    const mine = ++openSeq
    if (!open) return
    filling = true
    error.value = ''
    saving.value = false
    original = {}
    for (const key of Object.keys(values)) delete values[key]
    for (const field of props.fields) values[field.fieldname] = props.defaults?.[field.fieldname] ?? blank(field)
    state.value = props.name ? 'loading' : 'ready'
    if (props.name) {
      try {
        const doc = await getDoc(props.doctype, props.name)
        // The dialog may have been closed, or reopened for another record, while this loaded.
        if (mine !== openSeq) return
        for (const field of props.fields) values[field.fieldname] = toInput(field, doc[field.fieldname])
        original = { ...values }
        state.value = 'ready'
      } catch (e) {
        if (mine !== openSeq) return
        // No form is shown for a record that could not be read: saving blanks over it would
        // erase the fields that failed to load.
        error.value = errorMessage(e)
        state.value = 'failed'
      }
    }
    await nextTick()
    if (mine === openSeq) filling = false
  },
  { immediate: true },
)

watch(
  () => ({ ...values }),
  (now, before) => {
    if (filling || state.value !== 'ready') return
    const changed = Object.keys(now).filter((key) => now[key] !== before[key])
    if (!changed.length) return
    // A message about the last attempt is stale as soon as the user changes anything.
    if (!saving.value) error.value = ''
    for (const field of props.fields) {
      if (field.clearOn?.some((dep) => changed.includes(dep)) && !changed.includes(field.fieldname)) {
        values[field.fieldname] = blank(field)
      }
    }
    for (const key of changed) props.onChange?.(key, values)
  },
)

function filtersFor(field: FieldDef) {
  return typeof field.filters === 'function' ? field.filters(values) : field.filters
}

function selectOptions(field: FieldDef) {
  // A stored value outside the offered list (one the system sets, such as a lead's "Converted")
  // is still shown, so the select never renders blank or silently changes it.
  const current = values[field.fieldname]
  const options = field.options || []
  return current && !options.includes(current) ? [current, ...options] : options
}

function locked(field: FieldDef) {
  return !!props.name && !!field.readOnlyOnEdit
}

function close() {
  emit('update:modelValue', false)
}

async function save() {
  if (saving.value || state.value !== 'ready') return
  error.value = ''
  const missing = props.fields.filter(
    (f) => f.reqd && (values[f.fieldname] === '' || values[f.fieldname] === null || values[f.fieldname] === undefined),
  )
  if (missing.length) {
    error.value = `Required: ${missing.map((f) => f.label).join(', ')}`
    return
  }
  const payload: Record<string, any> = {}
  for (const field of props.fields) {
    if (locked(field)) continue
    if (props.name && values[field.fieldname] === original[field.fieldname]) continue
    payload[field.fieldname] = toServer(field, values[field.fieldname])
  }
  if (props.name && Object.keys(payload).length === 0) {
    close()
    return
  }
  // The dialog can be dismissed, and opened again for another record, while this save is in
  // flight. The answer then belongs to a dialog that is gone: lists still refresh, but it must
  // not close, or write an error into, whatever is open now.
  const mine = openSeq
  saving.value = true
  try {
    const doc = props.name
      ? await setValues(props.doctype, props.name, payload)
      : await insertDoc({ doctype: props.doctype, ...(props.defaults || {}), ...payload })
    toast.success(props.name ? 'Saved' : `${props.doctype} created`)
    emit('saved', doc)
    if (mine === openSeq) close()
  } catch (e) {
    if (mine === openSeq) error.value = errorMessage(e)
    else toast.error(errorMessage(e))
  } finally {
    if (mine === openSeq) saving.value = false
  }
}

const inputClass = 'po-input'
</script>

<template>
  <Dialog :model-value="modelValue" :title="title" :size="fields.length > 5 ? '2xl' : 'lg'" @update:model-value="(v: boolean) => !v && close()">
    <template #default>
      <div v-if="state === 'loading'" class="py-6 text-center text-sm text-gray-500">Loading…</div>
      <p v-else-if="state === 'failed'" role="alert" class="po-alert">
        Could not open this record: {{ error }}
      </p>
      <form v-else class="grid grid-cols-1 gap-x-4 gap-y-4" :class="fields.length > 5 ? 'sm:grid-cols-2' : ''" @submit.prevent="save">
        <div v-for="field in fields" :key="field.fieldname" :class="field.type === 'textarea' ? 'sm:col-span-full' : ''">
          <label v-if="field.type === 'check'" class="flex cursor-pointer items-center gap-2 text-sm text-gray-800">
            <input
              type="checkbox"
              :checked="!!values[field.fieldname]"
              :disabled="locked(field)"
              @change="values[field.fieldname] = ($event.target as HTMLInputElement).checked ? 1 : 0"
            />
            {{ field.label }}
          </label>
          <template v-else>
            <label :for="`f-${field.fieldname}`" class="po-label">
              {{ field.label }} <span v-if="field.reqd" class="text-red-500" aria-hidden="true">*</span>
            </label>
            <LinkField
              v-if="field.type === 'link'"
              v-model="values[field.fieldname]"
              :input-id="`f-${field.fieldname}`"
              :doctype="field.doctype!"
              :filters="filtersFor(field)"
              :disabled="locked(field)"
            />
            <select
              v-else-if="field.type === 'select'"
              :id="`f-${field.fieldname}`"
              v-model="values[field.fieldname]"
              :class="inputClass"
              :disabled="locked(field)"
            >
              <option v-if="!field.reqd" value=""></option>
              <option v-for="option in selectOptions(field)" :key="option" :value="option">{{ option }}</option>
            </select>
            <textarea
              v-else-if="field.type === 'textarea'"
              :id="`f-${field.fieldname}`"
              v-model="values[field.fieldname]"
              rows="3"
              :class="inputClass"
            />
            <input
              v-else
              :id="`f-${field.fieldname}`"
              v-model="values[field.fieldname]"
              :type="field.type === 'datetime' ? 'datetime-local' : field.type"
              :step="field.type === 'number' ? 'any' : undefined"
              :class="inputClass"
              :disabled="locked(field)"
            />
          </template>
          <p v-if="field.help" class="po-help">{{ field.help }}</p>
        </div>
        <p v-if="error" role="alert" class="po-alert sm:col-span-full">{{ error }}</p>
        <button type="submit" class="hidden" :disabled="saving" />
      </form>
    </template>
    <template #actions>
      <DialogActions
        :cancel-label="state === 'failed' ? 'Close' : 'Cancel'"
        :confirm-label="submitLabel || (name ? 'Save' : 'Create')"
        :busy="saving"
        :disabled="state !== 'ready'"
        :hide-confirm="state === 'failed'"
        @cancel="close"
        @confirm="save"
      />
    </template>
  </Dialog>
</template>
