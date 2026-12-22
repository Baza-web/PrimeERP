<script setup lang="ts">
// Shows an uploaded 3D model (.glb / .gltf), for example the architect's model of an apartment
// or of the whole building. Drag to turn it, scroll to zoom.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'

const props = defineProps<{ src: string }>()
const host = ref<HTMLDivElement | null>(null)
const state = ref<'loading' | 'ready' | 'failed'>('loading')

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene
let camera: THREE.PerspectiveCamera
let controls: OrbitControls
let model: THREE.Object3D | null = null
let frame = 0
let observer: ResizeObserver | null = null

function load() {
  state.value = 'loading'
  if (model) scene.remove(model)
  new GLTFLoader().load(
    props.src,
    (gltf) => {
      model = gltf.scene
      scene.add(model)
      const box = new THREE.Box3().setFromObject(model)
      const size = box.getSize(new THREE.Vector3()).length() || 1
      const center = box.getCenter(new THREE.Vector3())
      controls.target.copy(center)
      camera.near = size / 100
      camera.far = size * 100
      // far enough back that the whole model fits, whichever way the stage is shaped
      const vertical = THREE.MathUtils.degToRad(camera.fov / 2)
      const narrowest = Math.min(vertical, Math.atan(Math.tan(vertical) * Math.max(camera.aspect, 0.4)))
      const distance = (size / 2 / Math.sin(narrowest)) * 1.12
      camera.position.copy(center).add(new THREE.Vector3(0.62, 0.42, 0.66).normalize().multiplyScalar(distance))
      camera.far = distance * 20
      camera.updateProjectionMatrix()
      controls.update()
      state.value = 'ready'
    },
    undefined,
    () => (state.value = 'failed'),
  )
}

onMounted(() => {
  const el = host.value!
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  el.prepend(renderer.domElement)
  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000)
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8892b0, 1.6))
  const sun = new THREE.DirectionalLight(0xffffff, 2)
  sun.position.set(5, 10, 7)
  scene.add(sun)
  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  // it turns slowly until someone takes hold of it
  controls.autoRotate = !window.matchMedia('(prefers-reduced-motion: reduce)').matches
  controls.autoRotateSpeed = 0.9
  controls.addEventListener('start', () => (controls.autoRotate = false))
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
    controls.update()
    renderer!.render(scene, camera)
  }
  tick()
})

watch(() => props.src, load)

onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  observer?.disconnect()
  controls?.dispose()
  renderer?.dispose()
  renderer?.domElement.remove()
  renderer = null
})
</script>

<template>
  <div ref="host" class="relative size-full overflow-hidden rounded-2xl" style="background: linear-gradient(180deg, #eef2ff, #f8fafc)">
    <div v-if="state !== 'ready'" class="absolute inset-0 flex items-center justify-center px-6 text-center text-sm text-gray-700">
      {{ state === 'loading' ? 'Loading the 3D model…' : 'This 3D model could not be loaded. Upload it as a .glb file.' }}
    </div>
  </div>
</template>
