// kadhai cut open / oil and water / splashing oil / inside hot oil: an iron kadhai with hot oil cut in half, open towards +z, 0.32 m wide. `.oil` is the golden oil (surface at y = 0.075), `.drops` are water drops that have sunk to its bottom. Clip 'burst': the drops turn into steam bubbles, swell and throw up the oil
const iron = K.mat('iron', '#2f3136'), gold = K.mat('water', '#e0a02a', { roughness: 0.08 }), wet = K.mat('water', '#58b7f0', { roughness: 0.1 })
const pot = K.group(K.half([[0.001, 0], [0.04, 0.002], [0.09, 0.022], [0.13, 0.06], [0.155, 0.105], [0.161, 0.108], [0.151, 0.108], [0.126, 0.064], [0.087, 0.028], [0.04, 0.008], [0.001, 0.007]], iron, K.mat('paint', '#8d929a')), [-1, 1].map((s) => K.put(K.group(K.ring(0.032, 0.0055, iron), K.box(0.012, 0.014, 0.04, iron, [-0.026 * s, 0, 0])), [s * 0.178, 0.1, -0.04], [90, 0, s * 12])))
const oil = K.half([[0.001, 0.0075], [0.04, 0.0085], [0.0868, 0.0285], [0.1255, 0.0645], [0.131, 0.075], [0.001, 0.075]], gold, gold), spots = [[-0.052, 0.017], [-0.016, 0.0125], [0.024, 0.0135], [0.061, 0.021]]
const drops = K.many(K.solid(new THREE.SphereGeometry(1, 20, 14), wet), 4, (i) => ({ at: [...spots[i], 0.002], scale: [0.0085, 0.0055, 0.006] })), steam = K.many(K.solid(new THREE.SphereGeometry(1, 24, 16), K.mat('ceramic', '#f4fbff')), 4, () => ({ at: [0, 0, 0], scale: 0 }))
const fly = Array.from({ length: 70 }, (_, i) => [i % 4, K.rnd(-0.55, 0.55), K.rnd(0.6, 1), K.rnd(0.0016, 0.0042), K.rnd(0, 0.18)]), splash = K.many(K.solid(new THREE.SphereGeometry(1, 10, 8), gold), fly.length, () => ({ at: [0, 0, 0], scale: 0 }))
const burst = (p) => {
  drops.redo((i) => ({ at: [...spots[i], 0.002], scale: [0.0085, 0.0055, 0.006].map((s) => s * (1 - K.smooth(p / 0.3))) }))
  steam.redo((i) => { const q = K.clamp((p - 0.08 - i * 0.03) / 0.42), [x, y] = spots[i]; return { at: [x, K.mix(y, 0.066, q * q), 0.004], scale: q >= 1 ? 0 : 0.004 + 0.02 * q } })
  splash.redo((i) => { const [k, side, up, r, late] = fly[i], q = K.clamp((p - 0.46 - k * 0.03 - late * 0.4) / 0.5); return { at: [spots[k][0] + side * q * 0.24, 0.072 + up * (q * 0.95 - q * q) * 0.75, 0.004 + side * side * 0.04], scale: q <= 0 || q >= 1 ? 0 : r } })
}
const all = K.group(pot, oil, drops, steam, splash); all.moves = { burst: { seconds: 1.6, at: burst } }; Object.assign(all, { oil, drops }); return all
