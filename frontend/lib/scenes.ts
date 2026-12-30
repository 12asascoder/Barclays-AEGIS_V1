// The two 3D scenes on the product page, in plain three.js.
import * as THREE from 'three'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'

export type SceneState = { explode: number; active: number; dark: boolean }
type Frame = (time: number, state: SceneState, pointer: THREE.Vector2) => void

const BLUE = 0x0071e3
const lerp = THREE.MathUtils.lerp

/** Seeded so the scene is identical on every visit. */
function randomizer(seed: number) {
  return () => {
    seed = (seed * 16807) % 2147483647
    return seed / 2147483647
  }
}

function shieldShape(scale = 1) {
  const s = new THREE.Shape()
  s.moveTo(0, 1.5 * scale)
  s.bezierCurveTo(0.45 * scale, 1.22 * scale, 0.9 * scale, 1.12 * scale, 1.25 * scale, 1.1 * scale)
  s.bezierCurveTo(1.32 * scale, -0.1 * scale, 0.98 * scale, -1.05 * scale, 0, -1.6 * scale)
  s.bezierCurveTo(-0.98 * scale, -1.05 * scale, -1.32 * scale, -0.1 * scale, -1.25 * scale, 1.1 * scale)
  s.bezierCurveTo(-0.9 * scale, 1.12 * scale, -0.45 * scale, 1.22 * scale, 0, 1.5 * scale)
  return s
}

const outline = shieldShape(0.84).getPoints(24)
function inside(x: number, y: number) {
  let hit = false
  for (let i = 0, j = outline.length - 1; i < outline.length; j = i++) {
    const a = outline[i], b = outline[j]
    if (a.y > y !== b.y > y && x < ((b.x - a.x) * (y - a.y)) / (b.y - a.y) + a.x) hit = !hit
  }
  return hit
}

function plate(material: THREE.Material, depth = 0.08) {
  const g = new THREE.ExtrudeGeometry(shieldShape(), { depth, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.025, bevelSegments: 5, curveSegments: 48 })
  g.center()
  g.translate(0, -0.05, 0)
  return new THREE.Mesh(g, material)
}

