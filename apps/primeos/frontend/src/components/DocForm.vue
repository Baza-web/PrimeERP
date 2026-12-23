<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { Dialog, toast } from 'frappe-ui'
import DialogActions from './DialogActions.vue'
import LinkField from './LinkField.vue'
import { planHasDoctype } from '../platform'
import { errorMessage, getDoc, insertDoc, saveChanges } from '../docActions'

// One schema-driven create/edit dialog for every PRIME OS screen. It writes through Frappe's
// own insert / set_value, so the doctype's validation and permissions always apply.
export interface FieldDef {
  fieldname: string
  label: string
  type: 'text' | 'textarea' | 'number' | 'date' | 'datetime' | 'select' | 'link' | 'check' | 'table'
  options?: string[] // select
  /** link: the doctype searched; a function when it depends on another field (a contract's party). */
  doctype?: string | ((values: Record<string, any>) => string)
  filters?: Record<string, any> | ((values: Record<string, any>) => Record<string, any>)
  reqd?: boolean
  help?: string
  readOnlyOnEdit?: boolean
  /** Cleared whenever one of these fields changes (a project picked under another company). */
  clearOn?: string[]
  /** table: the fields of each line (text, number, date, select or link). */
  columns?: FieldDef[]
  /** table: the label of the button that adds a line. */
  addLabel?: string
  /** table: a line under the lines, such as their total. */
  summary?: (rows: Record<string, any>[]) => string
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
  /** Last look at a new record before it is sent (copy a date onto each line, say). */
  beforeInsert?: (doc: Record<string, any>) => Record<string, any>
}>()
const emit = defineEmits<{ 'update:modelValue': [open: boolean]; saved: [doc: any] }>()

const values = reactive<Record<string, any>>({})
// What the record held when it was loaded, so an edit sends only what the user changed.
let original: Record<string, any> = {}
// When the record was last saved, as loaded: an edit is refused if it has been saved since.
let loadedModified: string | undefined
const state = ref<'loading' | 'ready' | 'failed'>('ready')
const saving = ref(false)
const error = ref('')
let filling = false
let openSeq = 0

function blank(field: FieldDef): any {
  if (field.type === 'table') return field.reqd ? [blankRow(field)] : []
  return field.type === 'check' ? 0 : field.type === 'number' ? null : ''
}

// A field that points at records the subscription does not include has nothing to offer.
const fields = computed(() => props.fields.filter((f) => typeof f.doctype === 'function' || planHasDoctype(f.doctype)))

// A table field holds its lines as plain objects, one per line, each with a key of its own so a
// removed line does not hand its inputs to the next one.
let rowKey = 0
function blankRow(field: FieldDef) {
  const row: Record<string, any> = { _k: ++rowKey }
  for (const col of field.columns || []) row[col.fieldname] = blank(col)
  return row
}
function emptyValue(value: any) {
  return value === '' || value === null || value === undefined
}
function rowIsEmpty(field: FieldDef, row: Record<string, any>) {
  return (field.columns || []).every((col) => emptyValue(row[col.fieldname]))
}
/** The lines as they are sent: lines left wholly blank are dropped. */
function rowsFor(field: FieldDef, rows: Record<string, any>[]) {
  return (rows || [])
    .filter((row) => !rowIsEmpty(field, row))
    .map((row) => Object.fromEntries((field.columns || []).map((col) => [col.fieldname, toServer(col, row[col.fieldname])])))
}
function addRow(field: FieldDef) {
  values[field.fieldname].push(blankRow(field))
}
function removeRow(field: FieldDef, index: number) {
  values[field.fieldname].splice(index, 1)
  if (!saving.value) error.value = ''
}

