import type { Outlook } from './plate'

/** From `a` to `b` the short way round the compass, in degrees. */
export const between = (a: number, b: number) => ((((b - a) % 360) + 540) % 360) - 180

/** How far from its middle a view opens: towards what it is known for. */
export const opensAt = (view: Pick<Outlook, 'faces' | 'opens'>) => (view.opens == null ? 0 : between(view.faces, view.opens))

/** The same, as a share of the picture's width from its left. */
export const opensAcross = (view: Pick<Outlook, 'faces' | 'opens' | 'span'>) => Math.max(0, Math.min(100, 50 + (opensAt(view) / view.span) * 100))

/** Names standing over a skyline: each takes the lowest row where it does not touch the one beside it. */
export function rowsOf(names: { x: number; width: number }[], gap = 6) {
  const rows: number[] = []
  const ends: number[] = []
  names
    .map((n, i) => ({ ...n, i }))
    .sort((a, b) => a.x - b.x)
    .forEach(({ x, width, i }) => {
      let row = ends.findIndex((end) => end + gap <= x - width / 2)
      if (row < 0) row = ends.length
      ends[row] = x + width / 2
      rows[i] = row
    })
  return rows
}
