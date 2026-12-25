<script setup lang="ts">
// The big screen from the salesperson's side: choosing which of the two this device is, and then a bar
// that stays in reach with what matters while the buyer watches: prices, hold, stop.
import { computed, nextTick, ref, watch } from 'vue'
import { big, join, openScreen, stop } from './bigScreen'

const asking = defineModel<boolean>('asking', { required: true })
const emit = defineEmits<{ joined: [] }>()
const code = ref('')
const small = window.matchMedia('(max-width: 767px)').matches
const clean = computed(() => code.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))
const panel = ref<HTMLElement | null>(null)
let before: HTMLElement | null = null
watch(asking, async (on) => {
  if (!on) {
    big.error = ''
    return before?.focus?.()
  }
  // an error that is there already says why a scanned square did not work
  code.value = ''
  before = document.activeElement as HTMLElement | null
  await nextTick()
  panel.value?.focus()
}, { flush: 'post' })
function round(e: KeyboardEvent) {
  const all = [...(panel.value?.querySelectorAll<HTMLElement>('button:not(:disabled), input') || [])]
  const [from, to] = e.shiftKey ? [all[0], all[all.length - 1]] : [all[all.length - 1], all[0]]
  if (document.activeElement !== from && !(e.shiftKey && document.activeElement === panel.value)) return
  e.preventDefault()
  to?.focus()
}
async function lead() {
  if (clean.value.length !== 6 || !(await join(clean.value))) return
  asking.value = false
  emit('joined')
}
async function be() {
  // the browser allows full screen only straight from a press
  document.documentElement.requestFullscreen?.().catch(() => undefined)
  if (await openScreen()) asking.value = false
  else if (document.fullscreenElement) document.exitFullscreen().catch(() => undefined)
}
</script>

<template>
  <div v-if="asking" class="po-sell" @click.self="asking = false">
    <div ref="panel" tabindex="-1" class="po-greet po-screen-ask outline-none" @keydown.tab="round" role="dialog" aria-modal="true" aria-labelledby="po-screen-ask" @keydown.esc.stop="asking = false">
      <div class="flex items-start justify-between gap-3">
        <h2 id="po-screen-ask" class="text-xl font-extrabold text-gray-900">Show it on the big screen</h2>
        <button type="button" class="po-btn !px-3" aria-label="Close" @click="asking = false"><span class="lucide-x size-5" aria-hidden="true" /></button>
      </div>
      <p class="mt-1 text-sm text-gray-600">The buyer watches the big screen; you lead it from your phone. Your guide, your notes and the prices stay with you.</p>
      <div class="mt-5 flex gap-4" :class="small ? 'flex-col' : 'flex-col-reverse'">
        <form class="po-screen-choice" @submit.prevent="lead">
          <label for="po-screen-code" class="font-bold text-gray-900">This is my phone</label>
          <p class="text-sm text-gray-600">Type the code from the big screen, or scan its square with the camera.</p>
          <div class="mt-3 flex gap-2">
            <input id="po-screen-code" v-model="code" class="po-input min-w-0 flex-1 text-center text-lg font-extrabold uppercase tracking-[0.25em]" maxlength="8" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="ABC DEF" :aria-invalid="!!big.error" />
            <button type="submit" class="po-btn-primary min-h-11" :disabled="clean.length !== 6 || big.busy">{{ big.busy ? 'Joining…' : 'Lead it' }}</button>
          </div>
        </form>
        <div class="po-screen-choice">
          <div class="font-bold text-gray-900">This is the big screen</div>
          <p class="text-sm text-gray-600">On the television or the computer the buyer looks at. It shows a code for your phone.</p>
          <button type="button" class="po-btn mt-3 min-h-11 w-full justify-center" @click="be"><span class="lucide-monitor size-4" aria-hidden="true" /> Use this one as the big screen</button>
        </div>
      </div>
      <p v-if="big.error" class="po-alert mt-4" role="alert">{{ big.error }}</p>
    </div>
  </div>

  <div v-if="big.role === 'phone'" class="po-remote" role="region" aria-label="Big screen">
    <span class="po-remote-state" :class="{ 'is-lost': !big.here, 'is-held': big.held }" role="status">
      <i aria-hidden="true" />{{ big.leaving ? 'Letting the screen go…' : !big.here ? 'The screen does not answer' : big.held ? 'Screen on hold' : 'On the big screen' }}
    </span>
    <button type="button" :aria-pressed="big.prices" :aria-label="big.prices ? 'Take the prices off the big screen' : 'Show the prices on the big screen'" @click="big.prices = !big.prices"><span :class="big.prices ? 'lucide-eye' : 'lucide-eye-off'" class="size-4" aria-hidden="true" /> Prices</button>
    <button type="button" :aria-pressed="big.held" :aria-label="big.held ? 'Let the screen follow again' : 'Hold the screen as it is while you look something up'" @click="big.held = !big.held"><span :class="big.held ? 'lucide-play' : 'lucide-pause'" class="size-4" aria-hidden="true" /> {{ big.held ? 'Go on' : 'Hold' }}</button>
    <button type="button" class="is-stop" aria-label="Stop showing on the big screen" @click="stop"><span class="lucide-x size-4" aria-hidden="true" /></button>
  </div>
</template>
