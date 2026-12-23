// The toolbox for one reel: maths, materials, solid shapes and copies. Metres, y is up, things face +z.
// Everything on stage is a pure function of time, so any frame can be drawn on its own.
import * as THREE from './vendor/three.module.js'

// --- numbers ---
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x))
export const mix = (a, b, p) => a + (b - a) * p
export const smooth = (p) => { p = clamp(p); return p * p * (3 - 2 * p) }
/** 0 before a, 1 after b, a soft ramp between them. */
export const span = (t, a, b) => smooth((t - a) / (b - a || 1e-6))
export const out = (p) => 1 - (1 - clamp(p)) ** 3
export const bounce = (p) => { p = clamp(p); return 1 + 2.7 * (p - 1) ** 3 + 1.7 * (p - 1) ** 2 }
export const v3 = (p) => (p?.isVector3 ? p.clone() : p?.isObject3D ? p.getWorldPosition(new THREE.Vector3()) : new THREE.Vector3(...(p ?? [0, 0, 0])))

let seed = 7
export const reseed = (n) => { seed = (n * 7919 + 17) >>> 0 }
export const rnd = (a = 0, b = 1) => { seed = (seed * 1664525 + 1013904223) % 4294967296; return a + (b - a) * (seed / 4294967296) }
/** Run something with its own random numbers, so its result never depends on what was made before it. */
export function apart(name, make) {
  const before = seed; reseed([...name].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7))
  try { return make() } finally { seed = before }
}

