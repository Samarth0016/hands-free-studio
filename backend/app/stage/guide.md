# The stage

You film the reel with code. The stage is a 3D world in Three.js with its own toolbox. For every beat of the script you write the body of one
JavaScript function:

    function (b, K, P, THREE) { ...your code... }

`b` is the beat, `K` makes materials and solid shapes, `P` holds ready-made things, `THREE` is Three.js itself for the rare case that nothing else fits.

- Each beat is a set of its own. Nothing carries over from one beat to the next, so add what you need again.
- Its clock starts at 0 and ends at `b.len` seconds.
- Units are metres, y is up, the ground is y = 0. Colours are texts like '#c23b2e'. Every turn is in degrees. A point is `[x, y, z]`.
- The code runs once and sets everything up. Movement comes from the calls below, which are functions of time. There are no timers, no
  `requestAnimationFrame`, no `document`, no imports, no loading of files.
- Captions, the channel's name and the progress bar are drawn for you, in the top fifth of the picture and at the bottom edge. Never add subtitles, and keep faces and everything
  that matters below the top fifth.

## The picture is tall: 1080 x 1920

Tall and narrow things fill it best. For something wide, come closer and show a part of it, or look along it from the front, so that it runs into the
depth. The thing that the narrator talks about should fill most of the width. A tiny thing in an empty world is the most common mistake.

## b: the beat

World
- `b.world({ sky, ground, far, tint })`. sky: `dusk dawn day night storm space underwater studio`. ground: `grass sand soil gravel road concrete tiles wood
  snow water floor none`. far, what stands on the horizon: `trees hills city mountains none`. Outdoors use a sky with a far. For a cutaway, a small object, or
  anything that needs explaining, use `sky: 'studio', ground: 'floor', tint: '#6f8fc4'` with a tint of your choice. For things that float use `ground: 'none'`.
- Add `cut: 2` to open the ground along z = 2: a camera at `side` 0 to 30 then sees the layers of soil below. What lies underground has to reach a little
  in front of that plane, for example a pipe at z = 2.1 and y = -1, or a pipe along z that ends there. Point the camera at z = 2 and at both sides of y = 0.
- `b.add(thing, ...)` puts things on the set and gives the first one back.

Camera
- `b.camera({ on, side, up, fill, turn, push, fov, from, until, follow, shake })`. You never place the camera yourself, you say what it should show:
  - `on`: the thing or a list of things and points to look at, for example `on: [stones, plank]` or `on: [[-1, 0, 0], [1, 2, 0]]`. Left out, it is everything.
  - `side`: degrees around the subject. 0 looks at its front (from +z), 90 at its right side (from +x), 180 at its back. 20 to 40 looks best for most things.
  - `up`: degrees above the ground. 5 is low and dramatic, 12 is normal, 35 looks down, 80 is a map, -10 looks up at something that hangs.
  - `fill`: how much of the picture the subject takes. 0.9 is all of it with some air, 1.4 cuts into it, 2.5 is a close-up. Big things look best at 1.2 to 1.6.
  - `fov`: 40 is normal, 50 to 58 is wide and makes near things huge, good for vehicles, tracks and buildings, 25 is a flat close-up.
  - `turn`: degrees the camera travels around the subject during the shot, for example 14 or -20. `push`: 1.2 moves in, 0.85 moves out.
  - `from`, `until`: seconds. Several calls give several shots, cut hard: `b.camera({ on: pot, until: 1.6 }); b.camera({ on: valve, from: 1.6, fill: 1.2 })`.
  - `follow: true` keeps a moving subject in the picture. `shake: 0.5` for an impact.

Time
- `b.when('word')` is the moment when that word of the shown text is spoken. `b.when('paani', 2)` looks for it after second 2. Tie every event to a word.
- `b.tick((t, p) => { ... })` runs for every frame, t in seconds, p from 0 to 1 over the beat. Use it only when the calls below can't do it. The picture
  has to depend on t alone, so never add something up from frame to frame.

Movement of things. from and until are seconds, ease is `smooth linear in out bounce`
- `b.move(thing, { to: [x, y, z], from, until, ease })`, `b.turn(thing, { axis: 'y', angle: 90, from, until, ease })`, `b.spin(thing, { axis: 'y', speed: 90 })`
  in degrees a second, `b.swing(thing, { axis: 'z', angle: 12, seconds: 1.6 })`, `b.shake(thing, { from, until, size: 0.02 })`
- `b.grow(thing, { from })` pops up, `b.vanish(thing, { from })`, `b.show(thing, from, until)`, `b.drop(thing, { from, height })` falls onto its place with a thud.

