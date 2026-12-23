b.world({ sky: 'studio', ground: 'floor', tint: '#4a7fb5' })
const at = Array.from({ length: 60 }, (_, i) => [(i % 5 - 2) * 0.32, 0.17 + (i / 15 | 0) * 0.27, ((i / 5 | 0) % 3 - 1) * 0.3]), tones = ['#c2b8a8', '#a99f92', '#d3cabc'], fall = b.when('phisal') - 0.4
const place = (i, p) => { const [x, y, z] = at[i], go = p * p * (1 + y * 2.4), side = x < 0 || (x === 0 && i % 2) ? -1 : 1; return { at: [x + side * go, Math.max(0.17, y * (1 - p * 2)), z + (i % 3 - 1) * go * 0.4], turn: [0, 0, -side * go * 150], scale: 0.36, color: tones[i % 3] } }
const balls = b.add(K.many(K.rock('stone', { round: true }), 60, (i) => place(i, 0)))
b.tick((t) => balls.redo((i) => place(i, K.clamp((t - fall) / 1.2))))
const sleeper = b.add(K.box(2, 0.18, 0.7, K.mat('concrete'), [0, 1.26, 0])); b.move(sleeper, { to: [0, 0.4, 0], from: fall, until: fall + 0.7, ease: 'in' })
b.camera({ on: [[-1, 0, -0.5], [1, 1.4, 0.5]], side: 18, up: 7, fill: 1.3, turn: 20, fov: 46 }); b.sound('crumble', fall); b.sound('thud', fall + 0.7)