function buildShield(scene: THREE.Scene): Frame {
  const rnd = randomizer(11)
  const metal = (color: number, roughness = 0.32) => new THREE.MeshPhysicalMaterial({ color, metalness: 0.9, roughness, clearcoat: 0.4 })
  const blue = new THREE.MeshPhysicalMaterial({ color: BLUE, metalness: 0.25, roughness: 0.25, clearcoat: 1 })
  const pale = new THREE.MeshPhysicalMaterial({ color: 0xf5f5f7, metalness: 0, roughness: 0.35, clearcoat: 0.6 })
  const layers = Array.from({ length: 5 }, () => new THREE.Group())

  // 1. Transactions: a field of bars, one per payment
  layers[0].add(plate(metal(0x8a8d93)))
  const spots: [number, number][] = []
  for (let x = -1.05; x <= 1.05; x += 0.15) for (let y = -1.4; y <= 1.3; y += 0.15) if (inside(x, y)) spots.push([x, y])
  const bars = new THREE.InstancedMesh(new RoundedBoxGeometry(0.095, 0.095, 1, 2, 0.02), metal(0xd9dbe0, 0.25), spots.length)
  const m = new THREE.Matrix4()
  spots.forEach(([x, y], i) => {
    const h = 0.03 + rnd() ** 3 * 0.24
    bars.setMatrixAt(i, m.makeScale(1, 1, h).setPosition(x, y, 0.06 + h / 2))
    bars.setColorAt(i, new THREE.Color(h > 0.14 ? BLUE : 0xd9dbe0))
  })
  layers[0].add(bars)

  // 2. Detection: linked nodes
  layers[1].add(plate(new THREE.MeshPhysicalMaterial({ color: 0x1d1d1f, metalness: 0.6, roughness: 0.35, clearcoat: 1 })))
  const nodes: THREE.Vector3[] = []
  while (nodes.length < 15) {
    const x = rnd() * 2.2 - 1.1, y = rnd() * 2.7 - 1.4
    if (inside(x, y) && nodes.every((n) => Math.hypot(n.x - x, n.y - y) > 0.34)) nodes.push(new THREE.Vector3(x, y, 0.1))
  }
  nodes.forEach((n, i) => {
    const dot = new THREE.Mesh(new THREE.SphereGeometry(i % 4 ? 0.045 : 0.085, 24, 16), i % 4 ? pale : blue)
    dot.position.copy(n)
    layers[1].add(dot)
    const next = nodes.filter((o) => o !== n).sort((a, b) => a.distanceTo(n) - b.distanceTo(n))[0]
    layers[1].add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.LineCurve3(n, next), 1, 0.01, 8), pale))
    layers[1].add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.LineCurve3(n, nodes[(i + 3) % nodes.length]), 1, 0.005, 6), blue))
  })

  // 3. Narrative: lines of text, some of them cited evidence
  layers[2].add(plate(pale))
  for (let row = 0; row < 13; row++) {
    const y = 0.85 - row * 0.145
    const half = Math.max(0.1, outline.reduce((w, p) => (Math.abs(p.y - y) < 0.12 ? Math.max(w, p.x) : w), 0) - 0.14)
    const width = half * 2 * (row % 4 === 3 ? 0.55 : 0.94)
    const line = new THREE.Mesh(new RoundedBoxGeometry(width, 0.045, 0.03, 3, 0.012), row === 5 || row === 6 ? blue : metal(0x6e6e73))
    line.position.set(-half + width / 2, y, 0.08)
    layers[2].add(line)
  }

  // 4. Quality: one ring per measure
  layers[3].add(plate(metal(0xc7cad0, 0.22)))
  ;[0.82, 0.64, 0.46, 0.28].forEach((r, i) => {
    const track = new THREE.Mesh(new THREE.TorusGeometry(r, 0.05, 16, 96), metal(0x5b5e64, 0.5))
    const value = new THREE.Mesh(new THREE.TorusGeometry(r, 0.056, 16, 96, Math.PI * 2 * [0.82, 0.68, 0.9, 0.74][i]), i % 2 ? pale : blue)
    track.position.set(0, 0.1, 0.07)
    value.position.set(0, 0.1, 0.085)
    value.rotation.z = Math.PI / 2
    layers[3].add(track, value)
  })

  // 5. Review: the glass front, with a check mark
  layers[4].add(plate(new THREE.MeshPhysicalMaterial({ color: 0xcfe4ff, metalness: 0, roughness: 0.04, transparent: true, opacity: 0.3, clearcoat: 1, envMapIntensity: 1.6 }), 0.1))
  const path = new THREE.CurvePath<THREE.Vector3>()
  const [a, b, c] = [new THREE.Vector3(-0.42, 0, 0), new THREE.Vector3(-0.1, -0.34, 0), new THREE.Vector3(0.5, 0.44, 0)]
  path.add(new THREE.LineCurve3(a, b))
  path.add(new THREE.LineCurve3(b, c))
  const check = new THREE.Mesh(new THREE.TubeGeometry(path as unknown as THREE.Curve<THREE.Vector3>, 80, 0.075, 16), blue)
  check.position.z = 0.12
  layers[4].add(check)
  ;[a, b, c].forEach((p) => {
    const cap = new THREE.Mesh(new THREE.SphereGeometry(0.075, 16, 16), blue)
    cap.position.copy(p).setZ(0.12)
    layers[4].add(cap)
  })

  const group = new THREE.Group()
  group.add(...layers)
  scene.add(group)
  let explode = 0
  let last = 0
  let focus = 4 // eased index of the layer on show
  const turn = new THREE.Vector2()
  const GAP = 0.42
  const OPENING = 1.75 // extra room in front of the layer on show, so its face can be seen

  return (time, state, pointer) => {
    const ease = time ? 1 - Math.exp(-Math.min(time - last, 0.25) * 5.5) : 1
    last = time
    explode = lerp(explode, state.explode, ease)
    focus = lerp(focus, state.active < 0 ? 4 : state.active, ease)
    turn.lerp(pointer, ease * 0.6)
    const depth = (i: number) => i * GAP + THREE.MathUtils.smoothstep(i - focus, 0, 1) * OPENING
    const middle = (depth(0) + depth(4)) / 2
    layers.forEach((layer, i) => { layer.position.z = lerp((i - 2) * 0.13, depth(i) - middle, explode) })
    group.rotation.y = lerp(Math.sin(time * 0.45) * 0.42 + turn.x * 0.35, -0.86 + turn.x * 0.12, explode)
    group.rotation.x = lerp(-turn.y * 0.18, 0.2 - turn.y * 0.06, explode)
    group.position.y = Math.sin(time * 0.9) * 0.04 * (1 - explode)
    group.scale.setScalar(lerp(1.06, 0.78, explode))
  }
}

