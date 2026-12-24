// Runs inside the headless browser. ?mode=check sends a few stills of each beat, ?mode=film sends every frame of one beat, ?mode=portrait sends a picture of each model.
import * as K from './kit.js'
import { learn, load, model, portrait, spot, whereBroken } from './models.js'
import * as P from './props.js'
import { Stage } from './stage.js'

const query = new URLSearchParams(location.search), wanted = (query.get('beats') ?? '').split(',').map(Number), width = Number(query.get('width'))
const send = (path, body) => fetch(path, { method: 'POST', body })
const tell = (path, data) => send(path, JSON.stringify(data))
const picture = (canvas, quality) => new Promise((done) => canvas.toBlob(done, 'image/jpeg', quality))
const base64 = (blob) => new Promise((done) => { const r = new FileReader(); r.onload = () => done(r.result.split(',')[1]); r.readAsDataURL(blob) })
Math.random = () => K.rnd() // the same picture every time

const explain = (e) => { const [, thing, line] = /(?:beats|made)\/([\w-]+)\.js[^:]*:(\d+)/.exec(e.stack ?? '') ?? []; return { error: `${isNaN(thing ?? 0) ? `in the code of '${thing}': ` : ''}${e.name ?? 'Error'}: ${e.message ?? e}`, line: Number(line ?? 0) } }

/** The ready-made things, marked, so that a set of bare shapes can be told from one with a real thing in it. */
const things = Object.fromEntries(Object.entries({ ...P, model }).map(([name, make]) => [name, (...a) => { const o = make(...a); o.userData.made = name; return o }]))
/** Which models a scene has used, and how. */
let used = {}
things.spot = spot
things.model = ((get) => (id, how = {}) => { const o = get(id, how); used[id] = { ...used[id], ...how }; return o })(things.model)
/** What a set lacks, whatever it shows. */
function lacks(beat) {
  const out = []; let shapes = 0, made = false; beat.set.traverse((o) => { shapes += o.isMesh ? 1 : 0; made ||= 'made' in o.userData })
  if (!beat.ticks.length && !beat.marks.length) out.push('nothing on the set moves or changes, only the camera does')
  if (!made && shapes < 4) out.push(`the whole set is ${shapes} bare shape${shapes === 1 ? '' : 's'}, which looks cheap. Build the thing from the parts that people know it by`)
  return out
}

try {
  await Promise.all(['700 20px Poppins', '600 20px Poppins'].map((f) => document.fonts.load(f)))
  await learn(); const kit = [K, things, K.THREE]
  const reel = await (await fetch('reel.json')).json(), code = {}, failed = {}
  for (const i of wanted) try { code[i] = (await import(`./beats/${i}.js`)).default } catch (e) { failed[i] = e instanceof SyntaxError ? { error: `SyntaxError: ${e.message}`, ...(await whereBroken(`./beats/${i}.js`)) } : explain(e) }
  for (const i of wanted) if (code[i]) await load(code[i].toString(), kit)
  const stage = new Stage({ width, reel, build: (i, beat) => code[i](beat, K, things, K.THREE) })

  if (query.get('mode') === 'portrait') {
    for (const id of query.get('models').split(',')) {
      await tell('begin', { id }); const found = { id }
      try { K.reseed(1); await load(`'${id}'`, kit); const { canvas, ...about } = portrait(id, stage, width); Object.assign(found, about, { image: await base64(await picture(canvas, 0.86)) }) } catch (e) { found.error = explain(e).error }
      await tell('found', found)
    }
  } else if (query.get('mode') === 'check') {
    for (const i of wanted) {
      await tell('begin', { beat: i }); const { start, end } = reel.beats[i], found = { beat: i, stills: [], notes: [], sounds: [], used: {}, ...failed[i] }
      if (!failed[i]) try {
        used = found.used; const beat = stage.beat(i); found.notes = [...beat.notes, ...lacks(beat)]; found.sounds = beat.sounds; const begun = performance.now(); let shots = 0
        const times = [...new Set([0.1, 0.5, 0.92].map((p) => p * beat.len).concat(beat.shots.slice(1).map((s) => (s.from + s.until) / 2)))].sort((a, b) => a - b).slice(0, 5)
        for (const t of times) { const canvas = stage.frame(start + Math.min(t, end - start - 0.01), i); shots++; const g = stage.small.getContext('2d'), d = g.getImageData(0, 0, stage.small.width, stage.small.height).data; let light = 0; for (let k = 0; k < d.length; k += 4) light += d[k] + d[k + 1] + d[k + 2]; found.stills.push({ t: Number(t.toFixed(2)), notes: beat.inspect(), light: light / d.length / 191.25 * 1.0, image: await base64(await picture(canvas, 0.82)) }) }
        found.ms = Math.round((performance.now() - begun) / shots); found.triangles = stage.gl.info.render.triangles
      } catch (e) { stage.beats[i] = undefined; Object.assign(found, explain(e)) }
      await tell('found', found)
    }
  } else {
    if (failed[wanted[0]]) throw new Error(failed[wanted[0]].error)
    const [a, b] = [Number(query.get('from')), Number(query.get('to'))]
    for (let f = a; f < b; f++) await send('frame', await picture(stage.frame((f + 0.5) / 30, wanted[0]), 0.95))
  }
  await tell('done', {})
} catch (e) { await tell('broken', explain(e)) }
