b.world({ sky: 'storm', ground: 'grass', far: 'trees', cut: 4 })
b.add(K.put(P.track(20), [0, 0, -6])); b.rain({}); const mud = b.when('Sirf')
// rain runs down between the stones and out at the sides
b.flow([-1.7, -1.1, -0.5, 0.5, 1.1, 1.7].map((x) => [[x, 1.6, 4.1], [x, 0.4, 4.15], [x * 1.15, 0.16, 4.2], [Math.sign(x) * 2.4, 0.05, 4.2], [Math.sign(x) * 3.3, 0.03, 4.2]]), { color: '#1a6cff', from: b.when('Paani'), until: mud + 0.3 })
b.camera({ on: [[-0.2, 0, 3.8], [2.4, 0.9, 4]], until: mud, side: 24, up: 9, fill: 1.2, turn: -14, fov: 48 })
// without stones the sleepers lie in mud, and the rail sinks
b.add(K.box(4.4, 0.16, 12, K.mat('soil', '#5a4230'), [40, 0, -2.02]))
const bare = b.add(K.group(K.many(K.box(2.7, 0.2, 0.25, K.mat('concrete')), 16, (i) => ({ at: [40, 0.14, 3.6 - i * 0.6] })), [39.13, 40.87].map((x) => K.box(0.08, 0.17, 10, K.mat('rust'), [x, 0.32, -1]))))
b.move(bare, { to: [0, -0.13, 0], from: mud + 0.4 }); b.shake(bare, { from: b.when('dhans'), size: 0.02 })
b.camera({ on: [[38.7, -0.2, 2.5], [41.3, 0.6, 3.9]], from: mud, side: 20, up: 14, fill: 1.2, push: 1.2, fov: 48 })
b.sound('rain', 0, { seconds: b.len }); b.sound('water', b.when('Paani'), { seconds: 2 }); b.sound('crumble', b.when('dhans'))
