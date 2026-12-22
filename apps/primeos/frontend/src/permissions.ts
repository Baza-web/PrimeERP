import { reactive } from 'vue'
import { call } from 'frappe-ui'

// What the signed-in user may do, per doctype, straight from Frappe's role permissions. The UI
// uses it only to decide which action buttons to show; the server enforces every write itself.

type Ptype = 'read' | 'write' | 'create' | 'submit' | 'cancel' | 'delete'

const perms = reactive<Record<string, Partial<Record<Ptype, boolean>>>>({})
const requested = new Set<string>()
// Bumped at sign-in/sign-out so an answer still in flight for the previous user is dropped.
let generation = 0

export function loadPermissions(doctypes: string[]) {
  const missing = doctypes.filter((d) => !requested.has(d))
  if (!missing.length) return
  missing.forEach((d) => requested.add(d))
  const mine = generation
  call('primeos.prime_os.access.my_permissions', { doctypes: missing })
    .then((result: Record<string, Partial<Record<Ptype, boolean>>>) => {
      if (mine === generation) Object.assign(perms, result || {})
    })
    .catch(() => {
      if (mine === generation) missing.forEach((d) => requested.delete(d))
    })
}

/** False until the answer has loaded, so a button never flashes for a user who cannot use it. */
export function can(doctype: string, ptype: Ptype = 'create'): boolean {
  return !!perms[doctype]?.[ptype]
}

export function resetPermissions() {
  generation++
  requested.clear()
  for (const key of Object.keys(perms)) delete perms[key]
}
