<script setup lang="ts">
import { computed } from 'vue'
import { money } from '../../accounts'

// Largest first; each bar opens what is behind it.
const props = defineProps<{ rows: { key: string; label: string; value: number }[] }>()
defineEmits<{ open: [key: string] }>()
const most = computed(() => Math.max(1, ...props.rows.map((r) => Math.abs(r.value))))
</script>

<template>
  <div class="acc-bars">
    <button v-for="r in rows" :key="r.key" type="button" @click="$emit('open', r.key)">
      <span class="mb-1 flex justify-between gap-3 text-[13px]" style="color: var(--po-ink-2)">
        <span class="truncate">{{ r.label }}</span>
        <span class="font-semibold tabular-nums" :class="{ 'acc-neg': r.value < 0 }">{{ money(r.value, 0) }}</span>
      </span>
      <span class="block h-2 rounded-full bg-gray-100">
        <span
          class="block h-2 rounded-full"
          :style="{ width: Math.max(1.5, (100 * Math.abs(r.value)) / most) + '%', background: r.value < 0 ? '#e11d48' : '#4f46e5' }"
        />
      </span>
    </button>
  </div>
</template>
