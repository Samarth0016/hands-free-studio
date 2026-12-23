b.world({ sky: 'dusk', ground: 'grass', far: 'hills' })
b.add(P.track(24))
// two wheels on an axle, turned from their outline
const steel = K.mat('steel', '#7c838b'), outline = [[0.07, -0.09], [0.1, -0.09], [0.12, -0.03], [0.4, -0.045], [0.5, -0.065], [0.505, 0.045], [0.53, 0.055], [0.53, 0.082], [0.43, 0.085], [0.12, 0.05], [0.07, 0.1]]
const pair = K.group([-0.87, 0.87].map((x) => K.lathe(outline, steel, [x, 0, 0], [0, 0, x > 0 ? 90 : -90])), K.cylinder(0.08, 1.7, K.mat('iron'), [0, 0, 0], [0, 0, 90]))
const wheels = b.add(K.group(pair)); wheels.position.set(0, 1.07, -5)
b.move(wheels, { to: [0, 1.07, 3], until: 1.3, ease: 'out' }); b.turn(pair, { axis: 'x', angle: 900, until: 1.3, ease: 'out' })
const t = b.when('haathi') - 0.3
const elephants = [-0.55, 0.55].map((x, i) => { const e = b.add(K.put(P.elephant(), [x, 1.68, 3], [0, x * 60, 0], 0.4)); b.drop(e, { from: t + i * 0.25 }); return e })
b.camera({ on: [[-0.2, 0.5, 2.6], [1.4, 1.7, 3.4]], until: t, side: 38, up: 7, fill: 1.15, turn: -14, fov: 48 })
b.camera({ on: [wheels, ...elephants], from: t, side: 24, up: 4, fill: 1.25, push: 1.2, shake: 0.5, fov: 46 })
b.number(11, 'ton', { from: b.when('kareeb'), until: t, note: 'ek pahiye par', spot: 'bottom' })
