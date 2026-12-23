import { createResource } from 'frappe-ui'

// Records hold a project's number (PROJ-0003); people know it by its name. The names are read
// once and shared by every screen. Someone who may not read projects keeps seeing the number.

const names = createResource({
  url: 'frappe.client.get_list',
  params: { doctype: 'Project', fields: ['name', 'project_name'], limit_page_length: 0 },
  transform: (rows: { name: string; project_name: string }[]) => Object.fromEntries(rows.map((p) => [p.name, p.project_name])),
})
const askedFor = new Set<string>()

export function projectName(project?: string | null): string {
  if (!project) return ''
  const name = names.data?.[project]
  // unknown: not read yet, or made since. Asked for once each, so a missing one does not loop.
  if (!name && !askedFor.has(project)) {
    askedFor.add(project)
    if (!names.loading) queueMicrotask(() => names.fetch().catch(() => undefined))
  }
  return name || project
}
