import { reactive } from 'vue'
import { call } from 'frappe-ui'
import { resetCompanyContext } from './companyStore'
import { resetPermissions } from './permissions'
import { resetPlatform } from './platform'

interface SessionState {
  user: string | null
  fullName: string | null
  checked: boolean
}

// Frappe's auth is cookie-based (the `sid` session cookie, set by /api/method/login).
// On login it also sets plain, readable `user_id`/`full_name` cookies — reading those
// is the standard way a frontend app checks who's signed in, with no extra API call.
function readCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'))
  return match ? decodeURIComponent(match[1]) : null
}

export const session = reactive<SessionState>({
  user: null,
  fullName: null,
  checked: false,
})

export function isLoggedIn() {
  return Boolean(session.user) && session.user !== 'Guest'
}

export function fetchSession() {
  const user = readCookie('user_id')
  session.user = user && user !== 'Guest' ? user : null
  session.fullName = session.user ? readCookie('full_name') : null
  session.checked = true
}

export async function login(usr: string, pwd: string) {
  await call('login', { usr, pwd })
  resetCompanyContext()
  resetPermissions()
  resetPlatform()
  fetchSession()
}

export async function logout() {
  await call('logout')
  resetCompanyContext()
  resetPermissions()
  resetPlatform()
  session.user = null
  session.fullName = null
}
