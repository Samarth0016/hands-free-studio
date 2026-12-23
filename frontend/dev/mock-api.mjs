// A stand-in for the backend, for working on the page without it. Node only.
//   node dev/mock-api.mjs [scenario]           listens on :8000 (PORT to change)
//   curl -X POST localhost:8000/__mock/idle    switches scenario while it runs
import { readFileSync } from 'node:fs'
import { createServer } from 'node:http'

const SCENARIOS = ['running', 'early', 'done', 'idle', 'waiting', 'quota', 'retrying', 'failed', 'empty', 'down']
const TZ = '+05:30'
const sample = readFileSync(new URL('./sample.mp4', import.meta.url))

let scenario = process.argv[2] ?? 'running'
let started = Date.now()

const at = (day, time) => `${day}T${time}:00${TZ}`
const TODAY = '2026-12-22'
const YESTERDAY = '2026-12-21'
const TOMORROW = '2026-12-23'

/** What the wall clock says when a scenario starts; it runs from there. */
const CLOCK = {
  running: '09:21', early: '09:03', done: '10:05', idle: '06:40', waiting: '09:06', quota: '09:16',
  retrying: '09:31', failed: '11:10', empty: '19:30', down: '09:21',
}
const now = () => new Date(Date.parse(at(TODAY, CLOCK[scenario])) + Date.now() - started).toISOString()

// --- crew -------------------------------------------------------------------

const CREW = [
  ['analyst', 'Analyst', 'agent', 'Reads YouTube numbers and tells the team what to learn'],
  ['scout', 'Scout', 'agent', 'Finds everyday things nobody has asked “why” about'],
  ['writer', 'Writer', 'agent', 'Writes several scripts at once, then polishes the winner'],
  ['critic', 'Critic', 'agent', 'Checks the facts, scores the scripts and sends the best one back until it is good'],
  ['director', 'Director', 'agent', 'Builds a 3D scene for every sentence, looks at it and improves it'],
  ['publisher', 'Publisher', 'agent', 'Writes the title, description and hashtags'],
  ['voice', 'Voice', 'worker', 'Reads the script aloud and times every word'],
  ['camera', 'Camera', 'worker', 'Films the 3D scenes, frame by frame'],
  ['editor', 'Editor', 'worker', 'Adds music and sounds and cuts the reel'],
  ['uploader', 'Uploader', 'worker', 'Uploads the reel to YouTube'],
]

const DONE = {
  analyst: ['08:02', 'Read 12 videos. Try next: open on a bold claim'],
  scout: ['09:01', 'Found 3 questions'],
  writer: ['09:05', 'Wrote 3 scripts'],
  critic: ['09:08', 'Chose “Cooker Ki Seeti”, 8.6 out of 10'],
  director: ['09:18', '8 scenes are ready'],
  publisher: ['09:19', 'Wrote the title “Cooker seeti kyun maarta hai?”'],
  voice: ['09:10', 'Read 35 seconds with Charon'],
  camera: ['09:24', 'Filmed 1,052 pictures'],
  editor: ['09:25', 'Finished a 35 second reel'],
  uploader: ['09:26', 'The reel is on YouTube as private'],
}

/** Everyone before `id` is done, `id` has the given status, everyone after is idle. */
function crew(id, status, detail, since) {
  const stopAt = id === 'end' ? CREW.length : CREW.findIndex(([member]) => member === id)
  return CREW.map(([member, name, kind, role], index) => {
    const base = { id: member, name, kind, role, status: 'idle', detail: '', started_at: null, finished_at: null }
    if (index < stopAt) {
      const [time, text] = DONE[member]
      return { ...base, status: 'done', detail: text, started_at: at(TODAY, time), finished_at: at(TODAY, time) }
    }
    if (index > stopAt) return base
    return { ...base, status, detail, started_at: at(TODAY, since), finished_at: status === 'failed' ? at(TODAY, since) : null }
  })
}

// --- setup, run, log, videos ------------------------------------------------

const setup = (missing = []) => [
  { key: 'scripts', label: 'Gemini or OpenAI', required: true, hint: 'Set GEMINI_API_KEY (free) or OPENAI_API_KEY in .env' },
  { key: 'youtube', label: 'YouTube sign-in', required: true, hint: 'Run: docker compose run --rm --service-ports signin' },
].map((item) => ({ ...item, ok: !missing.includes(item.key) }))