What the eye can't see otherwise. This is what explains
- `b.flow([[x, y, z], ...], { color, from, until, speed })` lets glowing dashes run along a line, or along several when you give a list of lines. Use it for
  force (orange), heat (red), cold or water (blue), air (white), current (yellow).
- `b.arrow(from, to, { color, from, until })` for one push or pull. Its first two values are points.
- `b.steam([x, y, z], { height, width })`, `b.smoke(...)`, `b.fire(...)`, `b.bubbles([x, y, z], { height, width, size, count })`, `b.sparks([x, y, z], { size })`,
  `b.puff([x, y, z], { at, size })`, `b.rain({})`, `b.snow({})`, `b.wind({ to: [1, 0, 0] })`. The sizes are in metres, so fit them to the thing.

Words and numbers on the picture. At most one at a time, short, in Latin script
- `b.number(121, '°C', { from, until, note: 'cooker ke andar', spot: 'top' })` counts up. spot: `top bottom left right middle`.
- `b.label('sleeper', thingOrPoint, { from, until, side: 'right' })` names a part, with a line to it. side: `left right up down`.
- `b.measure([x, y, z], [x, y, z], '27 mm', { from })`, `b.stamp('cross' or 'tick', { from, until, spot })`, `b.title('GALAT!', { from, until, spot })`

Sound
- `b.sound(name, at, { seconds, level })`: {{sounds}}. Give seconds for a lasting sound such as rain. Two or three in a beat are enough.
  A cut has a whoosh of its own, and `b.drop` a thud.

## K: materials and shapes

- `K.mat(look, colour)` with one of these looks: {{looks}}. Leave the colour out for the natural one. `K.glass('#bfe4f5', 0.3)`, `K.glow('#ff6a1a', 2)` for things
  that shine by themselves.
- Shapes, all with `material, at, turn` at the end, `at` being the middle of the shape: `K.box(w, h, d, m, at, turn)`, `K.ball(r, m, at, [sx, sy, sz])`,
  `K.cylinder(r, h, m, at, turn)` upright, or `[top, bottom]` as r for a taper, `K.cone(r, h, m, at, turn)`, `K.ring(r, thickness, m, at, turn)` stands like a wheel
  that faces +z, `K.disc(r, m, at, turn)`, `K.sheet(w, h, m, at, turn)`, `K.capsule(r, h, m, at, turn)`.
- `K.bar([x, y, z], [x, y, z], r, m)` between two points, `K.pipe([[x, y, z], ...], r, m)` a soft tube through points, `K.lathe([[r, y], ...], m, at)` a round body from
  its outline: bottles, bowls, domes, valves. `K.slab([[x, y], ...], depth, m, at, turn)` a flat outline with a thickness along z. `K.rock('stone')` about 1 m.
- `K.loft([[z, y, w, h], ...], m, at, turn)` a soft body along z through oval slices, from back to front: animals, muscles, fruits, boats, drops.
- `K.sign('TEXT', { w: 1 })` is a board with words.
- `K.group(a, b, ...)` makes one thing of several. `K.put(thing, at, turn, scale)` places it and gives it back.
- `K.many(shape, count, (i) => ({ at, turn, scale, color }))` makes hundreds of copies of one single shape cheaply. Its `.redo((i) => ({ ... }))` inside `b.tick` moves
  them. Use it for grains, drops, molecules, stones, bricks.
- `K.cutaway(thing, 'z', 0)` opens a thing up: everything in front of z = 0 goes away, so that a camera at `side: 0` to 40 looks inside. Call it once the thing is in place, and
  don't move the thing afterwards. Put what is inside separately, not cut.
- Numbers: `K.rnd(a, b)` random but the same in every frame, `K.mix(a, b, p)`, `K.clamp(x, 0, 1)`, `K.smooth(p)`, `K.span(t, a, b)` 0 before a and 1 after b.

## P: ready-made things

Real sizes. They stand on y = 0 with their middle at x = z = 0 and face +z, unless it says otherwise. Use them as they are, and build only what is missing.
To show a small thing, don't enlarge it: point the camera at it, and it fills the picture.

{{things}}

## What makes a beat good

1. It shows the reason, not only the thing. If the narrator says that pressure pushes from all sides, we see arrows push from all sides.
2. One idea in one picture. Two or three things, well placed, beat ten.
3. Something changes while the words are said: it falls, opens, fills, bends, breaks, heats up. Tie it to its word with `b.when`.
4. The first beat stops the thumb: close, unusual, already moving in its first frame.
5. Neighbouring beats look different: near and far, inside and outside, high and low, dark and bright.
6. Sizes are honest, and contact is real: things stand on what carries them, nothing floats or cuts through something else.
7. Comparisons beat numbers. Two elephants on one wheel say more than "11 tons".

## Example: why there are stones under railway tracks

{{example}}
