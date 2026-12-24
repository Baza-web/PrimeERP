<script setup lang="ts">
// The view from a home. First the photographic pictures that fit its side of the building and its height,
// the brochure's before an AI one; then, to look round in, the picture drawn from where it really stands.
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import PanoramaViewer from './PanoramaViewer.vue'
import type { Outlook, Sight } from './plate'

const OutlookViewer = defineAsyncComponent(() => import('./OutlookViewer.vue'))
const props = defineProps<{ sights: Sight[]; outlook?: Outlook | null; label?: string | null }>()
const emit = defineEmits<{ drawn: [boolean] }>()

const pick = ref(0)
const sight = computed(() => props.sights[pick.value] || (props.outlook ? null : props.sights[0]) || null)
const choices = computed(() => props.sights.length + (props.outlook ? 1 : 0))
// another home on the same side and at the same height keeps the picture that is open
watch(
  () => [...props.sights.map((s) => s.src), props.outlook?.day].join(),
  () => (pick.value = 0),
)
watch(sight, (s) => emit('drawn', !s), { immediate: true })
</script>

<template>
  <div class="po-homeview">
    <Transition name="po-fade">
      <PanoramaViewer v-if="sight" :key="sight.src" class="po-homeview-picture" :src="sight.src" :title="sight.title" plain />
      <OutlookViewer v-else-if="outlook" :view="outlook" :label="label" />
    </Transition>
    <span v-if="sight?.ai" class="po-ai-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> AI concept visual</span>
    <div class="po-homeview-bar" :class="{ 'is-drawn': !sight }">
      <p v-if="sight">{{ sight.title }}</p>
      <div v-if="choices > 1" role="group" aria-label="Pictures of the view">
        <button v-for="(s, i) in sights" :key="s.src" type="button" :aria-pressed="pick === i" :aria-label="s.title" @click="pick = i">
          <img :src="s.src" alt="" loading="lazy" />
        </button>
        <button v-if="outlook" type="button" class="is-round" :aria-pressed="!sight" @click="pick = sights.length">
          <span class="lucide-rotate-3d size-4" aria-hidden="true" /> Look round
        </button>
      </div>
    </div>
  </div>
</template>
