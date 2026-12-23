<script lang="ts">
// The bell in the top bar: what the person has been told, by the Management Panel's hourly check and
// by the daily alerts. Kept outside the component so that moving between screens does not empty it.
import { ref } from 'vue'
import { call } from 'frappe-ui'

interface Notice {
  name: string
  subject: string
  creation: string
  read: boolean
  route: string | null
}
const notices = ref<{ unread: number; rows: Notice[] }>({ unread: 0, rows: [] })
let asked = 0
async function load(force = false) {
  // once a minute is plenty: the check behind it runs once an hour
  if (!force && Date.now() - asked < 60_000) return
  asked = Date.now()
  try {
    notices.value = await call('primeos.prime_os.watch.bell')
  } catch {
    // signed out or offline: the bell keeps what it had
  }
}
</script>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const open = ref(false)
const root = ref<HTMLElement | null>(null)
const button = ref<HTMLElement | null>(null)

const when = (v: string) => {
  const d = new Date(v.replace(' ', 'T').slice(0, 19))
  return `${d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}, ${d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`
}
async function seen(name?: string) {
  try {
    notices.value = await call('primeos.prime_os.watch.seen', { name })
  } catch {
    // it stays unread and can be tried again
  }
}
function go(n: Notice) {
  if (!n.read) seen(n.name)
  open.value = false
  router.push(n.route ? `/prime-os/${n.route}` : '/prime-os/panel')
}
function toggle() {
  open.value = !open.value
  if (open.value) {
    load(true)
    nextTick(() => root.value?.querySelector<HTMLElement>('.po-bell-list button, .po-bell-foot a')?.focus())
  }
}
function close(back = false) {
  if (!open.value) return
  open.value = false
  if (back) button.value?.focus()
}
const outside = (e: Event) => {
  if (!root.value?.contains(e.target as Node)) close()
}
const visible = () => document.visibilityState === 'visible' && load()
let timer = 0
onMounted(() => {
  load()
  timer = window.setInterval(visible, 120_000)
  document.addEventListener('pointerdown', outside)
  document.addEventListener('visibilitychange', visible)
})
onBeforeUnmount(() => {
  window.clearInterval(timer)
  document.removeEventListener('pointerdown', outside)
  document.removeEventListener('visibilitychange', visible)
})
</script>

<template>
  <div ref="root" class="po-bell" @keydown.esc.stop="close(true)">
    <button
      ref="button"
      type="button"
      class="po-bell-button"
      :aria-label="notices.unread ? `Notices, ${notices.unread} not read` : 'Notices'"
      :aria-expanded="open"
      aria-haspopup="true"
      @click="toggle"
    >
      <span class="lucide-bell size-5" aria-hidden="true" />
      <span v-if="notices.unread" class="po-bell-count" aria-hidden="true">{{ notices.unread > 99 ? '99+' : notices.unread }}</span>
    </button>
    <div v-if="open" class="po-bell-panel" role="dialog" aria-label="Notices">
      <div class="po-bell-head">
        <strong>Notices</strong>
        <button v-if="notices.unread" type="button" class="po-link min-h-11 text-sm" @click="seen()">Mark all as read</button>
      </div>
      <ul v-if="notices.rows.length" class="po-bell-list">
        <li v-for="n in notices.rows" :key="n.name">
          <button type="button" :class="{ 'po-bell-new': !n.read }" @click="go(n)">
            <span class="po-bell-dot" aria-hidden="true" />
            <span class="min-w-0">
              <span class="block">{{ n.subject }}<span v-if="!n.read" class="sr-only"> (not read)</span></span>
              <small>{{ when(n.creation) }}</small>
            </span>
          </button>
        </li>
      </ul>
      <p v-else class="px-4 py-6 text-center text-sm" style="color: var(--po-muted)">Nothing has needed telling you.</p>
      <div class="po-bell-foot">
        <router-link to="/prime-os/panel" class="po-link inline-flex min-h-11 items-center gap-1.5 text-sm" @click="open = false">
          <span class="lucide-radar size-4" aria-hidden="true" /> Open the Management Panel
        </router-link>
      </div>
    </div>
  </div>
</template>
