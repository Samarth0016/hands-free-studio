// The stage: one sky, one sun and one camera for a reel. Each beat of the script gets a set of its own, built by an agent with the tools of Beat.
import { THREE, apart, ball, bounce, box, clamp, cone, cylinder, fbm, glow, group, lumpy, many, mat, mix, out, put, reseed, rnd, rock, smooth, solid, span, terrain, texture, v3 } from './kit.js'
import { clipsOf, player } from './models.js'
import { city, mountain, trees } from './props.js'

export const W = 1080, H = 1920
const TOP = 0.23, FOOT = 0.9 // the picture's own part of the frame: captions sit above it, the app's buttons below
const YELLOW = '#ffd21f', RAD = Math.PI / 180

const SKIES = {
  dusk: { top: '#16264a', mid: '#54688f', low: '#d9a583', cloud: '#39415f', clouds: 0.75, sun: '#ffd9b0', power: 3.3, rim: '#6f8fff', rimPower: 1.2, fill: 0.75, ground: 'grass' },
  dawn: { top: '#3f6fae', mid: '#a9b9cf', low: '#f4d3b4', cloud: '#f7e2d6', clouds: 0.6, sun: '#ffe6c4', power: 3.2, rim: '#9fc0ff', rimPower: 0.9, fill: 0.85, ground: 'grass' },
  day: { top: '#2f78c8', mid: '#86bdea', low: '#dcebf5', cloud: '#ffffff', clouds: 0.8, sun: '#fff1da', power: 3.4, rim: '#bcd8ff', rimPower: 0.8, fill: 0.9, ground: 'grass' },
  night: { top: '#070d1c', mid: '#162544', low: '#37547f', cloud: '#0d1526', clouds: 0.6, sun: '#bcd0ff', power: 3, rim: '#ffb066', rimPower: 1.3, fill: 0.9, ground: 'grass' },
  storm: { top: '#1c2735', mid: '#465867', low: '#8b9aa4', cloud: '#19222c', clouds: 0.85, sun: '#dfe9ff', power: 2.8, rim: '#7fd9ff', rimPower: 1.4, fill: 1.05, ground: 'grass' },
  space: { top: '#020308', mid: '#05070f', low: '#0a0f1f', cloud: '#1a1f3f', clouds: 0.5, sun: '#fff4e0', power: 4.2, rim: '#5f8fff', rimPower: 1.6, fill: 0.5, ground: 'none', stars: true },
  underwater: { top: '#2f9fc4', mid: '#12607f', low: '#0a3a52', cloud: '#59c3dd', clouds: 0.3, sun: '#c4f4ff', power: 2.6, rim: '#4fd0ff', rimPower: 1.2, fill: 0.9, ground: 'sand', mist: 5 },
  studio: { top: '#0c111c', mid: '#1f2a42', low: '#46587a', clouds: 0, sun: '#fff0dc', power: 3.4, rim: '#9fc0ff', rimPower: 2.4, fill: 1, ground: 'floor', mist: 3.2 },
}
// the look, its two tones, what lies on it
const GROUNDS = {
  grass: ['grass', '#5b7a38', '#6f7f3d', 'blades'], sand: ['sand', '#cfae76', '#b98f58', 'pebbles'], soil: ['soil', '#6d5440', '#4d3b2e', 'pebbles'], gravel: ['gravel', '#aaa299', '#857e78', 'pebbles'],
  road: ['asphalt', '#46484d', '#393b40'], concrete: ['concrete', '#aba79e', '#928d84'], tiles: ['tiles', '#cfc8ba', '#c2baab'], wood: ['wood', '#8f6d49', '#7c5d3e'], snow: ['snow', '#eef3f8', '#dbe5ef'], water: ['water', '#2b6a8c', '#24607f'],
}

/** A colour of the sky as light: however dark the sky is, the things below it stay visible, as in a film. */
const lit = (color, least) => { const c = new THREE.Color(color), m = Math.max(c.r, c.g, c.b); return c.multiplyScalar(Math.max(1, least / Math.max(m, 1e-3))) }

