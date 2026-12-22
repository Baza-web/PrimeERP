<script setup lang="ts">
// The building, drawn from the real inventory: one slab per floor, one block per apartment,
// coloured by availability. It is a stacking diagram, not an architect's render: the number of
// floors and apartments is exactly what is in PRIME OS, the shape is schematic.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'

export interface StackUnit {
  name: string
  unit_code: string
  status: string
}
export interface StackFloor {
  tower: string
  floor: number
  units: StackUnit[]
  /** How many storeys these homes rise through: 2 for a duplex level. */
  span?: number
}

const props = defineProps<{
  floors: StackFloor[]
  selected?: { tower: string; floor: number } | null
  /** Hour of the day, 6-22: where the sun is over Colombo, and whether the windows are lit. */
  hour?: number
}>()
const emit = defineEmits<{ pick: [floor: StackFloor] }>()

const host = ref<HTMLDivElement | null>(null)
const hint = ref<{ x: number; y: number; text: string } | null>(null)

const STATUS_COLOR: Record<string, number> = {
  Available: 0x10b981,
  Reserved: 0xf59e0b,
  Sold: 0x6366f1,
  'Handed Over': 0x6366f1,
}

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene
let camera: THREE.PerspectiveCamera
let controls: OrbitControls
let frame = 0
let observer: ResizeObserver | null = null
const floorGroups: { group: THREE.Group; floor: StackFloor; baseY: number; order: number }[] = []
const labels: THREE.Sprite[] = []
let fit = { top: 0, width: 0 }
let sun: THREE.DirectionalLight
let sky: THREE.HemisphereLight
let night = 0
let introStart = 0
const raycaster = new THREE.Raycaster()
const pointer = new THREE.Vector2()
let hovered: (typeof floorGroups)[number] | null = null
let downAt = { x: 0, y: 0 }
let touched = false
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

const UNIT_W = 1.5
const UNIT_D = 1.7
const FLOOR_H = 0.56
const GAP = 0.09

function build() {
  for (const f of floorGroups) {
    scene.remove(f.group)
    dispose(f.group)
  }
  floorGroups.length = 0
  for (const l of labels) {
    scene.remove(l)
    l.material.map?.dispose()
    l.material.dispose()
  }
  labels.length = 0
  const towers = [...new Set(props.floors.map((f) => f.tower))]
  // Each tower is two rows of apartments deep, as wide as its fullest floor needs.
  const widths = towers.map((t) =>
    Math.max(1, ...props.floors.filter((f) => f.tower === t).map((f) => Math.ceil(f.units.length / 2))),
  )
  const total = widths.reduce((a, w) => a + w * UNIT_W, 0) + (towers.length - 1) * 3
  let x0 = -total / 2
  const minFloor = Math.min(...props.floors.map((f) => f.floor))
  let top = 0
  towers.forEach((tower, ti) => {
    const perRow = widths[ti]
    for (const floor of props.floors.filter((f) => f.tower === tower)) {
      const group = new THREE.Group()
      const y = (floor.floor - minFloor) * (FLOOR_H + GAP)
      const span = Math.max(1, floor.span || 1)
      const height = span * FLOOR_H + (span - 1) * GAP
      top = Math.max(top, y + height)
      // the slab the apartments stand on
      const slab = new THREE.Mesh(
        new THREE.BoxGeometry(perRow * UNIT_W + 0.16, 0.05, UNIT_D * 2 + 0.16),
        new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.9 }),
      )
      slab.position.set(x0 + (perRow * UNIT_W) / 2, -0.025, 0)
      slab.userData.slab = true
      group.add(slab)
      floor.units.forEach((unit, i) => {
        const row = i < perRow ? 0 : 1
        const col = row === 0 ? i : i - perRow
        const color = STATUS_COLOR[unit.status] ?? 0x94a3b8
        const mesh = new THREE.Mesh(
          new THREE.BoxGeometry(UNIT_W - 0.07, height, UNIT_D - 0.07),
          new THREE.MeshPhysicalMaterial({
            color,
            roughness: 0.25,
            metalness: 0.05,
            clearcoat: 0.6,
            emissive: color,
            emissiveIntensity: 0.12,
          }),
        )
        mesh.position.set(x0 + col * UNIT_W + UNIT_W / 2, height / 2, row === 0 ? UNIT_D / 2 : -UNIT_D / 2)
        mesh.castShadow = true
        mesh.receiveShadow = true
        mesh.userData.unit = true
        // a crisp outline, so each apartment reads as its own block
        const edges = new THREE.LineSegments(
          new THREE.EdgesGeometry(mesh.geometry),
          new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.28 }),
        )
        mesh.add(edges)
        group.add(mesh)
      })
      group.position.y = y
      scene.add(group)
      floorGroups.push({ group, floor, baseY: y, order: floor.floor - minFloor })
    }
    // floor numbers beside the tower: the lowest, every fifth, and the top one
    const own = props.floors.filter((f) => f.tower === tower)
    const highest = Math.max(...own.map((f) => f.floor))
    for (const floor of own) {
      if (!(floor.floor === highest || floor.floor === minFloor || floor.floor % 5 === 0)) continue
      if (floor.floor !== highest && highest - floor.floor < 2) continue
      const label = floorLabel(String(floor.floor))
      label.position.set(x0 - 0.75, (floor.floor - minFloor) * (FLOOR_H + GAP) + FLOOR_H / 2, UNIT_D + 0.2)
      scene.add(label)
      labels.push(label)
    }
    x0 += perRow * UNIT_W + 3
  })
  fit = { top, width: Math.max(total, UNIT_D * 2) }
  controls.target.set(0, top * 0.48, 0)
  frameBuilding()
  introStart = reduceMotion ? 0 : performance.now()
  paint()
}