const CANDIDATES = [
  { title: 'Cooker Ki Seeti', premise: 'Pressure cooker seeti kyun maarta hai?', score: 8.6, chosen: true },
  { title: 'Hawai Jahaz Ki Khidki', premise: 'Hawai jahaz ki khidki gol kyun hoti hai?', score: 7.9, chosen: false },
  { title: 'पटरी के नीचे पत्थर', premise: 'रेल की पटरी के नीचे नुकीले पत्थर क्यों बिछे होते हैं?', score: 7.1, chosen: false },
]

const run = (status, extra = {}) => ({
  id: 41, date: TODAY, status, attempt: 1, max_attempts: 3, next_attempt_at: null,
  title: 'Cooker Ki Seeti', question: 'Pressure cooker seeti kyun maarta hai?',
  error: '', started_at: at(TODAY, '09:00'), finished_at: null, candidates: CANDIDATES, ...extra,
})

const log = (...rows) => rows.map(([day, time, agent, message, level = 'info'], index) => ({
  id: 900 - index, ts: at(day, time), agent, level, message,
}))

const OLDER_LOG = [
  [TODAY, '08:02', 'analyst', 'Read 12 videos. Try next: open on a bold claim'],
  [YESTERDAY, '09:52', 'uploader', 'The reel is on YouTube as private'],
  [YESTERDAY, '09:50', 'editor', 'Finished a 37 second reel'],
  [YESTERDAY, '09:49', 'camera', 'Filmed 1,110 pictures'],
]
const RUN_LOG = [
  [TODAY, '09:19', 'publisher', 'Wrote the title “Cooker seeti kyun maarta hai?”'],
  [TODAY, '09:18', 'director', '8 scenes are ready'],
  [TODAY, '09:18', 'director', 'Scene 4 could not be drawn, so the scene next to it stays longer', 'warn'],
  [TODAY, '09:15', 'director', 'Improved 5 of 8 scenes'],
  [TODAY, '09:12', 'director', 'Built 8 scenes'],
  [TODAY, '09:10', 'voice', 'Read 35 seconds with Charon'],
  [TODAY, '09:08', 'critic', 'Chose “Cooker Ki Seeti”, 8.6 out of 10'],
  [TODAY, '09:07', 'critic', 'Picked “Cooker Ki Seeti” with 7.8 out of 10, weakest on hook'],
  [TODAY, '09:05', 'writer', 'Wrote 3 scripts'],
  [TODAY, '09:01', 'scout', 'Found 3 questions'],
]

/** Reels, and one story from the first weeks with its two parts. */
const MADE = [
  [YESTERDAY, 'Patri Ke Neeche Patthar', ['Rail ki patri ke neeche nukeele patthar kyun hote hain?'], [[312, 24, 3]]],
  ['2026-12-20', 'Hawai Jahaz Ki Khidki', ['Hawai jahaz ki khidki gol kyun hoti hai? #shorts'], [[1204, 86, 9]]],
  ['2026-12-19', 'पानी की टंकी', ['छत पर पानी की टंकी काली क्यों होती है?'], [[845, 52, 4]]],
  ['2026-12-18', 'Do Rupaye Ka Sikka', ['Ek sikke ne dosti kaise badal di', 'Sikka wapas kiske paas aaya?'], [[15320, 1104, 88], [11876, 940, 63]]],
]
function videos() {
  return MADE.flatMap(([date, title, titles, stats], place) =>
    titles.map((name, part) => {
      const [views, likes, comments] = stats[part]
      const key = `${date}-p${part + 1}`
      const removed = place === 2 // the file is gone; the YouTube copy stays
      return {
        part_key: key, title: name, part_label: titles.length > 1 ? `PART ${part + 1}/2` : '', series_title: title, date,
        status: 'Uploaded (Private)', youtube_url: `https://www.youtube.com/watch?v=mock${key}`,
        views, likes, comments, duration: 34 + place, file_url: removed ? '' : `/api/media/${key}.mp4`, poster_url: `/api/media/${key}.jpg`,
      }
    }),
  )
}
const freshReel = {
  part_key: `${TODAY}-p1`, title: 'Cooker seeti kyun maarta hai?', part_label: '', series_title: 'Cooker Ki Seeti', date: TODAY,
  status: 'Rendering', youtube_url: '', views: null, likes: null, comments: null, duration: null, file_url: '', poster_url: '',
}

