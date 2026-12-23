b.world({ sky: 'dusk', ground: 'grass', far: 'hills' })
b.add(P.track(24))
const wheels = b.add(K.put(P.model('wheelset'), [0, 0.54, -5]))
b.move(wheels, { to: [0, 0.54, 3], until: 1.3, ease: 'out' }); b.turn(wheels.pair, { axis: 'x', angle: 900, until: 1.3, ease: 'out' })
const t = b.when('haathi') - 0.3
const elephants = [-0.55, 0.55].map((x, i) => { const e = b.add(K.put(P.model('elephant-64bc', { height: 1.1 }), [x, 1.68, 3], [0, x * 60, 0])); b.drop(e, { from: t + i * 0.25 }); return e })
b.camera({ on: [[-0.2, 0.5, 2.6], [1.4, 1.7, 3.4]], until: t, side: 38, up: 7, fill: 1.15, turn: -14, fov: 48 })
b.camera({ on: [wheels, ...elephants], from: t, side: 24, up: 4, fill: 1.25, push: 1.2, shake: 0.5, fov: 46 })
b.number(11, 'ton', { from: b.when('kareeb'), until: t, note: 'ek pahiye par', spot: 'bottom' })
