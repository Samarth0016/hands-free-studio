// Real 3D models, and things that earlier reels have built. The scenes get them by name: P.model('elephant-a8e7', { height: 3.2 }).
import { THREE, group } from './kit.js'
import { GLTFLoader } from './vendor/GLTFLoader.js'
import { clone } from './vendor/SkeletonUtils.js'

const RAD = Math.PI / 180, SIDES = ['height', 'width', 'length', 'size']
let known = {} // what the server has: { id: { made, always, turn, height ... } }
const ready = {}, loading = {}, copies = new WeakMap() // the loaded ones, those on their way, and what belongs to each copy on a set

/** A module that does not even parse says where only through a script tag. */
export const whereBroken = (src) => new Promise((done) => {
  const s = document.createElement('script'); s.type = 'module'; s.src = `${src}?again`
  addEventListener('error', (e) => { e.preventDefault(); done({ error: e.message, line: e.lineno }) }, { once: true }); s.onload = () => done({}); document.head.append(s)
})
export const learn = async () => { known = await (await fetch('models.json')).json() }
/** Load the models whose names stand in a piece of code, and those that they are built with. */
export const load = (code, kit, inside = []) => { const names = new Set([...code.matchAll(/['"`]([a-z0-9-]+)['"`]/g)].map((m) => m[1])); return Promise.all([...names].filter((id) => known[id] && !inside.includes(id)).map((id) => (loading[id] ??= fetched(id, kit, [...inside, id])))) }
async function fetched(id, kit, inside) { try { ready[id] = known[id].made ? await built(id, kit, inside) : await open(id) } catch (e) { ready[id] = { error: e.message ?? String(e) } } }

async function built(id, kit, inside) {
  const { default: build } = await import(`./made/${id}.js`).catch(async (e) => { throw e instanceof SyntaxError ? new Error(`line ${(await whereBroken(`./made/${id}.js`)).line}: SyntaxError: ${e.message}`) : e })
  await load(build.toString(), kit, inside)
  return { build: () => { const o = build(...kit); if (!o?.isObject3D) throw new Error(`the code of '${id}' has to return the thing`); for (const name of ['layers', 'up']) if (Array.isArray(o[name]) || o[name]?.isObject3D) throw new Error(`a part of '${id}' can't be called '${name}', Three.js uses that name itself`); return o } }
}
async function open(id) {
  const { scene, animations } = await new GLTFLoader().loadAsync(`models/${id}.glb`).catch((e) => { throw / 404/.test(e.message) ? new Error('its file could not be downloaded, so take something else') : e }), extra = [], simpler = new Map()
  scene.traverse((o) => {
    if (o.isLight || o.isCamera || o.isLine || o.isPoints) return extra.push(o)
    if (!o.isMesh) return
    o.material = Array.isArray(o.material) ? o.material.map((m) => tame(m, simpler)) : tame(o.material, simpler); const clear = [o.material].flat().every((m) => m.transparent)
    o.castShadow = !clear; o.receiveShadow = true; o.frustumCulled = !o.isSkinnedMesh; if (!o.geometry.attributes.normal) o.geometry.computeVertexNormals()
  })
  for (const o of extra) o.removeFromParent()
  const clips = animations.filter((c) => c.duration > 0.05 && c.tracks.length)
  if (clips.length) pose(new THREE.AnimationMixer(scene), clips[0])(0) // the first moment of its movement looks better than arms spread wide
  return { scene, clips, boxes: {} }
}
/** Rough things need no reflections, and the simpler light is twice as fast to draw. */
function tame(m, simpler) {
  if (!m.isMeshStandardMaterial || m.metalness > 0.2 || m.metalnessMap || m.roughnessMap || m.roughness < 0.5) return m
  if (!simpler.has(m)) { const { color, map, normalMap, normalScale, emissive, emissiveMap, emissiveIntensity, alphaTest, alphaMap, transparent, opacity, depthWrite, side, vertexColors, flatShading } = m
    simpler.set(m, new THREE.MeshLambertMaterial({ color, map, normalMap, normalScale, emissive, emissiveMap, emissiveIntensity, alphaTest, alphaMap, transparent, opacity, depthWrite, side, vertexColors, flatShading })) }
  return simpler.get(m)
}
const pose = (mixer, clip) => { const a = mixer.clipAction(clip); a.play(); return (t) => { a.time = t % clip.duration; mixer.update(0) } }

/** Turn a body, make it as large as it has to be, and stand it on y = 0 with its middle at x = z = 0. What was built for the starter set stands right already. */
function place(body, m, angles, side, value, still) {
  const o = group(body), key = JSON.stringify(angles); o.rotation.set(...(Array.isArray(angles) ? angles : [0, angles, 0]).map((d) => d * RAD)); o.updateMatrixWorld(true)
  const box = m.boxes?.[key] ?? new THREE.Box3().setFromObject(o, true); if (m.boxes) m.boxes[key] = box; if (box.isEmpty()) throw new Error('there is nothing to see in it')
  const s = box.getSize(new THREE.Vector3()), c = box.getCenter(new THREE.Vector3()), k = m.build && !side ? 1 : (value ?? 1) / Math.max(1e-9, { height: s.y, width: s.x, length: s.z }[side] ?? Math.max(s.x, s.y, s.z))
  o.scale.setScalar(k); if (!still) o.position.set(-c.x * k, -box.min.y * k, -c.z * k); return o
}
/** What the code of a built thing gives names to: its parts, lists of parts, and lines for b.flow. */
const plain = (v) => Array.isArray(v) ? v.length > 0 && v.every((q) => typeof q === 'number' || q?.isObject3D || plain(q)) : v?.constructor === Object && Object.keys(v).length > 0 && Object.values(v).every(plain)
const named = (body) => { const usual = new THREE.Group(); return Object.entries(body).filter(([name, v]) => !(name in usual) && name !== 'moves' && (v?.isObject3D || plain(v))) }
/** turn is what it takes to face +z, and the size counts after that turn. What is always there faces +z already, so there a turn is one more. */
export function model(id, how = {}) {
  const m = ready[id], own = known[id]; if (!m) throw new Error(own ? `write the name '${id}' as a plain text in the code, so that it can be loaded` : `there is no model '${id}'. This reel has: ${[...Object.keys(known).filter((n) => !known[n].always), 'the starter set'].join(', ')}`)
  if (m.error) throw new Error(`the model '${id}' can't be used: ${m.error}`)
  const side = SIDES.find((s) => how[s] > 0) ?? SIDES.find((s) => own[s] > 0), still = own.always && !!m.build
  const body = m.build ? m.build() : clone(m.scene), here = place(body, m, (own.always ? null : how.turn) ?? own.turn ?? 0, side, how[side] ?? own[side], still), all = group(own.always && how.turn ? place(group(here), { build: true }, how.turn, undefined, undefined, still) : here)
  copies.set(all, { body, m, id, clips: m.clips ?? Object.entries(body.moves ?? {}).map(([name, move]) => ({ name, duration: move.seconds, ...move })) }); all.updateMatrixWorld(true)
  if (m.build) Object.assign(all, Object.fromEntries(named(body)))
  if (body.moves) all.moves = body.moves
  return all
}
export const clipsOf = (o) => copies.get(o)?.clips ?? []
/** A function that puts the model into its pose at a moment of a clip. What a built thing can do is a function of how far it is, from 0 to 1. */
export const player = (o, clip) => (clip.at ? (t) => clip.at(clip.loop ? (t / clip.duration) % 1 : Math.min(1, t / clip.duration)) : pose(new THREE.AnimationMixer(copies.get(o).body), clip))

/** The camera of the two pictures of a model: from the front or from its right side, as far away as it takes to see all of it. */
function viewer(box, view) {
  const s = box.getSize(new THREE.Vector3()), far = s.length(), eye = new THREE.PerspectiveCamera(24, 1, far * 0.02, far * 20), a = view === 'right' ? 90 * RAD : 0, up = (s.y < 0.3 * Math.min(s.x, s.z) ? 28 : 10) * RAD // flat things are seen from higher up
  const back = new THREE.Vector3(Math.sin(a) * Math.cos(up), Math.sin(up), Math.cos(a) * Math.cos(up)), right = new THREE.Vector3(Math.cos(a), 0, -Math.sin(a)), k = Math.tan(12 * RAD) * 0.9
  const corners = Array.from({ length: 8 }, (_, i) => new THREE.Vector3(...['x', 'y', 'z'].map((q, n) => box[i >> n & 1 ? 'max' : 'min'][q]))), reach = (way) => Math.max(...corners.map((c) => c.dot(way) + k * c.dot(back)))
  let away = 0; for (const way of [right, back.clone().cross(right)]) { const [one, other] = [reach(way), reach(way.clone().negate())]; eye.position.addScaledVector(way, (one - other) / 2); away = Math.max(away, (one + other) / 2 / k) }
  eye.position.addScaledVector(back, away); eye.lookAt(eye.position.clone().sub(back)); eye.updateMatrixWorld(true); return eye
}
/** A place on a model, given by where it lies in one of its two pictures: from 0 at the left to 1 at the right, and from 0 at the top to 1 at the bottom. It moves with the model. */
export function spot(o, view = 'front', x = 0.5, y = 0.5) {
  const it = copies.get(o); if (!it) throw new Error('P.spot needs a thing that P.model gave')
  o.updateWorldMatrix(true, true); o.updateMatrixWorld(true); const { body, m, id } = it, seen = group(place(m.build ? m.build() : clone(m.scene), m, known[id].turn ?? 0)); seen.updateMatrixWorld(true)
  const eye = viewer(new THREE.Box3().setFromObject(seen, true), view), ray = new THREE.Raycaster(), mark = new THREE.Object3D(), twin = seen.children[0].children[0]
  search: for (const r of [0, 0.02, 0.05, 0.09, 0.14, 0.2]) for (let i = 0; i < (r ? 12 : 1); i++) { // the nearest place that isn't background
    ray.setFromCamera(new THREE.Vector2((x + r * Math.cos(i * 0.5236)) * 2 - 1, 1 - (y + r * Math.sin(i * 0.5236)) * 2), eye); const hit = ray.intersectObject(seen, true)[0]
    if (hit) { mark.position.copy(hit.point); break search }
  }
  if (!mark.position.lengthSq()) new THREE.Box3().setFromObject(seen, true).getCenter(mark.position)
  mark.position.applyMatrix4(twin.matrixWorld.clone().invert()).applyMatrix4(body.matrixWorld); o.worldToLocal(mark.position); o.add(mark)
  const s = new THREE.Box3().setFromObject(o).getSize(new THREE.Vector3()); mark.userData.spot = Math.max(s.x, s.y, s.z) * 0.25 / o.getWorldScale(new THREE.Vector3()).x; return mark
}
/** What a model looks like from the front and from the right, side by side, and how it is built. */
export function portrait(id, stage, size) {
  const all = model(id), box = new THREE.Box3().setFromObject(all, true), s = box.getSize(new THREE.Vector3()), mid = box.getCenter(new THREE.Vector3()), far = s.length(), out = document.createElement('canvas'), g = out.getContext('2d')
  const room = new THREE.Scene(), sun = new THREE.DirectionalLight('#fff', 2.6), floor = new THREE.Mesh(new THREE.CircleGeometry(far * 3, 48), new THREE.MeshLambertMaterial({ color: '#7d8797' }))
  room.background = new THREE.Color('#8f99a9'); room.environment = stage.sky('studio').light; floor.rotation.x = -Math.PI / 2; floor.position.y = box.min.y - far * 0.002; room.add(all, floor, sun, sun.target, new THREE.HemisphereLight('#fff', '#8a8f99', 2.2)); sun.target.position.copy(mid)
  out.width = size * 2; out.height = size; const { gl } = stage, before = [gl.domElement.width, gl.domElement.height]; gl.setSize(size, size, false); gl.toneMappingExposure = 1.05
  ;['front', 'right'].forEach((view, i) => { const a = i * 90 * RAD + 0.8; sun.position.copy(mid).add(new THREE.Vector3(Math.sin(a), 1.1, Math.cos(a)).multiplyScalar(far * 2)); gl.render(room, viewer(box, view)); g.drawImage(gl.domElement, i * size, 0) })
  const triangles = gl.info.render.triangles; gl.setSize(...before, false)
  return { canvas: out, size: s.toArray().map((v) => Number(v.toPrecision(3))), triangles, clips: clipsOf(all).map((c) => ({ name: c.name, seconds: Number(c.duration.toFixed(2)) })), parts: named(all).map(([name]) => name) }
}
