b.world({ sky: 'dusk', ground: 'grass', far: 'trees' })
b.add(P.track(40))
b.camera({ on: [[0.2, 0.2, 0], [1.3, 0.6, 1.2]], side: 40, up: 13, fill: 1.5, turn: -16, push: 1.3, fov: 50 })
b.sound('stones', 0); b.sound('wind', 0, { seconds: b.len })
