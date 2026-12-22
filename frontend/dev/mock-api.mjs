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
  ['analyst', 'Analyst', 'agent', 'Reads yesterday’s YouTube numbers and tells the crew what worked and what to try next.'],
  ['scout', 'Scout', 'agent', 'Finds fresh, human story angles for today.'],
  ['writer', 'Writer', 'agent', 'Writes the full two-part Hindi story, with characters and dialogue.'],
  ['critic', 'Critic', 'agent', 'Scores every draft, asks for changes and picks the one to make.'],
  ['director', 'Director', 'agent', 'Turns each line of dialogue into a shot: picture, movement and camera.'],
  ['publisher', 'Publisher', 'agent', 'Writes the YouTube title, description and hashtags for each part.'],
  ['voice', 'Voice', 'worker', 'Speaks the dialogue.'],
  ['artist', 'Artist', 'worker', 'Paints a picture for every shot.'],
  ['animator', 'Animator', 'worker', 'Brings the pictures to life.'],
  ['editor', 'Editor', 'worker', 'Cuts pictures, voice and captions into one video.'],
  ['uploader', 'Uploader', 'worker', 'Sends the videos to Drive and YouTube.'],
]

const DONE = {
  analyst: ['08:02', 'Read 12 videos. Family stories hold viewers longest.'],
  scout: ['09:01', 'Found 3 angles'],
  writer: ['09:05', 'Drafted 3 stories'],
  critic: ['09:08', 'Picked “Aakhri Chitthi”, 8.6 out of 10'],
  director: ['09:11', 'Planned 26 shots'],
  publisher: ['09:12', 'Wrote 2 titles'],
  voice: ['09:14', 'Part 2 of 2, 13 lines'],
  artist: ['09:19', 'Part 2 of 2, 13 pictures'],
  animator: ['09:36', 'Part 2 of 2, 4 shots moving'],
  editor: ['09:44', 'Part 2 of 2, 52 seconds'],
  uploader: ['09:48', 'Both parts on Drive and YouTube'],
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
  { key: 'cloudflare', label: 'Cloudflare', required: true, hint: 'Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in .env' },
  { key: 'google', label: 'Google', required: true, hint: 'Run “docker compose run --rm backend python -m app.google_login” once and sign in' },
  { key: 'huggingface', label: 'Hugging Face', required: false, hint: 'Set HF_TOKEN in .env to animate more shots' },
].map((item) => ({ ...item, ok: !missing.includes(item.key) }))

const CANDIDATES = [
  { title: 'Aakhri Chitthi', premise: 'Ek postman ko apne hi pita ki likhi chitthi milti hai, bees saal der se. Use pahunchane ke liye use us ghar lautna hoga jise usne chhod diya tha.', score: 8.6, chosen: true },
  { title: 'छत वाली दोस्ती', premise: 'दो पड़ोसी बच्चे पतंग काटने पर दुश्मन बन जाते हैं, फिर एक तूफ़ान की रात उन्हें एक ही छत पर रोक देती है।', score: 7.9, chosen: false },
  { title: 'Udhaar Ki Muskaan', premise: 'A tea seller keeps a ledger of kindness instead of money, until someone comes to settle every debt.', score: 7.1, chosen: false },
]

const run = (status, extra = {}) => ({
  id: 41, date: TODAY, status, attempt: 1, max_attempts: 3, next_attempt_at: null,
  series_title: 'Aakhri Chitthi', core_message: 'Maafi maangne mein kabhi itni der nahi hoti ki darwaza hi na khule.',
  error: '', started_at: at(TODAY, '09:00'), finished_at: null, candidates: CANDIDATES, ...extra,
})

const log = (...rows) => rows.map(([day, time, agent, message, level = 'info'], index) => ({
  id: 900 - index, ts: at(day, time), agent, level, message,
}))

