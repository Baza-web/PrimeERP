// A request that changes something carries the session's token (window.csrf_token, put on the
// page by www/prime_os.py). A tab left open while the same person signed out and in again in
// another tab still holds the old session's token, and the server answers "Invalid Request".
// Here that answer is caught once: the new token is read from a fresh copy of the page and the
// request is sent again, so nothing the person typed is lost. Where somebody else is signed in
// now, the page is loaded again instead: what this tab shows is no longer theirs.
import { session } from './session'

const TOKEN = /window\["csrf_token"\]\s*=\s*"([0-9a-zA-Z]+)"/

function cookieUser(): string | null {
  const match = document.cookie.match(/(?:^|; )user_id=([^;]*)/)
  return match ? decodeURIComponent(match[1]) : null
}

export function startTokenRefresh() {
  const send = window.fetch.bind(window)
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const reply = await send(input, init)
    if (reply.status !== 400 || !init) return reply
    let stale = false
    try {
      stale = (await reply.clone().json())?.exc_type === 'CSRFTokenError'
    } catch {
      // not an answer of Frappe's
    }
    if (!stale) return reply
    if (cookieUser() !== session.user) {
      window.location.reload()
      return reply
    }
    try {
      const page = await send('/prime-os', { credentials: 'same-origin', cache: 'no-store' })
      const token = (await page.text()).match(TOKEN)?.[1]
      if (!token || token === window.csrf_token) return reply
      window.csrf_token = token
      const headers = new Headers(init.headers)
      headers.set('X-Frappe-CSRF-Token', token)
      return send(input, { ...init, headers })
    } catch {
      return reply
    }
  }
}
