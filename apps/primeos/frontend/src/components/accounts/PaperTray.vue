<script setup lang="ts">
import { fileSize } from '../../files'
import PickPapers from './PickPapers.vue'

// Papers chosen while a form is still being filled in. They are added once the entry is posted.
defineProps<{ id: string; label: string; busy?: boolean }>()
const papers = defineModel<File[]>({ required: true })
</script>

<template>
  <div role="group" :aria-labelledby="`${id}-label`">
    <span :id="`${id}-label`" class="po-label">{{ label }}</span>
    <ul v-if="papers.length" class="mb-2 space-y-1">
      <li v-for="(p, i) in papers" :key="i" class="acc-paper">
        <span class="acc-paper-icon"><span :class="p.type === 'application/pdf' ? 'lucide-file-text' : 'lucide-image'" class="size-5" aria-hidden="true" /></span>
        <span class="min-w-0 flex-1 truncate text-sm">{{ p.name }} · {{ fileSize(p.size) }}</span>
        <button type="button" class="acc-x" :disabled="busy" :aria-label="`Take off ${p.name}`" @click="papers = papers.filter((_, n) => n !== i)">
          <span class="lucide-x size-4" aria-hidden="true" />
        </button>
      </li>
    </ul>
    <PickPapers :id="id" :busy="busy" @pick="papers = [...papers, ...$event]" />
  </div>
</template>
