// Ready-made things in real sizes (metres). Each stands on y = 0 with its middle at x = z = 0 and faces +z, unless the guide says otherwise.
import { THREE, apart, ball, bar, box, capsule, clamp, cone, cylinder, disc, fbm, glass, glow, group, lathe, loft, lumpy, many, mat, mix, pipe, put, ring, rnd, rock, sheet, slab, smooth, solid, texture, v3 } from './kit.js'

const TAU = Math.PI * 2
const round = (n, f) => Array.from({ length: n }, (_, i) => f(i / n * TAU, i))
const picture = (w, h, draw, options) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h); const map = new THREE.CanvasTexture(c); map.colorSpace = THREE.SRGBColorSpace; return new THREE.MeshBasicMaterial({ map, ...options }) }

// --- people and animals ---
const POSES = { // hands: left, right [x, y, z]
  stand: [[-0.33, 0.8, 0.04], [0.33, 0.8, 0.04]], wave: [[-0.33, 0.8, 0.04], [0.5, 1.72, 0.12]], point: [[-0.33, 0.8, 0.04], [0.72, 1.36, 0.32]], push: [[-0.2, 1.22, 0.58], [0.2, 1.22, 0.58]],
  think: [[-0.12, 1.08, 0.24], [0.1, 1.36, 0.27]], shock: [[-0.17, 1.52, 0.2], [0.17, 1.52, 0.2]], cheer: [[-0.42, 1.86, 0.05], [0.42, 1.86, 0.05]], hold: [[-0.14, 1.1, 0.42], [0.14, 1.1, 0.42]], walk: [[-0.3, 0.88, 0.26], [0.3, 0.88, -0.2]], sit: [[-0.2, 0.86, 0.36], [0.2, 0.86, 0.36]],
}
/** person({ shirt, trousers, skin, hair, pose, woman }) 1.7 m */
export function person({ shirt = '#e07a2f', trousers = '#2b3550', skin = '#a8704c', hair = '#17110f', pose = 'stand', woman = false } = {}) {
  const s = mat('skin', skin), c = mat('cloth', shirt), t = mat('cloth', trousers), k = mat('plastic', '#121212'), h = mat('hide', hair), sit = pose === 'sit', drop = sit ? -0.42 : 0, [left, right] = POSES[pose] ?? POSES.stand
  const arm = (x, hand) => { const a = v3([x * 0.2, 1.36 + drop, 0]), b = v3(hand), y = b.y + (sit ? -0.22 : 0), e = a.clone().lerp(v3([b.x, y, b.z]), 0.5).add(v3([x * 0.1, -0.07, -0.05])), end = [b.x, y, b.z]; return [bar(a, e, 0.06, c, 0.052), ball(0.053, c, e.toArray()), bar(e, end, 0.045, c, 0.038), ball(0.055, s, end), ball(0.075, c, a.toArray())] }
  const leg = (x, step) => sit ? [bar([x, 0.48, 0], [x * 1.2, 0.48, 0.42], 0.085, t, 0.07), ball(0.07, t, [x * 1.2, 0.48, 0.42]), bar([x * 1.2, 0.48, 0.42], [x * 1.2, 0.08, 0.42], 0.068, t, 0.055), box(0.11, 0.08, 0.26, k, [x * 1.2, 0.04, 0.48])]
    : [bar([x, 0.86, 0], [x * 1.1, 0.46, step * 0.5], 0.088, t, 0.07), ball(0.07, t, [x * 1.1, 0.46, step * 0.5]), bar([x * 1.1, 0.46, step * 0.5], [x * 1.15, 0.09, step], 0.068, t, 0.055), box(0.11, 0.08, 0.26, k, [x * 1.15, 0.04, step + 0.05])]
  const walk = pose === 'walk' ? 0.2 : 0, y = drop
  const body = lathe([[0.001, 0.82], [0.155, 0.83], [0.165, 0.95], [0.15, 1.08], [0.19, 1.28], [0.185, 1.37], [0.12, 1.44], [0.05, 1.47], [0.001, 1.47]], c, [0, y, 0], undefined, true); body.scale.z = 0.72
  const face = [ball(0.135, s, [0, 1.63 + y, 0.005], [0.93, 1.08, 0.98]), ...[-1, 1].flatMap((q) => [ball(0.021, mat('ceramic', '#f4f1ea', { roughness: 0.5 }), [q * 0.05, 1.643 + y, 0.114], [1, 1.1, 0.42]), ball(0.0125, k, [q * 0.048, 1.641 + y, 0.1195], [1, 1.1, 0.45]), bar([q * 0.025, 1.688 + y, 0.121], [q * 0.074, 1.69 + y, 0.108], 0.006, h), ball(0.03, s, [q * 0.128, 1.625 + y, 0], [0.5, 1, 0.8])]), ball(0.019, s, [0, 1.612 + y, 0.138]),
    pose === 'shock' ? ball(0.026, k, [0, 1.562 + y, 0.115], [0.8, 1.2, 0.4]) : pipe([[-0.038, 1.572 + y, 0.117], [0, 1.56 + y, 0.126], [0.038, 1.572 + y, 0.117]], 0.006, mat('skin', '#7a3b30'))]
  const top = [solid(new THREE.SphereGeometry(0.145, 28, 16, 0, TAU, 0, 1.45), h, [0, 1.648 + y, -0.016]), woman ? [capsule(0.075, 0.2, h, [0, 1.5 + y, -0.115]), ball(0.13, h, [0, 1.6 + y, -0.045])] : box(0.17, 0.045, 0.06, h, [0.01, 1.748 + y, 0.078], [22, 0, 4], 0.02)]
  return group(body, cylinder(0.05, 0.12, s, [0, 1.5 + y, 0]), face, top, arm(-1, left), arm(1, right), leg(-0.09, walk), leg(0.09, -walk), woman ? lathe([[0.16, 0.9], [0.25, 0.42], [0.245, 0.4], [0.15, 0.88]], c, [0, y, 0]) : [])
}
/** crowd(12, 6): people in rows, count and width */
export const crowd = (n = 12, width = 6) => group(Array.from({ length: n }, (_, i) => put(person({ shirt: ['#e07a2f', '#2f7fd1', '#c23b4e', '#3f9a5f', '#e6c14b', '#7a55b5'][i % 6], skin: ['#a8704c', '#8a5a3c', '#c08a62'][i % 3], woman: i % 3 === 1, pose: ['stand', 'think', 'hold'][i % 3] }), [rnd(-width / 2, width / 2), 0, -(i % 4) * 0.8 - rnd(0, 0.4)], [0, rnd(-25, 25), 0])))
/** elephant() 2.7 m high */
export function elephant() {
  const s = mat('hide'), e = mat('hide', '#a39da0'), w = mat('ceramic'), k = mat('plastic', '#0c0c0c')
  const ear = (x) => { const q = ball(0.5, e, [x * 0.62, 2.2, 1.12], [0.75, 1.05, 0.09]); q.rotation.y = x * 0.75; return q }
  return group(ball(1, s, [0, 1.75, 0], [0.78, 0.86, 1.22]), ball(0.52, s, [0, 2.2, 1.35], [0.95, 1.08, 0.95]), ear(-1), ear(1), [[-0.42, 0.72], [0.42, 0.72], [-0.42, -0.72], [0.42, -0.72]].map(([x, z]) => cylinder([0.23, 0.25], 1.3, s, [x, 0.65, z])),
    pipe([[0, 2.1, 1.75], [0, 1.7, 2.02], [0, 1.15, 2.08], [0, 0.7, 2.0], [0, 0.45, 2.15]], 0.14, s), [-1, 1].map((q) => [pipe([[q * 0.24, 1.9, 1.72], [q * 0.27, 1.65, 2.0], [q * 0.24, 1.62, 2.3]], 0.055, w), ball(0.05, k, [q * 0.36, 2.32, 1.74])]), pipe([[0, 2.0, -1.2], [0, 1.6, -1.38], [0, 1.2, -1.36]], 0.035, s))
}
const BEASTS = { // shoulder height, length of the trunk, its width, [neck up, neck forward], head size, leg radius, tail, ears, colours
  cow: { h: 1.32, l: 1.5, w: 0.62, neck: [0.12, 0.42], head: 0.24, leg: 0.085, tail: 0.85, ear: 0.16, color: '#e9e2d6', dark: '#4a3a30', horns: true }, horse: { h: 1.5, l: 1.45, w: 0.5, neck: [0.52, 0.42], head: 0.25, leg: 0.075, tail: 0.75, ear: 0.12, color: '#8a5a38', dark: '#2a1c14' },
  goat: { h: 0.62, l: 0.75, w: 0.3, neck: [0.24, 0.2], head: 0.13, leg: 0.036, tail: 0.12, ear: 0.13, color: '#d9cbb8', dark: '#4b3b2f', horns: true }, dog: { h: 0.5, l: 0.6, w: 0.21, neck: [0.1, 0.13], head: 0.13, leg: 0.034, tail: 0.3, ear: 0.1, color: '#c89a5e', dark: '#3a2a1f', up: true }, cat: { h: 0.25, l: 0.36, w: 0.13, neck: [0.06, 0.07], head: 0.082, leg: 0.018, tail: 0.28, ear: 0.05, color: '#e39a4f', dark: '#5b3a22', up: true },
}
/** animal('cow' | 'horse' | 'goat' | 'dog' | 'cat', { color }) in its real size, faces +z; children[1] is the head, children[2] the tail */
export function animal(kind = 'dog', { color } = {}) {
  const b = BEASTS[kind] ?? BEASTS.dog, c = mat('hide', color ?? b.color), d = mat('hide', b.dark), k = mat('plastic', '#0c0c0c'), { h, l, w, head: q } = b, y = h - w * 0.46, front = l / 2
  const trunk = loft([[-front, y + w * 0.06, w * 0.3, w * 0.36], [-front * 0.86, y + w * 0.03, w * 0.78, w * 0.86], [-front * 0.4, y - w * 0.02, w * 0.94, w * 0.98], [front * 0.2, y - w * 0.04, w, w * 1.04], [front * 0.75, y, w * 0.84, w * 0.98], [front, y + w * 0.05, w * 0.46, w * 0.6]], c)
  const leg = (x, z, back) => [bar([x, y - w * 0.12, z], [x, h * 0.36, z + (back ? -h * 0.05 : h * 0.01)], b.leg * 1.5, c, b.leg), ball(b.leg, c, [x, h * 0.36, z + (back ? -h * 0.05 : h * 0.01)]), bar([x, h * 0.36, z + (back ? -h * 0.05 : h * 0.01)], [x, b.leg * 0.7, z], b.leg * 0.95, c, b.leg * 0.75), ball(b.leg * 1.05, d, [x, b.leg * 0.62, z + b.leg * 0.25], [1, 0.62, 1.3])]
  const at = [0, y + w * 0.2 + b.neck[0], front + b.neck[1]], neck = bar([0, y + w * 0.12, front * 0.78], [0, at[1], at[2]], w * 0.34, c, q * 0.42), long = kind === 'cat' ? 0.55 : kind === 'dog' ? 0.95 : 1.35
  const face = group(loft([[-q * 0.55, 0, q * 0.4, q * 0.5], [-q * 0.2, 0.02 * q, q * 0.95, q * 0.98], [q * 0.25, -q * 0.03, q * 0.8, q * 0.84], [q * long * 0.75, -q * 0.17, q * 0.48, q * 0.46], [q * long, -q * 0.2, q * 0.36, q * 0.32]], c), ball(q * 0.13, b.up ? k : d, [0, -q * 0.12, q * long * 0.99], [1.25, 0.85, 0.7]),
    [-1, 1].map((s) => [ball(q * 0.095, k, [s * q * 0.34, q * 0.16, q * 0.34]), ball(q * 0.03, glow('#ffffff', 1.2), [s * q * 0.37, q * 0.2, q * 0.42]), b.up ? cone(b.ear * 0.42, b.ear * 1.15, c, [s * q * 0.32, q * 0.62, -q * 0.08], [-8, 0, -s * 14]) : ball(b.ear * 0.5, c, [s * (q * 0.45 + b.ear * 0.42), q * 0.28, -q * 0.12], [1.2, 0.5, 0.3]), b.horns ? pipe([[s * q * 0.24, q * 0.42, -q * 0.1], [s * q * 0.5, q * 0.75, -q * 0.12], [s * q * 0.4, q * 1.1, 0]], q * 0.075, mat('ceramic', '#cfc2a8', { roughness: 0.5 })) : []]))
  const t = b.tail, tail = b.up ? pipe([[0, 0, 0], [0, t * 0.35, -t * 0.4], [0, t * 0.85, -t * 0.42], [0, t, -t * 0.25]], b.leg * 0.55, c) : group(pipe([[0, 0, 0], [0, -t * 0.25, -t * 0.14], [0, -t * 0.8, -t * 0.12]], b.leg * 0.3, kind === 'horse' ? d : c), ball(b.leg * 0.95, d, [0, -t * 0.86, -t * 0.12], [0.8, 2, 0.8]))
  return group(group(trunk, neck, kind === 'horse' ? slab([[0, 0], [b.neck[1] + q * 0.2, b.neck[0] + q * 0.3], [b.neck[1] - q * 0.35, b.neck[0] + q * 0.45], [-q * 0.6, q * 0.35]], 0.05, d, [0, y + w * 0.42, front * 0.78], [0, -90, 0]) : [], [-1, 1].flatMap((s) => [leg(s * w * 0.29, front * 0.72, false), leg(s * w * 0.29, -front * 0.74, true)])), put(face, at, [12, 0, 0]), put(group(tail), [0, y + w * 0.26, -front * 0.97]))
}
/** bird({ color }) 0.3 m, its middle at y = 0; tilt children[1] and children[2] around z to flap */
export function bird({ color = '#8a94a3' } = {}) {
  const c = mat('hide', color), wing = (x) => group(slab([[0, 0], [x * 0.3, 0.05], [x * 0.34, 0.0], [x * 0.2, -0.09], [0, -0.1]], 0.012, c, [0, 0, 0], [90, 0, 0]))
  return group(ball(0.07, c, [0, 0, 0], [0.8, 0.8, 1.7]), wing(-1), wing(1), ball(0.045, c, [0, 0.04, 0.12]), cone(0.014, 0.05, mat('plastic', '#e8a13a'), [0, 0.035, 0.18], [90, 0, 0]), slab([[-0.02, 0], [0.02, 0], [0.05, -0.12], [-0.05, -0.12]], 0.01, c, [0, 0, -0.1], [90, 0, 0]))
}
/** fish({ color }) 0.3 m long along x, its middle at y = 0 */
export function fish({ color = '#e8853a' } = {}) { const c = mat('plastic', color); return group(ball(0.1, c, [0, 0, 0], [1.35, 0.75, 0.42]), slab([[0, 0], [-0.1, 0.08], [-0.075, 0], [-0.1, -0.08]], 0.012, c, [-0.11, 0, 0]), slab([[-0.05, 0], [0.04, 0], [-0.03, 0.06]], 0.01, c, [0, 0.065, 0]), [-1, 1].map((q) => [ball(0.017, mat('ceramic'), [0.085, 0.02, q * 0.028]), ball(0.009, mat('plastic', '#111'), [0.093, 0.022, q * 0.038])])) }

