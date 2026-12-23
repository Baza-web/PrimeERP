// What is said about a project to its buyers (Project Profile): shared by the Studio and the buyer's page.
export interface ProfileLine {
  part: 'Facts' | 'Team' | 'Amenities' | 'Specification'
  section: string
  title: string
  detail: string
}
export interface Profile {
  tagline: string
  developer: string
  address: string
  phone: string
  website: string
  about: string
  location: string
  picture_note: string
  lines: ProfileLine[]
}
export const PARTS: ProfileLine['part'][] = ['Facts', 'Team', 'Amenities', 'Specification']
/** One part's lines under their headings, in the order they were written. */
export function sectionsOf(profile: Profile | null | undefined, part: ProfileLine['part']) {
  const map = new Map<string, ProfileLine[]>()
  for (const l of profile?.lines || []) if (l.part === part) map.set(l.section, [...(map.get(l.section) || []), l])
  return [...map].map(([name, lines]) => ({ name, lines }))
}
export const paragraphs = (text: string) => text.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean)
/** A website as it is written, as an address that opens: only http and https. */
export const siteUrl = (text: string) => (/^https?:\/\//i.test(text) ? text : `https://${text.replace(/^[a-z][a-z0-9+.-]*:\/*/i, '')}`)

/** Blocks shared out over printed pages: `size` is a rough height in lines, `room` a page's. */
export function pagesOf<T>(blocks: T[], size: (b: T) => number, room: number): T[][] {
  const pages: T[][] = []
  let left = 0
  for (const b of blocks) {
    const need = size(b)
    if (!pages.length || need > left) {
      pages.push([])
      left = room
    }
    pages[pages.length - 1].push(b)
    left -= need
  }
  return pages
}

type Section = ReturnType<typeof sectionsOf>[number]
const lineSize = (l: ProfileLine, wide: number) => Math.ceil((l.title.length + (l.part === 'Specification' ? l.detail.length + 2 : 0)) / wide) + 0.25
/** A long section in pieces short enough for one column of a page. */
export const piecesOf = (sections: Section[], column = 44, wide = 54): Section[] =>
  sections.flatMap((s) => pagesOf(s.lines, (l) => lineSize(l, wide), column).map((lines) => ({ ...s, lines })))
export const pieceSize = (s: Section, wide = 54) => 2.6 + s.lines.reduce((sum, l) => sum + lineSize(l, wide), 0)
