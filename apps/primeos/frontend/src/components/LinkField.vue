<script setup lang="ts">
import { ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../docActions'

// A Link picker backed by Frappe's own link search, so the options a user is offered are
// exactly the records they are permitted to read (Company User Permissions included).
const props = defineProps<{
  modelValue: string | null | undefined
  doctype: string
  filters?: Record<string, any>
  placeholder?: string
  disabled?: boolean
  inputId?: string
}>()
const emit = defineEmits<{ 'update:modelValue': [value: string | null] }>()

interface Option {
  value: string
  description?: string
  label?: string
}

const listId = `lf-${Math.random().toString(36).slice(2, 9)}`
const failed = ref('')
const text = ref(props.modelValue || '')
const open = ref(false)
const focused = ref(false)
const loading = ref(false)
const options = ref<Option[]>([])
const active = ref(0)
// True from a keystroke until the search for that text has answered: the listed options
// belong to older text, so Enter must not pick from them.
const pending = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined
let seq = 0

// The options listed belong to the doctype they were searched in (a contract's party can be a
// customer, a supplier or an employee): drop them when it changes.
watch(
  () => props.doctype,
  () => {
    seq++
    options.value = []
    open.value = false
    // a record picked from the other list is not one of these
    text.value = ''
    if (props.modelValue) emit('update:modelValue', null)
  },
)

watch(
  () => props.modelValue,
  (v) => {
    // A value cleared from outside while the user is typing here must not wipe their text.
    if (!v && focused.value) return
    if ((v || '') !== text.value) text.value = v || ''
  },
)

async function search() {
  const mine = ++seq
  loading.value = true
  try {
    const rows = await call('frappe.desk.search.search_link', {
      doctype: props.doctype,
      txt: text.value || '',
      filters: props.filters || {},
      page_length: 10,
    })
    if (mine === seq) {
      options.value = rows || []
      active.value = 0
    }
    if (mine === seq) failed.value = ''
  } catch (e) {
    if (mine === seq) {
      options.value = []
      // Say why the list is empty: "No matches" would hide a missing permission.
      failed.value = errorMessage(e)
    }
  } finally {
    if (mine === seq) {
      loading.value = false
      pending.value = false
    }
  }
}

function onInput() {
  // Typed text is only a search: the value changes when an option is picked, or is cleared
  // when the field is left empty. Clearing it on the first keystroke would wipe fields that
  // depend on this one (a lead's project when its company is merely retyped).
  open.value = true
  pending.value = true
  // Any search already on its way was for older text: its answer must not be offered, or
  // picked by Enter, as if it matched what is typed now.
  seq++
  clearTimeout(timer)
  timer = setTimeout(search, 200)
}

function onFocus() {
  focused.value = true
  open.value = true
  pending.value = true
  search()
}

function onClick() {
  // Clicking a field that already has focus (after a pick, say) shows the list again.
  if (!open.value) onFocus()
}

function pick(option: Option) {
  text.value = option.value
  emit('update:modelValue', option.value)
  open.value = false
}

function onBlur() {
  focused.value = false
  // Let a click on an option land first.
  setTimeout(() => {
    open.value = false
    if (!text.value.trim() && props.modelValue) emit('update:modelValue', null)
    else text.value = props.modelValue || ''
  }, 150)
}

function move(step: number) {
  if (!open.value) {
    open.value = true
    pending.value = true // Enter must not pick from the list of an earlier search
    search()
    return
  }
  if (options.value.length) active.value = (active.value + step + options.value.length) % options.value.length
}

function onEnter(event: KeyboardEvent) {
  // Enter chooses from the list; it must never submit the surrounding form with this field
  // half-typed, nor pick from options that belong to text typed earlier.
  if (!open.value) return
  event.preventDefault()
  if (pending.value) return
  if (!text.value.trim()) {
    if (props.modelValue) emit('update:modelValue', null)
    open.value = false
    return
  }
  const option = options.value[active.value]
  if (option) pick(option)
}

function onEscape(event: KeyboardEvent) {
  // The first Escape closes the list, not the dialog the field sits in.
  if (!open.value) return
  event.stopPropagation()
  open.value = false
  text.value = props.modelValue || ''
}
</script>

<template>
  <div class="relative">
    <input
      :id="inputId"
      v-model="text"
      type="text"
      role="combobox"
      :aria-expanded="open"
      :aria-controls="listId"
      :aria-activedescendant="open && options[active] ? `${listId}-${active}` : undefined"
      aria-autocomplete="list"
      autocomplete="off"
      :disabled="disabled"
      :placeholder="placeholder || `Search ${doctype}…`"
      class="po-input"
      @input="onInput"
      @focus="onFocus"
      @click="onClick"
      @blur="onBlur"
      @keydown.down.prevent="move(1)"
      @keydown.up.prevent="move(-1)"
      @keydown.enter="onEnter"
      @keydown.escape="onEscape"
    />
    <ul
      v-if="open && !disabled"
      :id="listId"
      role="listbox"
      class="absolute z-50 mt-1 max-h-56 w-full overflow-auto rounded-xl border border-gray-200 bg-white p-1 text-sm shadow-xl"
    >
      <li v-if="(loading || pending) && options.length === 0" class="px-3 py-1.5 text-gray-600">Searching…</li>
      <li v-else-if="failed" class="px-3 py-1.5 text-red-700">{{ failed }}</li>
      <li v-else-if="options.length === 0" class="px-3 py-1.5 text-gray-600">No matches</li>
      <li
        v-for="(option, index) in options"
        :id="`${listId}-${index}`"
        :key="option.value"
        role="option"
        :aria-selected="index === active"
        class="cursor-pointer rounded-lg px-3 py-2"
        :class="index === active ? 'bg-indigo-50 text-indigo-800' : ''"
        @mousedown.prevent="pick(option)"
        @mousemove="active = index"
      >
        <span class="text-gray-900">{{ option.label || option.value }}</span>
        <span
          v-if="option.description && option.description !== (option.label || option.value)"
          class="ml-2 text-xs text-gray-400"
        >{{ option.description }}</span>
      </li>
    </ul>
  </div>
</template>
