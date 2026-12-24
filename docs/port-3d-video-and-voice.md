# Build the 3D video and narration pipeline

Implement this brief in my project. Start by tracing the existing path from script to exported MP4. Reuse working components and keep the current stack where it supports the requirements below. Use Hands-Free Studio as the reference implementation if its source is available. The goal is a vertical explainer with actual 3D geometry, a continuous Hindi narrator, and visual events and captions synchronized to the words in the recorded audio.

```text
Script beats → full narration → word timestamps → shared timeline
                                                       ↓
                         Three.js scene code → preview → repair
                                                       ↓
                         fixed-time frame renders → FFmpeg → MP4
```

## 1. Give every script beat a spoken line, a caption line, and an action

Each beat has three fields. Keep the spoken and captioned content equivalent and in the same order. The spoken line uses Devanagari, with numbers, units, and borrowed English words spelled as the narrator should pronounce them. The display line uses Roman Hindi and can show digits. The picture describes the model and the physical change the camera must show.

```json
{
  "line": "भारी गोला नीचे गिरता है।",
  "display": "Bhaari gola neeche girta hai.",
  "picture": "A steel ball drops into a shallow cradle. The oblique camera shows the gap closing and the scale of the objects."
}
```

For the reference Hindi short, plan 6–9 beats and roughly 35 seconds. The reference validator allows 85–135 spoken words total and at most 26 per beat. Use one visual idea per beat. Write for a narrator who can say each line comfortably in one breath. Use punctuation to guide questions, emphasis, and pauses. Have an editorial pass confirm that the visuals explain the cause, and that comparisons and technical terms in the script are accurate.

## 2. Record one continuous narration and measure its timing

1. Join the approved spoken lines with newlines and make a single text-to-speech request. Hands-Free Studio uses the Gemini voice `Charon` with the style `lively, curious Hindi explainer, fast and conversational`. Continuity comes from giving the voice model the whole reel at once and asking it to speak the script verbatim. Use a supported speech model and voice for the provider configured in the target environment.
2. Decode the narration to PCM and validate that it contains usable speech. Keep the selected narration, speaker/model, and word timings as build artifacts. Recompute downstream timing and scene renders whenever the script or accepted recording changes.
3. Get word starts and ends for the actual accepted recording. If the provider returns reliable timings for that audio, verify and use them. The reference builds a second reading with Piper (`hi_IN-pratham-medium`) and uses its phoneme alignments to establish reference word boundaries. It resamples both recordings to 16 kHz, compares their acoustic features in 10 ms steps using dynamic time warping, and transfers the reference boundaries onto the main recording. The second reading serves as the timing reference. Gemini supplies the audible primary track.
4. Check the reading against the script. In Hands-Free Studio, per-line acoustic distance and unusual pace are heuristics for detecting a cut, repeat, or deviation. Listen to a new voice/model before shipping and spot-check difficult pronunciations and words at scene changes. If a take fails, retry or use a fallback, then align the audio that will actually be exported. The reference tries configured Gemini speech models and falls back to Piper on the CPU. For that fallback, Piper reads beat by beat with a short gap and uses punctuation to shape pauses and pitch. The current reference also needs the Piper model available for alignment when Gemini succeeds.
5. Trim excess leading and trailing silence and shift timestamps by the same amount. The reference aims for about 120 ms before the first word and 700 ms after the last. Persist the clean narration separately so timing can be checked before final audio processing.

Voice quality has three separate checks. Listen for pronunciation, natural phrasing, and consistent delivery. Compare the transcript with the script for dropped or repeated phrases. Play back the video to verify that the captions and the physical action land on the right words. Automatic alignment is an estimate of when the words occur, so include human listening in the acceptance test.

## 3. Use narration as the timeline for every layer

- Store a single timeline with `duration`, `beats: [{start, end}]`, and `captions: [{start, end, words: [{text, start, end}]}]`. These times are global seconds. Each scene uses local time `globalTime - beat.start`.
- Cut to the next scene near its first word. The reference tries to give it 120 ms of lead, limited by the end of the preceding speech and the start of the next word before quantization. Round cut boundaries and the timeline end to the 30 fps frame grid. Derive each clip’s frame count from its two global frame indices.
- Map spoken word intervals to display tokens. Account for several spoken words becoming one printed number, and for Roman Hindi spelling variations. Draw short caption groups, typically two or three words. Highlight the active word as audio plays. Keep the top fifth of the frame clear of important parts of the 3D subject because the reference stage puts captions there.
- Use the same aligned timeline for animation and timed effects. For example, `b.when('girta')` finds the local time for the Roman caption word `girta`. The reference accepts normalized prefix matches and an optional minimum time to select a later occurrence. A missing match generates a preview warning and a default timestamp. Treat that warning as a defect to fix before export.