export class Stage {
  /** reel: { duration, handle, world, beats: [{ start, end }], captions: [{ start, end, words: [{ text, start, end }] }] } */
  constructor({ width = 720, reel, build }) {
    this.k = width / W; this.reel = reel; this.build = build; this.beats = []; this.skies = {}
    this.gl = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' })
    this.gl.setPixelRatio(1); this.gl.setSize(width, Math.round(width * H / W / 2) * 2, false); this.gl.localClippingEnabled = true
    this.gl.shadowMap.enabled = true; this.gl.shadowMap.type = THREE.PCFShadowMap; this.gl.toneMapping = THREE.ACESFilmicToneMapping
    const paper = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c }
    this.canvas = paper(this.gl.domElement.width, this.gl.domElement.height); this.g = this.canvas.getContext('2d'); this.small = paper(this.canvas.width >> 3, this.canvas.height >> 3)
    this.scene = new THREE.Scene(); this.scene.fog = new THREE.FogExp2('#fff', 0.01); this.camera = new THREE.PerspectiveCamera(36, W / H, 0.05, 900)
    this.sun = new THREE.DirectionalLight(); this.sun.castShadow = true; this.sun.shadow.mapSize.set(2048, 2048); this.sun.shadow.bias = -0.0004; this.sun.shadow.radius = 3
    this.rim = new THREE.DirectionalLight(); this.fill = new THREE.HemisphereLight(); this.scene.add(this.sun, this.sun.target, this.rim, this.rim.target, this.fill)
  }
  sky(kind, tint) {
    const name = kind + (tint ?? ''); if (this.skies[name]) return this.skies[name]
    const s = { ...(SKIES[kind] ?? SKIES.dusk) }; if (tint) { const c = new THREE.Color(tint), hsl = c.getHSL({}); for (const [k, v] of kind === 'studio' ? [['top', 0.035], ['mid', 0.09], ['low', 0.2]] : [['top', 0.12], ['mid', 0.34], ['low', 0.66]]) s[k] = '#' + c.setHSL(hsl.h, hsl.s * (kind === 'studio' ? 0.62 : 1), kind === 'studio' ? v : Math.max(hsl.l, 0.34) * v).getHexString() }
    const [top, mid, low, cloud] = [s.top, s.mid, s.low, s.cloud ?? s.mid].map((q) => new THREE.Color(q)), c = new THREE.Color()
    const map = apart('sky', () => { const n = fbm(512, 5, 5); return texture('sky' + name, 512, (x, y, i) => {
      const e = kind === 'space' ? Math.abs(1 - y / 256) : 1 - y / 256; c.copy(low).lerp(mid, smooth(e / 0.28)).lerp(top, smooth((e - 0.2) / 0.7))
      if (e > 0) c.lerp(cloud, s.clouds * smooth((n[i] - 0.48) / 0.22) * smooth(e / 0.12))
      if (e < 0) c.copy(low).lerp(top, 0.85 * smooth(-e / 0.5)) // no seam where the ground ends
      const q = c.clone().convertLinearToSRGB(); return [q.r, q.g, q.b].map((v) => 255 * v)
    }, { colour: true }) })
    map.mapping = THREE.EquirectangularReflectionMapping
    const p = new THREE.PMREMGenerator(this.gl), light = p.fromEquirectangular(map).texture; p.dispose(); return (this.skies[name] = { ...s, map, light })
  }
  beat(i) { return (this.beats[i] ??= new Beat(this, i)) }
  /** Draw the moment T of the reel, which lies in beat i. */
  frame(T, i) { this.enter(i); this.beat(i).draw(T - this.reel.beats[i].start); this.finish(T); return this.canvas }
  enter(i) {
    if (this.on === i) return; if (this.on !== undefined) this.scene.remove(this.beats[this.on].all)
    this.on = i; const b = this.beat(i), s = b.sky; this.scene.add(b.all)
    this.scene.background = s.map; this.scene.environment = s.light; this.scene.environmentIntensity = s.fill; this.scene.fog.color.set(s.low); this.gl.toneMappingExposure = 1.05
    this.sun.color.set(s.sun); this.rim.color.set(s.rim); this.rim.intensity = s.rimPower; this.fill.color.copy(lit(s.mid, 0.16)).lerp(lit(s.low, 0.22), 0.45); this.fill.groundColor.copy(lit(s.low, 0.22)).multiplyScalar(0.35); this.fill.intensity = s.fill * 2.6
  }
  screen(p) { const s = v3(p).project(this.camera); return [(s.x + 1) / 2 * W, (1 - s.y) / 2 * H, s.z < 1] }

  finish(T) {
    const g = this.g, w = this.canvas.width, h = this.canvas.height, b = this.small.getContext('2d')
    g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; g.drawImage(this.gl.domElement, 0, 0)
    b.filter = 'brightness(0.72) contrast(3.2) blur(3px)'; b.drawImage(this.canvas, 0, 0, this.small.width, this.small.height)
    g.globalCompositeOperation = 'screen'; g.globalAlpha = 0.4; g.imageSmoothingQuality = 'high'; g.drawImage(this.small, 0, 0, w, h)
    g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1
    const v = g.createRadialGradient(w / 2, h * 0.5, h * 0.28, w / 2, h * 0.5, h * 0.72); v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,.45)'); g.fillStyle = v; g.fillRect(0, 0, w, h)
    g.setTransform(this.k, 0, 0, this.k, 0, 0); this.beats[this.on].overlay(g); this.caption(g, T)
    if (this.reel.series) this.badge(g, this.reel.series)
    if (this.reel.handle) { g.globalAlpha = 0.5; text(g, this.reel.handle, 60, H * 0.62, 26, '#fff', 'left', 600); g.globalAlpha = 1 }
    g.fillStyle = 'rgba(255,255,255,.18)'; g.fillRect(0, H - 10, W, 10); g.fillStyle = YELLOW; g.fillRect(0, H - 10, W * clamp(T / this.reel.duration), 10)
  }
  /** The name of the series, the same on every reel of it. */
  badge(g, name) { g.font = '600 32px Poppins'; const w = g.measureText(name).width + 56, y = H * 0.106; g.fillStyle = 'rgba(8,12,22,.5)'; g.beginPath(); g.roundRect((W - w) / 2, y - 30, w, 60, 30); g.fill(); text(g, name, W / 2, y + 11, 32, YELLOW, 'center', 600) }
  caption(g, T) {
    const c = this.reel.captions.find((w) => T >= w.start && T < w.end); if (!c) return
    const size = 74, gap = size * 0.28, now = c.words.findLast((w) => T >= w.start) ?? c.words[0]
    g.font = `700 ${size}px Poppins`; const widths = c.words.map((w) => g.measureText(w.text).width), total = widths.reduce((a, b) => a + b + gap, -gap)
    const s = Math.min(1, (W - 140) / total) * mix(0.9, 1, out((T - c.start) / 0.12)); g.save(); g.translate(W / 2, H * 0.17); g.scale(s, s); let x = -total / 2
    c.words.forEach((w, i) => { text(g, w.text, x, 0, size, w === now ? YELLOW : T >= w.start ? '#fff' : '#cfd3d8', 'left'); x += widths[i] + gap }); g.restore()
  }
}

/** One beat: its own set, its own clock that starts at 0, its own camera moves. */
export class Beat {
  constructor(stage, index) {
    const { start, end } = stage.reel.beats[index]
    Object.assign(this, { stage, index, len: end - start, set: group(), all: group(), ticks: [], shots: [], marks: [], sounds: [], notes: [], placed: false, look: { ...stage.reel.world } })
    this.words = stage.reel.captions.flatMap((c) => c.words).filter((w) => w.start >= start - 0.05 && w.start < end - 0.05).map((w) => ({ ...w, start: Math.max(0, w.start - start), end: w.end - start }))
    this.all.add(this.set); reseed(index + 1); stage.build(index, this)
    this.sky = stage.sky(this.look.sky ?? 'dusk', this.look.tint)
    if (!this.shots.length) this.camera({}); this.shots.sort((a, b) => a.from - b.from); this.shots.forEach((s, i) => { s.until = Math.min(s.until, this.shots[i + 1]?.from ?? this.len) })
    this.set.traverse((o) => { const g = o.geometry; if (!g) return; const { min, max } = g.boundingBox ?? (g.computeBoundingBox(), g.boundingBox); if (Number.isNaN(min.x + min.y + min.z + max.x + max.y + max.z)) throw new Error('a shape got a size that is not a number, so it cannot be seen. Compare what you give to the K and P functions with the guide') })
    this.measureShots(); this.dress()
  }

