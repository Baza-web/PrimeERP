<script setup lang="ts">
// What a home sees from its own side and near its own floor: stand on the balcony and look round.
// The picture covers what is in front of the balcony, not a full circle, so the head stops turning
// where it ends. It opens towards what the view is known for, and the known buildings carry their names.
// A slider brings the evening.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { big, mirrored } from './bigScreen'
import { between, opensAt, rowsOf } from './landmarks'
import { windOf, type Outlook } from './plate'

const props = defineProps<{ view: Outlook; label?: string | null }>()

// how far down and up the pictures go, degrees from level
const LOW = -36
const HIGH = 20
const R = 50

const host = ref<HTMLDivElement | null>(null)
const state = ref<'loading' | 'ready' | 'failed'>('loading')
const evening = ref(0)
const turned = ref(0)
mirrored('evening', evening, true)
// where someone turned it to (round, up, and how near); it turns by itself until then
const looked = ref('')
mirrored('turned', looked)
let aim: number[] | null = null
watch(looked, (at) => {
  if (big.role !== 'screen' || !at) return
  aim = at.split(',').map(Number)
  drift = 0
})
const named = ref(true)
const tags = ref<HTMLElement[]>([])
const landmarks = computed(() => props.view.marks || [])
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

const facing = computed(() => windOf(props.view.faces + turned.value))

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene
let camera: THREE.PerspectiveCamera
let day: THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial> | null = null
let dusk: THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial> | null = null
let observer: ResizeObserver | null = null
let sight: IntersectionObserver | null = null
let near = false
let raf = 0
let last = 0
let lon = opensAt(props.view)
let lat = -5
let widest = 54
let drift = reduceMotion ? 0 : 1
let grip: { x: number; y: number; lon: number; lat: number } | null = null
let pinch = 0
const touches = new Map<number, { x: number; y: number }>()

// the part of a ball the picture lies on, seen from its middle
function sheet(span: number) {
  const [across, up] = [64, 24]
  const shape = new THREE.PlaneGeometry(1, 1, across, up)
  const at = shape.attributes.position
  const uv = shape.attributes.uv
  for (let i = 0; i < at.count; i++) {
    const a = THREE.MathUtils.degToRad((uv.getX(i) - 0.5) * span)
    const b = THREE.MathUtils.degToRad(LOW + uv.getY(i) * (HIGH - LOW))
    at.setXYZ(i, Math.sin(a) * Math.cos(b) * R, Math.sin(b) * R, -Math.cos(a) * Math.cos(b) * R)
  }
  return shape
}
// the names lie on the water under the skyline, each with a line up to its building, so that none covers one
const point = new THREE.Vector3()
/** a direction and a height, in degrees, as a place on the stage */
function onStage(bearing: number, up: number) {
  const a = THREE.MathUtils.degToRad(between(props.view.faces, bearing))
  const b = THREE.MathUtils.degToRad(up)
  point.set(Math.sin(a) * Math.cos(b), Math.sin(b), -Math.cos(a) * Math.cos(b)).multiplyScalar(R)
  const ahead = point.clone().applyMatrix4(camera.matrixWorldInverse).z < 0
  point.project(camera)
  return { x: ((point.x + 1) / 2) * host.value!.clientWidth, y: ((1 - point.y) / 2) * host.value!.clientHeight, ahead }
}
let widths: number[] = []
function name() {
  const el = host.value
  if (!el || !tags.value.length) return
  // the shore lies lower the higher the home is
  const shore = -2.5 - props.view.floor * 0.34
  const seen = landmarks.value.map((m, i) => {
    const foot = onStage(m.bearing, Math.min(0, m.top))
    const width = widths[i] || 90
    return { i, x: foot.x, foot: foot.y, y: onStage(m.bearing, shore).y, width, ahead: foot.ahead, in: foot.x > width / 2 && foot.x < el.clientWidth - width / 2 }
  })
  // the rows are worked out with the names just outside the stage too, so that none jumps when one leaves it
  const ahead = seen.filter((s) => s.ahead)
  const rows = rowsOf(ahead)
  // the pictures and the buttons keep the foot of the stage
  const last = el.clientHeight - (el.clientWidth <= 640 ? 158 : 112) - 24
  for (const s of seen) if (!s.ahead && tags.value[s.i]) tags.value[s.i].style.visibility = 'hidden'
  ahead.forEach((s, n) => {
    const y = s.y + rows[n] * 30
    const tag = tags.value[s.i]
    if (!tag) return
    tag.style.visibility = s.in && y <= last ? 'visible' : 'hidden'
    tag.style.zIndex = String(20 - rows[n]) // a line passes under the names above it
    tag.style.transform = `translate(${s.x.toFixed(1)}px, ${y.toFixed(1)}px)`
    tag.style.setProperty('--rise', `${Math.max(0, y - s.foot).toFixed(1)}px`)
  })
}
const measure = () => nextTick(() => (widths = tags.value.map((t) => (t.firstElementChild as HTMLElement).offsetWidth)))
watch([state, named, landmarks], measure)
let asked = 0
function clear() {
  for (const m of [day, dusk]) {
    if (!m) continue
    scene.remove(m)
    m.geometry.dispose()
    m.material.map?.dispose()
    m.material.dispose()
  }
  day = dusk = null
}
function load() {
  if (!renderer) return
  const mine = ++asked
  state.value = 'loading'
  clear()
  const put = (src: string, over: boolean) =>
    new THREE.TextureLoader().loadAsync(src).then((map) => {
      if (mine !== asked || !renderer) return map.dispose()
      map.colorSpace = THREE.SRGBColorSpace
      map.anisotropy = 8
      const mesh = new THREE.Mesh(sheet(props.view.span), new THREE.MeshBasicMaterial({ map, side: THREE.DoubleSide, transparent: over, opacity: over ? evening.value / 100 : 1, depthTest: false }))
      mesh.renderOrder = over ? 1 : 0
      scene.add(mesh)
      if (over) dusk = mesh
      else day = mesh
    })
  put(props.view.day, false)
    .then(() => {
      if (mine === asked) state.value = 'ready'
      return put(props.view.night, true).catch(() => undefined)
    })
    .catch(() => mine === asked && (state.value = 'failed'))
}