// Put the camera where the whole building fits the stage, whatever its height and the stage's shape.
function frameBuilding() {
  if (!camera || !fit.top) return
  const half = THREE.MathUtils.degToRad(camera.fov / 2)
  // generous headroom: the near corner of the tower sits closer to the camera than its centre
  const forHeight = (fit.top * 0.8) / Math.tan(half)
  const forWidth = (fit.width * 0.95) / (Math.tan(half) * Math.max(camera.aspect, 0.4))
  const distance = Math.max(forHeight, forWidth, 9)
  const from = new THREE.Vector3(0.58, 0.2, 0.79).normalize().multiplyScalar(distance)
  camera.position.set(from.x, controls.target.y + from.y, from.z)
  controls.maxDistance = distance * 2.5
  controls.minDistance = Math.min(6, distance * 0.4)
  controls.update()
}

function floorLabel(text: string) {
  const canvas = document.createElement('canvas')
  canvas.width = 128
  canvas.height = 64
  const ctx = canvas.getContext('2d')!
  ctx.font = '600 40px Inter, system-ui, sans-serif'
  ctx.textAlign = 'right'
  ctx.textBaseline = 'middle'
  ctx.fillStyle = 'rgba(224, 231, 255, 0.92)'
  ctx.fillText(text, 120, 34)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false }))
  sprite.scale.set(1.5, 0.75, 1)
  sprite.center.set(1, 0.5)
  return sprite
}

function dispose(root: THREE.Object3D) {
  root.traverse((o) => {
    const mesh = o as THREE.Mesh
    mesh.geometry?.dispose?.()
    const m = mesh.material as THREE.Material | THREE.Material[] | undefined
    if (Array.isArray(m)) m.forEach((x) => x.dispose())
    else m?.dispose?.()
  })
}

