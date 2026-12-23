import { reactive } from 'vue'
import { call } from 'frappe-ui'

// Is this the platform's own site (where the businesses are listed and opened), and may the
// person signed in run it? A business's own site answers "no" to both and shows no sign of the
// console. The server enforces this on every call; here it only decides what the menu shows.

// What the business's subscription does not open (primeos/plans.py). Empty where it has no plan:
// everything is open then.
export interface PlanInfo {
  plan: string | null
  routes: string[]
  doctypes: string[]
  features: { key: string; name: string; from: string; routes: string[] }[]
}
const everything = (): PlanInfo => ({ plan: null, routes: [], doctypes: [], features: [] })

export const platform = reactive({ loaded: false, platform: false, admin: false, domain: '', plan: everything() })

/** Does the subscription open this feature, by its key in plans.json? */
export const planHas = (key: string) => !platform.plan.features.some((f) => f.key === key)
/** Does it open this screen? `path` is the full one, such as /prime-os/studio. */
export function planOpens(path: string) {
  const page = path.replace(/^\/prime-os\/?/, '').split('/')[0]
  return !platform.plan.routes.includes(page)
}
export const planHasDoctype = (doctype?: string) => !doctype || !platform.plan.doctypes.includes(doctype)

let asking: Promise<void> | null = null

const ask = () => call('primeos.saas_platform.api.context')
const wait = (ms: number) => new Promise((done) => setTimeout(done, ms))

export function loadPlatform(): Promise<void> {
  if (platform.loaded) return Promise.resolve()
  if (!asking) {
    asking = ask()
      // one more try: a dropped connection must not turn the platform's site into a business's
      .catch(() => wait(600).then(ask))
      .then((r: any) => {
        Object.assign(platform, { platform: !!r?.platform, admin: !!r?.admin, domain: r?.domain || '', plan: r?.plan || everything() })
        platform.loaded = true
      })
      // Still no answer: nothing is remembered, so the next screen asks again. Until then the
      // menu is a business's, and the server refuses every call that is not this site's to make.
      .catch(() => undefined)
      .then(() => {
        asking = null
      })
  }
  return asking
}

export function resetPlatform() {
  Object.assign(platform, { loaded: false, platform: false, admin: false, domain: '', plan: everything() })
  asking = null
}