// --- on the move ---
/** wheel({ r, width }) stands on y = 0 and rolls along z */
export function wheel({ r = 0.32, width = 0.2, hub = '#b9bec5' } = {}) {
  const k = r / 0.32, w = width / 2, tyre = lathe([[0.2 * k, -w], [0.29 * k, -w], [r, -w * 0.7], [r, w * 0.7], [0.29 * k, w], [0.2 * k, w]], mat('rubber')), tread = many(box(0.03 * k, width * 0.9, 0.012 * k, mat('rubber', '#111214')), 40, (i) => ({ at: [Math.cos(i / 40 * TAU) * r, 0, Math.sin(i / 40 * TAU) * r], turn: [0, -i * 9, 0] }))
  const g = group(tyre, tread, cylinder(0.2 * k, width * 0.7, mat('steel', hub)), round(5, (a) => box(0.05 * k, width * 0.82, 0.17 * k, mat('steel', '#8d939b'), [Math.sin(a) * 0.1 * k, 0, Math.cos(a) * 0.1 * k], [0, a * 180 / Math.PI, 0]))); g.rotation.z = Math.PI / 2; return group(put(group(g), [0, r, 0]))
}
const four = (r, x, zs, width) => zs.flatMap((z) => [-1, 1].map((s) => put(wheel({ r, width }), [s * x, 0, z])))
const lamps = (x, y, z, r = 0.09) => [-1, 1].flatMap((s) => [ball(r, glow('#fff3cf', 1.6), [s * x, y, z], [1.2, 0.8, 0.4]), ball(r, glow('#ff3020', 1.1), [s * x, y, -z], [1.2, 0.8, 0.4])])
/** car({ color }) 4.2 m long, drives towards +z */
export function car({ color = '#c8352c' } = {}) {
  const c = mat('paint', color, { roughness: 0.28, metalness: 0.25 }), g = mat('plastic', '#141a22', { roughness: 0.12 })
  const body = slab([[-2.1, 0.32], [2.1, 0.32], [2.1, 0.68], [1.95, 0.8], [1.0, 0.9], [-1.75, 0.92], [-2.1, 0.8]], 1.72, c, [0, 0, 0], [0, -90, 0], 0.07), cabin = slab([[0.95, 0.86], [0.25, 1.38], [-1.05, 1.4], [-1.65, 0.88]], 1.46, g, [0, 0, 0], [0, -90, 0], 0.05), roof = slab([[0.22, 1.37], [-1.02, 1.39], [-1.0, 1.44], [0.18, 1.42]], 1.4, c, [0, 0, 0], [0, -90, 0], 0.03)
  return group(body, cabin, roof, [-1, 1].map((s) => slab([[-0.35, 0.86], [-0.25, 0.86], [-0.3, 1.4], [-0.4, 1.4]], 0.03, c, [s * 0.77, 0, 0], [0, -90, 0])), four(0.32, 0.78, [1.3, -1.3], 0.22), lamps(0.62, 0.66, 2.1), box(1.7, 0.12, 0.1, mat('plastic', '#1a1c20'), [0, 0.42, 2.12]), box(0.45, 0.11, 0.03, mat('paper'), [0, 0.5, 2.18]))
}
/** bus({ color }) 9 m long, 3 m high */
export function bus({ color = '#d8432e' } = {}) {
  const c = mat('paint', color), g = mat('plastic', '#1a2530', { roughness: 0.12 })
  return group(box(2.4, 2.3, 9, c, [0, 1.65, 0], undefined, 0.16), box(2.44, 0.75, 7.6, g, [0, 2.05, -0.3]), box(2.1, 1.05, 0.1, g, [0, 2.0, 4.47]), box(2.43, 0.18, 9.02, mat('paint', '#f1e3c0'), [0, 1.42, 0], undefined, 0.02), four(0.48, 1.05, [2.9, -2.8], 0.28), lamps(0.9, 0.95, 4.5, 0.12), box(1.5, 0.28, 0.06, glow('#ffb347', 1.1), [0, 2.68, 4.5]))
}
/** truck({ color }) 7 m long, with an open load bed (its floor is at y = 1.1, z from -3.4 to 1.2) */
export function truck({ color = '#e8a02c' } = {}) {
  const c = mat('paint', color), g = mat('plastic', '#1a2530', { roughness: 0.12 }), w = mat('wood', '#9a5a34')
  return group(box(2.3, 1.9, 1.7, c, [0, 1.7, 2.5], undefined, 0.12), box(2.0, 0.75, 0.08, g, [0, 2.0, 3.35]), box(2.34, 0.6, 0.8, g, [0, 2.0, 2.6]), box(2.3, 0.14, 4.7, w, [0, 1.03, -1.1]), [-1, 1].map((s) => box(0.08, 0.7, 4.7, w, [s * 1.12, 1.42, -1.1])), box(2.3, 0.7, 0.08, w, [0, 1.42, -3.42]), box(1, 0.3, 6.6, mat('iron'), [0, 0.8, 0]), four(0.48, 0.98, [2.4, -1.5, -2.6], 0.3), lamps(0.85, 1.0, 3.38, 0.11))
}
/** auto() an Indian auto-rickshaw, 2.6 m long */
export function auto() {
  const y = mat('paint', '#f0b51e'), g = mat('paint', '#1f8a4c'), k = mat('plastic', '#17191d')
  return group(slab([[-1.2, 0.35], [0.75, 0.35], [1.2, 0.55], [1.02, 1.0], [0.55, 1.05], [0.45, 0.55], [-0.35, 0.55], [-0.45, 1.05], [-1.2, 1.05]], 1.24, g, [0, 0, 0], [0, -90, 0], 0.04), slab([[-1.25, 1.55], [-1.1, 1.82], [0.45, 1.82], [0.72, 1.58]], 1.3, y, [0, 0, 0], [0, -90, 0], 0.05), box(1.24, 0.6, 0.05, y, [0, 1.3, -1.18]), [-1, 1].flatMap((s) => [bar([s * 0.58, 1.0, 0.98], [s * 0.6, 1.62, 0.64], 0.025, k), bar([s * 0.6, 1.0, -0.42], [s * 0.6, 1.6, -0.42], 0.025, k)]), sheet(1.1, 0.6, glass('#bfe4f5', 0.3), [0, 1.3, 0.83], [-28, 0, 0]), box(1.1, 0.35, 0.4, k, [0, 0.72, -0.72]), put(wheel({ r: 0.22, width: 0.1 }), [0, 0, 0.98]), [-1, 1].map((s) => put(wheel({ r: 0.22, width: 0.1 }), [s * 0.55, 0, -0.75])), ball(0.09, glow('#fff3cf', 1.6), [0, 0.82, 1.14], [1, 1, 0.5]))
}
/** bicycle({ color }) 1.7 m long, seen best from the side; wheels are children[0] and children[1] */
export function bicycle({ color = '#2f7fd1' } = {}) {
  const c = mat('paint', color), k = mat('rubber'), s = mat('steel'), w = (z) => put(group(put(group(ring(0.33, 0.017, k), ring(0.305, 0.009, s), many(cylinder(0.0022, 0.3, s), 18, (i) => ({ at: [Math.sin(i * TAU / 18) * 0.15, Math.cos(i * TAU / 18) * 0.15, 0], turn: [0, 0, -i * 20] })), cylinder(0.022, 0.09, s, [0, 0, 0], [90, 0, 0])), [0, 0, 0], [0, 90, 0])), [0, 0.345, z]), f = (a, b, r = 0.017) => bar([0, ...a], [0, ...b], r, c)
  return group(w(0.53), w(-0.53), f([0.3, 0], [0.82, -0.17]), f([0.3, 0], [0.8, 0.36]), f([0.74, -0.15], [0.86, 0.34]), f([0.3, 0], [0.345, -0.53], 0.011), f([0.76, -0.16], [0.345, -0.53], 0.01), f([0.96, 0.32], [0.345, 0.53], 0.014), bar([-0.27, 0.99, 0.3], [0.27, 0.99, 0.3], 0.013, s), box(0.15, 0.05, 0.27, k, [0, 0.88, -0.19]), ring(0.09, 0.009, s, [0.02, 0.3, 0], [0, 90, 0]), [-1, 1].map((q) => [bar([q * 0.03, 0.3, 0], [q * 0.05, 0.3 + q * 0.16, 0.03], 0.01, s), box(0.09, 0.02, 0.07, k, [q * 0.1, 0.3 + q * 0.16, 0.03])]))
}
/** track(length) a railway line along z: rails 1.74 m apart (tops at y = 0.57), sleepers and a bed of stones, seen in section at its ends. The most stones lie near its middle */
export function track(length = 30) {
  const G = 0.87, rail = [[-0.068, 0], [0.068, 0], [0.068, 0.012], [0.012, 0.03], [0.01, 0.125], [0.034, 0.135], [0.034, 0.165], [0.026, 0.172], [-0.026, 0.172], [-0.034, 0.165], [-0.034, 0.135], [-0.01, 0.125], [-0.012, 0.03], [-0.068, 0.012]], n = Math.round(length / 0.6)
  const sleeper = slab([[-1.37, 0], [1.37, 0], [1.37, 0.17], [1.05, 0.22], [0.62, 0.22], [0.42, 0.16], [-0.42, 0.16], [-0.62, 0.22], [-1.05, 0.22], [-1.37, 0.17]], 0.25, mat('concrete'), [0, 0, 0], [0, 0, 0], 0.012), tones = ['#a19c95', '#8b8782', '#b3aca2', '#7d7a78', '#98897b']
  return group(slab([[-2.35, 0], [2.35, 0], [1.72, 0.33], [-1.72, 0.33]], length, mat('gravel', '#b1aaa0')), many(sleeper, n, (i) => ({ at: [0, 0.17, length / 2 - 0.3 - i * 0.6] })), [-G, G].map((x) => [slab(rail, length, mat('rust'), [x, 0.395, 0]), box(0.05, 0.006, length, mat('steel', '#dfe5ea'), [x, 0.569, 0], undefined, 0)]),
    many(rock('stone', { detail: 0 }), Math.min(10000, Math.round(length * 420)), (i) => { const x = rnd(-2.4, 2.4), q = rnd(-1, 1); return { at: [x, clamp((2.42 - Math.abs(x)) / 0.7) * 0.35 + rnd(-0.05, 0.02), length > 24 ? Math.sign(q) * Math.abs(q) ** 2 * length / 2 : q * length / 2], turn: [rnd(0, 360), rnd(0, 360), 0], scale: rnd(0.1, 0.2), color: tones[i % 5] } }))
}
/** train(coaches, { color, engine }) drives towards +z, the nose is at z = 6.3. Put it at y = 0.57 on a track */
export function train(coaches = 4, { color = '#1d4f9c', engine = '#a8382c' } = {}) {
  const cream = mat('paint', '#d8ccb0'), dark = mat('paint', '#20242b'), pane = picture(256, 192, (g) => { const l = g.createLinearGradient(0, 0, 0, 192); l.addColorStop(0, '#ffe2a6'); l.addColorStop(1, '#e09a4a'); g.fillStyle = l; g.fillRect(0, 0, 256, 192); g.fillStyle = '#3a2318'; g.beginPath(); g.arc(96, 88, 30, 0, 7); g.fill(); g.beginPath(); g.ellipse(96, 192, 58, 72, 0, 0, 7); g.fill(); g.strokeStyle = '#1a2230'; g.lineWidth = 12; g.strokeRect(0, 0, 256, 192) })
  const hull = [[-1.6, 0.95], [1.6, 0.95], [1.64, 2.2], [1.55, 3.5], [1.05, 4.0], [-1.05, 4.0], [-1.55, 3.5], [-1.64, 2.2]]
  const coach = (z, first) => { const g = group(slab(hull, 12.4, mat('paint', first ? engine : color), [0, 0, 0], [0, 0, 0], 0.05), box(3.42, 0.34, 12.42, cream, [0, 1.75, 0], undefined, 0), box(2.6, 0.5, 12, dark, [0, 0.8, 0]), [-4.6, -3, 3, 4.6].flatMap((q) => [-1, 1].map((s) => cylinder(0.46, 0.12, mat('steel', '#5b6168'), [s * 0.87, 0.46, q], [0, 0, 90]))))
    if (first) g.add(box(2.3, 0.85, 0.1, dark, [0, 2.95, 6.24]), box(2.9, 0.5, 0.06, cream, [0, 1.75, 6.26]), ...[-0.95, 0.95].map((x) => ball(0.15, glow('#fff3cf', 5), [x, 1.75, 6.32])), ball(0.17, glow('#fff3cf', 5), [0, 3.72, 6.2]), ...[-4, -2.6, -1.2, 4.6].map((q) => box(3.42, 0.7, 1, dark, [0, 2.8, q], undefined, 0)))
    else for (let i = 0; i < 9; i++) for (const s of [-1, 1]) g.add(sheet(0.95, 0.72, pane, [s * 1.715, 2.55, -5.2 + i * 1.3], [0, s * 90, 0]))
    g.position.z = z; return g }
  return group(Array.from({ length: coaches + 1 }, (_, i) => coach(-i * 13, i === 0)))
}
/** plane({ color }) an airliner 38 m long, its middle at y = 0, flies towards +z */
export function plane({ color = '#1d4f9c' } = {}) {
  const w = mat('paint', '#e9edf2', { roughness: 0.3 }), c = mat('paint', color), body = lathe([[0.001, 19], [0.7, 18.4], [1.5, 16.6], [2, 13.5], [2, -8], [1.4, -14], [0.5, -18.6], [0.001, -19]], w, [0, 0, 0], [90, 0, 0])
  const wing = (s) => slab([[0, 0], [s * 17, -8.5], [s * 17, -10], [0, -6]], 0.35, w, [s * 1.5, -0.7, 4.5], [90, 0, 0], 0.1), engine = (s) => group(lathe([[0.9, 1.7], [1.1, 1.2], [1.05, -1.2], [0.7, -1.8]], c, [s * 6.2, -1.9, 1.5], [90, 0, 0]), cylinder(0.95, 0.1, mat('iron'), [s * 6.2, -1.9, 2.6], [90, 0, 0]))
  return group(body, wing(-1), wing(1), engine(-1), engine(1), [-1, 1].map((s) => slab([[0, 0], [s * 6, -3.4], [s * 6, -4.4], [0, -3]], 0.2, w, [s * 0.4, 0.5, -14.2], [90, 0, 0], 0.05)), slab([[0, 0], [4.6, 5.6], [6.2, 5.6], [5, 0]], 0.3, c, [0, 1, -12.6], [0, 90, 0], 0.06),
    [-1, 1].map((s) => many(ball(0.2, mat('plastic', '#16202c')), 34, (i) => ({ at: [s * 1.93, 0.55, 12.4 - i * 0.62], scale: [0.35, 1, 0.75] }))), box(2.2, 0.55, 0.9, mat('plastic', '#16202c'), [0, 1.15, 16.2], [28, 0, 0]))
}
/** ship({ color }) a cargo ship 60 m long, the water line is y = 0, sails towards +z */
export function ship({ color = '#8d2f28' } = {}) {
  const hull = slab([[-5, -26], [5, -26], [5, 18], [3.2, 26], [0, 31], [-3.2, 26], [-5, 18]], 7, mat('paint', color), [0, 0.5, 0], [90, 0, 0], 0.3), tones = ['#2f6fb0', '#d0862c', '#3f8f5a', '#b83a34', '#c9ccd1']
  return group(put(hull, null, [-90, 180, 0]), box(10.4, 0.5, 50, mat('paint', '#e6e2d8'), [0, 4.1, -2]), many(box(2.3, 2.4, 5.6, mat('paint', '#fff')), 72, (i) => ({ at: [-3.6 + (i % 4) * 2.4, 5.6 + (i / 24 | 0) * 2.45, -11 + ((i / 4 | 0) % 6) * 5.8], color: tones[(i * 7 + (i / 4 | 0)) % 5] })), box(9, 9, 5, mat('paint', '#eef0f2'), [0, 8.6, -20.5]), box(9.2, 1.2, 5.1, mat('plastic', '#17222e'), [0, 11.4, -20.4]), cylinder(0.9, 4, mat('paint', '#d0862c'), [0, 14.5, -22]))
}
/** rocket({ color }) 40 m high */
export function rocket({ color = '#e9edf2' } = {}) {
  const w = mat('paint', color), o = mat('paint', '#d8622a')
  return group(lathe([[1.7, 1.5], [1.8, 2], [1.8, 28], [1.6, 32], [1.0, 36.5], [0.35, 39.4], [0.001, 40]], w), [-1, 1].map((s) => [cylinder(0.9, 20, w, [s * 2.7, 12, 0]), cone(0.9, 3.4, o, [s * 2.7, 23.7, 0]), lathe([[0.4, 2], [0.8, 0.4]], mat('iron'), [s * 2.7, 0, 0])]), lathe([[0.6, 1.6], [1.3, 0]], mat('iron')), box(3.65, 1.4, 0.05, o, [0, 26, 1.8]), round(4, (a) => slab([[0, 0], [1.6, 0], [0, 3.2]], 0.12, o, [Math.sin(a + 0.78) * 1.7, 2, Math.cos(a + 0.78) * 1.7], [0, a * 57.3 - 45, 0])))
}

