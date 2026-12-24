# The stage

You film the reel with code. The stage is a 3D world in Three.js with its own toolbox. For every beat of the script you write the body of one
JavaScript function:

    function (b, K, P, THREE) { ...your code... }

`b` is the beat, `K` makes materials and solid shapes, `P` holds real 3D models and ready-made things, `THREE` is Three.js itself for the rare case that nothing else fits.

- Each beat is a set of its own. Nothing carries over from one beat to the next, so add what you need again.
- Its clock starts at 0 and ends at `b.len` seconds.
- Units are metres, y is up, the ground is y = 0. Colours are texts like '#c23b2e'. Every turn is in degrees. A point is `[x, y, z]`.
- The code runs once and sets everything up. Movement comes from the calls below, which are functions of time. There are no timers, no
  `requestAnimationFrame`, no `document`, no imports, no loading of files.
- Take things in this order: a real model of this reel or of the starter set if one truly shows it, then a ready-made thing, and only then build it yourself.
- Captions, the names of the channel and the series and the progress bar are drawn for you, in the top fifth of the picture and at the bottom edge. Never add subtitles, and keep faces and everything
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
- `b.play(model, { clip: 'walk', speed: 1, from, until })` lets a model move the way its maker made it: walk, fly, beat, turn, open. Only models that can move can do it. It
  walks on the spot, so add a `b.move` if it has to get somewhere. What starts at `from` stands still before.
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
- `K.half([[r, y], ...], m, '#e8784a', at, turn)` is a round body cut in half, open towards +z, with the cut edge in a colour of its own. Unlike in `K.lathe` the outline goes
  all around the wall, up the outside and down the inside: `K.half([[0.3, 0], [0.3, 1], [0.27, 1], [0.27, 0.03], [0, 0.03], [0, 0]], 'steel')` is an open pot.
- `K.sweep([[side, up], ...], [[x, y, z], ...], m)` pulls an outline along a line: rails, kerbs, road markings, gutters. For a line towards +z, `side` is towards +x.
- `K.loft([[z, y, w, h], ...], m, at, turn)` a soft body along z through oval slices, from back to front: animals, muscles, fruits, boats, drops.
- `K.sign('TEXT', { w: 1 })` is a board with words.
- `K.group(a, b, ...)` makes one thing of several. `K.put(thing, at, turn, scale)` places it and gives it back.
- `K.many(shape, count, (i) => ({ at, turn, scale, color }))` makes hundreds of copies of one single shape cheaply. Its `.redo((i) => ({ ... }))` inside `b.tick` moves
  them. Use it for grains, drops, molecules, stones, bricks.
- `K.cutaway(thing, 'z', 0)` opens a thing up: everything in front of z = 0 goes away, so that a camera at `side: 0` to 40 looks inside. Call it once the thing is in place, and
  don't move the thing afterwards. Put what is inside separately, not cut.
- `K.xray(thing, { color, opacity: 0.14 })` turns a thing into a glowing ghost, so that what is inside it shows: a body around its lungs, a car around its engine. Make a second
  copy for that, and change from the solid one to the ghost with `b.show`.
- `K.paint(thing, K.mat('gold'))` gives a whole thing another material, for example a model that came without colours.
- Numbers: `K.rnd(a, b)` random but the same in every frame, `K.mix(a, b, p)`, `K.clamp(x, 0, 1)`, `K.smooth(p)`, `K.span(t, a, b)` 0 before a and 1 after b.

## The starter set: always there

`P.model('rail-switch')` puts one of these on the set. They come in their real size, stand on y = 0 with their middle at x = z = 0 and face +z, unless it says otherwise, so they
need no size and no turn, and places given for them, such as [0, 0.86, -0.2], are places on the set. What the eye can't see without help, such as a cell or DNA, is about 1 m large. To place one, `K.put(P.model('car'), [2, 0, -1], [0, 40, 0])`.
What is written like `.this` is a part that can be moved, shown, labelled and looked at on its own: `b.turn(gate.arm, { axis: 'z', angle: 78 })`, `b.label('chain', coach.chain)`.
Some are lists, `house.jets[0]`, and what is called a line is for `b.flow`: `b.flow(fridge.loop.hot, { color: '#ff5a2a' })`. If you move or turn the thing, its lines stay behind.
What it can do is a clip: `b.play(points, { clip: 'switch', from: 1.2 })`, and `points.moves.switch.at(1)` puts it into its last position at once. The ones with a star move in
some way, `b.play(tiger)`.

{{starter}}

## P.model: the models of this reel

`P.model('elephant-64bc', { height: 3 })` puts a real model on the set. The models that were found for your reel are listed below with pictures, some of them from the starter set.
They look far better than anything made of simple shapes, so look there first, and give the hero of the reel the best of them.

- Choose by the picture. Take a model only if it really is that thing and looks right, and take models that fit each other: no cartoon next to a lifelike one. Leave out what
  shows a character from a film or a game, a brand, a god, a real person or a naked body. If none is good, use a ready-made thing or build it.
- Unless it is from the starter set, say its real size in metres with one of `height`, `width` (along x), `length` (along z) or `size` (its longest side), and the turn that it
  needs. It stands on y = 0 with its middle at x = z = 0.
- A model that isn't from the starter set has to be turned until it faces +z. The first picture is taken from +z and the second from +x, so if you see its face in the first picture it is right as it is. If you see its back there: `turn: 180`.
  If its face is in the second picture: `turn: -90`. If its back is there: `turn: 90`. If it lies on its side or stands on its nose, turn it around x or z: `turn: [-90, 0, 0]`.
- `P.spot(model, 'front' or 'right', x, y)` is a place on it, told by where you see it in one of its two pictures: x from 0 (left) to 1 (right), y from 0 (top) to 1 (bottom). The ear of an
  elephant could be `const ear = P.spot(elephant, 'right', 0.3, 0.35)`. Put the model on the set first, then use the place wherever a thing or a point is asked for: `b.label('kaan', ear)`,
  `b.camera({ on: ear })` for a close-up, `b.arrow([2, 3, 1], ear)`, `b.flow([[0, 1, 0], ear])`, `b.steam(ear, {})`. It moves with the model, and `ear.add(thing)` fastens something to it.
- Call `P.model` once for every copy that you need. A model is hollow, so after a `K.cutaway` you have to put in what is inside.

## Things you build yourself

Build what is neither a model nor ready-made once, in `built`: a name such as `hand-pump`, and the body of a

    function (K, P, THREE) { ...your code... return thing }

Then every beat gets it with `P.model('hand-pump')`, like a model, but in its own size. Build it in real metres and facing +z, out of the parts that people know it by, and don't
use `b` in it. It may use other models with `P.model`. Put a name on every part that has to move, `const g = K.group(body, handle); g.handle = handle; return g` (any name but `up` and `layers`), and move it in a
scene with `b.turn(pump.handle, { axis: 'x', angle: 40 })`. If several parts move together, give it a clip that is a function of how far it is, from 0 to 1:
`g.moves = { pump: { seconds: 1.2, loop: true, at: (p) => { handle.rotation.x = 0.7 * Math.sin(p * 6.283) } } }`, and play it with `b.play(pump, { clip: 'pump' })`.
Good things are kept for later reels. What only one beat needs, and what is just a shape or two, belongs into the beat itself.

## P: ready-made things

Simple shapes in real sizes, for what no model shows and for things that need their own colour, number or setting. They stand on y = 0 with their middle at x = z = 0 and face +z, unless it says otherwise. Use them as they are, and build only what is missing.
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

That reel had a model `elephant-64bc`, and its director built a `wheelset`.

{{example}}
