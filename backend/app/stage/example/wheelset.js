// two wheels on an axle, turned from their outline
const steel = K.mat('steel', '#7c838b'), outline = [[0.07, -0.09], [0.1, -0.09], [0.12, -0.03], [0.4, -0.045], [0.5, -0.065], [0.505, 0.045], [0.53, 0.055], [0.53, 0.082], [0.43, 0.085], [0.12, 0.05], [0.07, 0.1]]
const pair = K.group([-0.87, 0.87].map((x) => K.lathe(outline, steel, [x, 0, 0], [0, 0, x > 0 ? 90 : -90])), K.cylinder(0.08, 1.7, K.mat('iron'), [0, 0, 0], [0, 0, 90]))
const all = K.group(pair); all.pair = pair; return all