## 4. Build and direct an actual 3D scene for each beat

The Director receives the stage API, the beat duration, timed display words, the script’s visual intention, and a small working reference. Have it return structured scene records such as `{"scenes":[{"beat":1,"idea":"…","code":"…"}]}`. Require one nonempty JavaScript body for each 1-based beat on the first pass. The renderer wraps it as `export default function (b, K, P, THREE) { ... }`. The timeline and frame renderer use zero-based indices internally in the reference.

- `b` defines the world, adds objects, frames the camera, and schedules movement. `K` makes materials and geometry, including beveled boxes, cylinders, tubes, solids from outlines, and instance batches. `P` supplies reusable 3D props like track, trains, and wheels. `THREE` gives access to additional geometry when needed. Reuse meshes and materials and use `K.many` for large groups of repeated objects.
- Use a perspective camera, real mesh geometry on all relevant sides, material roughness and metalness, lighting, shadows, and visible contact with a surface. The reference stage sets up the key, rim, and fill lights, environment reflections, fog, ACES tone mapping, and a subtle glow/vignette before drawing captions. Geometry, camera angle, and lighting establish depth together. Keep a consistent sense of scale. Three.js uses meters by convention in this stage, with `y` up and the floor at `y = 0`.
- Frame the main object close enough to read on a phone. Use a three-quarter view to reveal depth. An orbit or a push can show different faces and make nearer surfaces shift relative to the background. Animate the thing the narrator describes as well as the camera. Vary shot size and angle across beats. Use cutaways, moving arrows, or flowing lines to show how the mechanism works. Give a longer beat a clear change or a purposeful second shot.
- Treat each beat as a new set. Build geometry once per scene and calculate animation from its local timestamp. Custom `b.tick((t, p) => { ... })` functions must compute positions and other properties from `t`. Incrementing a position on each draw makes the result depend on frame order and breaks retries or parallel rendering. Keep the toolkit, fonts, and assets available locally. The rendering worker needs isolated execution, limited filesystem and network access, and a timeout for generated code.

Use this small scene body as a smoke test with the sample beat above or a fixture with a `girta` word timestamp. It uses the reference stage API.

```js
b.world({ sky: 'studio', ground: 'floor', tint: '#4a7fb5' })
const base = b.add(K.box(1.55, 0.12, 0.85, K.mat('concrete'), [0, 0.06, 0]))
const paint = K.mat('paint', '#d78a35')
b.add(K.box(0.12, 0.24, 0.75, paint, [-0.46, 0.24, 0]))
b.add(K.box(0.12, 0.24, 0.75, paint, [0.46, 0.24, 0]))
const ball = b.add(K.ball(0.23, K.mat('steel'), [0, 1.16, 0]))
const release = Math.min(b.when('girta'), Math.max(0, b.len - 0.48))
b.move(ball, { to: [0, 0.35, 0], from: release, until: release + 0.42, ease: 'in' })
b.camera({ on: [ball, base], side: 32, up: 18, fill: 1.15, turn: 23, push: 1.12 })
```

The ball lands with its bottom at `y = 0.12`, the top of the slab. That visible contact, the change in relative position during the camera move, and the shadow and highlights are quick ways to verify the renderer is giving you depth. For a production scene whose action starts too late, adjust the script or shot timing so it can finish clearly on screen.

## 5. Render previews, fix scenes, then render every frame

