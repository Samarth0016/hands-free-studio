// cone wheels / conical train wheels: the trick that steers a train, with the slope of the wheels drawn much too strong on purpose, on two bits of rail. `.pair` rolls around x, move it along x to see which wheel runs on its larger part
const steel = K.mat('steel', '#a9b1ba'), shine = K.mat('chrome', '#ff9d3c', { roughness: 0.3 }), dark = K.mat('iron', '#4a4e55')
const half = [[0.075, 0], [0.075, 0.011], [0.032, 0.024], [0.01, 0.044], [0.0085, 0.122], [0.015, 0.136], [0.036, 0.143], [0.037, 0.162], [0.03, 0.17], [0.014, 0.1725]], rail = [...half, ...half.map(([x, y]) => [-x, y]).reverse()]
const wheel = (x) => K.put(K.group(K.lathe([[0.09, -0.16], [0.36, -0.16], [0.4, -0.15], [0.52, 0.13], [0.6, 0.15], [0.6, 0.19], [0.36, 0.19], [0.09, 0.12]], steel), K.lathe([[0.4015, -0.15], [0.5215, 0.13]], shine)), [x, 0, 0], [0, 0, x > 0 ? 90 : -90])
const pair = K.put(K.group(wheel(-0.87), wheel(0.87), K.cylinder(0.08, 1.7, dark, [0, 0, 0], [0, 0, 90])), [0, 0.63, 0])
const all = K.group(pair, [-0.88, 0.88].map((x) => [K.slab(rail, 2.2, K.mat('rust'), [x, 0, 0]), K.box(0.06, 0.003, 2.2, K.mat('chrome'), [x, 0.1735, 0], undefined, 0)]))
all.pair = pair; return all
