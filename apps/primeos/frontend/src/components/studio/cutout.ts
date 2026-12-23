// A picture of a floor or a home seen from above usually comes on a plain dark sheet. Over the
// surroundings that sheet is a black box, so it is taken away here, in the browser: starting from
// the picture's edges, everything of the sheet's own colour becomes clear. A picture that has no
// plain sheet (its edges are part of the scene) is left as it is.
const done = new Map<string, Promise<string>>()

export function cutout(src: string): Promise<string> {
  let job = done.get(src)
  if (!job) {
    job = work(src).catch(() => src)
    done.set(src, job)
  }
  return job
}

const sheets = new Map<string, Promise<string | null>>()

/** The colour of a picture's plain dark sheet, so that what is round the picture can be the same colour
 * and the home stands on one unbroken ground. Null when its edges are part of the scene. */
export function sheetOf(src: string): Promise<string | null> {
  let job = sheets.get(src)
  if (!job) {
    job = (async () => {
      const img = new Image()
      img.src = src
      await img.decode()
      const canvas = document.createElement('canvas')
      const w = (canvas.width = 96)
      const h = (canvas.height = 54)
      const ctx = canvas.getContext('2d', { willReadFrequently: true })!
      ctx.drawImage(img, 0, 0, w, h)
      const px = ctx.getImageData(0, 0, w, h).data
      const edge: number[] = []
      for (let x = 0; x < w; x++) edge.push(x, (h - 1) * w + x)
      for (let y = 0; y < h; y++) edge.push(y * w, y * w + w - 1)
      const [r, g, b] = [0, 1, 2].map((c) => edge.map((i) => px[i * 4 + c]).sort((a, z) => a - z)[edge.length >> 1])
      const same = edge.filter((i) => Math.max(Math.abs(px[i * 4] - r), Math.abs(px[i * 4 + 1] - g), Math.abs(px[i * 4 + 2] - b)) < 10)
      return r + g + b < 200 && same.length > edge.length * 0.95 ? `rgb(${r}, ${g}, ${b})` : null
    })().catch(() => null)
    sheets.set(src, job)
  }
  return job
}

const WIDE = 2048
const SHEET = 30 // how far from the sheet's colour still counts as the sheet

async function work(src: string): Promise<string> {
  const img = new Image()
  img.decoding = 'async'
  img.src = src
  await img.decode()
  const k = Math.min(1, WIDE / img.naturalWidth)
  const w = Math.round(img.naturalWidth * k)
  const h = Math.round(img.naturalHeight * k)
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d', { willReadFrequently: true })!
  ctx.drawImage(img, 0, 0, w, h)
  const data = ctx.getImageData(0, 0, w, h)
  const px = data.data
  const edge: number[] = []
  for (let x = 0; x < w; x += 4) edge.push(x, (h - 1) * w + x)
  for (let y = 0; y < h; y += 4) edge.push(y * w, y * w + w - 1)
  const middle = (c: number) => edge.map((i) => px[i * 4 + c]).sort((a, b) => a - b)[edge.length >> 1]
  const sheet = [middle(0), middle(1), middle(2)]
  const off = (i: number) => Math.max(Math.abs(px[i * 4] - sheet[0]), Math.abs(px[i * 4 + 1] - sheet[1]), Math.abs(px[i * 4 + 2] - sheet[2]))
  if (edge.filter((i) => off(i) < SHEET).length < edge.length * 0.95) return src

  const clear = new Uint8Array(w * h)
  const queue = new Int32Array(w * h)
  let head = 0
  let tail = 0
  const reach = (i: number) => {
    if (!clear[i] && off(i) < SHEET) {
      clear[i] = 1
      queue[tail++] = i
    }
  }
  edge.forEach(reach)
  while (head < tail) {
    const i = queue[head++]
    const x = i % w
    if (x > 0) reach(i - 1)
    if (x < w - 1) reach(i + 1)
    if (i >= w) reach(i - w)
    if (i < w * (h - 1)) reach(i + w)
  }
  // clear, with a soft edge one or two pixels wide so the cut does not look sawn
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = y * w + x
      let n = 0
      let all = 0
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          const xx = x + dx
          const yy = y + dy
          if (xx < 0 || yy < 0 || xx >= w || yy >= h) continue
          all++
          n += clear[yy * w + xx]
        }
      }
      if (n) px[i * 4 + 3] = clear[i] ? 0 : Math.round(255 * (1 - n / all))
    }
  }
  ctx.putImageData(data, 0, 0)
  const blob = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, 'image/webp', 0.9))
  return blob ? URL.createObjectURL(blob) : src
}