const OLDER_LOG = [
  [TODAY, '08:02', 'analyst', 'Read 12 videos. Family stories hold viewers longest.'],
  [TODAY, '08:00', 'analyst', 'Reading the last 14 days of views, likes and comments'],
  [YESTERDAY, '09:52', 'uploader', 'Part 2 uploaded to YouTube as private'],
  [YESTERDAY, '09:50', 'uploader', 'Part 1 uploaded to YouTube as private'],
  [YESTERDAY, '09:47', 'editor', 'Part 2 is 49 seconds long'],
]
const RUN_LOG = [
  [TODAY, '09:19', 'artist', 'Part 2: all 13 pictures finished'],
  [TODAY, '09:17', 'artist', 'Part 2, shot 6 came back blank. Painting it again.', 'warn'],
  [TODAY, '09:14', 'voice', 'Part 2: 13 lines spoken'],
  [TODAY, '09:12', 'publisher', 'Wrote titles and hashtags for both parts'],
  [TODAY, '09:11', 'director', 'Planned 26 shots across two parts'],
  [TODAY, '09:08', 'critic', 'Picked “Aakhri Chitthi” with 8.6 out of 10'],
  [TODAY, '09:07', 'critic', '“छत वाली दोस्ती” needs a stronger opening line'],
  [TODAY, '09:05', 'writer', 'Drafted 3 stories'],
  [TODAY, '09:01', 'scout', 'Found 3 angles in 40 headlines'],
]

