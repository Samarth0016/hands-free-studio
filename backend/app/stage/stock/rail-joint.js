// rail joint / rail gap / expansion joint: two rails with the gap that they need in summer, joined by a bolted steel plate, on wooden sleepers. The rails run along x. `.left` and `.right` can slide along x to open or close the gap of 14 mm
const half = [[0.075, 0], [0.075, 0.011], [0.032, 0.024], [0.01, 0.044], [0.0085, 0.122], [0.015, 0.136], [0.036, 0.143], [0.037, 0.162], [0.03, 0.17], [0.014, 0.1725]], profile = [...half, ...half.map(([x, y]) => [-x, y]).reverse()]
const side = (s) => K.group(K.slab(profile, 1.2, K.mat('rust', '#7a5a48'), [s * 0.607, 0.2, 0], [0, 90, 0]), K.slab(profile, 0.004, K.mat('chrome', '#cdd4dc'), [s * 0.0085, 0.2, 0], [0, 90, 0]), K.box(1.2, 0.003, 0.062, K.mat('chrome'), [s * 0.607, 0.3735, 0], undefined, 0))
const bolt = (x) => K.group(K.cylinder(0.017, 0.022, K.mat('iron'), [x, 0.27, 0.042], [90, 0, 0], 6), K.cylinder(0.009, 0.05, K.mat('steel'), [x, 0.27, 0.05], [90, 0, 0]))
const plate = K.group([-1, 1].map((s) => K.box(0.56, 0.082, 0.018, K.mat('iron', '#50463f'), [0, 0.268, s * 0.02])), [-0.21, -0.08, 0.08, 0.21].map(bolt))
const sleepers = [-0.95, -0.36, 0.36, 0.95].map((x) => K.group(K.box(0.24, 0.17, 1.1, K.mat('wood', '#6b5442'), [x, 0.1, 0]), K.box(0.2, 0.014, 0.3, K.mat('iron'), [x, 0.19, 0]), [-1, 1].map((s) => K.cylinder(0.012, 0.03, K.mat('iron'), [x + s * 0.05, 0.21, s * 0.095]))))
const left = side(-1), right = side(1), all = K.group(sleepers, left, right, plate)
Object.assign(all, { left, right, plate }); return all