  // --- what the agent uses ---
  /** Put things on the set. Gives back the first one. */
  add(...things) { const all = things.flat(3).filter((o) => o?.isObject3D); if (!all.length) throw new Error('b.add got nothing it can show'); this.set.add(...all); return all[0] }
  /** sky: dusk dawn day night storm space underwater studio; ground: grass sand soil road concrete tiles wood snow water floor none; far: trees hills city mountains none; tint: a colour for the sky */
  world(look) { Object.assign(this.look, look) }
  tick(f) { this.ticks.push(f) }
  /** The moment in this beat when a word of the caption is spoken. */
  when(word, after = 0) {
    const plain = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, ''), found = this.words.find((w) => w.start >= after && plain(w.text).startsWith(plain(word)))
    if (!found) this.notes.push(`b.when('${word}') found no such word, the words are: ${this.words.map((w) => w.text).join(' ')}`); return found?.start ?? this.len * 0.3
  }
  camera({ from = 0, until = this.len, on, side = 25, up = 12, fill = 0.95, turn = 12, push = 1.08, lift = 0, fov = 40, shake = 0, follow, ease = 'smooth', shift = [0, 0] }) {
    this.shots.push({ from, until, on: on === undefined ? null : [on].flat(), side, up, fill: Math.max(0.1, fill), turn, push: Math.max(0.2, push), lift, fov: clamp(fov, 12, 75), shake, follow, ease, shift })
  }
  sound(name, at = 0, { seconds = 0, level = 1, pan = 0 } = {}) { this.sounds.push({ name, at: clamp(at, 0, this.len), seconds, level: clamp(level, 0, 2), pan: clamp(pan, -1, 1) }) }

  // movement
  #home(o) { return (o.userData.home ??= { at: o.position.clone(), turn: o.rotation.clone(), size: o.scale.clone() }) }
  move(o, { to, from = 0, until = this.len, ease = 'smooth' }) { const h = this.#home(o), a = h.at.clone(), b = v3(to), first = !h.moved; h.at = b.clone(); h.moved = true; this.tick((t) => { if (t >= from || first) o.position.copy(a).lerp(b, eased(ease, (t - from) / (until - from))) }) }
  turn(o, { axis = 'y', angle = 90, from = 0, until = this.len, ease = 'smooth' }) { const a = this.#home(o).turn[axis]; this.#home(o).turn[axis] += angle * RAD; const first = !o.userData['turned' + axis]; o.userData['turned' + axis] = true; this.tick((t) => { if (t >= from || first) o.rotation[axis] = a + angle * RAD * eased(ease, (t - from) / (until - from)) }) }
  spin(o, { axis = 'y', speed = 90, from = 0, until = this.len } = {}) { const a = this.#home(o).turn[axis]; this.tick((t) => { o.rotation[axis] = a + speed * RAD * (clamp(t, from, until) - from) }) }
  swing(o, { axis = 'z', angle = 12, seconds = 1.6, from = 0, until = this.len } = {}) { const a = this.#home(o).turn[axis]; this.tick((t) => { o.rotation[axis] = a + (t >= from && t < until ? angle * RAD * Math.sin((t - from) / seconds * 2 * Math.PI) : 0) }) }
  grow(o, { from = 0, seconds = 0.45 } = {}) { const s = this.#home(o).size.clone(); this.tick((t) => { o.scale.copy(s).multiplyScalar(Math.max(1e-4, t < from ? 0 : bounce((t - from) / seconds))) }) }
  vanish(o, { from = 0, seconds = 0.3 } = {}) { const s = this.#home(o).size.clone(); this.tick((t) => { if (t >= from) o.scale.copy(s).multiplyScalar(Math.max(1e-4, 1 - out((t - from) / seconds))) }) }
  show(o, from = 0, until = this.len) { this.tick((t) => { o.visible = t >= from && t < until }) }
  shake(o, { from = 0, until = this.len, size = 0.02, speed = 34 } = {}) { const a = this.#home(o).at.clone(); this.tick((t) => { if (t >= from && t < until) { const q = size * Math.min(1, (until - t) * 6); o.position.set(a.x + Math.sin(t * speed) * q, a.y + Math.sin(t * speed * 1.3 + 1) * q * 0.4, a.z) } }) }
  /** Let a model move the way its maker made it: walk, fly, beat, turn. clip is a name or a number. */
  play(o, { clip = 0, speed = 1, from = 0, until = this.len + 1 } = {}) {
    const all = clipsOf(o), wanted = String(clip).toLowerCase(), found = typeof clip === 'number' ? all[clip] : all.find((c) => c.name.toLowerCase() === wanted) ?? all.find((c) => c.name.toLowerCase().includes(wanted))
    if (!found) return void this.notes.push(all.length ? `b.play found no clip '${clip}', only: ${all.map((c) => c.name).join(', ')}` : 'b.play got a thing that has no clips of its own')
    const pose = player(o, found); this.tick((t) => pose(Math.max(0, clamp(t, from, until) - from) * Math.abs(speed)))
  }
  /** Falls from a height and lands on its place with a small squash, dust and a thud. */
  drop(o, { from = 0, height, seconds = 0.45, sound = 'thud' } = {}) {
    const h = this.#home(o), a = h.at.clone(), s = h.size.clone(), size = new THREE.Box3().setFromObject(o).getSize(new THREE.Vector3()), far = height ?? Math.max(size.y * 2.2, 0.05), land = from + seconds
    this.tick((t) => { const p = clamp((t - from) / seconds); o.visible = t >= from; o.position.set(a.x, a.y + far * (1 - p * p), a.z); const q = t > land ? 0.16 * Math.exp(-9 * (t - land)) * Math.cos((t - land) * 26) : 0; o.scale.set(s.x * (1 + q * 0.4), s.y * (1 - q), s.z * (1 + q * 0.4)) })
    this.puff(a.toArray(), { at: land, size: Math.max(size.x, size.z) }); if (sound) this.sound(sound, land)
  }

  // things that flow. from and until say when
  #strength(from, until, soft = 0.35) { return (t) => span(t, from, from + soft) * (1 - span(t, until - soft, until)) }
  #size() { return (this.unit ??= () => this.shots.reduce((a, s) => Math.max(a, s.dist ?? 0), 0) || 5)() }
  /** Glowing dashes that run along curves [[x, y, z], ...]: force, heat, air, water, current. */
  flow(paths, { color = '#ff6a1a', count = 0, size = 0, speed = 0.5, from = 0, until = this.len + 1, bright = 2.4 } = {}) {
    const all = Array.isArray(paths[0][0]) ? paths : [paths], curves = all.map((p) => new THREE.CatmullRomCurve3(p.map(v3))), long = curves.reduce((a, c) => a + c.getLength(), 0) / curves.length, wide = Math.max(...all.map((p) => new THREE.Box3().setFromPoints(p.map(v3)).getSize(new THREE.Vector3()).length())), r = size || Math.min(long, wide * 1.2) * 0.011, n = count || curves.length * Math.round(12 * clamp(long / wide / 1.2, 1, 5)) // a coil is long, but not wide
    const shape = new THREE.CapsuleGeometry(r, r * 6, 3, 8); shape.rotateX(Math.PI / 2); const m = new THREE.InstancedMesh(shape, glow(color, bright, 0.95), n), o = new THREE.Object3D(), start = Array.from({ length: n }, (_, i) => ((i / curves.length | 0) + rnd(0, 0.6)) / Math.ceil(n / curves.length)), power = this.#strength(from, until)
    m.frustumCulled = false; this.all.add(m); this.tick((t) => { const s = power(t); m.visible = s > 0.01; if (!m.visible) return; m.material.opacity = 0.95 * s; const fit = size ? 1 : Math.min(1, this.#size() * 0.0085 / r); for (let i = 0; i < n; i++) { const c = curves[i % curves.length], p = (((start[i] + t * speed) % 1) + 1) % 1; c.getPointAt(p, o.position); o.lookAt(c.getTangentAt(p).multiplyScalar(Math.sign(speed) || 1).add(o.position)); o.scale.setScalar(Math.sin(p * Math.PI) ** 0.5 * s * fit + 1e-4); o.updateMatrix(); m.setMatrixAt(i, o.matrix) } m.instanceMatrix.needsUpdate = true })
    return m
  }
  /** A bright arrow that grows from one point to another: a push, a pull, a direction. */
  arrow(a, z, { color = '#ff5a1f', from = 0, until = this.len + 1, size = 0, bright = 1.7 } = {}) {
    const s = v3(a), e = v3(z), l = s.distanceTo(e), r = size || l * 0.045, m = glow(color, bright), up = new THREE.Vector3(0, 1, 0), moving = a?.isObject3D || z?.isObject3D, shaft = cylinder(r, 1, m), head = cylinder([0, r * 2.6], r * 5, m), g = group(shaft, head); shaft.castShadow = head.castShadow = false
    const aim = () => { g.position.copy(v3(a)); g.quaternion.setFromUnitVectors(up, v3(z).sub(g.position).normalize()) }; aim(); this.all.add(g)
    this.tick((t) => { if (moving) aim(); const p = out((t - from) / 0.35) * (1 - span(t, until - 0.2, until)), q = Math.max(1e-3, l * p * (1 + 0.04 * Math.sin(t * 9)) - r * 5); g.visible = p > 0.02; shaft.scale.set(1, q, 1); shaft.position.y = q / 2; head.position.y = q + r * 2.5; head.scale.setScalar(Math.min(1, p * 1.5)) }); return g
  }
  #soft() { return apart('soft', () => texture('soft', 64, (x, y) => { const v = 255 * smooth(1 - Math.hypot(x - 31.5, y - 31.5) / 31) ** 1.6; return [v, v, v] })) }
  #puffs(n, { color = '#fff', opacity = 0.5, add = false }, place) {
    const m = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ color, alphaMap: this.#soft(), transparent: true, opacity, depthWrite: false, blending: add ? THREE.AdditiveBlending : THREE.NormalBlending }), n), o = new THREE.Object3D(); m.frustumCulled = false; this.all.add(m)
    this.tick((t) => { let any = false; for (let i = 0; i < n; i++) { const [x, y, z, s] = place(i, t); any ||= s > 0; o.position.set(x, y, z); o.quaternion.copy(this.stage.camera.quaternion); o.scale.setScalar(Math.max(1e-5, s)); o.updateMatrix(); m.setMatrixAt(i, o.matrix) } m.visible = any; m.instanceMatrix.needsUpdate = true }); return m
  }
  #rise(at, n, { height, width, speed, from, until, grow = 1 }) { const still = v3(at), where = () => (at?.isObject3D ? v3(at) : still), d = Array.from({ length: n }, () => [rnd(), rnd(-1, 1), rnd(-1, 1), rnd(0.7, 1.3), rnd(0, 6)]), power = this.#strength(from, until, 0.5); return (i, t) => { const { x, y, z } = where(), [s, a, b, k, q] = d[i], p = (s + t * speed * k) % 1; return [x + a * width * (0.35 + p * 0.65) + Math.sin(t * 1.7 + q + p * 5) * width * 0.25, y + p * height * k, z + b * width * (0.35 + p * 0.65), width * (0.6 + p * 1.3) * grow * Math.sin(p * Math.PI) ** 0.7 * power(t)] } }
  /** Soft white steam that rises from a point. width and height in metres. */
  steam(at, { height = 0.4, width = 0.08, from = 0, until = this.len + 1, speed = 0.55, color = '#f4f8ff', opacity = 0.22 } = {}) { return this.#puffs(34, { color, opacity }, this.#rise(at, 34, { height, width, speed, from, until })) }
  smoke(at, { height = 2, width = 0.4, from = 0, until = this.len + 1, speed = 0.35, color = '#4a4c52', opacity = 0.35 } = {}) { return this.#puffs(40, { color, opacity }, this.#rise(at, 40, { height, width, speed, from, until })) }
  fire(at, { height = 0.6, width = 0.2, from = 0, until = this.len + 1, speed = 1.3 } = {}) { this.#puffs(26, { color: '#ff5a14', opacity: 0.5, add: true }, this.#rise(at, 26, { height, width, speed, from, until })); return this.#puffs(18, { color: '#ffc04a', opacity: 0.6, add: true }, this.#rise(at, 18, { height: height * 0.6, width: width * 0.55, speed, from, until })) }
  bubbles(at, { height = 0.2, width = 0.06, size = 0.006, count = 40, from = 0, until = this.len + 1, speed = 0.7 } = {}) { const [x, y, z] = v3(at).toArray(), d = Array.from({ length: count }, () => [rnd(), rnd(-1, 1), rnd(-1, 1), rnd(0.5, 1.2)]), m = many(ball(1, new THREE.MeshStandardMaterial({ color: '#dff4ff', transparent: true, opacity: 0.6, roughness: 0.05, depthWrite: false })), count, () => ({ at: [0, 0, 0], scale: 0 })), power = this.#strength(from, until); this.all.add(m); this.tick((t) => m.redo((i) => { const [s, a, b, k] = d[i], p = (s + t * speed * k) % 1; return { at: [x + a * width + Math.sin(t * 5 + i) * width * 0.08, y + p * height, z + b * width], scale: size * k * (0.5 + p) * power(t) * (p < 0.96 ? 1 : 0) } })); return m }
  /** One puff of dust at a moment, for a landing or a hit. */
  puff(at, { at: when = 0, size = 0.5, color = '#c4ae8d', opacity = 0.2 } = {}) {
    const [x, y, z] = v3(at).toArray(), d = Array.from({ length: 34 }, (_, i) => [i / 34 * 6.283 + rnd(-0.2, 0.2), rnd(0.55, 1.1), rnd(0.5, 1), rnd(0, 0.22)])
    const m = this.#puffs(34, { color, opacity }, (i, t) => { const p = (t - when) / 1.1, [a, r, s, h] = d[i]; return p <= 0 || p >= 1 ? [x, y, z, 0] : [x + Math.cos(a) * size * r * (0.35 + out(p) * 0.55), y + size * (0.04 + h * out(p)), z + Math.sin(a) * size * r * (0.35 + out(p) * 0.55), size * s * (0.25 + 0.5 * out(p))] })
    this.tick((t) => { m.material.opacity = opacity * clamp(1.15 - (t - when) / 1.1) }); return m
  }
  sparks(at, { from = 0, until = this.len, size = 0.3, count = 60, color = '#ffb347' } = {}) { const [x, y, z] = v3(at).toArray(), d = Array.from({ length: count }, () => [rnd(), rnd(0, 6.28), rnd(0.4, 1), rnd(0.5, 1.4)]), m = many(ball(1, glow(color, 3)), count, () => ({ at: [0, 0, 0], scale: 0 })); m.castShadow = false; this.all.add(m); this.tick((t) => m.redo((i) => { const [s, a, r, k] = d[i], p = (s + (t - from) * 1.6) % 1, live = t >= from && t < until; return { at: [x + Math.cos(a) * r * size * p, y + size * (k * p * 1.5 - 2.2 * p * p), z + Math.sin(a) * r * size * p], scale: live ? size * 0.018 * (1 - p) : 0 } })); return m }
  #fall(shape, { count = 900, from, until, speed, sway = 0, opacity }) {
    const m = new THREE.InstancedMesh(shape, new THREE.MeshBasicMaterial({ color: '#dcebff', transparent: true, opacity, depthWrite: false }), count), o = new THREE.Object3D(), d = Array.from({ length: count }, () => [rnd(-1, 1), rnd(), rnd(-1, 1), rnd(0.85, 1.25)]), power = this.#strength(from, until, 0.5); m.frustumCulled = false; this.all.add(m)
    this.tick((t) => { const s = power(t), a = this.#size() * 1.1; m.visible = s > 0.01; if (!m.visible) return; m.material.opacity = opacity * s; const c = this.stage.camera.position, q = this.target ?? new THREE.Vector3(); d.forEach((e, i) => { o.position.set((c.x + q.x) / 2 + e[0] * a + Math.sin(t * 2 + i) * sway * a, a * 1.4 * (1 - (e[1] + t * e[3] * speed) % 1), (c.z + q.z) / 2 + e[2] * a); o.scale.setScalar(o.position.distanceTo(c) < a * 0.3 ? 1e-5 : a / 6); o.updateMatrix(); m.setMatrixAt(i, o.matrix) }); m.instanceMatrix.needsUpdate = true })
  }
  rain({ from = 0, until = this.len + 1 } = {}) { this.#fall(new THREE.BoxGeometry(0.006, 0.22, 0.006), { count: 1000, from, until, speed: 1.5, opacity: 0.5 }) }
  snow({ from = 0, until = this.len + 1 } = {}) { this.#fall(new THREE.SphereGeometry(0.018, 6, 5), { count: 700, from, until, speed: 0.22, sway: 0.03, opacity: 0.9 }) }
  /** Thin white lines that race past: speed or wind. to is the direction [x, y, z]. */
  wind({ to = [1, 0, 0], from = 0, until = this.len + 1, count = 46, color = '#ffffff' } = {}) {
    const dir = v3(to).normalize(), m = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 0.006, 0.006), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.4, depthWrite: false }), count), o = new THREE.Object3D(), d = Array.from({ length: count }, () => [rnd(), rnd(-1, 1), rnd(-1, 1), rnd(0.6, 1.4)]), power = this.#strength(from, until), x = new THREE.Vector3(1, 0, 0); m.frustumCulled = false; this.all.add(m)
    this.tick((t) => { const s = power(t), a = this.#size() * 0.75, c = this.target ?? new THREE.Vector3(); m.visible = s > 0.01; if (!m.visible) return; m.material.opacity = 0.4 * s; d.forEach(([q, u, w, k], i) => { const p = (q + t * 0.9 * k) % 1; o.position.copy(dir).multiplyScalar((p - 0.5) * 2.4 * a).add(c).add(new THREE.Vector3(dir.x ? 0 : u, u * 0.7, dir.x ? w : 0).multiplyScalar(a)); o.quaternion.setFromUnitVectors(x, dir); o.scale.set(a * 0.3 * k * Math.sin(p * Math.PI) + 1e-4, a * 0.35, a * 0.35); o.updateMatrix(); m.setMatrixAt(i, o.matrix) }); m.instanceMatrix.needsUpdate = true })
  }

  // words and marks on the picture
  #mark(from, until, draw) { this.marks.push({ from, until, draw }) }
  /** A big number that counts up. spot: top bottom left right middle */
  number(value, unit = '', { from = 0, until = this.len, note = '', spot = 'top', decimals = Number.isInteger(value) ? 0 : 1, start = 0, color = '#fff', size = 190 } = {}) {
    this.#mark(from, until, (g, t) => { const p = out(t / 0.9), [x, y] = SPOTS[spot] ?? SPOTS.top, n = mix(start, value, p).toLocaleString('en-IN', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }), full = value.toLocaleString('en-IN', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
      const wide = (q, s) => { g.font = `700 ${s}px Poppins`; return g.measureText(q).width }, all = wide(full, size) + (unit ? wide(' ' + unit, size * 0.42) : 0), s = bounce(t / 0.35) * Math.min(1, (W - 120) / all), left = clamp(x - all * Math.min(1, (W - 120) / all) / 2, 60, W) - x
      g.translate(x, y); g.scale(s, s); const a = wide(n, size); text(g, n, left, 0, size, color, 'left'); if (unit) text(g, unit, left + a + size * 0.12, 0, size * 0.42, color, 'left'); if (note) text(g, note, left + all / 2, size * 0.48, size * 0.26, '#e8e8e8', 'center', 600) })
  }
  /** A name with a line to the thing it names. side: left right up down */
  label(words, at, { from = 0, until = this.len, side = 'right', color = YELLOW } = {}) {
    const [dx, dy] = { left: [-210, -120], right: [210, -120], up: [40, -230], down: [40, 210] }[side] ?? [210, -120]
    this.#mark(from, until, (g, t) => { const [x, y, ahead] = this.stage.screen(this.#point(at)); if (!ahead) return; const p = out(t / 0.4); g.font = '700 50px Poppins'; const half = g.measureText(words).width / 2 + 30, X = clamp(x + dx, half + 30, W - half - 30), Y = clamp(y + dy, H * TOP + 60, H * FOOT)
      stroke(g, '#fff', 4, () => { g.moveTo(x, y); g.lineTo(mix(x, X, p), mix(y, Y, p)) }); g.fillStyle = color; g.beginPath(); g.arc(x, y, 11, 0, 7); g.fill(); if (p > 0.7) text(g, words, X, Y + (dy < 0 ? -18 : 58), 50, '#fff') })
  }
  /** A measuring line between two points of the set. */
  measure(a, z, words, { from = 0, until = this.len, color = '#fff' } = {}) {
    this.#mark(from, until, (g, t) => { const p = out(t / 0.6), s = this.stage.screen(this.#point(a)), e = this.stage.screen(this.#point(z)), b = [mix(s[0], e[0], p), mix(s[1], e[1], p)], l = Math.hypot(b[0] - s[0], b[1] - s[1]) || 1; let n = [-(b[1] - s[1]) / l, (b[0] - s[0]) / l]; if (n[1] < -0.3 || (Math.abs(n[1]) <= 0.3 && n[0] < 0)) n = n.map((q) => -q)
      stroke(g, color, 5, () => { g.moveTo(s[0], s[1]); g.lineTo(b[0], b[1]); for (const q of [s, b]) { g.moveTo(q[0] - n[0] * 18, q[1] - n[1] * 18); g.lineTo(q[0] + n[0] * 18, q[1] + n[1] * 18) } })
      if (p > 0.6) { g.font = '700 52px Poppins'; const w = g.measureText(words).width / 2 + 20, X = (s[0] + e[0]) / 2 + n[0] * (w + 20), Y = (s[1] + e[1]) / 2 + n[1] * 66 + 16; text(g, words, clamp(X, w + 20, W - w - 20), clamp(Y, H * TOP + 50, H * FOOT), 52, color) } })
  }
  /** Short words that pop up, such as 'GALAT!' */
  title(words, { from = 0, until = this.len, spot = 'top', color = '#fff', size = 130 } = {}) { this.#mark(from, until, (g, t) => { const [, y] = SPOTS[spot] ?? SPOTS.top; g.font = `700 ${size}px Poppins`; const s = bounce(t / 0.3) * Math.min(1, (W - 120) / g.measureText(words).width); g.translate(W / 2, y); g.scale(s, s); text(g, words, 0, 0, size, color) }) }
  /** A big mark: 'cross' for wrong, 'tick' for right. */
  stamp(kind = 'cross', { from = 0, until = this.len, spot = 'middle', size = 300 } = {}) { this.#mark(from, until, (g, t) => { const [x, y] = SPOTS[spot] ?? SPOTS.middle, s = size * bounce(t / 0.3) / 2, p = out(t / 0.25); g.translate(x, y); if (kind === 'tick') stroke(g, '#35d36b', 42, () => { g.moveTo(-s * 0.8, 0); g.lineTo(-s * 0.2, s * 0.6 * p); g.lineTo(mix(-s * 0.2, s * 0.9, p), mix(s * 0.6, -s * 0.7, p)) }); else stroke(g, '#ff3b30', 42, () => { g.moveTo(-s * 0.7, -s * 0.7); g.lineTo(s * 0.7 * p, s * 0.7 * p); g.moveTo(s * 0.7, -s * 0.7); g.lineTo(-s * 0.7 * p, s * 0.7 * p) }) }) }

  // --- how it works ---
  #point(p) { return p?.isObject3D && !p.userData.spot ? new THREE.Box3().setFromObject(p).getCenter(new THREE.Vector3()) : v3(p) }
  bounds(things) {
    const b = new THREE.Box3(), q = new THREE.Box3()
    for (const o of things ?? [this.set]) {
      if (!o?.isObject3D) { b.expandByPoint(v3(o)); continue }
      if (o.userData.spot) { const r = o.userData.spot * o.getWorldScale(new THREE.Vector3()).x; b.union(q.setFromCenterAndSize(v3(o), new THREE.Vector3(r, r, r))); continue } // a place, and what is around it
      o.updateWorldMatrix(true, true)
      o.traverseVisible((m) => { if (!m.geometry) return; if (m.isInstancedMesh || m.isSkinnedMesh) { if (!m.boundingBox) { m.updateMatrixWorld(true); m.computeBoundingBox() } q.copy(m.boundingBox) } else { m.geometry.boundingBox ?? m.geometry.computeBoundingBox(); q.copy(m.geometry.boundingBox) } if (!q.isEmpty() && Number.isFinite(q.min.x + q.max.x)) b.union(q.applyMatrix4(m.matrixWorld)) })
    }
    return b
  }
  run(t) { for (const f of this.ticks) f(t, clamp(t / this.len)) }
  /** Work out where each camera has to stand, so that its subject fits the picture for the whole shot. */
  measureShots() {
    for (const s of this.shots) {
      const boxes = [0.02, 0.25, 0.5, 0.75, 0.98].map((p) => { const t = mix(s.from, s.until, p); this.run(t); return { t, box: this.bounds(s.on) } }).filter((q) => !q.box.isEmpty()); if (!boxes.length) boxes.push({ t: s.from, box: new THREE.Box3(v3([-1, 0, -1]), v3([1, 2, 1])) })
      const size = boxes.reduce((a, q) => a.max(q.box.getSize(new THREE.Vector3())), new THREE.Vector3()), whole = boxes.reduce((a, q) => a.union(q.box), new THREE.Box3()); let box
      if (s.follow === undefined) s.follow = whole.getSize(new THREE.Vector3()).length() > size.length() * 2
      if (s.follow) { s.path = boxes.map((q) => ({ t: q.t, at: q.box.getCenter(new THREE.Vector3()) })); box = new THREE.Box3().setFromCenterAndSize(new THREE.Vector3(), size) } else { box = whole; s.at = box.getCenter(new THREE.Vector3()) }
      s.size = Math.max(box.getSize(new THREE.Vector3()).length(), 1e-3); const tan = Math.tan(s.fov * RAD / 2), half = box.getSize(new THREE.Vector3()).multiplyScalar(0.5); s.dist = 0
      for (const p of [0, 0.5, 1]) { // the widest moment of the move decides
        const { d, x, y } = this.#axes(s, p), need = [-1, 1].flatMap((i) => [-1, 1].flatMap((j) => [-1, 1].map((k) => { const c = new THREE.Vector3(half.x * i, half.y * j, half.z * k); return c.dot(d) * (s.fill > 1.2 ? 0.3 : 1) + Math.max(Math.abs(c.dot(x)) / (tan * W / H * 0.94), Math.abs(c.dot(y)) / (tan * (FOOT - TOP))) / s.fill })))
        s.dist = Math.max(s.dist, Math.max(...need) * mix(1, s.push, p) / Math.max(1, s.push))
      }
    }
    this.size = this.shots[0].size
  }
  #axes(s, p) { const a = (s.side + s.turn * (p - 0.5)) * RAD, e = clamp(s.up + s.lift * p, -80, 89) * RAD, d = new THREE.Vector3(Math.sin(a) * Math.cos(e), Math.sin(e), Math.cos(a) * Math.cos(e)), x = new THREE.Vector3(Math.cos(a), 0, -Math.sin(a)); return { d, x, y: d.clone().cross(x) } }
  /** The ground, what lies on it, and what stands far behind the set. */
  dress() {
    const s = this.sky, kind = this.look.ground ?? s.ground, unit = clamp(this.size / 3, 0.02, 40), first = this.shots[0]; this.floor = kind !== 'none'
    if (this.floor) this.lay(kind, unit, Number.isFinite(this.look.cut) ? this.look.cut : null)
    if (kind === 'road') this.all.add(many(box(0.14, 0.004, 2.2, mat('paint', '#e9e6da'), undefined, undefined, 0), 60, (i) => ({ at: [0, 0.001, (i - 30) * 5] })))
    if (s.stars) { // points, because a star has no size
      const p = apart('stars', () => Array.from({ length: 1400 }, () => new THREE.Vector3(rnd(-1, 1), rnd(-1, 1), rnd(-1, 1)).normalize()).flatMap((q) => q.multiplyScalar(500).toArray())), g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3))
      this.stars = new THREE.Points(g, new THREE.PointsMaterial({ color: '#dfe8ff', size: 3.4 * this.stage.k, sizeAttenuation: false, fog: false, transparent: true, opacity: 0.85 })); this.stars.frustumCulled = false; this.all.add(this.stars)
    }
    const far = this.look.far ?? 'none'; if (far === 'none' || !this.floor) return
    this.run(0); const taken = this.bounds().expandByScalar(Math.max(2.5, this.size * 0.2)), back = first.side + 180, near = Math.max(12, this.size * 1.2)
    apart('far', () => {
      const spot = (r0, r1, wide = 75) => { for (let k = 0; k < 40; k++) { const a = (back + rnd(-wide, wide)) * RAD, r = mix(r0, r1, rnd() ** 0.7), x = Math.sin(a) * r, z = Math.cos(a) * r; if (x < taken.min.x || x > taken.max.x || z < taken.min.z || z > taken.max.z) return [x, z] } return [Math.sin(back * RAD) * r1, Math.cos(back * RAD) * r1] }
      if (far === 'trees' || far === 'hills') { this.all.add(trees(far === 'trees' ? 44 : 16, () => { const [x, z] = spot(near, near * 5); return [x, 0, z, rnd(3.6, 6.4) * Math.max(1, near / 40)] })); this.all.add(many(ball(1, mat('grass', '#3c4a34')), 9, (i) => { const a = (back + (i - 4) * 19 + rnd(-5, 5)) * RAD, r = near * 9; return { at: [Math.sin(a) * r, -r * 0.03, Math.cos(a) * r], scale: [r * 0.22, r * rnd(0.06, 0.13), r * 0.15] } })) }
      if (far === 'city') this.all.add(put(city(26, { from: near * 3.2, width: near * 11 }), null, [0, back + 180, 0]))
      if (far === 'mountains') this.all.add(...[-1, 0, 1].map((i) => { const a = (back + i * 34) * RAD, r = near * 7; return put(mountain({ h: r * 0.32, w: r * 0.9 }), [Math.sin(a) * r, -r * 0.01, Math.cos(a) * r], [0, i * 90, 0]) }))
    })
  }
  /** The ground reaches the horizon. cut opens it along z, so that a camera in front sees what is underneath. */
  lay(kind, unit, cut) {
    const s = this.sky, g = GROUNDS[kind], wide = unit * 700, end = cut ?? wide / 2, tile = unit * 4, m = g ? new THREE.MeshLambertMaterial({ map: terrain(...g.slice(0, 3)).clone() }) : new THREE.MeshStandardMaterial({ color: new THREE.Color(s.low).multiplyScalar(0.62), roughness: 0.55 })
    if (m.map) { m.map.repeat.set(wide / tile, wide / tile); m.map.needsUpdate = true }
    // small cells near the set and large ones far away: over one huge square the depth is too rough, and the ground hides a road that lies on it
    const flat = new THREE.PlaneGeometry(wide, wide, 48, 48), p = flat.attributes.position, uv = flat.attributes.uv, near = (q) => Math.sign(q) * Math.abs(q) ** 4
    for (let i = 0; i < p.count; i++) { const x = near(p.getX(i) / wide * 2) / 2, y = cut === null ? near(p.getY(i) / wide * 2) / 2 : (p.getY(i) / wide + 0.5) ** 4 - 0.5; p.setXY(i, x * wide, y * wide); uv.setXY(i, x + 0.5, y + 0.5) }
    const plane = solid(flat, m, [0, -0.0015 * unit, end - wide / 2], [-90, 0, 0]); plane.castShadow = false; this.all.add(plane)
    const eye = this.shots.map((q) => { const a = this.#axes(q, 0.5); return (q.at ?? q.path[0].at).clone().addScaledVector(a.d, q.dist) }), taken = this.bounds().expandByScalar(0.02 * unit), mid = this.shots[0].at ?? this.shots[0].path[0].at
    const free = (R) => { for (let k = 0; k < 12; k++) { const a = rnd(0, 6.283), d = R * Math.sqrt(rnd()), x = mid.x + Math.cos(a) * d, z = mid.z + Math.sin(a) * d; if (z < end - 0.03 * unit && (x < taken.min.x || x > taken.max.x || z < taken.min.z || z > taken.max.z) && eye.every((e) => Math.hypot(e.x - x, e.z - z) > 0.9 * unit)) return [x, z] } return null }
    const strew = (shape, count, one) => { const spots = Array.from({ length: count }, () => free(unit * 6.5)).filter(Boolean); if (spots.length) { const o = many(shape, spots.length, (i) => one(spots[i], i)); o.castShadow = false; this.all.add(o) } }
    if (g?.[3] === 'blades') apart('blades', () => { const tones = ['#6f8d3f', '#566f30', '#83904a', '#4a6230'], h = clamp(unit * 0.11, 0.012, 0.32); strew(cone(0.055, 1, mat('leaf', '#fff', { side: THREE.DoubleSide }), [0, 0, 0]), 5200, ([x, z], i) => ({ at: [x, h * 0.4, z], turn: [rnd(-24, 24), rnd(0, 360), rnd(-24, 24)], scale: [h * 0.9, h * rnd(0.5, 1.25), h * 0.5], color: tones[i % 4] })) })
    if (g?.[3] === 'pebbles') apart('pebbles', () => strew(rock('stone', { detail: 0 }), 900, ([x, z], i) => ({ at: [x, 0, z], turn: [rnd(0, 360), rnd(0, 360), 0], scale: unit * 0.075 * rnd(0.2, 1) ** 1.6, color: [g[1], g[2], '#8d857b'][i % 3] })))
    if (cut === null) return
    // the face of the cut: a strip for each layer, then soil with stones in it, darker and darker
    const deep = unit * 9, hard = ['road', 'concrete', 'tiles'].includes(kind), layers = hard ? [[g[0], g[2], 0.12], ['gravel', '#958c81', 0.2]] : kind === 'grass' ? [['soil', '#3a2a1e', 0.13]] : []; let y = 0
    for (const [look, color, h] of layers) { const o = solid(new THREE.BoxGeometry(wide / 2, h * unit, 0.05 * unit), new THREE.MeshLambertMaterial({ map: terrain(look, color, color).clone() }), [mid.x, y - h * unit / 2, cut - 0.014 * unit]); o.material.map.repeat.set(wide / 2 / tile, h / 4); o.castShadow = false; this.all.add(o); y -= h * unit }
    const face = new THREE.PlaneGeometry(wide / 2, deep, 1, 12), shade = []; for (let i = 0; i < face.attributes.position.count; i++) { const q = mix(0.14, 1, smooth(0.5 + face.attributes.position.getY(i) / deep) ** 1.5); shade.push(q, q, q) } face.setAttribute('color', new THREE.Float32BufferAttribute(shade, 3))
    const earth = new THREE.MeshLambertMaterial({ map: terrain('soil', kind === 'sand' ? '#a9824f' : '#7a5338', kind === 'sand' ? '#8a683d' : '#553a29').clone(), vertexColors: true }); earth.map.repeat.set(wide / 2 / tile, deep / tile); this.all.add(solid(face, earth, [mid.x, y - deep / 2, cut]))
    apart('buried', () => this.all.add(many(rock('stone', { detail: 1 }), 130, (i) => ({ at: [mid.x + rnd(-5, 5) * unit, y - rnd(0.05, 3.4) * unit, cut - 0.02 * unit], turn: [rnd(0, 360), rnd(0, 360), 0], scale: unit * rnd(0.03, 0.17), color: ['#7d6a58', '#94806b', '#5f5044'][i % 3] }))))
  }
  draw(t) {
    const st = this.stage, cam = st.camera, s = this.shots.findLast((q) => t >= q.from - 1e-6) ?? this.shots[0], raw = clamp((t - s.from) / (s.until - s.from || 1)), p = s.ease === 'linear' ? raw : s.ease === 'out' ? out(raw) : mix(raw, smooth(raw), 0.6)
    const { d, x, y } = this.#axes(s, p), tan = Math.tan(s.fov * RAD / 2), dist = s.dist * Math.max(1, s.push) / mix(1, s.push, p) * mix(1.06, 1, out((t - s.from) / 0.35)); let at = s.at
    if (s.follow) { const i = Math.max(1, s.path.findIndex((q) => q.t >= t)), k = s.path[i] && t < s.path.at(-1).t ? i : s.path.length - 1, a = s.path[Math.max(0, k - 1)], b = s.path[k]; at = a.at.clone().lerp(b.at, b.t > a.t ? (t - a.t) / (b.t - a.t) : 0) }
    this.target = at; const mid = 1 - (TOP + FOOT), look = at.clone().addScaledVector(y, (-mid - s.shift[1]) * tan * dist).addScaledVector(x, -s.shift[0] * tan * W / H * dist), eye = look.clone().addScaledVector(d, dist)
    const sway = dist * 0.0035, jolt = s.shake * dist * 0.02 * Math.exp(-3 * (t - s.from)); eye.x += Math.sin(t * 1.3) * sway + Math.sin(t * 47) * jolt; eye.y += Math.sin(t * 1.7 + 1) * sway + Math.sin(t * 53) * jolt
    if (this.floor) eye.y = Math.max(eye.y, dist * 0.025)
    cam.fov = s.fov; cam.near = dist * 0.02; cam.far = Math.max(900, dist * 60); cam.position.copy(eye); cam.updateProjectionMatrix(); cam.lookAt(look); cam.updateMatrixWorld()
    const sky = this.sky, key = (this.shots[0].side + 48) * RAD, area = Math.max(s.size * 1.25, dist * 0.55); st.scene.fog.density = Math.min(0.03, 0.072 / dist) * (sky.mist ?? 1)
    st.sun.intensity = sky.power; st.sun.target.position.copy(at); st.sun.position.copy(at).add(new THREE.Vector3(Math.sin(key) * 0.74, 0.72, Math.cos(key) * 0.74).multiplyScalar(area * 3)); st.rim.position.copy(at).add(new THREE.Vector3(-Math.sin(key), 0.6, -Math.cos(key)).multiplyScalar(area)); st.rim.target.position.copy(at)
    const c = st.sun.shadow.camera; if (c.right !== area) { Object.assign(c, { left: -area, right: area, top: area, bottom: -area, near: area * 0.1, far: area * 7 }); c.updateProjectionMatrix(); st.sun.shadow.normalBias = area * 0.0035 }
    if (this.stars) this.stars.position.copy(eye)
    this.t = t; this.shot = s; this.run(t); st.gl.render(st.scene, cam)
  }
  overlay(g) { for (const m of this.marks) if (this.t >= m.from && this.t < m.until) { g.save(); g.globalAlpha = clamp((m.until - this.t) / 0.15) * clamp((this.t - m.from) / 0.08); m.draw(g, this.t - m.from); g.restore() } }
  /** What a careful eye would notice about the current frame, in words for the agent. */
  inspect() {
    const box = this.bounds(this.shot.on), out = []; if (box.isEmpty()) return ['the camera looks at something that is not visible']
    const pts = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => this.stage.screen([i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z])), xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1]), l = Math.min(...xs), r = Math.max(...xs), t = Math.min(...ys), b = Math.max(...ys)
    const area = Math.max(1, (r - l) * (b - t)), seen = Math.max(0, Math.min(r, W) - Math.max(l, 0)) * Math.max(0, Math.min(b, H) - Math.max(t, 0)); if (seen / (W * H) < 0.05) out.push(`the subject covers only ${(seen / (W * H) * 100).toFixed(1)}% of the picture`); if (this.shot.fill <= 1.1 && seen / area < 0.6) out.push(`${Math.round(100 - seen / area * 100)}% of the subject is outside the picture`)
    const eye = this.stage.camera.position, mid = box.getCenter(new THREE.Vector3()), ray = new THREE.Raycaster(eye, mid.clone().sub(eye).normalize(), this.stage.camera.near, eye.distanceTo(mid)), mine = new Set(); for (const o of this.shot.on ?? [this.set]) (o?.userData?.spot ? o.parent : o)?.traverse?.((q) => mine.add(q))
    const hit = ray.intersectObject(this.set, true).find((h) => h.object.visible && !h.object.material?.transparent); if (hit && this.shot.on?.some((o) => o?.isObject3D) && !mine.has(hit.object)) out.push('something else stands between the camera and the subject')
    if (box.containsPoint(eye)) out.push('the camera is inside the subject'); return out
  }
}
const SPOTS = { top: [W / 2, 620], bottom: [W / 2, 1560], left: [290, 900], right: [790, 900], middle: [W / 2, 1020] }
const eased = (kind, p) => { p = clamp(p); return kind === 'linear' ? p : kind === 'out' ? out(p) : kind === 'in' ? p * p : kind === 'bounce' ? bounce(p) : smooth(p) }
export function text(g, s, x, y, size, color = '#fff', align = 'center', weight = 700) { g.font = `${weight} ${size}px Poppins`; g.textAlign = align; g.lineJoin = 'round'; g.strokeStyle = 'rgba(0,0,0,.75)'; g.lineWidth = size * 0.17; g.strokeText(s, x, y); g.fillStyle = color; g.fillText(s, x, y) }
export function stroke(g, color, width, path) { for (const [c, w] of [['rgba(0,0,0,.6)', width + 5], [color, width]]) { g.beginPath(); path(); g.strokeStyle = c; g.lineWidth = w; g.lineCap = g.lineJoin = 'round'; g.stroke() } }