const STORIES = [
  [YESTERDAY, 'Nani Ka Radio', ['Radio jo sirf raat ko bolta hai', 'Nani ne aakhir kya suna?'], [[312, 24, 3], [208, 19, 1]]],
  ['2026-12-20', 'टूटी घड़ी', ['रुकी हुई घड़ी का राज़ #shorts', 'जब समय फिर चल पड़ा #shorts'], [[1204, 86, 9], [987, 71, 12]]],
  ['2026-12-19', 'Peepal Ke Neeche', ['Gaon ka woh ped jise koi kaat nahi paya', 'Jad se judi ek purani kasam'], [[845, 52, 4], [790, 61, 7]]],
  ['2026-12-18', 'Do Rupaye Ka Sikka', ['Ek sikke ne dosti kaise badal di', 'Sikka wapas kiske paas aaya?'], [[15320, 1104, 88], [11876, 940, 63]]],
]
function videos(from = 0) {
  return STORIES.slice(from).flatMap(([date, series, titles, stats], story) =>
    [2, 1].map((part) => {
      const [views, likes, comments] = stats[part - 1]
      const key = `${date}-p${part}`
      const removed = story === 3 // old files are cleaned up; the YouTube copy stays
      return {
        part_key: key, title: titles[part - 1], part_label: part === 1 ? 'PART 1/2' : 'PART 2/2 FINALE', series_title: series, date,
        status: 'uploaded', youtube_url: `https://www.youtube.com/watch?v=mock${key}`, drive_url: `https://drive.google.com/file/d/mock${key}`,
        views, likes, comments, duration: 44 + part * 4 + story, file_url: removed ? '' : `/api/media/${key}.mp4`, poster_url: `/api/media/${key}.jpg`,
      }
    }),
  )
}
const freshPart = {
  part_key: `${TODAY}-p1`, title: 'Bees saal purani chitthi ka raaz', part_label: 'PART 1/2', series_title: 'Aakhri Chitthi', date: TODAY,
  status: 'rendering', youtube_url: '', drive_url: '', views: 0, likes: 0, comments: 0, duration: null, file_url: '', poster_url: '',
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
      const shot = 5 + (Math.floor((Date.now() - started) / 4000) % 9)
      return { ...base, agents: crew('animator', 'working', `Animating part 2, shot ${shot} of 13`, '09:19'), videos: [freshPart, ...videos()] }
    }
    case 'early':
      return {
        ...base, demo: true, agents: crew('writer', 'working', 'Drafting 3 stories', '09:01'),
        run: run('running', { series_title: '', core_message: '', candidates: undecided.slice(0, 2) }), events: log(RUN_LOG.at(-1), ...OLDER_LOG),
      }
    case 'done':
      return {
        ...base, schedule: production('done'), run: run('done', { finished_at: at(TODAY, '09:48') }),
        events: log([TODAY, '09:48', 'uploader', 'Both parts uploaded to YouTube as private'], ...RUN_LOG, ...OLDER_LOG),
      }
    case 'idle':
      return {
        ...base, agents: crew('analyst', 'idle', '', '08:00').map((member) => ({ ...member, started_at: null })), events: log(...OLDER_LOG.slice(2)),
        schedule: {
          analytics: { time: '08:00', next: at(TODAY, '08:00'), last: at(YESTERDAY, '08:00'), last_status: 'done' },
          production: { time: '09:00', next: at(TODAY, '09:00'), last: at(YESTERDAY, '09:00'), last_status: 'done' },
        },
        run: run('done', { id: 40, date: YESTERDAY, series_title: 'Nani Ka Radio', core_message: 'Jo log chale jaate hain, unki kahaniyan nahi jaati.', started_at: at(YESTERDAY, '09:00'), finished_at: at(YESTERDAY, '09:52') }),
      }
    case 'waiting':
      return {
        ...base, schedule: production('waiting'), setup: setup(['scripts', 'google', 'huggingface']), agents: crew('scout', 'waiting', 'OpenAI is not set up', '09:00'),
        run: run('waiting', { series_title: '', core_message: '', candidates: [], error: 'OpenAI is not set up', next_attempt_at: at(TODAY, '09:10') }),
        events: log([TODAY, '09:00', 'scout', 'OPENAI_API_KEY is missing, so the run is waiting', 'warn'], ...OLDER_LOG),
      }
    case 'quota':
      return {
        ...base, schedule: production('waiting'), agents: crew('artist', 'waiting', 'Daily picture allowance used up', '09:14'),
        run: run('waiting', { error: 'Cloudflare’s free pictures for today are used up', next_attempt_at: at(TOMORROW, '05:30') }),
        events: log([TODAY, '09:16', 'artist', 'Cloudflare’s free pictures for today are used up', 'warn'], ...RUN_LOG.slice(2), ...OLDER_LOG),
      }
    case 'retrying':
      return {
        ...base, agents: crew('editor', 'failed', 'ffmpeg stopped with code 1', '09:29'),
        run: run('retrying', { attempt: 2, error: 'The editor could not join the clips for part 1', next_attempt_at: at(TODAY, '09:40') }),
        events: log([TODAY, '09:29', 'editor', 'The editor could not join the clips for part 1', 'error'], ...RUN_LOG, ...OLDER_LOG),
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

const WRITER = `You write original Hindi short stories for a 3D-animated YouTube Shorts channel.

Each story has exactly two parts. Part 1 ends on a question the viewer has to have answered. Part 2 answers it and lands the message.

How to write
- Open inside a moment, never with background. The first line has to stop a thumb.
- Three characters at most. Give each one a want that collides with another's.
- Dialogue is everyday spoken Hindi in Devanagari, the way people talk at home. Write numbers as words.
- Start cold: distance, silence, blue light. Let warmth in only when someone chooses to be kind.
- Show the message through what a character does. Nobody explains it out loud until the last line.

Example of an opening line
"बीस साल बाद यह चिट्ठी मुझे ही क्यों मिली?"

Avoid
- Known characters, brands and retold folk tales.
- Violence, illness as a twist, and dream endings.`

const DEFAULTS = {
  analyst: 'You study how the channel’s recent shorts performed.\n\nCompare views, likes and comments across the last 14 days. Say what works, what to avoid, and one thing to try next. Use only the numbers you are given.',
  scout: 'You find story angles for a Hindi 3D-animated Shorts channel.\n\nRead today’s headlines for moods and tensions, not for plots. Return three original premises, each built on one human truth.',
  writer: WRITER,
  critic: 'You are the toughest reader the writer has.\n\nScore each story from 0 to 10 for hook, clarity, emotion and ending. List concrete changes that would raise the score. Do not be polite about a weak first line.',
  director: 'You turn dialogue into shots for vertical 3D animation.\n\nGive one shot per line of dialogue. Keep every character’s look identical from shot to shot. Begin in cool blue light and finish in warm amber.',
  publisher: 'You write the YouTube listing for each part.\n\nTitles stay under 70 characters, in Hinglish, and never give away the ending. Add five to eight hashtags.',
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
store('writer', WRITER.replace('Three characters at most.', 'Two characters at most.'), at('2026-12-18', '20:15'))
store('writer', WRITER.replace('- Three characters at most.', '- Four characters at most, one of them a child.'), at('2026-12-20', '21:40'))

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

/** A simple scene per story, cold for part 1 and warm for part 2. */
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
