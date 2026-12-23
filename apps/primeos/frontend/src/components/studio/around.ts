// What is around a building, as the project's own wide picture shows it.
export interface Side {
  /** where the middle of this side is on the picture, % across */
  x: number
  label: string
  /** the view of the homes on this side, as the inventory writes it */
  view?: string
  /** and more of them, where homes on several sides look this way */
  views?: string[]
}
export interface Around {
  src: string
  title: string
  sides: Side[]
  ai?: boolean
}
export const sideFor = (around?: Around | null, view?: string | null) => (view && around?.sides.find((s) => s.view === view || s.views?.includes(view))) || null