function state() {
  const base = {
    now: now(), timezone: 'Asia/Kolkata', demo: false, privacy: 'private', setup: setup(),
    schedule: {
      analytics: { time: '08:00', next: at(TOMORROW, '08:00'), last: at(TODAY, '08:00'), last_status: 'done' },
      production: { time: '09:00', next: at(TOMORROW, '09:00'), last: at(TODAY, '09:00'), last_status: null },
    },
    agents: crew('end'), run: run('running'), events: log(...RUN_LOG, ...OLDER_LOG), videos: videos(),
  }
  const production = (last_status) => ({ ...base.schedule, production: { ...base.schedule.production, last_status } })
  const undecided = CANDIDATES.map((candidate) => ({ ...candidate, score: null, chosen: false }))

  switch (scenario) {
    case 'running': {
      const done = 12 + (Math.floor((Date.now() - started) / 1000) % 80)
      return { ...base, agents: crew('camera', 'working', `Filming 8 scenes, ${done}% done`, '09:19'), videos: [freshReel, ...videos()] }
    }
    case 'early':
      return {
        ...base, demo: true, agents: crew('writer', 'working', 'Writing 3 scripts', '09:01'),
        run: run('running', { title: '', question: '', candidates: undecided.slice(0, 2) }), events: log(RUN_LOG.at(-1), ...OLDER_LOG),
      }
    case 'done':
      return {
        ...base, schedule: production('done'), run: run('done', { finished_at: at(TODAY, '09:26') }),
        events: log([TODAY, '09:26', 'uploader', 'The reel is on YouTube as private'], ...RUN_LOG, ...OLDER_LOG),
      }
    case 'idle':
      return {
        ...base, agents: crew('analyst', 'idle', '', '08:00').map((member) => ({ ...member, started_at: null })), events: log(...OLDER_LOG.slice(1)),
        schedule: {
          analytics: { time: '08:00', next: at(TODAY, '08:00'), last: at(YESTERDAY, '08:00'), last_status: 'done' },
          production: { time: '09:00', next: at(TODAY, '09:00'), last: at(YESTERDAY, '09:00'), last_status: 'done' },
        },
        run: run('done', { id: 40, date: YESTERDAY, title: 'Patri Ke Neeche Patthar', question: 'Rail ki patri ke neeche nukeele patthar kyun bichhe hote hain?', started_at: at(YESTERDAY, '09:00'), finished_at: at(YESTERDAY, '09:52') }),
      }
    case 'waiting':
      return {
        ...base, schedule: production('waiting'), setup: setup(['scripts', 'youtube']), agents: crew('scout', 'waiting', 'Gemini rejected the key. Check GEMINI_API_KEY in .env', '09:00'),
        run: run('waiting', { title: '', question: '', candidates: [], error: 'Gemini rejected the key. Check GEMINI_API_KEY in .env', next_attempt_at: at(TODAY, '09:10') }),
        events: log([TODAY, '09:00', 'scout', 'Gemini rejected the key. Check GEMINI_API_KEY in .env', 'warn'], ...OLDER_LOG),
      }
    case 'quota':
      return {
        ...base, schedule: production('waiting'), agents: crew('director', 'waiting', 'Gemini is overloaded right now', '09:14'),
        run: run('waiting', { error: 'Gemini is overloaded right now', next_attempt_at: at(TODAY, '09:26') }),
        events: log([TODAY, '09:16', 'director', 'Gemini is overloaded right now', 'warn'], ...RUN_LOG.slice(5), ...OLDER_LOG),
      }
    case 'retrying':
      return {
        ...base, agents: crew('editor', 'failed', 'ffmpeg stopped with code 1', '09:29'),
        run: run('retrying', { attempt: 2, error: 'ffmpeg failed: no space left on device', next_attempt_at: at(TODAY, '09:40') }),
        events: log([TODAY, '09:29', 'editor', 'ffmpeg failed: no space left on device', 'error'], ...RUN_LOG, ...OLDER_LOG),
      }
    case 'failed':
      return {
        ...base, schedule: production('failed'), agents: crew('uploader', 'failed', 'YouTube refused the upload', '11:02'),
        run: run('failed', { attempt: 3, error: 'YouTube refused the upload three times: the daily upload limit is reached', finished_at: at(TODAY, '11:02') }),
        events: log([TODAY, '11:02', 'uploader', 'YouTube refused the upload: the daily upload limit is reached', 'error'], [TODAY, '10:24', 'uploader', 'YouTube refused the upload. Trying again at 11:00 AM.', 'warn'], ...RUN_LOG, ...OLDER_LOG),
      }
    case 'empty':
      return {
        ...base, agents: crew('analyst', 'idle', '', '08:00').map((member) => ({ ...member, started_at: null })), run: null, events: [], videos: [],
        schedule: {
          analytics: { time: '08:00', next: at(TOMORROW, '08:00'), last: null, last_status: null },
          production: { time: '09:00', next: at(TOMORROW, '09:00'), last: null, last_status: null },
        },
      }
  }
}