// --- places ---
/** house({ wall, roof }) 6 m wide */
export function house({ wall = '#e6cfa3', roof = '#a4452f' } = {}) {
  const w = mat('concrete', wall), lit = glow('#ffcf7a', 1.05), f = mat('wood', '#5a3a26')
  return group(box(6, 3.2, 5, w, [0, 1.6, 0], undefined, 0.05), slab([[-3.5, 0], [3.5, 0], [0, 2.1]], 5.8, mat('brick', roof), [0, 3.2, 0], undefined, 0.04), box(1.1, 2.1, 0.12, f, [0, 1.05, 2.5]), [-1.9, 1.9].flatMap((x) => [box(1.25, 1.25, 0.1, f, [x, 1.75, 2.5]), sheet(1.05, 1.05, lit, [x, 1.75, 2.565]), box(0.05, 1.05, 0.03, f, [x, 1.75, 2.57]), box(1.05, 0.05, 0.03, f, [x, 1.75, 2.57])]), box(7, 0.16, 6, mat('stone'), [0, 0.05, 0.2]))
}
/** building({ floors, w, d, color }) 3 m for each floor, with lit windows */
export function building({ floors = 10, w = 12, d = 10, color = '#8a94a3', lit = 0.45 } = {}) {
  const h = floors * 3, side = (n) => picture(n * 32, floors * 32, (g) => { g.fillStyle = color; g.fillRect(0, 0, n * 32, floors * 32); for (let y = 0; y < floors; y++) for (let x = 0; x < n; x++) { g.fillStyle = rnd() < lit ? ['#ffd890', '#ffc766', '#fff0c4'][rnd(0, 3) | 0] : '#27313f'; g.fillRect(x * 32 + 7, y * 32 + 7, 18, 17) } }), wall = (m) => new THREE.MeshLambertMaterial({ map: m.map, emissive: '#ffffff', emissiveMap: m.map, emissiveIntensity: 0.35 })
  const front = wall(side(Math.round(w / 2.4))), flank = wall(side(Math.round(d / 2.4))), top = mat('concrete', color), m = solid(new THREE.BoxGeometry(w, h, d), top, [0, h / 2, 0]); m.material = [flank, flank, top, top, front, front]; return group(m, box(w * 0.3, 2, d * 0.3, top, [w * 0.15, h + 1, 0]))
}
/** city(count, { from, width }) rows of buildings behind the scene, from metres away */
export const city = (n = 26, { from = 60, width = 220 } = {}) => apart('city', () => group(Array.from({ length: n }, (_, i) => put(building({ floors: 6 + rnd(0, 22) | 0, w: rnd(10, 18), d: 12, color: ['#6d7787', '#8a7f78', '#5d6675', '#94887c'][i % 4] }), [(i / (n - 1) - 0.5) * width, 0, -from - (i % 3) * 18 - rnd(0, 8)]))))
/** pylon() a steel power pole 25 m high */
export function pylon() {
  const s = mat('steel', '#a9b0b8'), at = (y) => mix(2.6, 0.45, clamp(y / 19)), ys = [0, 4, 7.6, 10.8, 13.6, 16.2, 19, 22, 25], b = []
  for (let i = 0; i < 8; i++) for (const [p, q] of [[-1, 1], [1, 1], [1, -1], [-1, -1]]) { const a = at(ys[i]), c = at(ys[i + 1]); b.push(bar([p * a, ys[i], q * a], [p * c, ys[i + 1], q * c], 0.07, s), bar([p * a, ys[i], q * a], p === q ? [-p * c, ys[i + 1], q * c] : [p * c, ys[i + 1], -q * c], 0.04, s)) }
  return group(b, [17, 20, 23].map((y) => [bar([-4.4, y, 0], [4.4, y, 0], 0.09, s), [-4.2, 4.2].map((x) => cylinder(0.12, 1.1, mat('ceramic', '#7a4a3a'), [x, y - 0.6, 0]))]))
}
/** bridge(length, { width, height }) a road deck on pillars along x, the deck is at height */
export const bridge = (length = 60, { width = 9, height = 10, spans = 4 } = {}) => group(box(length, 1, width, mat('concrete'), [0, height - 0.5, 0], undefined, 0.05), box(length, 0.06, width - 1.4, mat('asphalt'), [0, height + 0.02, 0], undefined, 0), [-1, 1].map((s) => box(length, 0.9, 0.25, mat('concrete', '#c4bfb4'), [0, height + 0.45, s * (width / 2 - 0.2)], undefined, 0.03)), Array.from({ length: spans + 1 }, (_, i) => group(cylinder([1, 1.2], height - 1, mat('concrete'), [(i / spans - 0.5) * (length - 4), (height - 1) / 2, 0]), box(3, 1, width * 0.8, mat('concrete'), [(i / spans - 0.5) * (length - 4), height - 1.4, 0]))))
/** tree(height) */
export const tree = (h = 5) => trees(1, () => [0, 0, 0, h])
/** trees(count, (i) => [x, y, z, height], { leaf }) */
export function trees(count, place, { leaf = '#46603a', trunk = '#5d4a3a' } = {}) {
  const at = Array.from({ length: count }, (_, i) => place(i)), tones = [0.82, 1, 1.16].map((k) => '#' + new THREE.Color(leaf).multiplyScalar(k).getHexString()), lump = apart('leaves', () => solid(lumpy(new THREE.IcosahedronGeometry(1, 3), 0.8, 1.12, 0.8), mat('leaf', '#fff')))
  return group(many(cylinder([0.035, 0.06], 1, mat('wood', trunk), undefined, undefined, 8), count, (i) => ({ at: [at[i][0], at[i][1] + at[i][3] * 0.22, at[i][2]], scale: [at[i][3], at[i][3] * 0.45, at[i][3]] })),
    many(lump, count * 7, (i) => { const [x, y, z, h] = at[i / 7 | 0], q = i % 7, a = q * 2.4 + i, d = q ? 0.2 * h : 0; return { at: [x + Math.cos(a) * d, y + h * (q ? 0.42 + 0.38 * ((i * 0.618) % 1) : 0.72), z + Math.sin(a) * d], turn: [0, a * 57, 0], scale: h * (0.17 + 0.08 * ((i * 0.381) % 1)), color: tones[q % 3] } }))
}
/** mountain({ h, w, snow }) */
export function mountain({ h = 40, w = 70, color = '#5d5f58', snow = true } = {}) {
  return apart('mountain' + h + w, () => {
    const g = new THREE.PlaneGeometry(w, w, 90, 90), n = fbm(256, 5, 5), p = g.attributes.position, c = new Float32Array(p.count * 3), a = new THREE.Color(color), b = new THREE.Color('#f4f7fa'), k = new THREE.Color(); g.rotateX(-Math.PI / 2)
    for (let i = 0; i < p.count; i++) { const x = p.getX(i) / w, z = p.getZ(i) / w, r = clamp(1 - Math.hypot(x, z) * 2), f = n[((z + 0.5) * 255 | 0) * 256 + ((x + 0.5) * 255 | 0)], y = h * (r ** 1.25 * 0.8 + r * (f - 0.45) * 1.1); p.setY(i, Math.max(0, y)); k.copy(a).lerp(b, snow ? smooth((y / h - 0.5 + (f - 0.5) * 0.5) / 0.1) : 0); c.set([k.r, k.g, k.b], i * 3) }
    g.setAttribute('color', new THREE.BufferAttribute(c, 3)); g.computeVertexNormals(); return solid(g, new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true }))
  })
}
/** cloud(size) its middle at y = 0 */
export const cloud = (size = 6, color = '#ffffff') => group(many(ball(1, mat('snow', color, { emissive: '#8a93a3', emissiveIntensity: 0.35 })), 14, (i) => ({ at: [(i / 13 - 0.5) * size * 0.8, Math.sin(i * 2.1) * size * 0.05 + (i % 3) * size * 0.05, Math.cos(i * 1.7) * size * 0.1], scale: size * (0.1 + 0.09 * Math.sin(i / 13 * Math.PI)) })))
/** earth(r) with land, sea and air, its middle at y = 0. Spin it around y */
export function earth(r = 1) {
  const map = apart('earth', () => { const n = fbm(512, 5, 6); return texture('earth', 512, (x, y, i) => { const v = n[i], pole = Math.abs(y / 512 - 0.5) * 2, land = smooth((v - 0.5) / 0.02), dry = smooth((n[(i * 7) % n.length] - 0.45) / 0.2); let c = [mix(18, 38, v), mix(60, 110, v), mix(125, 175, v)]; const l = [mix(52, 176, dry), mix(104, 146, dry), mix(48, 88, dry)]; c = c.map((q, k) => mix(q, l[k], land)); const ice = smooth((pole - 0.82 + (v - 0.5) * 0.3) / 0.05); return c.map((q) => mix(q, 240, ice)) }, { colour: true }) })
  return group(solid(new THREE.SphereGeometry(r, 72, 48), new THREE.MeshStandardMaterial({ map, roughness: 0.75 })), ball(r * 1.035, new THREE.MeshBasicMaterial({ color: '#6fb4ff', transparent: true, opacity: 0.13, side: THREE.BackSide, depthWrite: false })), ball(r * 1.012, new THREE.MeshLambertMaterial({ color: '#fff', transparent: true, opacity: 0.32, alphaMap: apart('air', () => { const n = fbm(256, 6, 5); return texture('air', 256, (x, y, i) => { const v = 255 * smooth((n[i] - 0.52) / 0.16); return [v, v, v] }) }), depthWrite: false })))
}
/** moon(r) */
export const moon = (r = 0.27) => solid(new THREE.SphereGeometry(r, 48, 32), mat('stone', '#c9c6c0', { repeat: 2 }))
/** sun(r) a glowing ball */
export const sun = (r = 2) => group(ball(r, glow('#ffc14d', 1.9)), ball(r * 1.12, glow('#ff8a1e', 0.9, 0.28)), ball(r * 1.3, glow('#ff7a1e', 0.7, 0.1)))
/** pond(w, d) still water, its surface at y = 0 */
export const pond = (w = 10, d = 10, color = '#2f6f92') => solid(new THREE.PlaneGeometry(w, d), mat('water', color, { transparent: true, opacity: 0.82, repeat: 4 }), [0, 0, 0], [-90, 0, 0])

