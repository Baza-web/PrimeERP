<script setup lang="ts">
import { ref } from 'vue'
import { toast } from 'frappe-ui'
import { ask, changed, day } from '../../accounts'
import { errorMessage } from '../../docActions'
import { addPapers, fileSize } from '../../files'
import PickPapers from './PickPapers.vue'

// The papers kept with one entry: photos of receipts, bills and slips.
interface Paper {
  name: string
  file_name: string
  file_url: string
  file_size: number
  creation: string
  by: string
  can_remove: boolean
}
const props = defineProps<{ type: string; no: string; files: Paper[]; mayAdd: boolean }>()
const busy = ref(false)
const error = ref('')
const asking = ref('')
const picture = (f: Paper) => /\.(jpe?g|png|webp|gif)$/i.test(f.file_url)

async function add(files: File[]) {
  busy.value = true
  error.value = ''
  const failed = await addPapers(props.type, props.no, files)
  if (failed.length < files.length) toast.success(files.length - failed.length === 1 ? 'It is added.' : 'They are added.')
  error.value = failed.map((x) => `${x.name}: ${x.why}`).join(' ')
  // the entry may have been closed meanwhile, and its message with it
  if (failed.length) toast.error(`Not added: ${error.value}`, { duration: 12000 })
  busy.value = false
  changed.value++
}
async function remove(f: Paper) {
  busy.value = true
  error.value = ''
  try {
    await ask('receipts.remove_file', { file: f.name })
    toast.success(`${f.file_name} is removed.`)
    changed.value++
  } catch (e) {
    error.value = errorMessage(e)
  }
  asking.value = ''
  busy.value = false
}
</script>

<template>
  <section class="mt-5" aria-label="Receipts and papers">
    <h3 class="po-section-title">Receipts and papers</h3>
    <p v-if="!files.length" class="mb-2 text-[13px]" style="color: var(--po-muted)">None yet.</p>
    <ul v-else class="mb-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
      <li v-for="f in files" :key="f.name" class="acc-paper">
        <a :href="f.file_url" target="_blank" rel="noopener" class="flex min-w-0 flex-1 items-center gap-3">
          <img v-if="picture(f)" :src="f.file_url" :alt="`${f.file_name}, opens in full`" loading="lazy" />
          <span v-else class="acc-paper-icon"><span class="lucide-file-text size-5" aria-hidden="true" /></span>
          <span class="min-w-0">
            <span class="block truncate text-sm font-semibold" style="color: var(--po-ink)">{{ f.file_name }}</span>
            <span class="block truncate text-xs" style="color: var(--po-muted)">{{ day(f.creation) }} · {{ f.by }} · {{ fileSize(f.file_size) }}</span>
          </span>
        </a>
        <template v-if="f.can_remove">
          <button v-if="asking !== f.name" type="button" class="acc-x" :disabled="busy" :aria-label="`Remove ${f.file_name}`" @click="asking = f.name">
            <span class="lucide-trash-2 size-4" aria-hidden="true" />
          </button>
          <button v-else type="button" class="po-btn po-btn-text-danger" :disabled="busy" @click="remove(f)">Remove</button>
        </template>
      </li>
    </ul>
    <PickPapers v-if="mayAdd" id="acc-paper" :busy="busy" @pick="add" />
    <div v-if="error" class="acc-error mt-3" role="alert">{{ error }}</div>
  </section>
</template>
