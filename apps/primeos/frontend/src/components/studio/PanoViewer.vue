<script setup lang="ts">
// A 360° room viewer for an equirectangular panorama (the standard export of architectural
// render tools and 360 cameras). Drag to look around, scroll to zoom. Hotspots are points in
// the room that lead somewhere else ("Balcony"); in edit mode a click places a new one.
import { onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { big, mirrored } from './bigScreen'
import * as THREE from 'three'

export interface Hotspot {
  yaw: number
  pitch: number
  label: string
  target: string
}

const props = defineProps<{ src: string; hotspots: Hotspot[]; editing?: boolean }>()
const emit = defineEmits<{ go: [target: string]; place: [point: { yaw: number; pitch: number }]; remove: [index: number] }>()

const host = ref<HTMLDivElement | null>(null)
const loading = ref(true)
const failed = ref(false)
const pins = reactive<{ x: number; y: number; visible: boolean }[]>([])

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene
let camera: THREE.PerspectiveCamera
let sphere: THREE.Mesh
let frame = 0
let observer: ResizeObserver | null = null
let lon = 0
let lat = 0
const looked = ref('')
mirrored('look', looked)
let aim: number[] | null = null
watch(looked, (at) => {
  if (big.role !== 'screen' || !at) return
  aim = at.split(',').map(Number)
  drifting = false
})
let drag: { x: number; y: number; lon: number; lat: number; moved: boolean } | null = null
// The room turns slowly by itself until someone takes hold of it.
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
let drifting = !reduceMotion
let hovering = false as boolean // a pointer over the room holds it still, so a doorway can be clicked
const shown = ref(false)
// Which way the view faces, in whole degrees, shown like a compass.
const heading = ref(0)
// Rooms already visited open at once when the tour comes back to them.
const cache = new Map<string, THREE.Texture>()

const direction = (yaw: number, pitch: number) => {
  const phi = THREE.MathUtils.degToRad(90 - pitch)
  const theta = THREE.MathUtils.degToRad(yaw)
  return new THREE.Vector3(Math.sin(phi) * Math.cos(theta), Math.cos(phi), Math.sin(phi) * Math.sin(theta))
}

function show(texture: THREE.Texture) {
  const material = sphere.material as THREE.MeshBasicMaterial
  material.map = texture
  material.needsUpdate = true
  lon = 0
  lat = 0
  camera.fov = 78
  camera.updateProjectionMatrix()
  loading.value = false
  requestAnimationFrame(() => (shown.value = true))
}

function load() {
  const src = props.src
  failed.value = false
  shown.value = false
  const ready = cache.get(src)
  if (ready) return show(ready)
  loading.value = true
  new THREE.TextureLoader().load(
    src,
    (texture) => {
      texture.colorSpace = THREE.SRGBColorSpace
      cache.set(src, texture)
      if (src === props.src && renderer) show(texture) // not a room the tour has already left
    },
    undefined,
    () => {
      if (src !== props.src) return
      loading.value = false
      failed.value = true
    },
  )
}

function place() {
  const el = host.value
  if (!el) return
  pins.length = props.hotspots.length
  props.hotspots.forEach((spot, i) => {
    const v = direction(spot.yaw, spot.pitch).multiplyScalar(10).project(camera)
    pins[i] = { x: ((v.x + 1) / 2) * el.clientWidth, y: ((1 - v.y) / 2) * el.clientHeight, visible: v.z < 1 }
  })
}

function onDown(e: PointerEvent) {
  drifting = false
  drag = { x: e.clientX, y: e.clientY, lon, lat, moved: false }
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function onMove(e: PointerEvent) {
  if (!drag) return
  const dx = e.clientX - drag.x
  const dy = e.clientY - drag.y
  if (Math.hypot(dx, dy) > 5) drag.moved = true
  lon = drag.lon - dx * 0.12 * (camera.fov / 70)
  lat = Math.max(-85, Math.min(85, drag.lat + dy * 0.12 * (camera.fov / 70)))
}
function onUp(e: PointerEvent) {
  const wasClick = drag && !drag.moved
  drag = null
  if (!wasClick || !props.editing || !renderer) return
  // where in the room the click landed
  const rect = renderer.domElement.getBoundingClientRect()
  const ray = new THREE.Raycaster()
  ray.setFromCamera(
    new THREE.Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1),
    camera,
  )
  const d = ray.ray.direction
  emit('place', {
    yaw: Math.round(THREE.MathUtils.radToDeg(Math.atan2(d.z, d.x)) * 10) / 10,
    pitch: Math.round((90 - THREE.MathUtils.radToDeg(Math.acos(d.y))) * 10) / 10,
  })
}
function onWheel(e: WheelEvent) {
  drifting = false
  camera.fov = Math.max(35, Math.min(95, camera.fov + e.deltaY * 0.04))
  camera.updateProjectionMatrix()
}
function onKey(e: KeyboardEvent) {
  const step = 8
  if (e.key === 'ArrowLeft') lon -= step
  else if (e.key === 'ArrowRight') lon += step
  else if (e.key === 'ArrowUp') lat = Math.min(85, lat + step)
  else if (e.key === 'ArrowDown') lat = Math.max(-85, lat - step)
  else return
  drifting = false
  e.preventDefault()
}

onMounted(() => {
  const el = host.value!
  renderer = new THREE.WebGLRenderer({ antialias: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.domElement.className = 'po-pano-canvas'
  el.prepend(renderer.domElement)
  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(78, 1, 0.1, 100)
  const geometry = new THREE.SphereGeometry(50, 64, 40)
  geometry.scale(-1, 1, 1)
  sphere = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ color: 0xffffff }))
  scene.add(sphere)
  const resize = () => {
    if (!renderer || !el.clientWidth || !el.clientHeight) return
    renderer.setSize(el.clientWidth, el.clientHeight, false)
    renderer.domElement.style.width = '100%'
    renderer.domElement.style.height = '100%'
    camera.aspect = el.clientWidth / el.clientHeight
    camera.updateProjectionMatrix()
  }
  observer = new ResizeObserver(resize)
  observer.observe(el)
  resize()
  load()
  const tick = () => {
    frame = requestAnimationFrame(tick)
    if (drifting && !hovering && !loading.value && !props.editing) lon += 0.045
    if (aim) {
      lon += (aim[0] - lon) * 0.12
      lat += (aim[1] - lat) * 0.12
    }
    if (!drifting && big.role === 'phone') looked.value = `${lon.toFixed(1)},${lat.toFixed(1)}`
    camera.lookAt(direction(lon, lat))
    const facing = ((Math.round(lon) % 360) + 360) % 360
    if (facing !== heading.value) heading.value = facing
    renderer!.render(scene, camera)
    place()
  }
  tick()
})