// --- things at home ---
/** bottle({ color, liquid, level, cap }) 0.28 m, level from 0 to 1 */
export function bottle({ color = '#bfe4f5', liquid = '#3a9ad9', level = 0.7, cap = '#2f7fd1' } = {}) {
  const top = mix(0.01, 0.2, level); return group(lathe([[0.001, 0.003], [0.034, 0.003], [0.037, 0.02], [0.037, 0.17], [0.034, 0.2], [0.015, 0.245], [0.0135, 0.262]], glass(color, 0.3)), level > 0 ? lathe([[0.001, 0.006], [0.0335, 0.006], [0.0345, 0.02], [0.0345, Math.min(top, 0.17)], [Math.min(0.0345, mix(0.0345, 0.031, clamp((top - 0.17) / 0.03))), top], [0.001, top]], mat('water', liquid, { transparent: true, opacity: 0.78 })) : [], cap ? group(cylinder(0.0165, 0.02, mat('plastic', cap), [0, 0.27, 0]), many(box(0.0015, 0.018, 0.002, mat('plastic', cap)), 24, (i) => ({ at: [Math.sin(i * TAU / 24) * 0.0168, 0.27, Math.cos(i * TAU / 24) * 0.0168], turn: [0, i * 15, 0] }))) : [])
}
/** tumbler({ liquid, level }) a drinking glass 0.13 m */
export function tumbler({ liquid = '#3a9ad9', level = 0.7 } = {}) { const y = mix(0.008, 0.12, level), r = (h) => mix(0.029, 0.037, h / 0.13); return group(lathe([[0.001, 0.002], [0.029, 0.002], [0.037, 0.13], [0.0355, 0.13], [0.0275, 0.008], [0.001, 0.008]], glass()), level > 0 ? lathe([[0.001, 0.009], [0.027, 0.009], [r(y) - 0.002, y], [0.001, y]], mat('water', liquid, { transparent: true, opacity: 0.8 })) : []) }
/** cup({ color, tea }) a tea cup 0.08 m */
export const cup = ({ color = '#f1ede4', tea = '#a8622c' } = {}) => group(lathe([[0.001, 0.004], [0.024, 0], [0.027, 0.006], [0.038, 0.04], [0.041, 0.078], [0.038, 0.078], [0.034, 0.04], [0.001, 0.01]], mat('ceramic', color)), disc(0.0375, mat('water', tea), [0, 0.066, 0], [-90, 0, 0]), ring(0.02, 0.0045, mat('ceramic', color), [0.048, 0.042, 0]))
/** cooker({ whistle }) an Indian pressure cooker 0.25 m high; children[0] is the pot, children[1] the lid, children[2] the weight on top (its foot is at y = 0.215) */
export function cooker() {
  const s = mat('steel', '#c3c8ce'), k = mat('plastic', '#17191d')
  const pot = group(lathe([[0.001, 0.004], [0.095, 0], [0.105, 0.012], [0.108, 0.15], [0.115, 0.155], [0.112, 0.16], [0.102, 0.156], [0.101, 0.016], [0.001, 0.012]], s), bar([0.11, 0.13, 0], [0.27, 0.14, 0], 0.014, k, 0.017), box(0.03, 0.03, 0.05, k, [-0.118, 0.13, 0]))
  return group(pot, group(lathe([[0.001, 0.195], [0.04, 0.192], [0.085, 0.178], [0.106, 0.162], [0.106, 0.157], [0.084, 0.171], [0.001, 0.188]], s), bar([0.02, 0.196, 0], [0.26, 0.17, 0], 0.012, k, 0.015), cylinder(0.006, 0.026, s, [0, 0.205, 0])), group(lathe([[0.006, 0.215], [0.016, 0.217], [0.017, 0.235], [0.011, 0.243], [0.011, 0.252], [0.001, 0.254]], mat('iron', '#3a3d42'))))
}
/** stove({ flame }) a gas ring 0.1 m high with blue flames; things stand on it at y = 0.1 */
export const stove = ({ flame = true } = {}) => group(box(0.42, 0.05, 0.36, mat('steel', '#b9bec5'), [0, 0.025, 0]), cylinder(0.045, 0.03, mat('bronze'), [0, 0.06, 0]), round(4, (a) => box(0.012, 0.045, 0.13, mat('iron'), [Math.sin(a) * 0.09, 0.077, Math.cos(a) * 0.09], [0, a * 57.3, 0])), cylinder(0.02, 0.025, mat('plastic', '#17191d'), [0.14, 0.03, 0.18], [90, 0, 0]), flame ? round(22, (a) => cone(0.0065, 0.044, glow('#3f9dff', 1.9, 0.85), [Math.sin(a) * 0.062, 0.082, Math.cos(a) * 0.062], [a ? Math.cos(a) * 24 : 24, 0, -Math.sin(a) * 24])) : [])
/** pan({ liquid }) an open pot 0.12 m high and 0.24 m wide */
export const pan = ({ liquid = '' } = {}) => group(lathe([[0.001, 0.004], [0.105, 0], [0.115, 0.01], [0.12, 0.12], [0.124, 0.124], [0.116, 0.122], [0.11, 0.012], [0.001, 0.01]], mat('steel', '#c3c8ce')), liquid ? disc(0.113, mat('water', liquid), [0, 0.09, 0], [-90, 0, 0]) : [], bar([0.12, 0.1, 0], [0.3, 0.115, 0], 0.01, mat('plastic', '#17191d'), 0.013))
/** candle({ h, lit }) 0.2 m */
export const candle = ({ h = 0.16, color = '#f0e6d0', lit = true } = {}) => group(lathe([[0.001, 0], [0.028, 0], [0.028, h - 0.004], [0.024, h], [0.012, h - 0.006], [0.001, h - 0.007]], mat('ceramic', color)), cylinder(0.0014, 0.02, mat('rubber'), [0, h + 0.003, 0]), lit ? flame(0.05, [0, h + 0.008, 0]) : [])
/** flame(height, at) */
export function flame(h = 0.05, at = [0, 0, 0], color = '#ff9a2e') { const f = (k, c, s, o) => lathe([[0.001, 0], [0.16, 0.08], [0.21, 0.25], [0.15, 0.5], [0.06, 0.8], [0.001, 1]].map(([r, y]) => [r * h * k, y * h * k]), glow(c, s, o), undefined, undefined, true); return put(group(f(1, color, 1.7, 0.75), f(0.62, '#ffe9a8', 2.2, 0.95)), at) }
/** bulb({ on, color }) 0.11 m, its screw at the bottom */
export const bulb = ({ on = true, color = '#ffd27a' } = {}) => group(lathe([[0.013, 0.03], [0.016, 0.04], [0.03, 0.068], [0.0305, 0.085], [0.02, 0.104], [0.001, 0.11]], glass('#eef6fb', 0.25), undefined, undefined, true), lathe([[0.001, 0], [0.008, 0.001], [0.0135, 0.008], [0.0135, 0.031], [0.001, 0.032]], mat('bronze', '#b98d4a')), many(ring(0.0137, 0.0009, mat('bronze', '#8a6a38'), undefined, [90, 0, 0]), 5, (i) => ({ at: [0, 0.01 + i * 0.0042, 0], turn: [90, 0, 0] })), pipe([[-0.008, 0.032, 0], [-0.011, 0.075, 0], [-0.004, 0.08, 0], [0, 0.074, 0], [0.004, 0.08, 0], [0.011, 0.075, 0], [0.008, 0.032, 0]], 0.0009, on ? glow(color, 5) : mat('steel')), on ? ball(0.028, glow(color, 0.9, 0.35), [0, 0.078, 0]) : [])
/** fan({ blades }) a ceiling fan 1.2 m wide that hangs below y = 0; turn children[1] around y */
export const fan = ({ color = '#e9e4d8', blades = 3 } = {}) => group(cylinder(0.014, 0.35, mat('steel'), [0, -0.175, 0]), put(group(lathe([[0.001, 0.05], [0.06, 0.045], [0.1, 0.01], [0.1, -0.02], [0.05, -0.05], [0.001, -0.055]], mat('paint', color)), round(blades, (a) => put(group(slab([[-0.045, 0.1], [0.045, 0.1], [0.07, 0.6], [-0.055, 0.6]], 0.008, mat('paint', color), [0, 0, 0], [90, 0, 9], 0.002)), null, [0, a * 180 / Math.PI, 0]))), [0, -0.38, 0]))
/** fridge() 1.7 m high */
export const fridge = ({ color = '#c9ced5' } = {}) => group(box(0.68, 1.7, 0.66, mat('steel', color), [0, 0.87, 0], undefined, 0.03), box(0.69, 0.012, 0.67, mat('rubber'), [0, 1.2, 0.002]), [1.42, 0.82].map((y, i) => bar([-0.27, y - (i ? 0.22 : 0.12), 0.36], [-0.27, y + (i ? 0.22 : 0.12), 0.36], 0.013, mat('chrome'))))
/** phone({ screen }) 0.16 m, stands up and faces +z */
export const phone = ({ screen = '#2f7fd1' } = {}) => group(box(0.076, 0.16, 0.009, mat('plastic', '#17191d'), [0, 0.08, 0], undefined, 0.004), sheet(0.069, 0.15, picture(128, 280, (g) => { const l = g.createLinearGradient(0, 0, 128, 280); l.addColorStop(0, screen); l.addColorStop(1, '#161c2c'); g.fillStyle = l; g.fillRect(0, 0, 128, 280); g.fillStyle = 'rgba(255,255,255,.85)'; for (let i = 0; i < 12; i++) { g.beginPath(); g.roundRect(14 + (i % 3) * 36, 120 + (i / 3 | 0) * 36, 26, 26, 7); g.globalAlpha = 0.35 + (i * 37 % 60) / 100; g.fill() } g.globalAlpha = 1; g.font = '700 30px Poppins'; g.textAlign = 'center'; g.fillText('9:00', 64, 70) }), [0, 0.08, 0.0048]))
/** battery({ level }) 0.05 m AA cell, level from 0 to 1 */
export const battery = ({ level = 1, color = '#1f2430' } = {}) => group(cylinder(0.0072, 0.046, mat('plastic', color), [0, 0.0235, 0]), cylinder(0.00725, 0.0445 * Math.max(0.02, level), glow(level > 0.3 ? '#4ade6a' : '#ff5a3c', 0.9), [0, 0.0012 + 0.0222 * Math.max(0.02, level), 0]), cylinder(0.00726, 0.011, mat('copper'), [0, 0.0415, 0]), cylinder(0.0026, 0.003, mat('chrome'), [0, 0.0485, 0]))
/** magnet() a red horseshoe 0.12 m high, its ends at the bottom */
export const magnet = () => group(solid(new THREE.TorusGeometry(0.04, 0.014, 18, 40, Math.PI), mat('paint', '#cf2f2a'), [0, 0.075, 0]), [-1, 1].map((s) => [cylinder(0.014, 0.05, mat('paint', '#cf2f2a'), [s * 0.04, 0.05, 0]), cylinder(0.0142, 0.026, mat('steel', '#dfe4ea'), [s * 0.04, 0.013, 0])]))
/** coin() 27 mm, lies flat */
export const coin = () => group(cylinder(0.0135, 0.0019, mat('gold', '#e8c46a'), [0, 0.001, 0]), cylinder(0.0098, 0.0023, mat('steel', '#c9ced4'), [0, 0.001, 0]))
/** clock(hour, minute) a wall clock 0.4 m wide, its middle at y = 0; the hands are children[2] (hour) and children[3] (minute), turn them around z */
export function clock(h = 10, m = 10) { const hand = (l, w, a) => put(group(box(w, l, 0.006, mat('plastic', '#17191d'), [0, l / 2 - 0.015, 0], undefined, 0)), [0, 0, 0.022], [0, 0, a]); return group(cylinder(0.2, 0.03, mat('plastic', '#b83a34'), [0, 0, 0], [90, 0, 0]), group(cylinder(0.18, 0.032, mat('paper'), [0, 0, 0], [90, 0, 0]), round(12, (a, i) => box(i % 3 ? 0.006 : 0.012, i % 3 ? 0.018 : 0.03, 0.004, mat('plastic', '#17191d'), [Math.sin(a) * 0.155, Math.cos(a) * 0.155, 0.018], [0, 0, -a * 57.3], 0))), hand(0.1, 0.014, -(h * 30 + m / 2)), hand(0.145, 0.009, -m * 6)) }
/** thermometer({ level }) 0.3 m, level from 0 to 1 */
export const thermometer = ({ level = 0.6 } = {}) => group(box(0.07, 0.3, 0.01, mat('paper'), [0, 0.15, -0.012]), ball(0.017, glow('#ff3b30', 1), [0, 0.035, 0]), cylinder(0.0105, 0.23, glass(), [0, 0.16, 0]), put(group(cylinder(0.0065, 0.21, glow('#ff3b30', 1), [0, 0.105, 0])), [0, 0.045, 0], null, [1, Math.max(0.03, level), 1]), many(box(0.012, 0.0016, 0.002, mat('plastic', '#17191d')), 11, (i) => ({ at: [0.022, 0.05 + i * 0.02, -0.005] })))
/** gauge({ level }) a round pressure meter 0.2 m wide, its middle at y = 0; the needle is children[2], turn it around z from 120 (empty) to -120 (full) */
export const gauge = ({ level = 0.5 } = {}) => group(cylinder(0.1, 0.03, mat('steel'), [0, 0, 0], [90, 0, 0]), group(disc(0.088, mat('paper'), [0, 0, 0.016]), round(13, (a, i) => box(0.004, 0.014, 0.002, i > 9 ? glow('#ff3b30', 1) : mat('plastic', '#17191d'), [Math.sin((i - 6) * 0.349) * 0.074, Math.cos((i - 6) * 0.349) * 0.074, 0.018], [0, 0, -(i - 6) * 20], 0))), put(group(box(0.005, 0.07, 0.003, mat('paint', '#cf2f2a'), [0, 0.03, 0.021], undefined, 0)), null, [0, 0, 120 - 240 * level]), cylinder(0.008, 0.01, mat('iron'), [0, 0, 0.022], [90, 0, 0]))
/** spring({ h, r, turns }) stands up; scale y to press it */
export const spring = ({ h = 0.3, r = 0.06, turns = 7, thick = 0.009, color = '#9aa1a8' } = {}) => solid(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(Array.from({ length: turns * 12 + 1 }, (_, i) => v3([Math.cos(i / 12 * TAU) * r, i / (turns * 12) * h, Math.sin(i / 12 * TAU) * r]))), turns * 18, thick, 8), mat('steel', color))
/** gear({ r, teeth, thick }) stands up and faces +z, its middle at y = 0; turn it around z */
export function gear({ r = 0.2, teeth = 16, thick = 0.05, color = '#9aa1a8' } = {}) { const p = []; for (let i = 0; i < teeth; i++) for (const [q, k] of [[0, 0.86], [0.2, 1], [0.5, 1], [0.7, 0.86]]) { const a = (i + q) / teeth * TAU; p.push([Math.cos(a) * r * k, Math.sin(a) * r * k]) } const m = mat('steel', color); return group(slab(p, thick, m, undefined, undefined, thick * 0.06), cylinder(r * 0.25, thick * 1.4, mat('iron'), [0, 0, 0], [90, 0, 0]), round(5, (a) => cylinder(r * 0.12, thick * 1.02, mat('iron', '#2a2c30'), [Math.cos(a) * r * 0.54, Math.sin(a) * r * 0.54, 0], [90, 0, 0]))) }
/** egg() 60 mm high */
export const egg = ({ color = '#ecdcc4' } = {}) => lathe(Array.from({ length: 25 }, (_, i) => { const a = i / 24 * Math.PI; return [Math.max(0.0001, Math.sin(a) * 0.0215 * (1 + 0.13 * Math.cos(a))), 0.03 - Math.cos(a) * 0.03] }), mat('ceramic', color, { roughness: 0.6 }))
/** icecube(size) */
export const icecube = (s = 0.03) => box(s, s, s, mat('ice', undefined, { transparent: true, opacity: 0.72 }), [0, s / 2, 0], undefined, s * 0.14)
/** balloon({ color, r }) with a string, the knot at y = 0 */
export const balloon = ({ color = '#e03a4b', r = 0.14 } = {}) => group(lathe([[0.001, 0], [0.09, 0.03], [0.55, 0.5], [0.95, 1.25], [1, 1.6], [0.82, 2.15], [0.4, 2.5], [0.001, 2.58]].map(([a, y]) => [a * r, y * r]), mat('plastic', color, { roughness: 0.2, transparent: true, opacity: 0.92 }), undefined, undefined, true), pipe([[0, 0, 0], [0.02, -0.15, 0], [-0.01, -0.3, 0], [0.01, -0.45, 0]], 0.0015, mat('paper')))
/** cricketball() 72 mm, its middle at y = 0 */
export const cricketball = () => group(ball(0.036, mat('paint', '#a31f22', { roughness: 0.35 })), [-1, 0, 1].map((k) => ring(0.0361 * Math.cos(k * 0.11), 0.0007, mat('paper'), [0, k * 0.0038, 0], [90, 0, 0])))
/** bat() 0.95 m, stands up */
export const bat = () => group(box(0.11, 0.58, 0.045, mat('wood', '#d8b582'), [0, 0.29, 0], undefined, 0.018), cone(0.04, 0.1, mat('wood', '#d8b582'), [0, 0.61, 0]), cylinder(0.017, 0.32, mat('rubber', '#22252b'), [0, 0.78, 0]))
/** matchstick({ lit }) 45 mm, stands up */
export const matchstick = ({ lit = false } = {}) => group(box(0.0022, 0.042, 0.0022, mat('wood', '#e0c08e'), [0, 0.021, 0], undefined, 0), ball(0.0022, mat('paint', '#7a1f1c'), [0, 0.0435, 0], [1, 1.5, 1]), lit ? flame(0.022, [0, 0.043, 0]) : [])
/** book({ color }) lies flat, 0.2 m */
export const book = ({ color = '#2f5f9c', thick = 0.03 } = {}) => group(box(0.15, thick * 0.84, 0.205, mat('paper'), [0.002, thick / 2, 0], undefined, 0.001), [0, 1].map((k) => box(0.16, 0.003, 0.215, mat('cloth', color), [0, k * (thick - 0.003) + 0.0015, 0], undefined, 0.001)), box(0.004, thick, 0.215, mat('cloth', color), [-0.079, thick / 2, 0], undefined, 0.001))
/** table({ w, d, h }) */
export const table = ({ w = 1.4, d = 0.8, h = 0.75, color = '#8a6a48' } = {}) => group(box(w, 0.04, d, mat('wood', color), [0, h - 0.02, 0]), [-1, 1].flatMap((x) => [-1, 1].map((z) => box(0.06, h - 0.04, 0.06, mat('wood', color), [x * (w / 2 - 0.06), (h - 0.04) / 2, z * (d / 2 - 0.06)]))))
/** chair() the seat is at y = 0.45 */
export const chair = ({ color = '#a4452f' } = {}) => group(box(0.44, 0.04, 0.44, mat('wood', color), [0, 0.45, 0]), [-1, 1].flatMap((x) => [box(0.04, 0.45, 0.04, mat('wood', color), [x * 0.19, 0.225, 0.19]), box(0.04, 0.95, 0.04, mat('wood', color), [x * 0.19, 0.475, -0.19])]), [0.65, 0.82].map((y) => box(0.38, 0.07, 0.02, mat('wood', color), [0, y, -0.19])))
/** manhole() a round lid 0.6 m wide that lies flat */
export const manhole = () => group(cylinder(0.3, 0.045, mat('iron'), [0, 0.0225, 0]), many(box(0.05, 0.008, 0.02, mat('iron', '#5b5f66')), 60, (i) => { const a = i * 2.4, r = 0.035 * Math.sqrt(i); return { at: [Math.cos(a) * r, 0.048, Math.sin(a) * r], turn: [0, i * 45, 0] } }), ring(0.285, 0.008, mat('iron', '#5b5f66'), [0, 0.045, 0], [90, 0, 0]))

