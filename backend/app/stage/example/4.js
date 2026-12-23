b.world({ sky: 'dusk', ground: 'grass', far: 'trees', cut: 4 })
b.add(K.put(P.track(20), [0, 0, -6])); const sleeper = b.when('sleeper')
b.add(K.box(2.74, 0.2, 0.25, K.mat('concrete'), [0, 0.28, 4.05]))
// the weight comes down on both rails and spreads through the sleeper and the stones into the ground
for (const x of [-0.87, 0.87]) b.arrow([x, 2, 4], [x, 0.62, 4], { from: 0, until: sleeper + 0.4 })
b.flow([-0.87, 0.87].flatMap((x) => [-0.7, 0, 0.7].map((q) => [[x, 0.6, 4.2], [x + q * 0.5, 0.3, 4.25], [x + q * 1.1, -0.2, 4.25], [x + q * 1.6, -1, 4.25]])), { from: sleeper, speed: 0.6 })
b.label('sleeper', [0.2, 0.3, 4.2], { from: sleeper, side: 'up' })
b.camera({ on: [[-1.5, -0.7, 4], [1.5, 1.2, 4]], side: 14, up: 10, fill: 1.15, turn: 16, push: 1.15, fov: 48 })
b.sound('hum', 0, { seconds: b.len })
