<script setup lang="ts">
// The words buyers read about a project, written by whoever may edit its profile.
import { reactive, watch } from 'vue'
import { call, Dialog } from 'frappe-ui'
import DialogActions from '../DialogActions.vue'
import { act } from '../../docActions'
import { PARTS, type Profile, type ProfileLine } from './profile'

const open = defineModel<boolean>({ required: true })
const props = defineProps<{ project: string; profile: Profile | null }>()
const emit = defineEmits<{ saved: [profile: Profile] }>()

const blank = (): Profile => ({ tagline: '', developer: '', address: '', phone: '', website: '', about: '', location: '', picture_note: '', lines: [] })
const form = reactive({ ...blank(), part: PARTS[0] as ProfileLine['part'], busy: false })
watch(open, (is) => {
  if (is) Object.assign(form, blank(), props.profile || {}, { lines: (props.profile?.lines || []).map((l) => ({ ...l })), part: PARTS[0], busy: false })
})
const words: Record<ProfileLine['part'], [string, string, string]> = {
  Facts: ['Heading', 'Figure', 'What it is'],
  Team: ['Role', 'Name', 'About them'],
  Amenities: ['Heading', 'Amenity', 'Detail (optional)'],
  Specification: ['Heading', 'Item', 'What it is'],
}
const addLine = () => {
  const own = form.lines.filter((l) => l.part === form.part)
  form.lines.push({ part: form.part, section: own[own.length - 1]?.section || '', title: '', detail: '' })
}
async function save() {
  if (form.busy) return
  form.busy = true
  let saved: Profile | null = null
  const { lines, part: _part, busy: _busy, ...texts } = form
  const ok = await act('Saved', async () => {
    saved = await call('primeos.property.studio.save_profile', { project: props.project, texts: JSON.stringify(texts), lines: JSON.stringify(lines) })
  })
  form.busy = false
  if (ok && saved) emit('saved', saved)
}
</script>

<template>
  <Dialog v-model="open" title="What buyers read about the project" size="3xl">
    <template #default>
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div><label class="po-label" for="prof-tag">Tagline</label><input id="prof-tag" v-model="form.tagline" class="po-input" maxlength="140" /></div>
        <div><label class="po-label" for="prof-dev">Developer</label><input id="prof-dev" v-model="form.developer" class="po-input" maxlength="140" /></div>
        <div class="sm:col-span-2"><label class="po-label" for="prof-about">About the project</label><textarea id="prof-about" v-model="form.about" class="po-input" rows="5" /><p class="po-help">Leave an empty line between paragraphs.</p></div>
        <div class="sm:col-span-2"><label class="po-label" for="prof-place">About the place</label><textarea id="prof-place" v-model="form.location" class="po-input" rows="4" /></div>
        <div class="sm:col-span-2"><label class="po-label" for="prof-addr">Address</label><input id="prof-addr" v-model="form.address" class="po-input" maxlength="140" /></div>
        <div><label class="po-label" for="prof-phone">Phone</label><input id="prof-phone" v-model="form.phone" class="po-input" maxlength="140" inputmode="tel" /></div>
        <div><label class="po-label" for="prof-web">Website</label><input id="prof-web" v-model="form.website" class="po-input" maxlength="140" /></div>
        <div class="sm:col-span-2"><label class="po-label" for="prof-note">Note with the pictures</label><input id="prof-note" v-model="form.picture_note" class="po-input" placeholder="Pictures are for illustration only." /></div>
      </div>
      <div class="po-tabs mt-6" role="tablist" aria-label="Lists">
        <button v-for="p in PARTS" :key="p" type="button" role="tab" class="po-tab" :class="form.part === p ? 'po-tab-active' : ''" :aria-selected="form.part === p" @click="form.part = p">{{ p }}</button>
      </div>
      <div class="mt-3">
        <template v-for="(l, i) in form.lines" :key="i">
          <div v-if="l.part === form.part" class="po-prof-row">
            <input v-model="l.section" class="po-input" :aria-label="words[form.part][0]" :placeholder="words[form.part][0]" maxlength="140" />
            <input v-model="l.title" class="po-input" :aria-label="words[form.part][1]" :placeholder="words[form.part][1]" maxlength="140" />
            <input v-model="l.detail" class="po-input" :aria-label="words[form.part][2]" :placeholder="words[form.part][2]" />
            <button type="button" class="po-btn !min-h-11 !px-0 justify-center" :aria-label="`Remove ${l.title || 'this line'}`" @click="form.lines.splice(i, 1)"><span class="lucide-x size-4" aria-hidden="true" /></button>
          </div>
        </template>
        <button type="button" class="po-btn min-h-11" @click="addLine"><span class="lucide-plus size-4" aria-hidden="true" /> Add a line</button>
      </div>
    </template>
    <template #actions>
      <DialogActions confirm-label="Save" :busy="form.busy" @cancel="open = false" @confirm="save" />
    </template>
  </Dialog>
</template>