// --- prompts ----------------------------------------------------------------

const WRITER = `You write the reels of SochaKabhi, a Hindi YouTube Shorts channel that answers one everyday "why" in about 35 seconds.

How to write
- The first beat stops the thumb. Name the thing within the first five words.
- Kill the wrong guess quickly, then go step by step. One idea a beat.
- Make a number felt with something from daily life. Two numbers in a reel are plenty.
- End on one specific person to send it to.

Example of a first line
"कभी सोचा है, रेल की पटरी के नीचे ये नुकीले पत्थर क्यों बिछे होते हैं?"

Avoid
- Greetings, textbook words and lines that are hard to say aloud.
- Claims that the sources don't support.`

const DEFAULTS = {
  analyst: 'You are the audience analyst.\n\nCompare similar reels with each other. Say what works, what to avoid, and one thing to try next. Use only the numbers you are given.',
  scout: 'You are the question scout.\n\nFind things that everybody has seen and nobody has asked about, with a real reason that a 3D model can show.',
  writer: WRITER,
  critic: 'You are the toughest editor in science video.\n\nCheck every claim against the sources first. Then score hook, clarity, surprise, pictures, Hindi and sharing from 0 to 10.',
  director: 'You turn a finished script into moving 3D pictures.\n\nFor every beat ask what the viewer must see to believe the sentence, and build that.',
  publisher: 'You write what viewers see around the video.\n\nTitles stay under 70 characters, in Hinglish, and never give the answer away.',
}
const item = (id) => {
  const [, name, , role] = CREW.find(([member]) => member === id)
  return { agent_id: id, name, role, prompt: DEFAULTS[id], default_prompt: DEFAULTS[id], is_default: true, version: 1, updated_at: null, history: [] }
}
const prompts = Object.fromEntries(Object.keys(DEFAULTS).map((id) => [id, item(id)]))

function store(id, prompt, when = now()) {
  const old = prompts[id]
  prompts[id] = {
    ...old, prompt, version: old.version + 1, updated_at: when, is_default: prompt === old.default_prompt,
    history: [{ version: old.version, prompt: old.prompt, created_at: old.updated_at ?? at('2026-12-15', '18:00') }, ...old.history],
  }
  return prompts[id]
}
store('writer', WRITER.replace('Two numbers', 'Three numbers'), at('2026-12-18', '20:15'))
store('writer', WRITER.replace('One idea a beat.', 'One idea a beat, and a joke in the middle.'), at('2026-12-20', '21:40'))

// --- http -------------------------------------------------------------------

function send(response, status, body, type = 'application/json') {
  response.writeHead(status, { 'Content-Type': type })
  response.end(type === 'application/json' ? JSON.stringify(body) : body)
}