// --- science ---
const ATOMS = { H: ['#eef2f6', 0.62], O: ['#e0392f', 0.9], C: ['#3a3d42', 0.92], N: ['#3f6fd8', 0.9], Na: ['#9a5fd0', 1.1], Cl: ['#49c25b', 1.05], S: ['#e6c437', 1.1], Fe: ['#c9793a', 1.15], Si: ['#c9b48a', 1.1] }
/** atom('O') 0.1 m ball; any colour works too */
export const atom = (kind = 'O', r = 0.05) => ball(r * (ATOMS[kind]?.[1] ?? 1), mat('plastic', ATOMS[kind]?.[0] ?? kind, { roughness: 0.25 }))
/** molecule('H2O' | 'CO2' | 'O2' | 'N2' | 'CH4' | 'NaCl') 0.2 m, its middle at y = 0 */
export function molecule(name = 'H2O') {
  const M = { H2O: [['O', 0, 0, 0], ['H', -0.058, -0.045, 0], ['H', 0.058, -0.045, 0]], CO2: [['C', 0, 0, 0], ['O', -0.09, 0, 0], ['O', 0.09, 0, 0]], O2: [['O', -0.045, 0, 0], ['O', 0.045, 0, 0]], N2: [['N', -0.045, 0, 0], ['N', 0.045, 0, 0]], CH4: [['C', 0, 0, 0], ['H', 0.05, 0.05, 0.05], ['H', -0.05, -0.05, 0.05], ['H', -0.05, 0.05, -0.05], ['H', 0.05, -0.05, -0.05]], NaCl: [['Na', -0.055, 0, 0], ['Cl', 0.055, 0, 0]] }[name] ?? [[name, 0, 0, 0]]
  return group(M.map(([k, ...at]) => put(atom(k), at)))
}
/** lattice(n, { a, b, gap }) a crystal of n x n x n balls, its middle at y = 0; children[0] is a copy group with .redo */
export const lattice = (n = 4, { a = '#c9793a', b = a, gap = 0.12, r = 0.045 } = {}) => group(many(ball(r, mat('plastic', '#fff', { roughness: 0.3 })), n ** 3, (i) => { const x = i % n, y = (i / n | 0) % n, z = i / n / n | 0; return { at: [x, y, z].map((q) => (q - (n - 1) / 2) * gap), color: (x + y + z) % 2 ? a : b } }))
/** hand({ curl }) 0.19 m, its wrist at y = 0, the fingers point up and the palm faces +z; curl from 0 (flat) to 1 (a fist) */
export function hand({ skin = '#a8704c', curl = 0.12 } = {}) {
  const s = mat('skin', skin), n = mat('ceramic', '#e3bba4', { roughness: 0.45 })
  const finger = (x, y, long, r, lean) => { const out = []; let at = v3([x, y, 0]), bend = 0; [0.44, 0.31, 0.25].forEach((k, i) => { bend += curl * [1.1, 1.75, 1.2][i]; const l = long * k, end = at.clone().add(v3([lean * l * Math.cos(bend), Math.cos(bend) * l, Math.sin(bend) * l])); out.push(ball(r, s, at.toArray()), bar(at, end, r, s, r * 0.92)); r *= 0.92; if (i === 2) out.push(ball(r, s, end.toArray()), put(ball(r * 0.8, n, [0, 0, 0], [0.85, 1.05, 0.3]), end.clone().add(v3([0, -Math.sin(bend) * r * -0.55, -Math.cos(bend) * r * 0.72])).toArray(), [bend * 180 / Math.PI, 0, 0])); at = end }); return out }
  return group(loft([[-0.012, 0, 0.05, 0.036], [0.01, 0, 0.052, 0.037], [0.04, 0, 0.074, 0.036], [0.075, 0, 0.086, 0.031], [0.1, 0, 0.082, 0.025], [0.108, 0, 0.066, 0.016]], s, [0, 0, 0], [-90, 0, 0]),
    finger(-0.031, 0.098, 0.07, 0.0098, -0.09), finger(-0.0105, 0.103, 0.081, 0.0102, -0.02), finger(0.0105, 0.101, 0.075, 0.0098, 0.04), finger(0.031, 0.094, 0.058, 0.0086, 0.12),
    ball(0.02, s, [-0.032, 0.036, 0.008], [1, 1.35, 0.9]), bar([-0.034, 0.04, 0.008], [-0.062, 0.076, 0.012 + curl * 0.02], 0.0128, s, 0.0112), ball(0.0113, s, [-0.062, 0.076, 0.012 + curl * 0.02]), bar([-0.062, 0.076, 0.012 + curl * 0.02], [-0.07 + curl * 0.03, 0.104, 0.014 + curl * 0.035], 0.011, s, 0.0098), ball(0.0099, s, [-0.07 + curl * 0.03, 0.104, 0.014 + curl * 0.035]))
}
/** foot() a bare foot 0.26 m long that stands on y = 0, the toes point towards +z, cut off above the ankle */
export function foot({ skin = '#a8704c' } = {}) {
  const s = mat('skin', skin), n = mat('ceramic', '#e3bba4', { roughness: 0.45 })
  return group(loft([[-0.118, 0.032, 0.03, 0.034], [-0.105, 0.034, 0.056, 0.064], [-0.07, 0.043, 0.066, 0.086], [-0.025, 0.05, 0.068, 0.096], [0.025, 0.036, 0.08, 0.068], [0.07, 0.024, 0.094, 0.044], [0.1, 0.016, 0.088, 0.03], [0.108, 0.015, 0.07, 0.022]], s),
    loft([[0, 0, 0.074, 0.086], [0.05, 0, 0.066, 0.076], [0.12, 0, 0.074, 0.084], [0.21, 0, 0.092, 0.1]], s, [0, 0.05, -0.062], [-90, 0, 0]), [-1, 1].map((q) => ball(0.014, s, [q * 0.031, 0.088, -0.056], [0.8, 1.1, 1.1])),
    [[-0.032, 0.122, 0.0165], [-0.0085, 0.13, 0.0115], [0.0115, 0.124, 0.0108], [0.0285, 0.114, 0.0102], [0.0425, 0.101, 0.0096]].map(([x, z, r]) => [ball(r, s, [x, r * 1.02, z], [1, 1, 1.25]), bar([x * 0.92, 0.02, 0.09], [x, r * 1.05, z], r * 0.98, s, r * 0.9), ball(r * 0.62, n, [x, r * 1.72, z + r * 0.45], [1, 0.4, 1.05])]))
}
/** torso() a see-through upper body 0.7 m high with its organs, faces +z; children[1] are the lungs (scale them to breathe), children[2] the heart, children[3] the stomach, children[4] the diaphragm (its middle at y = 0.27) */
export function torso() {
  const shell = new THREE.MeshStandardMaterial({ color: '#f0b89a', transparent: true, opacity: 0.2, roughness: 0.35, depthWrite: false }), pink = mat('plastic', '#e58f8f', { roughness: 0.5 }), pale = mat('plastic', '#e9d2c3', { roughness: 0.5 })
  const body = group(loft([[0, 0, 0.29, 0.19], [0.1, 0, 0.27, 0.185], [0.2, 0, 0.29, 0.2], [0.34, 0, 0.35, 0.225], [0.44, 0, 0.36, 0.21], [0.5, 0, 0.25, 0.15], [0.535, 0, 0.12, 0.115], [0.6, 0, 0.105, 0.11], [0.66, 0, 0.115, 0.12]], shell, [0, 0, 0], [-90, 0, 0]), [-1, 1].map((q) => ball(0.07, shell, [q * 0.185, 0.43, 0])))
  const lung = (q) => { const l = loft([[0, 0, 0.1, 0.12], [0.05, 0, 0.118, 0.14], [0.12, 0, 0.1, 0.125], [0.18, 0, 0.07, 0.09], [0.205, 0, 0.03, 0.04]], pink, [q * 0.078, 0.29, -0.005], [-90, 0, 0]); l.rotation.z = q * 0.12; return l }
  const h = put(heart(), [0.022, 0.355, 0.05], [0, 0, 18], 0.95), stomach = put(loft([[-0.075, 0.03, 0.03, 0.03], [-0.045, 0.012, 0.07, 0.07], [0, 0, 0.082, 0.085], [0.045, 0.01, 0.055, 0.055], [0.075, 0.032, 0.03, 0.03]], mat('plastic', '#d9805f', { roughness: 0.45 })), [0.04, 0.185, 0.03], [0, 90, 0])
  const dome = lathe([[0.001, 0.045], [0.05, 0.04], [0.1, 0.02], [0.128, -0.02]], mat('plastic', '#b8433f', { roughness: 0.6 }), [0, 0, 0]); dome.scale.z = 0.68
  return group(body, group(lung(-1), lung(1)), h, stomach, put(group(dome), [0, 0.27, 0]), group(pipe([[0, 0.66, 0.005], [0, 0.55, 0.008], [0, 0.465, 0]], 0.0125, pale), many(ring(0.0135, 0.0022, pale), 11, (i) => ({ at: [0, 0.485 + i * 0.016, 0.005], turn: [90, 0, 0] })), [-1, 1].map((q) => pipe([[0, 0.468, 0], [q * 0.03, 0.435, 0], [q * 0.062, 0.405, 0]], 0.008, pale))))
}
/** heart() 0.12 m, its middle at y = 0; scale it to beat */
export const heart = () => { const m = mat('plastic', '#c9303a', { roughness: 0.35 }), v = mat('plastic', '#3f5fb5', { roughness: 0.4 }); return group(ball(0.045, m, [0, -0.008, 0], [1, 1.25, 0.85]), ball(0.028, m, [-0.026, 0.032, 0]), ball(0.028, m, [0.026, 0.034, 0]), pipe([[0.004, 0.03, 0.01], [0.006, 0.075, 0.008], [0.03, 0.085, 0], [0.036, 0.055, -0.02]], 0.011, m), pipe([[-0.028, 0.04, 0], [-0.03, 0.085, 0]], 0.009, v), pipe([[0.012, 0.03, 0.022], [-0.004, 0.062, 0.02], [-0.03, 0.07, 0.004]], 0.009, v)) }
/** brain() 0.16 m, its middle at y = 0 */
export const brain = () => apart('brain', () => { const m = mat('plastic', '#d99a94', { roughness: 0.5 }); return group([-1, 1].map((s) => many(ball(0.016, m), 130, (i) => { const y = 1 - (i + 0.5) / 130 * 1.55, r = Math.sqrt(1 - y * y), a = i * 2.4; return { at: [s * (0.032 + Math.abs(Math.cos(a) * r) * 0.034), y * 0.052 + 0.01, Math.sin(a) * r * 0.076], turn: [i * 40, i * 77, 0], scale: [1, 0.75, 1.5] } })), ball(0.03, m, [0, -0.034, -0.045], [1.3, 0.8, 1]), cylinder([0.012, 0.009], 0.06, m, [0, -0.06, -0.02])) })
/** eye() 0.05 m ball that looks towards +z, its middle at y = 0; children[2] is the pupil, scale it */
export const eye = ({ color = '#7a4a2a' } = {}) => group(ball(0.024, mat('ceramic')), ball(0.0118, mat('plastic', color, { roughness: 0.15 }), [0, 0, 0.0182], [1, 1, 0.55]), ball(0.0056, mat('plastic', '#050505', { roughness: 0.05 }), [0, 0, 0.0222], [1, 1, 0.5]), ball(0.0016, glow('#ffffff', 1.4), [0.004, 0.005, 0.0243]))
