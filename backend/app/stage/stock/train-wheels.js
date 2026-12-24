// train wheels / wheelset / railway wheel / train wheel: a pair of railway wheels on one axle, with the sloping tread and the flange on the inside. On P.track its y is 0.54. `.pair` rolls around x
const steel = K.mat('steel', '#858c94'), shine = K.mat('chrome', '#d9dee4'), dark = K.mat('iron', '#4a4e55')
const web = [[0.09, -0.1], [0.135, -0.1], [0.155, -0.04], [0.38, -0.03], [0.425, -0.068], [0.499, -0.068], [0.505, 0.04], [0.512, 0.047], [0.532, 0.056], [0.532, 0.08], [0.516, 0.088], [0.425, 0.088], [0.38, 0.045], [0.155, 0.06], [0.135, 0.11], [0.09, 0.11]]
const wheel = (x) => K.put(K.group(K.lathe(web, steel), K.lathe([[0.5, -0.066], [0.5065, 0.04], [0.5135, 0.047]], shine), K.ring(0.27, 0.006, dark, [0, -0.034, 0], [90, 0, 0])), [x, 0, 0], [0, 0, x > 0 ? 90 : -90])
const axle = [K.cylinder(0.08, 1.5, dark, [0, 0, 0], [0, 0, 90]), ...[-1, 1].map((s) => K.cylinder([0.092, 0.092], 0.3, steel, [s * 0.86, 0, 0], [0, 0, 90])), ...[-1, 1].map((s) => K.cylinder(0.065, 0.24, shine, [s * 1.12, 0, 0], [0, 0, 90]))]
const pair = K.put(K.group(wheel(-0.87), wheel(0.87), axle), [0, 0.532, 0]), all = K.group(pair)
all.pair = pair; return all