function sendVideo(request, response) {
  const range = /bytes=(\d+)-(\d*)/.exec(request.headers.range ?? '')
  if (!range) {
    response.writeHead(200, { 'Content-Type': 'video/mp4', 'Content-Length': sample.length, 'Accept-Ranges': 'bytes' })
    return response.end(sample)
  }
  const from = Number(range[1])
  const to = range[2] ? Number(range[2]) : sample.length - 1
  response.writeHead(206, { 'Content-Type': 'video/mp4', 'Content-Length': to - from + 1, 'Content-Range': `bytes ${from}-${to}/${sample.length}`, 'Accept-Ranges': 'bytes' })
  response.end(sample.subarray(from, to + 1))
}

/** A simple picture for each video, cold for the first part and warm for the second. */
function poster(key) {
  const day = Number(key.slice(8, 10))
  const warm = key.endsWith('p2')
  const [sky, low, far, near] = warm ? ['#e8873a', '#f9d27a', '#b4552d', '#5b2b23'] : ['#14395c', '#5f97a8', '#24506b', '#0e2434']
  const x = 60 + (day * 37) % 150
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 270 480"><defs><linearGradient id="s" x2="0" y2="1"><stop stop-color="${sky}"/><stop offset="1" stop-color="${low}"/></linearGradient></defs>
<rect width="270" height="480" fill="url(#s)"/><circle cx="${270 - x}" cy="${warm ? 210 : 90}" r="${warm ? 44 : 22}" fill="${warm ? '#fff0c4' : '#dcebf0'}"/>
<path d="M0 ${300 - day} Q70 ${210 + day} 140 290 T270 270 V480 H0z" fill="${far}"/><path d="M0 370 Q90 320 180 365 T270 350 V480 H0z" fill="${near}"/>
<g fill="${near}"><path d="M${x - 18} 366 q18 -74 36 0z"/><circle cx="${x}" cy="296" r="15"/>${warm ? `<path d="M${x + 24} 366 q14 -56 28 0z"/><circle cx="${x + 38}" cy="312" r="12"/>` : ''}</g></svg>`
}

createServer(async (request, response) => {
  const { pathname: path } = new URL(request.url, 'http://mock')
  const switchTo = /^\/__mock\/(\w+)$/.exec(path)?.[1]
  if (switchTo) {
    if (!SCENARIOS.includes(switchTo)) return send(response, 404, { detail: `Use one of: ${SCENARIOS.join(', ')}` })
    scenario = switchTo
    started = Date.now()
    return send(response, 200, { scenario })
  }
  if (scenario === 'down') return send(response, 502, 'Bad gateway', 'text/plain')
  if (path === '/api/state') return send(response, 200, state())
  if (path === '/api/prompts') return send(response, 200, Object.values(prompts))
  if (/^\/api\/media\/.+\.mp4$/.test(path)) return sendVideo(request, response)
  const image = /^\/api\/media\/(.+)\.jpg$/.exec(path)
  if (image) return send(response, 200, poster(image[1]), 'image/svg+xml')

  if (path === '/api/runs' && request.method === 'POST') {
    const { run: current, setup: needs } = state()
    const missing = needs.filter((need) => need.required && !need.ok).map((need) => need.label)
    if (missing.length) return send(response, 422, { detail: `Set up ${missing.join(', ')} first` })
    if (current?.status === 'running') return send(response, 422, { detail: 'A video is already being made' })
    scenario = 'early'
    started = Date.now()
    return send(response, 202, { started: true })
  }

  const [, id, reset] = /^\/api\/prompts\/(\w+)(\/reset)?$/.exec(path) ?? []
  if (!prompts[id]) return send(response, 404, { detail: 'Not found' })
  if (reset && request.method === 'POST') return send(response, 200, store(id, prompts[id].default_prompt))
  if (!reset && request.method === 'PUT') {
    let body = ''
    for await (const chunk of request) body += chunk
    const { prompt } = JSON.parse(body)
    if (!prompt.trim()) return send(response, 422, { detail: 'The prompt can’t be blank.' })
    if (prompt.length > 20_000) return send(response, 422, { detail: 'The prompt is longer than 20,000 characters.' })
    return send(response, 200, store(id, prompt))
  }
  send(response, 405, { detail: 'Method not allowed' })
}).listen(Number(process.env.PORT ?? 8000), () => console.log(`Mock API, scenario: ${scenario}`))
