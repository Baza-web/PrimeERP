// A QR code drawn by the server (an SVG), as a picture file to put on a leaflet or a post.
export async function saveQr(svg: string, name: string, size = 1200) {
  const sized = svg.replace('<svg', `<svg width="${size}" height="${size}"`)
  const picture = new Image()
  await new Promise((done, failed) => {
    picture.onload = done
    picture.onerror = failed
    picture.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(sized)}`
  })
  const canvas = Object.assign(document.createElement('canvas'), { width: size, height: size })
  const ink = canvas.getContext('2d')!
  ink.fillStyle = '#ffffff'
  ink.fillRect(0, 0, size, size)
  ink.drawImage(picture, 0, 0, size, size)
  const link = document.createElement('a')
  link.href = canvas.toDataURL('image/png')
  link.download = `${name.replace(/[^\w-]+/g, '-').replace(/^-+|-+$/g, '').toLowerCase() || 'code'}.png`
  link.click()
}
