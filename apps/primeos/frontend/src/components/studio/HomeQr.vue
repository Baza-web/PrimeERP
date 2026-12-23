<script setup lang="ts">
// A home's QR code, large, for a buyer standing at the screen: scanned, it opens the home on their own
// phone, with the building, the brochure and a visit to book. No name and never a price.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { call } from 'frappe-ui'
import { errorMessage } from '../../docActions'

const props = defineProps<{ unit: { name: string; unit_code: string }; line: string; canSwitch: boolean; presenting: boolean; project: string }>()
const emit = defineEmits<{ close: [] }>()
const panel = ref<HTMLElement | null>(null)
const home = ref<{ svg: string; path: string; qr_off: number; gone: boolean } | null>(null)
const error = ref('')
const copied = ref(false)
const address = () => window.location.origin + home.value!.path
async function load() {
  try {
    home.value = (await call('primeos.property.buyer_link.qr_codes', { property_unit: props.unit.name })).homes[0]
  } catch (e) {
    error.value = errorMessage(e)
  }
}
async function toggle() {
  try {
    home.value!.qr_off = (await call('primeos.property.buyer_link.switch_qr', { property_unit: props.unit.name, on: home.value!.qr_off ? 1 : 0 })).qr_off
  } catch (e) {
    error.value = errorMessage(e)
  }
}
async function copy() {
  try {
    await navigator.clipboard.writeText(address())
    copied.value = true
    window.setTimeout(() => (copied.value = false), 2500)
  } catch {
    window.prompt('Copy this link', address())
  }
}
const before = document.activeElement as HTMLElement | null
function keys(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.stopPropagation()
    return emit('close')
  }
  if (e.key !== 'Tab' || !panel.value) return
  const all = [...panel.value.querySelectorAll<HTMLElement>('button:not(:disabled), a[href]')]
  const [a, z] = [all[0], all[all.length - 1]]
  if (e.shiftKey ? document.activeElement === a || document.activeElement === panel.value : document.activeElement === z) {
    e.preventDefault()
    ;(e.shiftKey ? z : a).focus()
  }
}
onMounted(() => {
  panel.value?.focus()
  load()
})
onBeforeUnmount(() => before?.focus?.())
</script>

<template>
  <div class="po-sell" @click.self="emit('close')">
    <div ref="panel" class="po-sell-panel" role="dialog" aria-modal="true" :aria-label="`QR code of ${unit.unit_code}`" tabindex="-1" @keydown="keys">
      <header class="po-sell-head">
        <div class="min-w-0">
          <div class="text-2xl font-extrabold tracking-tight">{{ unit.unit_code }}</div>
          <div class="text-sm opacity-85">{{ line }}</div>
        </div>
        <button type="button" class="po-btn-glass !px-3" aria-label="Close" @click="emit('close')"><span class="lucide-x size-5" aria-hidden="true" /></button>
      </header>
      <div class="po-sell-body text-center">
        <p v-if="error" class="po-alert" role="alert">{{ error }}</p>
        <p v-if="!home && !error" class="text-sm text-gray-500">Drawing the code…</p>
        <template v-if="home">
          <section>
            <h3 class="text-xl font-extrabold text-gray-900">Take this home with you</h3>
            <p class="mt-1 text-sm text-gray-600">Point your phone's camera at the code to walk through the home, see the building, keep the brochure and book a visit.</p>
            <!-- drawn by our own server from the home's own address -->
            <div class="po-qr" :class="{ 'opacity-20': home.qr_off || home.gone }" role="img" :aria-label="`QR code of ${unit.unit_code}`" v-html="home.svg" />
            <p v-if="home.gone" class="font-semibold text-red-700">This home is sold, so its page is closed.</p>
            <p v-else-if="home.qr_off" class="font-semibold text-red-700">Switched off: the code opens nothing.</p>
          </section>
          <section v-if="!presenting" class="grid gap-2">
            <a :href="home.path" target="_blank" rel="noopener" class="po-btn min-h-11 justify-center">Open the page</a>
            <button type="button" class="po-btn min-h-11 justify-center" @click="copy">{{ copied ? 'Copied' : 'Copy the link' }}</button>
            <router-link :to="`/prime-os/studio/qr/${encodeURIComponent(project)}`" class="po-btn min-h-11 justify-center"><span class="lucide-printer size-4" aria-hidden="true" /> Print the codes of every home</router-link>
            <button v-if="canSwitch && !home.gone" type="button" class="po-link min-h-11" @click="toggle">{{ home.qr_off ? 'Switch the code on' : 'Switch the code off' }}</button>
            <p class="text-xs text-gray-600">The page has no price on it. To show one, send the home to a buyer by name.</p>
          </section>
        </template>
      </div>
    </div>
  </div>
</template>
