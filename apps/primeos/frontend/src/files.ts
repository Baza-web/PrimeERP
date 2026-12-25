// Putting a file with a record: Frappe's own upload, which asks for write access to the record.
// Every file is private, so only people who may open the record can open it.

import { errorMessage } from './docActions'

const LONGEST = 2200 // pixels: a receipt photographed on a phone is still easy to read at this size

/** A phone's photo is several megabytes; the same picture, still sharp, is a tenth of that. A
 * picture that cannot be read here (or is small already) is sent as it is. */
export async function lighter(file: File): Promise<File> {
  if (!/^image\/(jpeg|png|webp|heic|heif)$/.test(file.type) || file.size < 900_000) return file
  try {
    const picture = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const scale = Math.min(1, LONGEST / Math.max(picture.width, picture.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(picture.width * scale)
    canvas.height = Math.round(picture.height * scale)
    const paint = canvas.getContext('2d')!
    paint.fillStyle = '#fff'
    paint.fillRect(0, 0, canvas.width, canvas.height)
    paint.drawImage(picture, 0, 0, canvas.width, canvas.height)
    picture.close()
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', 0.85))
    if (!blob || blob.size >= file.size) return file
    return new File([blob], file.name.replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' })
  } catch {
    return file
  }
}

export async function uploadTo(doctype: string, name: string, file: File) {
  const body = new FormData()
  body.append('file', file, file.name)
  body.append('is_private', '1')
  body.append('doctype', doctype)
  body.append('docname', name)
  const res = await fetch('/api/method/upload_file', {
    method: 'POST',
    headers: { Accept: 'application/json', 'X-Frappe-CSRF-Token': (window as any).csrf_token || '' },
    body,
  })
  if (res.ok) return
  const said = await res.json().catch(() => ({}))
  let words = res.status === 413 ? 'The file is too large.' : res.status >= 500 ? 'It could not be read. The file may be damaged.' : ''
  try {
    words = words || JSON.parse(JSON.parse(said._server_messages)[0]).message
  } catch {
    // no message came with it
  }
  throw new Error(words || (res.status === 403 ? 'You may not add files to this record.' : 'It could not be uploaded.'))
}

/** Add several. Says which could not be added, and why. */
export async function addPapers(doctype: string, name: string, files: File[]) {
  const failed: { name: string; why: string }[] = []
  for (const file of files) {
    try {
      await uploadTo(doctype, name, await lighter(file))
    } catch (e) {
      failed.push({ name: file.name, why: errorMessage(e) })
    }
  }
  return failed
}

export function fileSize(bytes: number) {
  return bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round((bytes || 0) / 1024))} KB`
}
