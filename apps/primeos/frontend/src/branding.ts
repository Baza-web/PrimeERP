import { reactive } from 'vue'
import { call } from 'frappe-ui'

// Whose system this is. Every business has its own site and the sign-in pages would otherwise
// look alike, so the site says its business name (and, where it chose to, its companies).

export const branding = reactive({ loaded: false, name: '', companies: [] as string[], product: 'PRIME OS', sampleData: false })

let asking: Promise<void> | null = null

export function loadBranding(): Promise<void> {
  if (branding.loaded) return Promise.resolve()
  if (!asking) {
    asking = call('primeos.prime_os.branding.get')
      .then((r: any) => {
        branding.name = r?.business_name || ''
        branding.companies = Array.isArray(r?.companies) ? r.companies : []
        branding.product = r?.product || 'PRIME OS'
        branding.sampleData = !!r?.sample_data
        branding.loaded = true
      })
      // no answer: the page stays unnamed and the next screen asks again
      .catch(() => undefined)
      .then(() => {
        asking = null
      })
  }
  return asking
}