1. Run each scene in headless Chromium with working WebGL 2. The reference tries Linux/Mesa software rendering and falls back to Chromium’s SwiftShader. Check for a WebGL context before running a full job. A basic CPU path is enough for this architecture, with throughput dependent on scene complexity and hardware.
2. Render actual previews with the same stage used for export. Hands-Free Studio checks at 405 px wide, near 10%, 50%, and 92% of each beat, plus additional shot samples up to five stills total. Check for JS errors, black/white frames, an off-screen or occluded subject, bad scale, missing timing words, and slow rendering. Send the stills, timing, and errors back to the Director. Render fixed scenes again and retain working takes. In the reference, a few failed scenes can be absorbed by adjacent scenes, and more than one-third failing triggers a retry. For the smoke test, require every planned scene to pass so missing 3D coverage is visible early.
3. Render at 1080 × 1920, 30 fps. For frame index `f`, the reference samples the center of the frame at `(f + 0.5) / 30`, then translates to beat-local time. Export the composited canvas, including the WebGL picture and the overlays, for every frame. Send the frames to FFmpeg to encode silent clips. Preserve clip order when rendering in parallel, check rendered frame counts, and retain previously verified clips when their inputs match.
4. Mix the narration to the same timeline. Keep it centered and easy to hear with gentle compression and EQ. The reference uses a 70 Hz high-pass, a small cut around 220 Hz, a slight presence boost around 3.4 kHz, and compression. It ducks background layers under speech and applies two-pass loudness normalization targeting −14 LUFS and a −1.2 dBTP ceiling. Start with the voice track alone for the first export. If approved background audio is part of the project, add it after sync works and repeat the listening check.
5. Join the video clips and mux the soundtrack. Export an MP4 with H.264, `yuv420p`, AAC, and `+faststart`. The reference uses 48 kHz stereo for the final audio and 192 kbps AAC. Verify with `ffprobe` that both streams exist, the video is 1080 × 1920 at 30 fps, and their durations agree with the timeline. The reference rejects any stream or container duration that differs from the expected length by over 0.25 seconds.

## 6. Prove it works in the real export path

- Export the smoke test first. Check stills before, during, and after the fall. The subject changes position in 3D, the camera reveals its depth, and the ball lands on the slab. Compare the same timestamps in the previews and in the downloaded MP4. If the previews work and the MP4 looks flat or static, trace the export input and confirm it receives those rendered frames in order. If the previews already look flat, inspect the scene for meshes with depth, a perspective camera, lighting, and object motion. If previews are black, start with WebGL 2 and the renderer logs.
- Export a short two-beat example with narration, then try a full reel. Check the cut, highlighted words, visual action, pronunciation, and continuity using the exported file. If the sync drifts, check timestamp units, changes to narration duration after alignment, and whether the export uses its real frame rate. If only one effect is late, inspect the word match and whether the code receives global or beat-local time.
- Return the MP4, at least three preview frames, and the timeline JSON from the same run. Include the codec, resolution, frame rate, duration, and which voice actually ran. Report any failed scene, timing warning, or voice fallback. Keep the first successful export local so publishing is independent of the technical test.

## Reference files in Hands-Free Studio

| File | What to look at |
| --- | --- |
| [Production flow](../backend/app/swarm.py) | Validates the script, records voice before directing, passes timestamped words to the Director, and handles previews and retries. |
| [Director prompt](../backend/app/crew.py) and [stage guide](../backend/app/stage/guide.md) | Visual direction and the real API the scene generator receives. The backend fills in the guide’s placeholders from the installed toolkit. |
| [Stage](../backend/app/stage/stage.js), [geometry kit](../backend/app/stage/kit.js), and [props](../backend/app/stage/props.js) | Camera, 3D lighting, materials, meshes, animation, scenery, and caption overlay. |
| [Browser frame loop](../backend/app/stage/film.js) and [render worker](../backend/app/media/stage.py) | WebGL previews and fixed-time frame export to FFmpeg. |
| [Voice](../backend/app/media/voice.py), [Piper](../backend/app/media/piper_voice.py), and [alignment](../backend/app/media/align.py) | Whole-script synthesis, fallback, timing transfer, and accepted audio. |
| [Timeline and final mux](../backend/app/media/reel.py), [captions](../backend/app/media/captions.py), and [audio mix](../backend/app/media/mix.py) | Scene edges, word highlights, audio processing, and MP4 checks. |
| [Railway example](../backend/app/stage/example) | Eight real scene bodies, script JSON, recorded narration, and word timings. The reference demo uses these fixed inputs and renders the scenes. It can demonstrate rendering and sync without API keys. Live voice quality needs a separate live TTS check. |
| [Media tests](../backend/tests/test_media.py) and [Dockerfile](../backend/Dockerfile) | Checks for captions, scene execution, frame counts, voice fallback, and output format, plus runtime dependencies. |