function paint() {
  const anySelected = !!props.selected && floorGroups.some((f) => same(f.floor))
  for (const f of floorGroups) {
    const isSelected = same(f.floor)
    f.group.userData.lift = isSelected ? 0.22 : f === hovered ? 0.1 : 0
    f.group.userData.grow = isSelected ? 1.07 : f === hovered ? 1.03 : 1
    const faded = anySelected && !isSelected
    f.group.traverse((o) => {
      if (!o.userData.unit && !o.userData.slab) return
      const m = (o as THREE.Mesh).material as THREE.MeshPhysicalMaterial
      // after dark the homes glow from inside, as lit windows do
      if (o.userData.unit) m.emissiveIntensity = (isSelected ? 0.6 : f === hovered ? 0.35 : 0.12) + night * 0.55
      // the chosen floor stands out: the others step back
      m.transparent = faded
      m.opacity = faded ? (o.userData.slab ? 0.12 : 0.34) : 1
      m.depthWrite = !faded
      m.needsUpdate = true
      for (const child of o.children) ((child as THREE.LineSegments).material as THREE.LineBasicMaterial).opacity = faded ? 0.1 : 0.28
    })
  }
}
const same = (floor: StackFloor) => !!props.selected && props.selected.tower === floor.tower && props.selected.floor === floor.floor

// Each frame: floors rise into place once when the building opens, then sit at their height
// (plus the small lift of the hovered or chosen floor).
function settle(now: number) {
  const elapsed = introStart ? (now - introStart) / 1000 : Infinity
  for (const f of floorGroups) {
    const t = Math.min(1, Math.max(0, (elapsed - f.order * 0.035) / 0.5))
    const ease = 1 - Math.pow(1 - t, 3)
    f.group.visible = t > 0
    f.group.position.y = f.baseY + (f.group.userData.lift || 0) - (1 - ease) * 1.4
    f.group.scale.setScalar((f.group.userData.grow || 1) * (0.6 + 0.4 * ease))
  }
}

function floorAt(event: PointerEvent) {
  if (!renderer) return null
  const rect = renderer.domElement.getBoundingClientRect()
  pointer.set(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1)
  raycaster.setFromCamera(pointer, camera)
  const hit = raycaster
    .intersectObjects(
      floorGroups.map((f) => f.group),
      true,
    )
    .find((h) => (h.object as THREE.Mesh).isMesh)
  if (!hit) return null
  return floorGroups.find((f) => f.group === hit.object.parent) || null
}

function onMove(event: PointerEvent) {
  const f = floorAt(event)
  if (f !== hovered) {
    hovered = f
    paint()
  }
  if (f && host.value) {
    const rect = host.value.getBoundingClientRect()
    const free = f.floor.units.filter((u) => u.status === 'Available').length
    hint.value = {
      x: event.clientX - rect.left,
      y: event.clientY - rect.top,
      text: `${f.floor.tower ? f.floor.tower + ' · ' : ''}Floor ${f.floor.floor} · ${free} of ${f.floor.units.length} available`,
    }
    renderer!.domElement.style.cursor = 'pointer'
  } else {
    hint.value = null
    if (renderer) renderer.domElement.style.cursor = 'grab'
  }
}

function onUp(event: PointerEvent) {
  // a click, not the end of a drag
  if (Math.hypot(event.clientX - downAt.x, event.clientY - downAt.y) > 6) return
  const f = floorAt(event)
  if (f) emit('pick', f.floor)
}

onMounted(() => {
  const el = host.value!
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFSoftShadowMap
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.15
  el.appendChild(renderer.domElement)
  scene = new THREE.Scene()
  scene.fog = new THREE.Fog(0x0b1030, 60, 220)
  camera = new THREE.PerspectiveCamera(38, 1, 0.1, 600)
  sky = new THREE.HemisphereLight(0xdbe4ff, 0x1a1552, 1.15)
  scene.add(sky)
  sun = new THREE.DirectionalLight(0xffffff, 2.1)
  sun.position.set(18, 40, 24)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 60, bottom: -10 })
  scene.add(sun)
  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(90, 64),
    new THREE.MeshStandardMaterial({ color: 0x161a4a, roughness: 1 }),
  )
  ground.rotation.x = -Math.PI / 2
  ground.position.y = -0.06
  ground.receiveShadow = true
  scene.add(ground)
  const grid = new THREE.GridHelper(180, 90, 0x4f46e5, 0x272b6b)
  ;(grid.material as THREE.Material).opacity = 0.35
  ;(grid.material as THREE.Material).transparent = true
  grid.position.y = -0.05
  scene.add(grid)
  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.enablePan = false
  controls.maxPolarAngle = Math.PI / 2 - 0.04
  controls.minDistance = 4
  controls.autoRotate = !reduceMotion
  controls.autoRotateSpeed = 0.7
  controls.addEventListener('start', () => {
    controls.autoRotate = false
    touched = true
  })
  build()
  light()
  const resize = () => {
    const w = el.clientWidth
    const h = el.clientHeight
    if (!w || !h || !renderer) return
    renderer.setSize(w, h, false)
    renderer.domElement.style.width = '100%'
    renderer.domElement.style.height = '100%'
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    if (controls.autoRotate || !touched) frameBuilding()
  }
  observer = new ResizeObserver(resize)
  observer.observe(el)
  resize()
  renderer.domElement.addEventListener('pointermove', onMove)
  renderer.domElement.addEventListener('pointerdown', (e) => (downAt = { x: e.clientX, y: e.clientY }))
  renderer.domElement.addEventListener('pointerup', onUp)
  renderer.domElement.addEventListener('pointerleave', () => {
    hovered = null
    hint.value = null
    paint()
  })
  const tick = () => {
    frame = requestAnimationFrame(tick)
    settle(performance.now())
    controls.update()
    renderer!.render(scene, camera)
  }
  tick()
})