function buildNetwork(scene: THREE.Scene, canvas: HTMLCanvasElement): Frame {
  const rnd = randomizer(29)
  const group = new THREE.Group()
  const link = new THREE.LineBasicMaterial({ color: 0x86868b, transparent: true, opacity: 0.45 })
  const hot = new THREE.LineBasicMaterial({ color: BLUE })
  const grey = new THREE.MeshPhysicalMaterial({ color: 0xaeb1b8, metalness: 0.85, roughness: 0.28 })
  const blue = new THREE.MeshPhysicalMaterial({ color: BLUE, metalness: 0.2, roughness: 0.2, clearcoat: 1 })
  const centres = [[-1.35, 0.5, 0.2], [1.3, 0.65, -0.5], [0.15, -0.75, 0.75], [0.35, 0.95, 1], [-0.7, -0.6, -1.1]].map((p) => new THREE.Vector3(...(p as [number, number, number])))
  const lines: THREE.Vector3[] = []
  const hotLines: THREE.Vector3[] = []

  centres.forEach((centre, c) => {
    const repeat = c === 0 || c === 2 || c === 3 // customers that recur across cases
    const hub = new THREE.Mesh(new THREE.SphereGeometry(repeat ? 0.2 : 0.15, 40, 32), repeat ? blue : grey)
    hub.position.copy(centre)
    group.add(hub)
    for (let i = 0; i < 11; i++) {
      const p = new THREE.Vector3(rnd() - 0.5, rnd() - 0.5, rnd() - 0.5).normalize().multiplyScalar(0.42 + rnd() * 0.42).add(centre)
      const leaf = new THREE.Mesh(new THREE.SphereGeometry(0.03 + rnd() * 0.045, 20, 16), grey)
      leaf.position.copy(p)
      group.add(leaf)
      lines.push(centre, p)
    }
  })
  hotLines.push(centres[0], centres[2], centres[2], centres[3], centres[3], centres[0])
  lines.push(centres[1], centres[3], centres[4], centres[0])
  group.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(lines), link))
  group.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(hotLines), hot))

  const pulses = [0, 1, 2].map(() => new THREE.Mesh(new THREE.SphereGeometry(0.05, 20, 16), blue))
  group.add(...pulses)
  scene.add(group)

  let drag = 0, dragging = false
  canvas.style.touchAction = 'pan-y'
  canvas.addEventListener('pointerdown', (e) => { dragging = true; canvas.setPointerCapture(e.pointerId) })
  canvas.addEventListener('pointermove', (e) => { if (dragging) drag += e.movementX * 0.008 })
  canvas.addEventListener('pointerup', () => { dragging = false })
  canvas.addEventListener('pointercancel', () => { dragging = false })
  canvas.addEventListener('keydown', (e) => { if (e.key === 'ArrowLeft') drag -= 0.2; if (e.key === 'ArrowRight') drag += 0.2 })

  let angle = 0
  let last = 0
  return (time) => {
    angle = lerp(angle, drag, time ? 1 - Math.exp(-Math.min(time - last, 0.25) * 8) : 1)
    last = time
    group.rotation.y = time * 0.12 + angle
    group.rotation.x = 0.14
    pulses.forEach((p, i) => p.position.lerpVectors(hotLines[i * 2], hotLines[i * 2 + 1], (time * 0.35 + i / 3) % 1))
  }
}

/** Starts a scene on the canvas; returns a function that stops it and frees the GPU memory. */
export function mountScene(canvas: HTMLCanvasElement, kind: 'shield' | 'network', state: SceneState) {
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true })
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  renderer.toneMapping = THREE.NeutralToneMapping

  const scene = new THREE.Scene()
  const pmrem = new THREE.PMREMGenerator(renderer)
  const environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
  scene.environment = environment
  const key = new THREE.DirectionalLight(0xffffff, 2.2)
  key.position.set(3, 5, 6)
  scene.add(key)

  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50)
  const frame = kind === 'shield' ? buildShield(scene) : buildNetwork(scene, canvas)

  const resize = () => {
    const { clientWidth: w, clientHeight: h } = canvas
    if (!w || !h) return
    renderer.setSize(w, h, false)
    camera.aspect = w / h
    camera.position.z = Math.max(7.6, 7.6 / camera.aspect) // keep the whole object in view on narrow screens
    camera.updateProjectionMatrix()
  }
  const pointer = new THREE.Vector2()
  const move = (e: PointerEvent) => pointer.set((e.clientX / innerWidth) * 2 - 1, 1 - (e.clientY / innerHeight) * 2)
  const still = matchMedia('(prefers-reduced-motion: reduce)')
  const draw = (ms: number) => {
    renderer.toneMappingExposure = state.dark ? 0.85 : 0.95
    frame(still.matches ? 0 : ms / 1000, state, still.matches ? pointer.set(0, 0) : pointer)
    renderer.render(scene, camera)
  }

  const sizes = new ResizeObserver(resize)
  sizes.observe(canvas)
  const visible = new IntersectionObserver(([e]) => renderer.setAnimationLoop(e.isIntersecting ? draw : null))
  visible.observe(canvas)
  addEventListener('pointermove', move, { passive: true })
  resize()

  return () => {
    renderer.setAnimationLoop(null)
    sizes.disconnect()
    visible.disconnect()
    removeEventListener('pointermove', move)
    scene.traverse((o) => {
      const mesh = o as THREE.Mesh
      mesh.geometry?.dispose()
      ;[mesh.material].flat().forEach((mat) => mat?.dispose())
    })
    environment.dispose()
    pmrem.dispose()
    renderer.dispose()
  }
}
