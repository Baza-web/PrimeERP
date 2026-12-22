import { call, toast } from 'frappe-ui'

// Thin wrappers over Frappe's own document API. Every call goes through Frappe's normal
// permission checks (role permissions and Company User Permissions) and the doctype's own
// validation -- nothing here is a parallel write path.

export function errorMessage(e: any): string {
  const raw = e?.messages?.[0] || e?.message || 'Something went wrong.'
  // Frappe messages can carry markup (links, <details>). Reduce them to plain text with an inert
  // parser: assigning server text to innerHTML of a live element would run any handlers in it.
  const text = new DOMParser().parseFromString(String(raw), 'text/html').body.textContent
  return (text || '').trim() || 'Something went wrong.'
}

export function getDoc(doctype: string, name: string) {
  return call('frappe.client.get', { doctype, name })
}

export function insertDoc(doc: Record<string, any>) {
  return call('frappe.client.insert', { doc })
}

export function setValues(doctype: string, name: string, values: Record<string, any>) {
  return call('frappe.client.set_value', { doctype, name, fieldname: values })
}

// An edit from a form: refused if the record was saved by someone else after `modified`,
// the timestamp it had when the form loaded it.
export function saveChanges(doctype: string, name: string, values: Record<string, any>, modified?: string) {
  return call('primeos.prime_os.forms.save_changes', { doctype, name, values, modified })
}

export async function submitDoc(doctype: string, name: string) {
  const doc = await getDoc(doctype, name)
  return call('frappe.client.submit', { doc })
}

export function deleteDoc(doctype: string, name: string) {
  return call('frappe.client.delete', { doctype, name })
}

export function runDocMethod(doctype: string, name: string, method: string, args?: Record<string, any>) {
  return call('run_doc_method', { dt: doctype, dn: name, method, args: args || {} })
}

/** Run an action, toast the outcome, and report success so the caller can reload. */
export async function act(label: string, fn: () => Promise<any>): Promise<boolean> {
  try {
    await fn()
    toast.success(label)
    return true
  } catch (e) {
    toast.error(errorMessage(e))
    return false
  }
}

export function deskUrl(doctype: string, name?: string) {
  const slug = doctype.toLowerCase().replace(/ /g, '-')
  return `${window.location.origin}/app/${slug}/${name ? encodeURIComponent(name) : 'new'}`
}
