<script setup lang="ts">
// The footer of every PRIME OS dialog. The confirm button is disabled while the action runs,
// so a double click cannot send it twice.
defineProps<{
  confirmLabel?: string
  cancelLabel?: string
  busy?: boolean
  disabled?: boolean
  danger?: boolean
  hideConfirm?: boolean
}>()
defineEmits<{ cancel: []; confirm: [] }>()
</script>

<template>
  <div class="flex justify-end gap-2">
    <button type="button" class="po-btn" :disabled="busy" @click="$emit('cancel')">
      {{ cancelLabel || 'Cancel' }}
    </button>
    <button
      v-if="!hideConfirm"
      type="button"
      :class="danger ? 'po-btn-danger' : 'po-btn-primary'"
      :disabled="busy || disabled"
      @click="$emit('confirm')"
    >
      {{ busy ? 'Working…' : confirmLabel || 'Confirm' }}
    </button>
  </div>
</template>