watch(() => props.floors, build)
watch(() => props.selected, paint)
watch(() => props.hour, light)

// Where the sun stands over Colombo (6.93° N) at this hour today: the usual declination and
// hour-angle formulas, as in an ordinary sunlight study. Night is simply the sun below the horizon.
const LATITUDE = THREE.MathUtils.degToRad(6.93)
function sunAt(hour: number) {
  const now = new Date()
  const day = Math.floor((now.getTime() - new Date(now.getFullYear(), 0, 0).getTime()) / 86400000)
  const decl = THREE.MathUtils.degToRad(23.44) * Math.sin(((2 * Math.PI) / 365) * (284 + day))
  const ha = THREE.MathUtils.degToRad(15 * (hour - 12))
  const elevation = Math.asin(Math.sin(LATITUDE) * Math.sin(decl) + Math.cos(LATITUDE) * Math.cos(decl) * Math.cos(ha))
  const azimuth = Math.atan2(-Math.sin(ha), Math.tan(decl) * Math.cos(LATITUDE) - Math.sin(LATITUDE) * Math.cos(ha))
  return { elevation, azimuth }
}
function light() {
  if (!sun || !sky) return
  if (props.hour === undefined) {
    night = 0
    paint()
    return
  }
  const { elevation, azimuth } = sunAt(props.hour)
  const up = Math.max(0, Math.sin(elevation))
  // the sun's direction in the scene: north is -z, east is +x
  const r = 60
  sun.position.set(
    r * Math.cos(elevation) * Math.sin(azimuth),
    Math.max(2, r * Math.sin(elevation)),
    -r * Math.cos(elevation) * Math.cos(azimuth),
  )
  const low = 1 - Math.min(1, up * 2.2)
  sun.color.setRGB(1, 1 - low * 0.35, 1 - low * 0.6)
  sun.intensity = 0.15 + 2.2 * Math.min(1, up * 1.6)
  night = Math.min(1, Math.max(0, (0.12 - Math.sin(elevation)) / 0.24))
  sky.intensity = 0.35 + 0.85 * (1 - night)
  sky.color.setRGB(0.86 - night * 0.45, 0.89 - night * 0.4, 1)
  paint()
}

onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  observer?.disconnect()
  controls?.dispose()
  for (const l of labels) l.material.map?.dispose()
  if (scene) dispose(scene)
  renderer?.dispose()
  renderer?.domElement.remove()
  renderer = null
})
</script>

<template>
  <div ref="host" class="relative size-full select-none" role="img" aria-label="Building diagram. Use the floor list to choose a floor.">
    <div
      v-if="hint"
      class="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full whitespace-nowrap rounded-lg bg-white px-3 py-1.5 text-xs font-semibold text-gray-900 shadow-lg"
      :style="{ left: hint.x + 'px', top: hint.y - 12 + 'px' }"
    >
      {{ hint.text }}
    </div>
  </div>
</template>