// --- textures, painted once ---
const textures = {}, materials = {}
function noise(size, cells) {
  const grid = Array.from({ length: cells * cells }, () => rnd()), o = new Float32Array(size * size), at = (p, q) => grid[(q % cells) * cells + (p % cells)]
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    const u = x / size * cells, v = y / size * cells, i = u | 0, j = v | 0, a = smooth(u - i)
    o[y * size + x] = mix(mix(at(i, j), at(i + 1, j), a), mix(at(i, j + 1), at(i + 1, j + 1), a), smooth(v - j))
  }
  return o
}
export function fbm(size, cells, octaves = 4) {
  const o = new Float32Array(size * size); let all = 0
  for (let k = 0; k < octaves; k++) { const n = noise(size, cells * 2 ** k), w = 0.55 ** k; all += w; for (let i = 0; i < o.length; i++) o[i] += n[i] * w }
  return o.map((x) => x / all)
}
/** paint(x, y, i) gives [r, g, b] from 0 to 255. */
export function texture(name, size, paint, { colour = false } = {}) {
  if (textures[name]) return textures[name]
  const c = document.createElement('canvas'); c.width = c.height = size
  const g = c.getContext('2d'), d = g.createImageData(size, size)
  for (let i = 0; i < size * size; i++) d.data.set([...paint(i % size, (i / size) | 0, i), 255], i * 4)
  g.putImageData(d, 0, 0)
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 4
  if (colour) t.colorSpace = THREE.SRGBColorSpace
  return (textures[name] = t)
}
function grain(name, { cells = 8, low = 0.75, high = 1.1, streak = 1, tiles = 0 }) {
  return apart(name, () => {
    const n = fbm(256, cells), f = fbm(256, 64, 2)
    return texture(name, 256, (x, y) => {
      const s = n[((y / streak | 0) % 256) * 256 + x] * 0.65 + f[y * 256 + x] * 0.35; let v = clamp(mix(low, high, (s - 0.3) / 0.4))
      if (tiles) { // bricks or floor tiles: rows with a joint between them
        const h = 256 / tiles, w = tiles === 8 ? h * 2 : h, row = y / h | 0, u = (x + (tiles === 8 && row % 2 ? w / 2 : 0)) % w
        if (y % h < 2.5 || u < 2.5) v *= 0.55; else v *= 0.88 + 0.12 * Math.sin(row * 7.1 + ((x + (row % 2 ? w / 2 : 0)) / w | 0) * 3.3)
      }
      return [v * 255, v * 255, v * 255]
    })
  })
}
/** Packed stones: every cell has a tone of its own, a lit side and a dark joint. */
function pebbles(name, cells) {
  return apart(name, () => {
    const p = Array.from({ length: cells * cells }, () => [rnd(0.12, 0.88), rnd(0.12, 0.88), rnd(0.62, 1.1)]), w = 512 / cells, f = fbm(256, 48, 2)
    return texture(name, 512, (x, y) => {
      const u = x / w, v = y / w, i = u | 0, j = v | 0; let a = 9, b = 9, tone = 1, dx = 0, dy = 0
      for (let q = -1; q < 2; q++) for (let r = -1; r < 2; r++) { const c = p[((j + r + cells) % cells) * cells + ((i + q + cells) % cells)], X = u - i - q - c[0], Y = v - j - r - c[1], d = Math.hypot(X, Y); if (d < a) { b = a; a = d; tone = c[2]; dx = X; dy = Y } else if (d < b) b = d }
      const l = 255 * clamp(tone * (0.92 - 0.42 * dy - 0.24 * dx) * mix(0.3, 1, smooth((b - a) / 0.24)) * (0.8 + 0.4 * f[(y & 255) * 256 + (x & 255)])); return [l, l, l]
    })
  })
}
// colour, roughness, metalness, grain
const LOOKS = {
  gravel: ['#a39c93', 0.95, 0, { stones: 11 }],
  concrete: ['#a9a59c', 0.95, 0, { cells: 6, low: 0.72, high: 1.02 }], stone: ['#8d8a86', 0.95, 0, { cells: 10, low: 0.6, high: 1.1 }],
  marble: ['#e4e0d8', 0.3, 0, { cells: 4, low: 0.8, high: 1.04 }], brick: ['#a4513a', 0.95, 0, { cells: 10, low: 0.75, high: 1.05, tiles: 8 }],
  tiles: ['#d8d2c6', 0.35, 0, { cells: 6, low: 0.88, high: 1.02, tiles: 4 }], asphalt: ['#3b3d42', 0.95, 0, { cells: 30, low: 0.7, high: 1.1 }],
  soil: ['#66523f', 1, 0, { cells: 14, low: 0.55, high: 1.05 }], sand: ['#c9a56b', 1, 0, { cells: 18, low: 0.8, high: 1.05 }],
  grass: ['#4d6b34', 1, 0, { cells: 24, low: 0.66, high: 1.08 }], leaf: ['#46703a', 1, 0, { cells: 12, low: 0.65, high: 1.1 }],
  snow: ['#eef3f8', 1, 0, { cells: 8, low: 0.9, high: 1.02 }], wood: ['#8a6a48', 0.92, 0, { cells: 5, low: 0.62, high: 1.05, streak: 9 }],
  cloth: ['#b8433a', 1, 0, { cells: 60, low: 0.82, high: 1.04 }], paper: ['#ece6d6', 1, 0, { cells: 20, low: 0.92, high: 1.02 }],
  skin: ['#9c6b4a', 0.95, 0, { cells: 6, low: 0.94, high: 1.03 }], hide: ['#85888f', 0.95, 0, { cells: 12, low: 0.8, high: 1.02 }],
  steel: ['#b3bac1', 0.32, 0.9, { cells: 10, low: 0.86, high: 1, streak: 7 }], chrome: ['#dfe4ea', 0.12, 1, { cells: 4, low: 0.94, high: 1 }],
  iron: ['#4a4d52', 0.6, 0.7, { cells: 14, low: 0.7, high: 1.05 }], rust: ['#5e4a3f', 0.72, 0.45, { cells: 12, low: 0.55, high: 1.1 }],
  gold: ['#e2b04a', 0.28, 1, { cells: 6, low: 0.85, high: 1 }], copper: ['#c4744a', 0.32, 1, { cells: 8, low: 0.8, high: 1 }], bronze: ['#8a6338', 0.42, 0.85, { cells: 9, low: 0.6, high: 1.05 }],
  paint: ['#c23b2e', 0.45, 0.1, { cells: 4, low: 0.9, high: 1 }], plastic: ['#2f7fd1', 0.4, 0, { cells: 4, low: 0.95, high: 1 }], rubber: ['#1f2023', 0.85, 0, { cells: 30, low: 0.8, high: 1.05 }],
  ceramic: ['#f1ede4', 0.18, 0, { cells: 4, low: 0.96, high: 1 }], water: ['#2f6f92', 0.08, 0.1, { cells: 8, low: 0.9, high: 1 }], ice: ['#bfe3f2', 0.12, 0, { cells: 6, low: 0.85, high: 1.05 }],
}
export const looks = Object.keys(LOOKS)
/** mat('steel'), mat('paint', '#1d4f9c'), mat('brick', '#a4513a', { repeat: [4, 2] }) */
export function mat(look, color, { repeat, bump = 0.6, ...more } = {}) {
  if (color && typeof color === 'object') ({ color, repeat, bump = 0.6, ...more } = color)
  const key = JSON.stringify([look, color, repeat, bump, more]); if (materials[key]) return materials[key]
  const [base, roughness, metalness, g] = LOOKS[look] ?? LOOKS.plastic; let map = g.stones ? pebbles(look, g.stones) : grain(LOOKS[look] ? look : 'plastic', g)
  if (repeat) { map = map.clone(); map.repeat.set(...[repeat].flat(), ...(Array.isArray(repeat) ? [] : [repeat])); map.needsUpdate = true }
  // Rough things need no reflections, and the simpler light is twice as fast to draw.
  const rough = roughness >= 0.9 && !metalness && more.roughness === undefined && more.metalness === undefined
  return (materials[key] = rough ? new THREE.MeshLambertMaterial({ color: color ?? base, map, ...more })
    : new THREE.MeshStandardMaterial({ color: color ?? base, roughness, metalness, map, ...(bump && metalness ? { bumpMap: map, bumpScale: bump } : {}), ...more }))
}
/** The same grain with large patches of a second tone, for the ground. One tile is 1024 pixels wide. */
export function terrain(look, one, two) {
  const [, , , g] = LOOKS[look], fine = (g.stones ? pebbles(look, g.stones) : grain(look, g)).image, n = fine.width, px = fine.getContext('2d').getImageData(0, 0, n, n).data, a = new THREE.Color(one), b = new THREE.Color(two), c = new THREE.Color()
  return apart('terrain' + look + one + two, () => { const p = fbm(256, 4, 5), q = fbm(256, 7, 3), at = (f, x, y) => { const u = x / 4, v = y / 4, i = u | 0, j = v | 0, s = u - i, t = v - j, k = (m, l) => f[((l & 255) << 8) + (m & 255)]; return mix(mix(k(i, j), k(i + 1, j), s), mix(k(i, j + 1), k(i + 1, j + 1), s), t) }
    return texture('terrain' + look + one + two, 1024, (x, y) => { const v = px[((y % n) * n + (x % n)) * 4] / 255 * mix(0.86, 1.08, clamp((at(q, x, y) - 0.3) / 0.4)); c.copy(a).lerp(b, smooth((at(p, x, y) - 0.38) / 0.24)).convertLinearToSRGB(); return [c.r * v * 255, c.g * v * 255, c.b * v * 255] }, { colour: true }) })
}
/** Something that shines by itself: lamps, hot metal, energy. */
export const glow = (color = '#ffb347', strength = 2.5, opacity = 1) => new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(strength), transparent: opacity < 1, opacity, toneMapped: false, depthWrite: opacity >= 1 })
export const glass = (color = '#bfe4f5', opacity = 0.28) => new THREE.MeshStandardMaterial({ color, transparent: true, opacity, roughness: 0.06, metalness: 0.15, envMapIntensity: 2.2, side: THREE.DoubleSide, depthWrite: false })
const as = (m) => (m?.isMaterial ? m : typeof m === 'string' ? (LOOKS[m] ? mat(m) : mat('plastic', m)) : mat('plastic', '#c9ccd1'))

