<script setup lang="ts">
// The view from a home: the photographic pictures that fit its side of the building and its height, and the
// picture made from where it really stands, to look round in. Which comes first: see photosLead.
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import PanoramaViewer from './PanoramaViewer.vue'
import { mirrored } from './bigScreen'
import { photosLead, type Outlook, type Sight } from './plate'

const OutlookViewer = defineAsyncComponent(() => import('./OutlookViewer.vue'))
const props = defineProps<{ sights: Sight[]; outlook?: Outlook | null; label?: string | null }>()
const emit = defineEmits<{ drawn: [boolean] }>()

/** the picture that is open; -1 is the drawn one */
const first = () => (photosLead(props.sights, props.outlook) ? 0 : -1)
const pick = ref(first())
mirrored('sight', pick)
const sight = computed(() => props.sights[pick.value] || (props.outlook ? null : props.sights[0]) || null)
const drawnFirst = computed(() => !photosLead(props.sights, props.outlook))
const choices = computed(() => props.sights.length + (props.outlook ? 1 : 0))
// another home on the same side and at the same height keeps the picture that is open
watch(
  () => [...props.sights.map((s) => s.src), props.outlook?.day].join(),
  () => (pick.value = first()),
)
watch(sight, (s) => emit('drawn', !s), { immediate: true })
</script>

<template>
  <div class="po-homeview">
    <Transition name="po-fade">
      <PanoramaViewer v-if="sight" :key="sight.src" class="po-homeview-picture" :src="sight.src" :title="sight.title" plain />
      <OutlookViewer v-else-if="outlook" :view="outlook" :label="label" />
    </Transition>
    <span v-if="sight ? sight.ai : outlook?.concept" class="po-ai-tag"><span class="lucide-sparkles size-3.5" aria-hidden="true" /> Concept</span>
    <div class="po-homeview-bar" :class="{ 'is-drawn': !sight }">
      <p v-if="sight">{{ sight.title }}</p>
      <div v-if="choices > 1" role="group" aria-label="Pictures of the view">
        <button v-if="outlook && drawnFirst" type="button" class="is-round" :aria-pressed="!sight" @click="pick = -1">
          <span class="lucide-rotate-3d size-4" aria-hidden="true" /> From the balcony
        </button>
        <button v-for="(s, i) in sights" :key="s.src" type="button" :aria-pressed="pick === i" :aria-label="s.title" @click="pick = i">
          <img :src="s.src" alt="" loading="lazy" />
        </button>
        <button v-if="outlook && !drawnFirst" type="button" class="is-round" :aria-pressed="!sight" @click="pick = -1">
          <span class="lucide-rotate-3d size-4" aria-hidden="true" /> Look round
        </button>
      </div>
    </div>
  </div>
</template>
