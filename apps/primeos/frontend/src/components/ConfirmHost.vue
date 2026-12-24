<script setup lang="ts">
import { Dialog } from 'frappe-ui'
import DialogActions from './DialogActions.vue'
import { watch } from 'vue'
import { confirmState } from '../confirm'

// it can be asked from a panel that lies over the page: the question lies over that
watch(() => confirmState.open, (open) => document.documentElement.classList.toggle('po-confirming', open))

async function confirm() {
  const run = confirmState.run
  if (!run || confirmState.busy) return
  confirmState.busy = true
  try {
    // Close either way: a failure is reported by toast, and the record may have changed.
    await run()
  } finally {
    // If this dialog was dismissed and another confirmation opened while the action ran, that
    // newer one is left alone.
    if (confirmState.run === run) {
      confirmState.busy = false
      confirmState.open = false
    }
  }
}
</script>

<template>
  <Dialog v-model="confirmState.open" :title="confirmState.title">
    <template #default>
      <p class="whitespace-pre-line text-sm text-gray-600">{{ confirmState.message }}</p>
    </template>
    <template #actions>
      <DialogActions
        cancel-label="Back"
        :confirm-label="confirmState.confirmLabel"
        :busy="confirmState.busy"
        :danger="confirmState.danger"
        @cancel="confirmState.open = false"
        @confirm="confirm"
      />
    </template>
  </Dialog>
</template>
