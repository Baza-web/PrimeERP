<script setup lang="ts">
// HR: which account a person signs in with, and who answers their requests (prime_os/leave_desk.py).
import { computed, reactive, ref, watch } from 'vue'
import { call, Dialog } from 'frappe-ui'
import DialogActions from '../DialogActions.vue'
import { act, errorMessage } from '../../docActions'

const employee = defineModel<string | null>({ required: true })
const emit = defineEmits<{ saved: [] }>()
const open = computed({ get: () => !!employee.value, set: (on: boolean) => { if (!on) employee.value = null } })
const accounts = ref<{ user: string; name: string; employee: string | null }[]>([])
const form = reactive({ person: '', user: '', answers: '', busy: false, ready: false, error: '' })
watch(employee, async (name) => {
  if (!name) return
  Object.assign(form, { person: '', user: '', answers: '', ready: false, error: '' })
  try {
    const [list, who] = await Promise.all([call('primeos.prime_os.leave_desk.sign_ins'), call('primeos.prime_os.leave_desk.person', { employee: name })])
    accounts.value = list as typeof accounts.value
    const p = who as { person: string; user_id: string | null; leave_approver: string | null }
    Object.assign(form, { person: p.person, user: p.user_id || '', answers: p.leave_approver || '', ready: true })
  } catch (e) {
    form.error = errorMessage(e)
  }
})
const free = computed(() => accounts.value.filter((a) => !a.employee || a.employee === employee.value))
async function save() {
  form.busy = true
  const ok = await act('Saved', () => call('primeos.prime_os.leave_desk.set_person', { employee: employee.value, user_id: form.user, leave_approver: form.answers }))
  form.busy = false
  if (ok) { employee.value = null; emit('saved') }
}
</script>

<template>
  <Dialog v-model="open" :options="{ title: form.person ? `Sign-in of ${form.person}` : 'Sign-in' }">
    <template #body-content>
      <p v-if="form.error" class="po-alert" role="alert">{{ form.error }}</p>
      <p v-else-if="!form.ready" class="text-sm text-gray-500">Loading…</p>
      <div v-else class="grid gap-4">
        <div><label class="po-label" for="si-user">Signs in with</label>
          <select id="si-user" v-model="form.user" class="po-input"><option value="">Does not sign in</option><option v-for="a in free" :key="a.user" :value="a.user">{{ a.name }} ({{ a.user }})</option></select>
          <p class="mt-1 text-sm text-gray-600">They see their own leave and attendance, and nobody else's record. When their status becomes Left, this account is closed.</p></div>
        <div><label class="po-label" for="si-ans">Who answers their leave</label>
          <select id="si-ans" v-model="form.answers" class="po-input"><option value="">HR</option><option v-for="a in accounts.filter((x) => x.user !== form.user)" :key="a.user" :value="a.user">{{ a.name }}</option></select></div>
      </div>
    </template>
    <template #actions><DialogActions confirm-label="Save" :busy="form.busy" :disabled="!form.ready" @cancel="open = false" @confirm="save" /></template>
  </Dialog>
</template>
