import { computed, ref } from 'vue'
import { createListResource, createResource } from 'frappe-ui'

// Shared across the app: the Executive Dashboard's company switcher sets this,
// and any page that wants to scope its data to one company (or the group-wide
// view) reads it. `null` means "All Companies (Group)".
export const activeCompany = ref<string | null>(null)

export const companies = createListResource({
  doctype: 'Company',
  fields: ['name', 'is_group', 'default_currency'],
  // Excludes ERPNext's own "_Test Company..." fixtures, left in the DB by its core test suite
  // (bench run-tests seeds and reuses them) — not real Prime Group entities.
  filters: { name: ['not like', '_Test%'] },
  orderBy: 'name asc',
  pageLength: 20,
})

// The session user's company scope (DATABASE_ARCHITECTURE.md §7): null when unrestricted (Super
// Admin), else the companies they are assigned. Every report is scoped server-side regardless;
// this only keeps the "all companies" wording honest for a restricted user.
export const companyScope = createResource({
  url: 'primeos.prime_os.access.my_company_scope',
})

// Both lists depend on who is signed in, so they are (re)loaded per user rather than once at
// import: otherwise a second user signing in on the same tab would inherit the first user's
// company list. The selected company is cleared at sign-in/sign-out (resetCompanyContext, called
// from session.ts) -- before any page mounts and fetches with it, which the server would refuse.
let loadedFor: string | null = null
export function loadCompanyContext(user: string | null) {
  if (!user || user === loadedFor) return
  loadedFor = user
  companies.reload()
  companyScope.reload()
}

export function resetCompanyContext() {
  activeCompany.value = null
  loadedFor = null
}

// What a company keeps its books in; with no company named, the one currency they all share, or
// nothing where they differ (an amount is then shown bare rather than under the wrong name).
export function currencyOf(company?: string | null): string {
  const rows = (companies.data || []) as { name: string; default_currency: string }[]
  if (company) return rows.find((c) => c.name === company)?.default_currency || ''
  const used = new Set(rows.map((c) => c.default_currency))
  return used.size === 1 ? rows[0].default_currency : ''
}

export const isRestricted = computed(() => Array.isArray(companyScope.data))

export const allCompaniesLabel = computed(() =>
  isRestricted.value ? 'All My Companies' : 'All Companies (Group)',
)

export const allCompaniesSubtitle = computed(() =>
  isRestricted.value
    ? `Your companies — ${(companyScope.data as string[]).join(', ')}`
    : 'Group-wide view — all companies',
)
