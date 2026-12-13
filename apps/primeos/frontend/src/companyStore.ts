import { ref } from 'vue'
import { createListResource } from 'frappe-ui'

// Shared across the app: the Executive Dashboard's company switcher sets this,
// and any page that wants to scope its data to one company (or the group-wide
// view) reads it. `null` means "All Companies (Group)".
export const activeCompany = ref<string | null>(null)

export const companies = createListResource({
  doctype: 'Company',
  fields: ['name', 'is_group', 'default_currency'],
  // Excludes ERPNext's own "_Test Company..." fixtures, left in the DB by its core test suite
  // (bench run-tests seeds and reuses them) — not real Prime Group entities.
  filters: { name: ['not like', '\\_Test%'] },
  orderBy: 'name asc',
  pageLength: 20,
  auto: true,
})
