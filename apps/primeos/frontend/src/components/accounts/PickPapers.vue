<script setup lang="ts">
// Choosing photos or scans. On a phone the first button opens the camera straight away.
defineProps<{ busy?: boolean; id: string }>()
const emit = defineEmits<{ pick: [files: File[]] }>()
function picked(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files || [])
  input.value = ''
  if (files.length) emit('pick', files)
}
</script>

<template>
  <div class="flex flex-wrap gap-2">
    <label class="po-btn acc-pick acc-pick-camera" :class="{ 'opacity-60': busy }">
      <input :id="`${id}-camera`" type="file" accept="image/*" capture="environment" class="sr-only" :disabled="busy" @change="picked" />
      <span class="lucide-camera size-4" aria-hidden="true" />Take a photo
    </label>
    <label class="po-btn acc-pick" :class="{ 'opacity-60': busy }">
      <input :id="`${id}-file`" type="file" accept="image/*,application/pdf" multiple class="sr-only" :disabled="busy" @change="picked" />
      <span class="lucide-paperclip size-4" aria-hidden="true" />{{ busy ? 'Adding…' : 'Choose a photo or PDF' }}
    </label>
  </div>
</template>
