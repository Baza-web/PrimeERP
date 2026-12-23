<script setup lang="ts">
// The grounds from above, a numbered mark on each amenity: choosing one, on the picture or in the
// list, points it out in both.
import { computed, ref } from 'vue'

export interface SiteMark {
  x: number
  y: number
  number: number
  label: string
  group?: string
}
const props = defineProps<{ src: string; title: string; marks: SiteMark[]; ai?: boolean }>()
const on = ref<number | null>(null)
const groups = computed(() => {
  const map = new Map<string, SiteMark[]>()
  for (const m of [...props.marks].sort((a, b) => a.number - b.number)) map.set(m.group || '', [...(map.get(m.group || '') || []), m])
  return [...map].map(([name, marks]) => ({ name, marks }))
})
const chosen = computed(() => props.marks.find((m) => m.number === on.value) || null)
</script>

<template>
  <div class="po-site">
    <figure class="po-site-map">
      <img :src="src" :alt="title" />
      <button
        v-for="m in marks"
        :key="m.number"
        type="button"
        class="po-site-mark"
        :class="{ 'is-on': on === m.number }"
        :style="{ left: `${m.x}%`, top: `${m.y}%` }"
        :aria-label="m.label"
        :aria-pressed="on === m.number"
        @click="on = m.number"
        @pointerenter="(e) => e.pointerType === 'mouse' && (on = m.number)"
      ><span>{{ m.number }}</span></button>
      <figcaption aria-live="polite">{{ chosen ? `${chosen.number}. ${chosen.label}` : 'Choose a number to see what it is' }}</figcaption>
      <span v-if="ai" class="po-ai-tag">AI concept visual</span>
    </figure>
    <div v-for="g in groups" :key="g.name" class="po-site-list">
      <h4 v-if="g.name">{{ g.name }}</h4>
      <ol>
        <li v-for="m in g.marks" :key="m.number">
          <button type="button" :aria-pressed="on === m.number" @click="on = on === m.number ? null : m.number"><b>{{ m.number }}</b>{{ m.label }}</button>
        </li>
      </ol>
    </div>
  </div>
</template>
