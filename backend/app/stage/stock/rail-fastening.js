// rail fastening / rail clip / railway sleeper / rail piece / steel rail: a cut piece of rail held on its concrete sleeper by two spring clips, with the rubber pad between them. `.rail`, `.pad`, `.clips` and `.sleeper` can be lifted apart
const half = [[0.075, 0], [0.075, 0.011], [0.032, 0.024], [0.01, 0.044], [0.0085, 0.122], [0.015, 0.136], [0.036, 0.143], [0.037, 0.162], [0.03, 0.17], [0.014, 0.1725]], profile = [...half, ...half.map(([x, y]) => [-x, y]).reverse()]
const rail = K.group(K.slab(profile, 0.66, K.mat('rust', '#7a5a48'), [0, 0.212, 0]), [-1, 1].map((s) => K.slab(profile, 0.004, K.mat('chrome', '#c5ccd4'), [0, 0.212, s * 0.331])), K.box(0.062, 0.003, 0.66, K.mat('chrome'), [0, 0.3855, 0], undefined, 0))
const sleeper = K.group(K.slab([[-0.52, 0], [0.52, 0], [0.52, 0.16], [0.24, 0.2], [-0.24, 0.2], [-0.52, 0.16]], 0.27, K.mat('concrete', '#bdb8ae'), [0, 0, 0], undefined, 0.012), [-1, 1].map((s) => K.box(0.035, 0.06, 0.1, K.mat('iron', '#3a3d42'), [s * 0.112, 0.225, 0])))
const pad = K.box(0.17, 0.011, 0.24, K.mat('rubber', '#15161a'), [0, 0.2065, 0], undefined, 0.002)
const clip = (s) => K.pipe([[0.112, 0.232, -0.075], [0.112, 0.234, 0.05], [0.13, 0.25, 0.092], [0.105, 0.272, 0.1], [0.078, 0.262, 0.06], [0.058, 0.238, 0.02], [0.056, 0.236, -0.05], [0.085, 0.262, -0.09], [0.13, 0.27, -0.06], [0.152, 0.246, 0], [0.15, 0.236, 0.045]].map(([x, y, z]) => [s * x, y, z]), 0.0095, K.mat('paint', '#e0672a'))
const clips = K.group(clip(-1), clip(1)), all = K.group(sleeper, pad, rail, clips)
Object.assign(all, { rail, pad, clips, sleeper }); return all
