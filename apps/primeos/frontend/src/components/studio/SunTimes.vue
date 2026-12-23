<script setup lang="ts">
// When the sun is in each room on the day chosen, as a plain line of words and a bar for each room;
// and what the working counts.
import { computed } from 'vue'
import { clock, inWords, mainRoom, windOf, type SunHome } from './sun'

const props = defineProps<{ light: SunHome }>()
const day = computed(() => props.light.ready!)
const span = computed(() => props.light.last - props.light.first || 1)
const left = (h: number) => `${((h - props.light.first) / span.value) * 100}%`
const times = (t: [number, number][]) => t.map(([a, b]) => `${clock(a)} to ${clock(b)}`).join(' and ')
const main = computed(() => mainRoom(day.value.rooms))
const when = computed(() => (props.light.day === props.light.days[0].key ? 'today' : `on ${props.light.days.find((d) => d.key === props.light.day)?.label}`))
const line = computed(() =>
  main.value?.times.length
    ? `The sun reaches the ${inWords(main.value)} from ${times(main.value.times)} ${when.value}.`
    : `No direct sun reaches the ${main.value ? inWords(main.value) : 'home'} ${when.value}: daylight only.`,
)
</script>

<template>
  <div class="po-sun-times">
    <div class="flex flex-wrap gap-2" role="group" aria-label="Day of the year">
      <button v-for="d in light.days" :key="d.key" type="button" class="po-chip" :aria-pressed="light.day === d.key" @click="light.day = d.key">{{ d.label }}</button>
    </div>
    <p class="mt-3 text-lg font-bold" aria-live="polite">{{ line }}</p>
    <ul class="mt-3 space-y-2">
      <li v-for="r in day.rooms" :key="r.key">
        <div class="flex justify-between gap-3 text-sm">
          <span class="font-semibold">{{ r.label }}</span>
          <span class="tabular-nums">{{ times(r.times) || 'No direct sun' }}</span>
        </div>
        <div class="po-sun-track" aria-hidden="true">
          <i v-for="([a, b], i) in r.times" :key="i" :style="{ left: left(a), width: `${((b - a) / span) * 100}%` }" />
          <b :style="{ left: left(light.hour) }" />
        </div>
      </li>
    </ul>
    <p class="mt-3 text-xs opacity-80">
      <template v-if="day.rise !== null && day.set !== null">Sunrise {{ clock(day.rise) }}, sunset {{ clock(day.set) }}. </template>{{ day.real ? 'The balcony' : day.unit.view }} looks {{ windOf(day.faces) }}. <template v-if="day.real">Worked out from the sun's path and the way the home stands on the floor plan. Clouds, balconies above, nearby buildings and the rest of the building are not counted.</template><template v-else>Worked out from the sun's path for a sample layout with glass to 2.3 m and a balcony above{{ day.unit.size ? '' : ', taken as 1,000 ft² because its size is not recorded' }}. Clouds, nearby buildings and the other wings are not counted.</template>
    </p>
    <slot />
  </div>
</template>