// as far as the picture goes, whatever the shape of the stage
function hold() {
  const v = camera.fov / 2
  const h = THREE.MathUtils.radToDeg(Math.atan(Math.tan(THREE.MathUtils.degToRad(v)) * camera.aspect))
  lat = Math.max(LOW + v + 0.5, Math.min(HIGH - v - 0.5, lat))
  // looking down, the corners of the stage reach further round than its middle
  const reach = Math.min(props.view.span / 2 - 2, h / Math.cos(THREE.MathUtils.degToRad(Math.min(60, Math.abs(lat) + v * 0.8))))
  const far = props.view.span / 2 - reach
  if (Math.abs(lon) >= far && drift) drift = lon > 0 ? -1 : 1
  lon = Math.max(-far, Math.min(far, lon))
}
function zoom(by: number) {
  camera.fov = Math.max(18, Math.min(widest, camera.fov * by))
  camera.updateProjectionMatrix()
}
function down(e: PointerEvent) {
  drift = 0
  touches.set(e.pointerId, { x: e.clientX, y: e.clientY })
  grip = { x: e.clientX, y: e.clientY, lon, lat }
  pinch = 0
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function move(e: PointerEvent) {
  if (!touches.has(e.pointerId)) return
  touches.set(e.pointerId, { x: e.clientX, y: e.clientY })
  if (touches.size === 2) {
    const [a, b] = [...touches.values()]
    const apart = Math.hypot(a.x - b.x, a.y - b.y)
    if (pinch) zoom(pinch / (apart || 1))
    pinch = apart
    return
  }
  if (!grip) return
  const each = camera.fov / (host.value?.clientHeight || 1)
  lon = grip.lon - (e.clientX - grip.x) * each
  lat = grip.lat + (e.clientY - grip.y) * each
}
function up(e: PointerEvent) {
  touches.delete(e.pointerId)
  grip = null
  pinch = 0
}
// The page scrolls on under the mouse; the wheel zooms once the view was clicked, or on a trackpad's pinch.
function wheel(e: WheelEvent) {
  if (!e.ctrlKey && document.activeElement !== host.value) return
  e.preventDefault()
  drift = 0
  zoom(Math.exp(e.deltaY * 0.001))
}
function key(e: KeyboardEvent) {
  const go: Record<string, [number, number]> = { ArrowLeft: [-6, 0], ArrowRight: [6, 0], ArrowUp: [0, 4], ArrowDown: [0, -4] }
  if (e.target !== e.currentTarget) return
  if (e.key === '+' || e.key === '=') zoom(0.85)
  else if (e.key === '-') zoom(1.18)
  else if (go[e.key]) {
    lon += go[e.key][0]
    lat += go[e.key][1]
  } else return
  drift = 0
  e.preventDefault()
}

onMounted(() => {
  const el = host.value!
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true })
  } catch {
    state.value = 'failed'
    return
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.domElement.className = 'block size-full'
  el.prepend(renderer.domElement)
  scene = new THREE.Scene()
  scene.background = new THREE.Color(0x1b2436)
  camera = new THREE.PerspectiveCamera(50, 1, 0.1, 200)
  const resize = () => {
    if (!renderer || !el.clientWidth || !el.clientHeight) return
    renderer.setSize(el.clientWidth, el.clientHeight, false)
    camera.aspect = el.clientWidth / el.clientHeight
    // a wide stage would run off both ends of the picture before it ran off its top
    const most = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(46)) / camera.aspect))
    widest = Math.min(HIGH - LOW - 2, most)
    camera.fov = Math.min(camera.fov, widest)
    if (!last) camera.fov = widest
    camera.updateProjectionMatrix()
  }
  observer = new ResizeObserver(resize)
  observer.observe(el)
  resize()
  // the pictures come once the view is near the screen, and it is only drawn while it is
  sight = new IntersectionObserver(
    ([e]) => {
      near = e.isIntersecting
      if (near && !asked) load()
    },
    { rootMargin: '400px' },
  )
  sight.observe(el)
  const tick = (now: number) => {
    raf = requestAnimationFrame(tick)
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0
    last = now
    if (state.value !== 'ready' || !near) return
    lon += drift * dt * 1.6
    if (aim) {
      const k = Math.min(1, dt * 6)
      lon += (aim[0] - lon) * k
      lat += (aim[1] - lat) * k
      camera.fov += (aim[2] * widest - camera.fov) * k
      camera.updateProjectionMatrix()
    }
    hold()
    if (!drift && big.role === 'phone') looked.value = [lon.toFixed(1), lat.toFixed(1), (camera.fov / widest).toFixed(2)].join()
    const [a, b] = [THREE.MathUtils.degToRad(lon), THREE.MathUtils.degToRad(lat)]
    camera.lookAt(Math.sin(a) * Math.cos(b), Math.sin(b), -Math.cos(a) * Math.cos(b))
    if (Math.round(lon) !== turned.value) turned.value = Math.round(lon)
    renderer!.render(scene, camera)
    if (named.value) name()
  }
  raf = requestAnimationFrame(tick)
})
watch(
  () => [props.view.day, props.view.night],
  () => {
    aim = null
    looked.value = ''
    lon = opensAt(props.view)
    lat = -5
    if (camera) {
      camera.fov = widest
      camera.updateProjectionMatrix()
    }
    if (asked) load()
  },
)
watch(evening, (v) => dusk && (dusk.material.opacity = v / 100))
onBeforeUnmount(() => {
  asked++
  cancelAnimationFrame(raf)
  observer?.disconnect()
  sight?.disconnect()
  if (!renderer) return
  clear()
  renderer.dispose()
  renderer.forceContextLoss()
  renderer.domElement.remove()
  renderer = null
})
</script>