watch(() => props.src, load)

onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  observer?.disconnect()
  for (const texture of cache.values()) texture.dispose()
  cache.clear()
  ;(sphere?.material as THREE.Material)?.dispose()
  sphere?.geometry.dispose()
  renderer?.dispose()
  renderer?.domElement.remove()
  renderer = null
})
</script>

<template>
  <div
    ref="host"
    class="po-pano relative size-full overflow-hidden rounded-2xl bg-slate-900 outline-none"
    :data-shown="String(shown)"
    :class="editing ? 'cursor-crosshair' : 'cursor-grab active:cursor-grabbing'"
    tabindex="0"
    role="application"
    aria-label="360 degree view. Drag or use the arrow keys to look around."
    @pointerenter="(e) => (hovering = e.pointerType === 'mouse')"
    @pointerleave="hovering = false"
    @pointerdown="onDown"
    @pointermove="onMove"
    @pointerup="onUp"
    @wheel.prevent="onWheel"
    @keydown="onKey"
  >
    <div v-if="loading" class="absolute inset-0 flex items-center justify-center text-sm font-medium text-white/80">
      Loading the view…
    </div>
    <div v-if="!loading && !failed && drifting && !editing" class="po-pano-hint" aria-hidden="true">
      <span class="lucide-move-3d size-4" /> Drag to look around
    </div>
    <div v-if="!loading && !failed" class="po-compass" aria-hidden="true">
      <span class="po-compass-dial" :style="{ transform: `rotate(${heading}deg)` }" />
      <span class="tabular-nums">{{ heading }}°</span>
    </div>
    <div v-if="failed" class="absolute inset-0 flex items-center justify-center px-6 text-center text-sm text-white">
      This view could not be loaded. Check that the uploaded file is an image.
    </div>
    <template v-for="(spot, i) in hotspots" :key="i">
      <button
        v-if="pins[i]?.visible"
        type="button"
        class="po-hotspot absolute"
        :style="{ left: pins[i].x + 'px', top: pins[i].y + 'px' }"
        @pointerdown.stop
        @pointerup.stop
        @click.stop="editing ? emit('remove', i) : emit('go', spot.target)"
      >
        <span class="po-hotspot-dot" aria-hidden="true" />
        <span class="po-hotspot-label">{{ editing ? `Remove “${spot.label}”` : spot.label }}</span>
      </button>
    </template>
  </div>
</template>
