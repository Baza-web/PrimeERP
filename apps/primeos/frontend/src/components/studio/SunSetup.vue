<script setup lang="ts">
// Where the project stands and which way each view looks: set once, by whoever may edit the
// project. The place starts at the main city of the system's time zone; a direction is never guessed.
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../../docActions'
import { windOf, type SunSite } from './sun'

type Sun = SunSite & { faces: Record<string, number> }
const props = defineProps<{ project: string; views: string[]; sun: Sun | null }>()
const emit = defineEmits<{ close: []; saved: [sun: Sun] }>()
const panel = ref<HTMLElement | null>(null)
const place = reactive<{ latitude: number | string; longitude: number | string }>({ latitude: props.sun?.latitude ?? '', longitude: props.sun?.longitude ?? '' })
const city = ref('')
const zone = ref(props.sun?.time_zone ?? '')
const zones: string[] = (Intl as unknown as { supportedValuesOf?: (key: string) => string[] }).supportedValuesOf?.('timeZone') || []
const faces = reactive<Record<string, number | string>>(Object.fromEntries(props.views.map((v) => [v, props.sun?.faces[v] ?? ''])))
const error = ref('')
const busy = ref(false)
async function save() {
  const set = Object.fromEntries(Object.entries(faces).filter(([, at]) => at !== '').map(([v, at]) => [v, ((Number(at) % 360) + 360) % 360]))
  if (!Object.keys(set).length) return (error.value = 'Set the direction of at least one view.')
  busy.value = true
  error.value = ''
  try {
    emit('saved', await call('primeos.property.studio.save_sun', { project: props.project, latitude: place.latitude, longitude: place.longitude, time_zone: zone.value.trim(), faces: JSON.stringify(set) }))
  } catch (e) {
    error.value = errorMessage(e)
  }
  busy.value = false
}
const before = document.activeElement as HTMLElement | null
function keys(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.stopPropagation()
    return emit('close')
  }
  if (e.key !== 'Tab' || !panel.value) return
  const all = [...panel.value.querySelectorAll<HTMLElement>('button:not(:disabled), input')]
  const [a, z] = [all[0], all[all.length - 1]]
  if (e.shiftKey ? document.activeElement === a || document.activeElement === panel.value : document.activeElement === z) {
    e.preventDefault()
    ;(e.shiftKey ? z : a).focus()
  }
}
onMounted(async () => {
  panel.value?.focus()
  if (props.sun) return
  try {
    const at = await call('primeos.property.studio.sun_place', { project: props.project })
    zone.value ||= at.time_zone
    if (at.latitude === null || place.latitude !== '' || place.longitude !== '') return
    Object.assign(place, { latitude: at.latitude, longitude: at.longitude })
    city.value = at.city
  } catch {
    // it can be typed
  }
})
onBeforeUnmount(() => before?.focus?.())
</script>

<template>
  <div class="po-sell" @click.self="emit('close')">
    <form ref="panel" class="po-sell-panel" role="dialog" aria-modal="true" aria-label="Set the directions" tabindex="-1" @keydown="keys" @submit.prevent="save">
      <header class="po-sell-head">
        <div class="min-w-0">
          <div class="text-2xl font-extrabold tracking-tight">Set the directions</div>
          <div class="text-sm opacity-85">Once for the whole project</div>
        </div>
        <button type="button" class="po-btn-glass !px-3" aria-label="Close" @click="emit('close')"><span class="lucide-x size-5" aria-hidden="true" /></button>
      </header>
      <div class="po-sell-body">
        <section>
          <p class="mb-4 text-sm text-gray-600">Which way do the windows of each view look? Take it from the site plan, or stand with your back to the building and read the compass on your phone. North is 0, east 90, south 180, west 270.</p>
          <div v-for="(v, i) in views" :key="v" class="mb-3">
            <label :for="`po-face-${i}`" class="po-label">{{ v }}, in degrees</label>
            <div class="flex items-center gap-3">
              <input :id="`po-face-${i}`" v-model="faces[v]" type="number" inputmode="numeric" min="0" max="360" step="any" class="po-input !w-32" />
              <span class="text-sm text-gray-600">{{ faces[v] === '' ? 'Not set' : `Looks ${windOf(Number(faces[v]))}` }}</span>
            </div>
          </div>
        </section>
        <section>
          <div class="grid grid-cols-2 gap-3">
            <div><label for="po-lat" class="po-label">Latitude</label><input id="po-lat" v-model="place.latitude" type="number" step="any" min="-66" max="66" required class="po-input" /></div>
            <div><label for="po-lon" class="po-label">Longitude</label><input id="po-lon" v-model="place.longitude" type="number" step="any" min="-180" max="180" required class="po-input" /></div>
          </div>
          <p class="mt-2 text-sm text-gray-600">{{ city ? `This is ${city}. Change it if the project is somewhere else.` : 'Where the project stands.' }}</p>
          <label for="po-zone" class="po-label mt-3">Time zone there</label>
          <input id="po-zone" v-model="zone" list="po-zones" required class="po-input" autocomplete="off" placeholder="Asia/Colombo" />
          <datalist id="po-zones"><option v-for="z in zones" :key="z" :value="z" /></datalist>
        </section>
        <p v-if="error" class="text-sm font-semibold text-red-700" role="alert">{{ error }}</p>
        <button type="submit" class="po-btn-gold min-h-12 w-full justify-center" :disabled="busy">{{ busy ? 'Saving…' : 'Save' }}</button>
      </div>
    </form>
  </div>
</template>