<template>
  <div class="po-outlook">
    <div
      ref="host"
      class="po-outlook-stage"
      tabindex="0"
      role="application"
      :aria-label="`The view from this home${label ? `, ${label}` : ''}. Drag or use the arrow keys to look round.`"
      @pointerdown="down"
      @pointermove="move"
      @pointerup="up"
      @pointercancel="up"
      @wheel="wheel"
      @keydown="key"
    />
    <div v-if="state === 'loading'" class="po-outlook-note" role="status">Opening the view…</div>
    <div v-else-if="state === 'failed'" class="po-outlook-note" role="alert">The view could not be opened. Check the connection and try again.</div>
    <template v-else>
      <div v-if="landmarks.length && named" class="po-outlook-names" aria-hidden="true">
        <span v-for="m in landmarks" :key="m.label" ref="tags" class="po-outlook-name"><b>{{ m.label }}</b></span>
      </div>
      <p v-if="landmarks.length" class="sr-only">In this view: {{ landmarks.map((m) => `${m.label}, ${windOf(m.bearing)}`).join('; ') }}.</p>
      <div class="po-outlook-foot">
        <div class="po-outlook-where"><span class="lucide-compass size-4" aria-hidden="true" /> Looking {{ facing }}</div>
        <button v-if="landmarks.length" type="button" class="po-outlook-toggle" :aria-pressed="named" aria-label="Names of the buildings" @click="named = !named">
          <span class="lucide-map-pin size-4" aria-hidden="true" /> Names
        </button>
      </div>
      <div class="po-daynight po-outlook-day">
        <span class="lucide-sun size-4" aria-hidden="true" />
        <label for="po-outlook-evening" class="sr-only">Day to evening</label>
        <input id="po-outlook-evening" v-model.number="evening" type="range" min="0" max="100" step="1" :aria-valuetext="evening < 34 ? 'Day' : evening < 67 ? 'Late afternoon' : 'Evening'" />
        <span class="lucide-moon size-4" aria-hidden="true" />
      </div>
    </template>
  </div>
</template>