// --- solid shapes. at is the centre, turn is in degrees ---
export function solid(geometry, material, at = [0, 0, 0], turn = [0, 0, 0]) {
  const m = new THREE.Mesh(geometry, as(material)); m.position.copy(v3(at)); m.rotation.set(...turn.map((d) => d * Math.PI / 180))
  m.castShadow = !m.material.transparent; m.receiveShadow = !m.material.isMeshBasicMaterial; return m
}
/** A box with softly rounded edges that catch the light. */
export function box(w, h, d, material, at, turn, round = Math.min(w, h, d) * 0.08) {
  const r = Math.min(round, w / 2.05, h / 2.05, d / 2.05); if (r <= 0) return solid(new THREE.BoxGeometry(w, h, d), material, at, turn)
  const x = w / 2 - r, y = h / 2 - r, s = new THREE.Shape([[-x, -y], [x, -y], [x, y], [-x, y]].map((p) => new THREE.Vector2(...p)))
  const g = new THREE.ExtrudeGeometry(s, { depth: d - 2 * r, bevelSize: r, bevelThickness: r, bevelSegments: 2 }); g.translate(0, 0, r - d / 2); return solid(flatMap(g), material, at, turn)
}
/** Texture coordinates from the position, so the grain has the same size on every side. */
function flatMap(g, scale = 0.5) {
  g.computeBoundingBox(); const b = g.boundingBox.getSize(new THREE.Vector3()), k = Math.max(b.x, b.y, b.z) < 0.5 ? 1 / Math.max(b.x, b.y, b.z) : scale
  const p = g.attributes.position, n = g.attributes.normal, uv = g.attributes.uv
  for (let i = 0; i < p.count; i++) { const a = [n.getX(i), n.getY(i), n.getZ(i)].map(Math.abs), side = a.indexOf(Math.max(...a)), [u, v] = side === 0 ? [p.getZ(i), p.getY(i)] : side === 1 ? [p.getX(i), p.getZ(i)] : [p.getX(i), p.getY(i)]; uv.setXY(i, u * k, v * k) }
  return g
}
export const ball = (r, material, at, stretch) => { const m = solid(new THREE.SphereGeometry(r, 36, 24), material, at); if (stretch) m.scale.set(...stretch); return m }
/** An upright cylinder. Give two radii for a cone or a tapered pole: cylinder([top, bottom], height, ...) */
export const cylinder = (r, h, material, at, turn, sides = 40) => { const [a, b] = Array.isArray(r) ? r : [r, r]; return solid(new THREE.CylinderGeometry(a, b, h, sides), material, at, turn) }
export const cone = (r, h, material, at, turn) => cylinder([0, r], h, material, at, turn)
/** A ring that stands up like a wheel and faces +z. */
export const ring = (r, thick, material, at, turn, degrees = 360) => solid(new THREE.TorusGeometry(r, thick, 16, 64, degrees * Math.PI / 180), material, at, turn)
export const disc = (r, material, at, turn) => solid(new THREE.CircleGeometry(r, 48), material, at, turn)
export const sheet = (w, h, material, at, turn) => solid(new THREE.PlaneGeometry(w, h, 1, 1), material, at, turn)
export const capsule = (r, h, material, at, turn) => solid(new THREE.CapsuleGeometry(r, h, 8, 20), material, at, turn)
/** A bar between two points. */
export function bar(from, to, r, material, r2 = r) {
  const a = v3(from), b = v3(to), m = solid(new THREE.CylinderGeometry(r2, r, a.distanceTo(b), 20), material); m.position.copy(a).lerp(b, 0.5)
  m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.sub(a).normalize()); return m
}
/** A soft tube through points: pipes, wires, ropes, tails. */
export const pipe = (points, r, material, closed = false) => solid(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points.map(v3), closed), Math.max(16, points.length * 12), r, 14, closed), material)
/** A round body from its outline [[radius, height], ...]: bottles, cups, wheels, domes. soft makes the outline a flowing curve. */
export const lathe = (outline, material, at, turn, soft = false) => { const line = outline.map(([r, y]) => new THREE.Vector2(r, y)), m = solid(new THREE.LatheGeometry(soft ? new THREE.SplineCurve(line).getPoints(outline.length * 7).map((p) => p.setX(Math.max(1e-4, p.x))) : line, 64), material, at, turn); if (m.material.side === THREE.FrontSide) { m.material = m.material.clone(); m.material.side = THREE.DoubleSide } return m }
/** The back half of a round body, open towards +z. The outline runs all around its wall: up the outside, down the inside. The cut edge has a colour of its own. */
export function half(outline, material, cut = '#e8784a', at, turn) {
  const thin = Math.max(0.0015, Math.max(...outline.map((p) => p[0])) * 0.03); outline = outline.map(([r, y]) => [r <= thin ? 0 : r, y]) // both sides meet in the middle, without a gap
  const line = [...outline, outline[0]].map(([r, y]) => new THREE.Vector2(r, y)), m = as(material).clone(); m.side = THREE.DoubleSide
  const face = (points) => solid(new THREE.ShapeGeometry(new THREE.Shape(points.map((p) => new THREE.Vector2(...p)))), cut), other = outline.map(([r, y]) => [-r, y]).reverse()
  const closed = !outline[0][0] && !outline.at(-1)[0] // its middle is solid, so both sides are one face
  return put(group(solid(new THREE.LatheGeometry(line, 40, Math.PI / 2, Math.PI), m), closed ? face([...outline, ...other]) : [face(outline), face(other)]), at, turn)
}
/** A soft body through oval slices [z, y, width, height], from back to front: animals, feet, fruits, boats. */
export function loft(slices, material, at, turn) {
  const line = (k, l) => new THREE.CatmullRomCurve3(slices.map((q) => new THREE.Vector3(q[k], q[l], 0)), false, 'centripetal'), way = line(0, 1), size = line(2, 3), n = 28, rows = slices.length * 6, p = [], uv = [], faces = []
  for (let i = 0; i <= rows; i++) {
    const c = way.getPoint(i / rows), s = size.getPoint(i / rows), end = i === 0 || i === rows ? 0.001 : 1
    for (let j = 0; j <= n; j++) { const a = j / n * 2 * Math.PI; p.push(Math.sin(a) * Math.max(0, s.x) / 2 * end, c.y + Math.cos(a) * Math.max(0, s.y) / 2 * end, c.x); uv.push(j / n * 2, i / rows * 2); if (i < rows && j < n) { const q = i * (n + 1) + j; faces.push(q, q + n + 1, q + 1, q + 1, q + n + 1, q + n + 2) } }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(faces); g.computeVertexNormals()
  const m = g.attributes.normal, q = new THREE.Vector3(), r = new THREE.Vector3(); for (let i = 0; i <= rows; i++) { const a = i * (n + 1), b = a + n; q.fromBufferAttribute(m, a).add(r.fromBufferAttribute(m, b)).normalize(); m.setXYZ(a, ...q); m.setXYZ(b, ...q) } // no seam along the back
  return solid(g, material, at, turn)
}
/** A flat outline [[x, y], ...] with a thickness along z. */
export function slab(outline, depth, material, at, turn, bevel = 0) {
  const g = new THREE.ExtrudeGeometry(new THREE.Shape(outline.map((p) => new THREE.Vector2(...p))), { depth: Math.max(1e-4, depth - 2 * bevel), bevelEnabled: bevel > 0, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 2, curveSegments: 16 })
  g.translate(0, 0, bevel - depth / 2); return solid(flatMap(g), material, at, turn)
}
/** An outline [[side, up], ...] drawn along a line of points: rails, roads, kerbs, canals, also around a bend. tilt banks it, in degrees. */
export function sweep(outline, points, material, { tilt = 0 } = {}) {
  const way = points.length > 2 ? new THREE.CatmullRomCurve3(points.map(v3)) : new THREE.LineCurve3(...points.map(v3)), rows = points.length > 2 ? points.length * 10 : 1, n = outline.length, up = new THREE.Vector3(0, 1, 0), p = [], uv = [], faces = [], a = tilt * Math.PI / 180, long = way.getLength()
  for (let i = 0; i <= rows; i++) {
    const c = way.getPointAt(i / rows), side = up.clone().cross(way.getTangentAt(i / rows)).normalize(), high = up.clone().applyAxisAngle(way.getTangentAt(i / rows), a); side.applyAxisAngle(way.getTangentAt(i / rows), a)
    let round = 0; for (let j = 0; j <= n; j++) { const [x, y] = outline[j % n], [u, v] = outline[(j || n) - 1]; if (j) round += Math.hypot(x - u, y - v); p.push(...c.clone().addScaledVector(side, x).addScaledVector(high, y)); uv.push(round / 2, i / rows * long / 2); if (i < rows && j < n) { const q = i * (n + 1) + j; faces.push(q, q + 1, q + n + 1, q + 1, q + n + 2, q + n + 1) } }
  }
  const ends = THREE.ShapeUtils.triangulateShape(outline.map((q) => new THREE.Vector2(...q)), []); for (const [q, r, s] of ends) { const e = rows * (n + 1); faces.push(q, s, r, e + q, e + r, e + s) }
  if (THREE.ShapeUtils.isClockWise(outline.map((q) => new THREE.Vector2(...q)))) for (let i = 0; i < faces.length; i += 3) [faces[i], faces[i + 1]] = [faces[i + 1], faces[i]]
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(faces); const flat = g.toNonIndexed(); flat.computeVertexNormals(); return solid(flat, material)
}
/** A broken stone, or a river pebble when it is round. About 1 m wide, so scale it. */
export function rock(material = 'stone', { round = false, detail = 1 } = {}) {
  if (round) { const g = new THREE.SphereGeometry(0.5, 22, 16); g.scale(1, 0.82, 1.08); return solid(g, material) }
  return solid(lumpy(new THREE.IcosahedronGeometry(0.5, detail), 0.68, 1.18, 0.82), material)
}
export function lumpy(g, low = 0.8, high = 1.12, flat = 1) {
  const p = g.attributes.position, seen = {}
  for (let i = 0; i < p.count; i++) { const v = v3([p.getX(i), p.getY(i), p.getZ(i)]), s = (seen[v.toArray().map((q) => q.toFixed(3)).join()] ??= rnd(low, high)); p.setXYZ(i, v.x * s, v.y * s * flat, v.z * s) }
  g.computeVertexNormals(); return g
}
/** A board with words on it. Latin script only. */
export function sign(words, { w = 1, h = w * 0.4, color = '#fff', back = '#1d4f9c' } = {}) {
  const c = document.createElement('canvas'); c.width = 512; c.height = Math.round(512 * h / w); const g = c.getContext('2d'), lines = String(words).split('\n')
  g.fillStyle = back; g.fillRect(0, 0, c.width, c.height); g.fillStyle = color; g.textAlign = 'center'; g.textBaseline = 'middle'
  let size = c.height / lines.length * 0.72; g.font = `700 ${size}px Poppins`; size *= Math.min(1, 460 / Math.max(...lines.map((l) => g.measureText(l).width))); g.font = `700 ${size}px Poppins`
  lines.forEach((l, i) => g.fillText(l, 256, c.height / lines.length * (i + 0.55)))
  const map = new THREE.CanvasTexture(c); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 4
  return group(box(w * 1.04, h * 1.08, w * 0.04, mat('paint', back), [0, 0, 0]), solid(new THREE.PlaneGeometry(w, h), new THREE.MeshLambertMaterial({ map }), [0, 0, w * 0.0215]))
}

// --- putting things together ---
export function group(...parts) { const g = new THREE.Group(), all = parts.flat(3).filter((p) => p?.isObject3D); if (all.length) g.add(...all); return g }
/** Place, turn (degrees) and scale something, and get it back. */
export function put(thing, at, turn, scale) { if (at) thing.position.copy(v3(at)); if (turn) thing.rotation.set(...turn.map((d) => d * Math.PI / 180)); if (scale) Array.isArray(scale) ? thing.scale.set(...scale) : thing.scale.setScalar(scale); return thing }
/** Hundreds of copies of one solid shape. place(i) gives { at, turn, scale, color }. redo(place) moves them. */
export function many(shape, count, place) {
  const m = new THREE.InstancedMesh(shape.geometry, shape.material, count), o = new THREE.Object3D(), c = new THREE.Color()
  if (count && place(0).color) { m.material = shape.material.clone(); m.material.color.set('#fff') }
  m.redo = (f) => {
    for (let i = 0; i < count; i++) {
      const p = f(i), s = p.scale ?? 1; o.position.copy(v3(p.at)); o.rotation.set(...(p.turn ?? [0, 0, 0]).map((d) => d * Math.PI / 180)); Array.isArray(s) ? o.scale.set(...s) : o.scale.setScalar(Math.max(1e-5, s))
      o.updateMatrix(); m.setMatrixAt(i, o.matrix); if (p.color) m.setColorAt(i, c.set(p.color))
    }
    m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true; m.boundingBox = m.boundingSphere = null
  }
  m.redo(place); m.castShadow = !m.material.transparent; m.receiveShadow = true; m.frustumCulled = false; return m
}
/** Open something up: takes away the half that faces the axis, so we look inside. The thing must stay where it is. */
export function cutaway(thing, axis = 'z', at = 0) {
  const n = { x: [-1, 0, 0], y: [0, -1, 0], z: [0, 0, -1] }[axis] ?? [0, 0, -1], plane = new THREE.Plane(v3(n), at)
  thing.traverse((o) => { if (o.material) { o.material = o.material.clone(); o.material.clippingPlanes = [plane]; o.material.clipShadows = true; o.material.side = THREE.DoubleSide } }); return thing
}
const meshes = (thing, f) => { thing.traverse((o) => { if (o.isMesh) f(o) }); return thing }
/** The whole thing in another material: K.paint(thing, K.mat('gold')). */
export const paint = (thing, material) => { const m = as(material); return meshes(thing, (o) => { o.material = m; o.castShadow = !m.transparent }) }
/** See through a thing: its outline glows, and what is inside it shows. */
export function xray(thing, { color = '#8fd3ff', opacity = 0.14 } = {}) {
  const m = new THREE.MeshLambertMaterial({ color, emissive: color, emissiveIntensity: 0.5, transparent: true, opacity, depthWrite: false })
  m.onBeforeCompile = (s) => { s.fragmentShader = s.fragmentShader.replace('#include <opaque_fragment>', 'diffuseColor.a = mix(diffuseColor.a, 0.85, pow(1.0 - abs(dot(normalize(vNormal), normalize(vViewPosition))), 2.2));\n#include <opaque_fragment>') }
  return meshes(thing, (o) => { o.material = m; o.castShadow = o.receiveShadow = false; o.renderOrder = 1 })
}
export { THREE }
