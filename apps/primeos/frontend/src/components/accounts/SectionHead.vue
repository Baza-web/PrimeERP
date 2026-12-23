<script setup lang="ts">
import { company, currency, day } from '../../accounts'

// The top of every page here: what it is, and taking it away (a file, or paper).
defineProps<{ title: string; sub?: string; csv?: boolean; print?: boolean; from?: string; to?: string; on?: string; noExport?: boolean }>()
defineEmits<{ csv: [] }>()
const printPage = () => window.print()
</script>

<template>
  <div class="mb-4 flex flex-wrap items-start justify-between gap-3">
    <div class="min-w-0">
      <h2 class="po-page-title">{{ title }}</h2>
      <p v-if="sub" class="po-page-sub acc-screen !mb-0">{{ sub }}</p>
      <p class="acc-print-only">
        {{ company }} · {{ currency }}<span v-if="from"> · {{ day(from) }} to {{ day(to) }}</span
        ><span v-if="on"> · {{ day(on) }}</span>
      </p>
    </div>
    <div class="acc-screen flex flex-wrap gap-2">
      <button v-if="csv" type="button" class="po-btn" :disabled="noExport" @click="$emit('csv')">
        <span class="lucide-download size-4" aria-hidden="true" />Export CSV
      </button>
      <button v-if="print" type="button" class="po-btn" :disabled="noExport" @click="printPage">
        <span class="lucide-printer size-4" aria-hidden="true" />Print
      </button>
      <slot />
    </div>
  </div>
</template>
