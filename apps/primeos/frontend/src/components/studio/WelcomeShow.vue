<script setup lang="ts">
// The opening for one buyer: what is around the building, then the building itself, with their name
// over it, and then the Studio. A few seconds long, and one press skips it.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps<{
  name: string
  project: string
  /** the pictures in order; each may be an AI visual, which is said */
  pictures: { src: string; ai: boolean; wide?: boolean }[]
}>()
const emit = defineEmits<{ done: [] }>()

const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
const step = ref(0)
const leaving = ref(false)
const skip = ref<HTMLButtonElement | null>(null)
const HOLD = 4600
let timer: number | undefined
const last = computed(() => step.value >= props.pictures.length - 1)

function next() {
  if (!last.value) {
    step.value++
    timer = window.setTimeout(next, HOLD)
  } else finish()
}
function finish() {
  if (leaving.value) return
  window.clearTimeout(timer)
  leaving.value = true
  timer = window.setTimeout(() => emit('done'), still ? 0 : 900)
}
onMounted(() => {
  skip.value?.focus()
  timer = window.setTimeout(next, HOLD)
})
onBeforeUnmount(() => window.clearTimeout(timer))
</script>

<template>
  <div class="po-welcome" :class="{ 'is-leaving': leaving }" role="dialog" aria-modal="true" :aria-label="`Welcome, ${name}`" @keydown.esc.stop="finish">
    <div v-for="(p, i) in pictures" :key="p.src" class="po-welcome-shot" :class="{ 'is-on': i === step, 'is-wide': p.wide, 'is-still': still }">
      <img :src="p.src" alt="" />
    </div>
    <div class="po-welcome-shade" aria-hidden="true" />
    <div class="po-welcome-words">
      <template v-if="step === 0">
        <div class="po-welcome-small">Welcome</div>
        <div class="po-welcome-name">{{ name }}</div>
      </template>
      <template v-else>
        <div class="po-welcome-small">This is</div>
        <div class="po-welcome-name">{{ project }}</div>
      </template>
    </div>
    <span v-if="pictures[step]?.ai" class="po-ai-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> AI concept visual</span>
    <button ref="skip" type="button" class="po-btn-glass po-welcome-skip" @click="finish">Go to the building <span class="lucide-arrow-right size-4" aria-hidden="true" /></button>
  </div>
</template>
