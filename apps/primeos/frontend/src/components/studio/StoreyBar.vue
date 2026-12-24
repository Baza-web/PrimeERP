<script setup lang="ts">
// The floors of one home, always in sight: the whole home, then each floor from its lowest.
import { type HomeStoreys, storeyHolds } from './storeys'

defineProps<{
  home: HomeStoreys
  /** the picture open now, by its place among the pictures */
  pick: number
  /** on a dark page */
  dark?: boolean
}>()
const emit = defineEmits<{ pick: [index: number] }>()
</script>

<template>
  <div class="po-storeys" :class="{ 'is-dark': dark }" role="group" aria-label="The floors of this home">
    <button v-if="home.whole >= 0" type="button" class="po-storey" :aria-pressed="pick === home.whole" @click="emit('pick', home.whole)">
      <span class="po-storey-n"><span class="lucide-layers size-4" aria-hidden="true" /></span>
      <span class="po-storey-words"><strong>Whole home</strong><small>{{ home.storeys.length }} floors{{ home.bedrooms ? ` · ${home.bedrooms} bedrooms` : '' }}</small></span>
    </button>
    <button v-for="(s, n) in home.storeys" :key="s.row" type="button" class="po-storey" :aria-pressed="pick === s.index" @click="emit('pick', s.index)">
      <span class="po-storey-n" aria-hidden="true">{{ n + 1 }}</span>
      <span class="po-storey-words"><strong>{{ s.name }}</strong><small>{{ storeyHolds(s) }}</small></span>
    </button>
  </div>
</template>