// <input type="datetime-local"> speaks "YYYY-MM-DDTHH:mm"; Frappe speaks "YYYY-MM-DD HH:mm:ss".
function toInput(field: FieldDef, value: any): any {
  if (field.type === 'table') {
    return (value || []).map((line: Record<string, any>) => {
      const row: Record<string, any> = { _k: ++rowKey }
      for (const col of field.columns || []) row[col.fieldname] = toInput(col, line[col.fieldname])
      return row
    })
  }
  if (value === null || value === undefined) return blank(field)
  if (field.type === 'datetime') return String(value).replace(' ', 'T').slice(0, 16)
  return value
}
function toServer(field: FieldDef, value: any): any {
  if (field.type === 'table') return rowsFor(field, value)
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
    loadedModified = undefined
    for (const key of Object.keys(values)) delete values[key]
    for (const field of fields.value) values[field.fieldname] = props.defaults?.[field.fieldname] ?? blank(field)
    state.value = props.name ? 'loading' : 'ready'
    if (props.name) {
      try {
        const doc = await getDoc(props.doctype, props.name)
        // The dialog may have been closed, or reopened for another record, while this loaded.
        if (mine !== openSeq) return
        for (const field of fields.value) values[field.fieldname] = toInput(field, doc[field.fieldname])
        original = snapshot()
        loadedModified = doc.modified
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
    for (const field of fields.value) {
      if (field.clearOn?.some((dep) => changed.includes(dep)) && !changed.includes(field.fieldname)) {
        values[field.fieldname] = blank(field)
      }
    }
    for (const key of changed) props.onChange?.(key, values)
  },
)

// What the record held, in the form it would be sent, so lines compare by content.
function snapshot() {
  const held: Record<string, any> = {}
  for (const field of fields.value) {
    held[field.fieldname] = field.type === 'table' ? JSON.stringify(rowsFor(field, values[field.fieldname])) : values[field.fieldname]
  }
  return held
}
function unchanged(field: FieldDef) {
  if (field.type === 'table') return JSON.stringify(rowsFor(field, values[field.fieldname])) === original[field.fieldname]
  return values[field.fieldname] === original[field.fieldname]
}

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

function doctypeOf(field: FieldDef): string {
  return (typeof field.doctype === 'function' ? field.doctype(values) : field.doctype) || ''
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
  // A field that cannot be changed here is not asked for: a record that came without it (a
  // ticket raised by email, say) could otherwise never be saved from this form.
  const missing = fields.value.filter((f) =>
    locked(f)
      ? false
      : f.type === 'table'
        ? f.reqd && !rowsFor(f, values[f.fieldname]).length
        : f.reqd && emptyValue(values[f.fieldname]),
  )
  if (missing.length) {
    error.value = `Required: ${missing.map((f) => f.label).join(', ')}`
    return
  }
  // A line that was started must be finished: name the line and what it lacks.
  for (const field of fields.value) {
    if (field.type !== 'table') continue
    const rows = (values[field.fieldname] as Record<string, any>[]).filter((row) => !rowIsEmpty(field, row))
    for (const [i, row] of rows.entries()) {
      const lacking = (field.columns || []).filter((col) => col.reqd && emptyValue(row[col.fieldname]))
      if (lacking.length) {
        error.value = `${field.label}, line ${i + 1}: ${lacking.map((col) => col.label).join(', ')} required`
        return
      }
    }
  }
  const payload: Record<string, any> = {}
  for (const field of fields.value) {
    if (locked(field)) continue
    if (props.name && unchanged(field)) continue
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
      ? await saveChanges(props.doctype, props.name, payload, loadedModified)
      : await insertDoc(
          props.beforeInsert
            ? props.beforeInsert({ doctype: props.doctype, ...(props.defaults || {}), ...payload })
            : { doctype: props.doctype, ...(props.defaults || {}), ...payload },
        )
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
const hasTable = computed(() => fields.value.some((f) => f.type === 'table'))
</script>

<template>
  <Dialog :model-value="modelValue" :title="title" :size="hasTable ? '3xl' : fields.length > 5 ? '2xl' : 'lg'" @update:model-value="(v: boolean) => !v && close()">
    <template #default>
      <div v-if="state === 'loading'" class="py-6 text-center text-sm text-gray-500">Loading…</div>
      <p v-else-if="state === 'failed'" role="alert" class="po-alert">
        Could not open this record: {{ error }}
      </p>
      <form v-else class="grid grid-cols-1 gap-x-4 gap-y-4" :class="fields.length > 5 ? 'sm:grid-cols-2' : ''" @submit.prevent="save">
        <div
          v-for="field in fields"
          :key="field.fieldname"
          :class="field.type === 'textarea' || field.type === 'table' ? 'sm:col-span-full' : ''"
        >
          <fieldset v-if="field.type === 'table'" class="po-rows" :disabled="locked(field)">
            <legend class="po-label">
              {{ field.label }} <span v-if="field.reqd" class="text-red-500" aria-hidden="true">*</span>
            </legend>
            <p v-if="!values[field.fieldname]?.length" class="po-rows-none">None yet.</p>
            <div v-for="(row, i) in values[field.fieldname]" :key="row._k" class="po-rows-row">
              <div class="po-rows-cells">
                <div v-for="col in field.columns" :key="col.fieldname" :class="col.type === 'link' || col.fieldname === 'description' ? 'po-rows-wide' : ''">
                  <label :for="`f-${field.fieldname}-${row._k}-${col.fieldname}`" class="po-rows-label">
                    {{ col.label }} <span v-if="col.reqd" class="text-red-500" aria-hidden="true">*</span>
                  </label>
                  <LinkField
                    v-if="col.type === 'link'"
                    v-model="row[col.fieldname]"
                    :input-id="`f-${field.fieldname}-${row._k}-${col.fieldname}`"
                    :doctype="doctypeOf(col)"
                    :filters="filtersFor(col)"
                  />
                  <select
                    v-else-if="col.type === 'select'"
                    :id="`f-${field.fieldname}-${row._k}-${col.fieldname}`"
                    v-model="row[col.fieldname]"
                    :class="inputClass"
                  >
                    <option value=""></option>
                    <option v-for="option in col.options" :key="option" :value="option">{{ option }}</option>
                  </select>
                  <input
                    v-else
                    :id="`f-${field.fieldname}-${row._k}-${col.fieldname}`"
                    v-model="row[col.fieldname]"
                    :type="col.type"
                    :step="col.type === 'number' ? 'any' : undefined"
                    :inputmode="col.type === 'number' ? 'decimal' : undefined"
                    :class="inputClass"
                  />
                </div>
              </div>
              <button
                type="button"
                class="po-rows-remove"
                :aria-label="`Remove line ${Number(i) + 1} of ${field.label}`"
                @click="removeRow(field, Number(i))"
              >
                <span class="lucide-trash-2" aria-hidden="true" />
              </button>
            </div>
            <div class="po-rows-foot">
              <button type="button" class="po-btn" @click="addRow(field)">
                <span class="lucide-plus mr-1" aria-hidden="true" />{{ field.addLabel || 'Add a line' }}
              </button>
              <span v-if="field.summary" class="po-rows-sum" aria-live="polite">{{ field.summary(rowsFor(field, values[field.fieldname])) }}</span>
            </div>
          </fieldset>
          <label v-else-if="field.type === 'check'" class="flex cursor-pointer items-center gap-2 text-sm text-gray-800">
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
              :doctype="doctypeOf(field)"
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
