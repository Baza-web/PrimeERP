<script setup lang="ts">
// What lies over the Studio on the big screen: the code to scan while it waits, then one quiet line that
// says what is on show, and the homes the buyer loves. Nothing here can be pressed by the buyer but the
// two buttons that appear when the mouse is moved.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { big, stop } from './bigScreen'
import HeartMark from './HeartMark.vue'

defineProps<{
  /** something of the phone is on show */
  live: boolean
  loading: boolean
  title: string
  line: string
  facts: string[]
  price: string
  demoPrice: boolean
  loved: { name: string; code: string }[]
  /** the home on show is one of them */
  isLoved: boolean
  /** a film over everything */
  film: { src: string; title: string; ai: boolean } | null
  sample: string
}>()

const full = ref(!!document.fullscreenElement)
async function fill() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await document.documentElement.requestFullscreen()
  } catch {
    // it fills the window as it is
  }
}
const onFull = () => (full.value = !!document.fullscreenElement)

// the buttons and the pointer go away when the mouse rests
const awake = ref(true)
let rests: number | undefined
function stir() {
  awake.value = true
  window.clearTimeout(rests)
  rests = window.setTimeout(() => (awake.value = false), 3500)
}
// a screen that falls asleep in the middle of a visit helps nobody
let lock: { release: () => Promise<void> } | null = null
async function stayOn() {
  if (document.visibilityState !== 'visible') return
  try {
    lock = await (navigator as any).wakeLock?.request('screen')
  } catch {
    lock = null
  }
}
// nothing behind it can be reached, not with the keyboard or a remote control either
const app = document.getElementById('app')
onMounted(() => {
  if (app) app.inert = true
  stir()
  stayOn()
  document.addEventListener('fullscreenchange', onFull)
  document.addEventListener('visibilitychange', stayOn)
})
onBeforeUnmount(() => {
  if (app) app.inert = false
  window.clearTimeout(rests)
  lock?.release().catch(() => undefined)
  document.removeEventListener('fullscreenchange', onFull)
  document.removeEventListener('visibilitychange', stayOn)
})
async function end() {
  if (document.fullscreenElement) await document.exitFullscreen().catch(() => undefined)
  stop()
}
const spaced = (code: string) => `${code.slice(0, 3)} ${code.slice(3)}`
</script>

<template>
  <Teleport to="body">
  <div class="po-screen" :class="{ 'is-asleep': !awake && live }" @pointermove="stir" @pointerdown="stir">
    <Transition name="po-fade">
      <div v-if="!live" class="po-screen-wait">
        <div class="po-screen-card">
          <template v-if="big.by">
            <span class="po-sell-tick mx-auto"><span class="lucide-check size-9" aria-hidden="true" /></span>
            <h2>Ready when you are</h2>
            <p>{{ big.by }} is leading from their phone. Open a project there and it appears here.</p>
          </template>
          <template v-else>
            <h2>Lead this screen from your phone</h2>
            <p>Scan with the phone’s camera, or open the Studio on it, choose Big screen and type the code.</p>
            <!-- eslint-disable-next-line vue/no-v-html -->
            <div class="po-screen-qr" v-html="big.svg" />
            <div class="po-screen-code" :aria-label="`Code ${big.code.split('').join(' ')}`">{{ spaced(big.code) }}</div>
          </template>
          <p v-if="!big.here" class="po-screen-lost" role="status">No connection. Trying again…</p>
        </div>
      </div>
    </Transition>

    <Transition name="po-fade">
      <div v-if="live && film" class="po-screen-film">
        <video :src="film.src" autoplay muted playsinline loop :aria-label="film.title" />
        <span v-if="film.ai" class="po-ai-tag">Concept</span>
      </div>
    </Transition>

    <Transition name="po-fade">
      <div v-if="live && title && !film" class="po-screen-line">
        <div class="min-w-0">
          <div class="po-screen-title">{{ title }} <HeartMark v-if="isLoved" on /></div>
          <div v-if="line" class="po-screen-sub">{{ line }}</div>
        </div>
        <ul v-if="facts.length"><li v-for="f in facts" :key="f">{{ f }}</li></ul>
        <div v-if="price" class="po-screen-price">{{ price }}<span v-if="demoPrice" class="po-demo">Demo price</span></div>
      </div>
    </Transition>
    <TransitionGroup v-if="live && loved.length && !film" name="po-loved" tag="div" class="po-screen-loved" aria-label="Your favourites">
      <span key="heart" class="is-word"><HeartMark on /> Your favourites</span>
      <span v-for="h in loved" :key="h.name">{{ h.code }}</span>
    </TransitionGroup>
    <span v-if="live && sample" class="po-screen-sample">{{ sample }}</span>
    <p v-if="live && loading" class="po-screen-busy" role="status">One moment…</p>

    <div class="po-screen-tools">
      <button type="button" class="po-btn-glass" @click="fill"><span :class="full ? 'lucide-minimize' : 'lucide-maximize'" class="size-4" aria-hidden="true" /> {{ full ? 'Leave full screen' : 'Full screen' }}</button>
      <button type="button" class="po-btn-glass" @click="end"><span class="lucide-x size-4" aria-hidden="true" /> Close the big screen</button>
    </div>
  </div>
  </Teleport>
</template>
