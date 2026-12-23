<script setup lang="ts">
import { ref, watch } from 'vue'
import { call, createResource, Dialog, toast } from 'frappe-ui'
import { errorMessage } from '../docActions'

// The files kept with one record: a scanned contract, a buyer's ID, a signed handover sheet.
// Uploads go through Frappe's own upload, which asks for write access to the record; every file
// is private, so only people who may open the record can open it.
const props = defineProps<{ modelValue: boolean; doctype: string; name: string; title?: string; mayAdd?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [open: boolean] }>()

const files = createResource({ url: 'primeos.prime_os.documents_report.files_of' })
const busy = ref('')
const error = ref('')
const over = ref(false)

watch(
  () => [props.modelValue, props.doctype, props.name],
  () => {
    if (!props.modelValue || !props.name) return
    error.value = ''
    files.fetch({ doctype: props.doctype, name: props.name })
  },
  { immediate: true },
)
const reload = () => files.fetch({ doctype: props.doctype, name: props.name })

async function add(list: FileList | null | undefined) {
  if (!list?.length || busy.value) return
  error.value = ''
  for (const file of Array.from(list)) {
    busy.value = file.name
    const body = new FormData()
    body.append('file', file, file.name)
    body.append('is_private', '1')
    body.append('doctype', props.doctype)
    body.append('docname', props.name)
    try {
      const res = await fetch('/api/method/upload_file', {
        method: 'POST',
        headers: { Accept: 'application/json', 'X-Frappe-CSRF-Token': (window as any).csrf_token || '' },
        body,
      })
      if (!res.ok) {
        const said = await res.json().catch(() => ({}))
        let words = res.status === 413 ? 'The file is too large.' : res.status >= 500 ? 'It could not be read. The file may be damaged.' : ''
        try {
          words = words || JSON.parse(JSON.parse(said._server_messages)[0]).message
        } catch {
          // no message came with it
        }
        throw new Error(words || (res.status === 403 ? 'You may not add files to this record.' : 'It could not be uploaded.'))
      }
      toast.success(`${file.name} added`)
    } catch (e) {
      error.value = `${file.name}: ${errorMessage(e)}`
    }
  }
  busy.value = ''
  reload()
}

const removing = ref('')
async function remove(row: { name: string; file_name: string }) {
  if (removing.value || !window.confirm(`Remove ${row.file_name}? It is deleted for everyone.`)) return
  removing.value = row.name
  error.value = ''
  try {
    await call('primeos.prime_os.documents_report.remove_file', { file: row.name })
  } catch (e) {
    error.value = errorMessage(e)
  }
  removing.value = ''
  reload()
}

function size(bytes: number) {
  return bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round((bytes || 0) / 1024))} KB`
}
</script>

<template>
  <Dialog :model-value="modelValue" :title="title || `Files of ${name}`" @update:model-value="emit('update:modelValue', $event)">
    <template #default>
      <label
        v-if="mayAdd"
        class="mb-4 flex min-h-24 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-gray-300 px-4 py-5 text-center text-sm text-gray-600 transition-colors focus-within:border-indigo-500 hover:border-indigo-400 hover:bg-indigo-50/50"
        :class="{ '!border-indigo-500 bg-indigo-50': over }"
        @dragover.prevent="over = true"
        @dragleave="over = false"
        @drop.prevent="((over = false), add($event.dataTransfer?.files))"
      >
        <input
          type="file"
          multiple
          class="sr-only"
          :disabled="!!busy"
          @change="(add(($event.target as HTMLInputElement).files), (($event.target as HTMLInputElement).value = ''))"
        />
        <span class="lucide-upload mb-1 size-5 text-indigo-600" aria-hidden="true" />
        <span class="font-medium text-gray-900">{{ busy ? `Adding ${busy}…` : 'Add files' }}</span>
        <span class="text-xs text-gray-500">A scan, a photo or a PDF. Only people who can open this record see them.</span>
      </label>
      <p v-if="error" class="mb-3 text-sm text-red-700" role="alert">{{ error }}</p>
      <p v-if="files.error" class="text-sm text-red-700">{{ errorMessage(files.error) }}</p>
      <p v-else-if="!files.data" class="text-sm text-gray-500">Loading…</p>
      <p v-else-if="!files.data.length" class="text-sm text-gray-500">No files yet.</p>
      <ul v-else class="divide-y divide-gray-100">
        <li v-for="f in files.data" :key="f.name" class="flex items-center gap-2 py-1">
          <a :href="f.file_url" target="_blank" rel="noopener" class="min-w-0 flex-1 py-2">
            <span class="block truncate text-sm font-medium text-indigo-700">{{ f.file_name }}</span>
            <span class="block text-xs text-gray-500">{{ size(f.file_size) }} · {{ String(f.creation).slice(0, 10) }}</span>
          </a>
          <button
            v-if="f.mine"
            type="button"
            class="flex size-11 shrink-0 items-center justify-center rounded-lg text-gray-500 hover:bg-gray-100"
            :disabled="removing === f.name"
            :aria-label="`Remove ${f.file_name}`"
            @click="remove(f)"
          >
            <span class="lucide-trash-2 size-4" aria-hidden="true" />
          </button>
        </li>
      </ul>
    </template>
  </Dialog>
</template>
