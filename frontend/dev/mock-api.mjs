// A stand-in for the backend, for working on the page without it. Node only.
//   node dev/mock-api.mjs [scenario]           listens on :8000 (PORT to change)
//   curl -X POST localhost:8000/__mock/idle    switches scenario while it runs
import { readFileSync } from 'node:fs'
import { createServer } from 'node:http'

const file = (name) => readFileSync(new URL(name, import.meta.url))
const sample = file('./sample.mp4')

const TODAY = '2026-12-23'
const at = (day, time) => `${day}T${time}:00+05:30`

/** What the wall clock says in each scenario, and for a run how many seconds of the script below are over. */
const SCENARIOS = {
  idle: ['16:20'], two: ['16:20'], empty: ['16:20'], public: ['16:20'],
  looking: ['09:00', 1], ideas: ['09:03', 10], writing: ['09:07', 20], building: ['09:10', 27], filming: ['09:18', 45], finishing: ['09:26', 57],
  live: ['16:20', 0], paused: ['09:03', 10], retrying: ['09:20', 30], failed: ['11:10', 60], done: ['10:05', 60],
  setup: ['16:20'], signin: ['09:26', 57], demo: ['16:20'], down: ['16:20'],
}
let scenario = process.argv[2] ?? 'idle'
let started = Date.now()
let visibility = 'private'
const now = () => new Date(Date.parse(at(TODAY, SCENARIOS[scenario][0])) + Date.now() - started).toISOString()

// --- a reel that is being made ----------------------------------------------

const QUESTION = 'Train ki bijli ki taar zigzag kyun hoti hai?'
const LINES = [
  'Train ke upar ye electric wire bilkul seedhi nahi hai.', 'Kya ye galti se tedhi lagi hai? Bilkul nahi!', 'Ise jaan boojhkar zigzag lagate hain.',
  'Train ki chhat ka pantograph isi wire se bijli leta hai.', 'Agar wire seedhi hoti, toh ek hi jagah ghisti.', 'Aur carbon ki patti beech se kat jaati.',
  'Isliye ise har khambe par 20 cm hataate hain.', 'Ab ragad poori patti par baraabar bantti hai.', 'Ye us dost ko bhejo jo hamesha khidki waali seat leta hai.',
]
const PACE = [
  [3, 'Looking for 3 questions'], [6, 'Reading Wikipedia'], [14, 'Writing 3 scripts'], [18, 'Checking the facts'], [22, 'Recording the voice'],
  [26, 'Building 9 scenes in 3D'], [32, 'Improving the scenes'], [34, 'Writing the title'], [54, 'Filming'], [57, 'Adding music and sounds'], [60, 'Uploading to YouTube'],
]

/** One second here is about half a minute of the real thing. */
function run() {
  const [clock, second] = SCENARIOS[scenario]
  if (second === undefined) return null
  const t = scenario === 'live' ? (Date.now() - started) / 1000 : second
  if (scenario === 'live' && t >= 60) {
    scenario = 'done'
    started = Date.now()
  }
  const filmed = Math.min(Math.max((t - 34) / 20, 0), 1)
  const problems = {
    paused: ['waiting', '10:03', 'Today\'s free Gemini requests are used up. Google gives new ones at 1:30 PM'],
    signin: ['waiting', '09:41', 'The Google sign-in has expired. Sign in again with: docker compose run --rm --service-ports signin'],
    retrying: ['retrying', '09:30', '4 of 9 scenes could not be drawn'],
    failed: ['failed', null, 'No script got past the critic, so new questions are needed'],
    done: ['done', null, ''],
  }
  const [status, again, problem] = problems[scenario] ?? ['running', null, '']
  return {
    id: 4, status, started_at: at(TODAY, '09:00'), finished_at: ['done', 'failed'].includes(status) ? at(TODAY, clock) : null,
    goes_on_at: again && at(TODAY, again), problem,
    ideas: t < 6 ? [] : [QUESTION, 'Pressure cooker ki seeti baar baar kyun bajti hai?', 'Raat ko kutte aasmaan dekhkar kyun rote hain?'],
    question: t < 18 ? '' : QUESTION,
    doing: status === 'running' ? PACE.find(([until]) => t < until)?.[1] ?? '' : '',
    percent: Math.min(Math.round((t / 60) * 100), 99), minutes_left: Math.max(Math.ceil((60 - t) * 0.44), 1),
    scenes: t < 18 ? [] : LINES.map((text, n) => ({
      text, picture: t < 26 + n / 3 ? '' : `/api/runs/4/scenes/${n}.jpg?t=${Math.floor(t / 30)}`,
      // Several browsers film at the same time.
      filmed: Math.min(Math.max(filmed * 12 - Math.floor(n / 4) * 4 - (n % 4) * 0.25, 0) / 4, 1),
    })),
  }
}

// --- the channel -------------------------------------------------------------

const reel = (n, title, day, views, likes, watched, extra = {}) => ({
  id: `REEL-${n}`, title, made_at: at(day, '09:26'), youtube_id: `yt${n}`, instagram_id: '', instagram_url: '', visibility: 'public', views, likes, watched,
  video: `/api/media/${n}.mp4`, poster: `/api/media/${n}.jpg`, can_schedule: false, manual: false, ...extra,
})
const scheduledItems = [
  {
    id: 'SCHED-demo1',
    title: 'Sample scheduled reel (11:00 AM - 11:30 AM)',
    description: 'Scheduled inside the app',
    hashtags: '#Shorts',
    made_at: at(TODAY, '10:00'),
    schedule_start: at('2026-12-24', '11:00'),
    schedule_end: at('2026-12-24', '11:30'),
    scheduled_at: at('2026-12-24', '11:14'),
    visibility: 'public',
    error: '',
    attempts: 0,
    video: '/api/media/4.mp4',
    poster: '/api/media/4.jpg',
    manual: true,
  },
]
const byHand = { video: '', poster: '/api/media/wide.jpg' }
const RAILWAY = 'Railway track par patthar kyun hote hain? 🚂 Asli wajah'
const CHANNEL = [
  reel(4, `${QUESTION} | Train Ke Raaz #5`, TODAY, 0, 0, null, { visibility: 'private' }),
  reel(3, 'Haathi ke barabar wazan ek pahiye par? | Train Ke Raaz #4', '2026-12-22', 1840, 96, 71.4),
  reel(1, 'Rail ki patri ke beech gap kyun hota hai? | Train Ke Raaz #3', '2026-12-21', 15312, 1204, 83.2),
  reel(0, 'Sleeper ke upar patri kyun nahi hilti? | Train Ke Raaz #2', '2026-12-20', 912, 41, 58.9),
  reel(2, 'Baarish mein track kyun nahi doobta? | Train Ke Raaz #1', '2026-12-19', 2671, 130, 66),
  reel('a', RAILWAY, '2026-12-18', 1, 0, null, byHand), reel('b', RAILWAY, '2026-12-18', 277, 4, 61.8, byHand),
]

function state() {
  const reels = {
    empty: [], setup: [], two: CHANNEL.slice(5), done: CHANNEL, failed: CHANNEL.slice(1),
    demo: [reel(4, QUESTION, TODAY, 0, 0, null, { youtube_id: '', visibility: '' })],
  }[scenario] ?? CHANNEL.slice(1)
  return {
    now: now(), timezone: 'Asia/Kolkata', demo: scenario === 'demo', instagram_enabled: false, channel: { name: 'SochaKabhi', handle: '@SochaKabhi3D' },
    visibility: scenario === 'public' ? 'public' : visibility,
    series: scenario === 'two' ? null : { name: 'Train Ke Raaz', reel: { empty: 1, setup: 1, done: 6 }[scenario] ?? 5, of: 10 },
    missing: scenario === 'setup' ? [{ label: 'YouTube sign-in', hint: 'Run: docker compose run --rm --service-ports signin' }] : [],
    next_reel: at('2026-12-24', '09:00'), usual_minutes: 26, run: run(), scheduled: scenario === 'empty' ? [] : scheduledItems, reels,
    totals: { reels: reels.length, views: reels.reduce((sum, { views }) => sum + views, 0) },
  }
}

// --- prompts, the real ones ---------------------------------------------------

const crew = file('../../backend/app/crew.py').toString()
const prompts = Object.fromEntries([...crew.matchAll(/^ {4}"(\w+)": \("([^"]+)", "([^"]+)", ([A-Z]+)\)/gm)].map(([, agent_id, name, role, constant]) => {
  const prompt = new RegExp(`^${constant} = """(.*?)"""`, 'ms').exec(crew)[1]
  return [agent_id, { agent_id, name, role, prompt, default_prompt: prompt, is_default: true, version: 0, updated_at: null, history: [] }]
}))

function store(id, prompt, when = now()) {
  const old = prompts[id]
  prompts[id] = {
    ...old, prompt, version: old.version + 1, updated_at: when, is_default: prompt === old.default_prompt,
    history: [{ version: old.version, prompt: old.prompt, created_at: old.updated_at ?? at('2026-12-15', '18:00') }, ...old.history],
  }
  return prompts[id]
}
store('writer', `${prompts.writer.prompt}\n- End with a joke.`, at('2026-12-20', '21:40'))
store('writer', `${prompts.writer.prompt.replace('a joke', 'a very short joke')}`, at('2026-12-22', '20:15'))

// --- http ---------------------------------------------------------------------

function send(response, status, body, type = 'application/json') {
  response.writeHead(status, { 'Content-Type': type })
  response.end(type === 'application/json' ? JSON.stringify(body) : body)
}

function sendVideo(request, response) {
  const range = /bytes=(\d+)-(\d*)/.exec(request.headers.range ?? '')
  const from = Number(range?.[1] ?? 0)
  const to = Number(range?.[2] || sample.length - 1)
  response.writeHead(range ? 206 : 200, {
    'Content-Type': 'video/mp4', 'Content-Length': to - from + 1, 'Accept-Ranges': 'bytes', 'Content-Range': `bytes ${from}-${to}/${sample.length}`,
  })
  response.end(sample.subarray(from, to + 1))
}

async function json(request) {
  let body = ''
  for await (const chunk of request) body += chunk
  return JSON.parse(body)
}

createServer(async (request, response) => {
  const { pathname: path } = new URL(request.url, 'http://mock')
  const switchTo = /^\/__mock\/(\w+)$/.exec(path)?.[1]
  if (switchTo) {
    if (!SCENARIOS[switchTo]) return send(response, 404, { detail: `Use one of: ${Object.keys(SCENARIOS).join(', ')}` })
    scenario = switchTo
    started = Date.now()
    return send(response, 200, { scenario })
  }
  if (scenario === 'down') return send(response, 502, 'Bad gateway', 'text/plain')
  if (path === '/api/state') return send(response, 200, state())
  if (path === '/api/prompts') return send(response, 200, Object.values(prompts))
  if (path.endsWith('.mp4')) return sendVideo(request, response)
  const picture = /^\/api\/(media|runs\/4\/scenes)\/(\w+)\.jpg$/.exec(path)
  if (picture) return send(response, 200, file(`./pictures/${picture[2] === 'wide' ? '' : picture[1] === 'media' ? 'poster-' : 'scene-'}${picture[2]}.jpg`), 'image/jpeg')
  if (path === '/api/numbers' && request.method === 'POST') return send(response, 202, { asked: true })
  if (path === '/api/visibility' && request.method === 'PUT') {
    ({ visibility } = await json(request))
    return send(response, 200, { visibility })
  }
  if (path === '/api/runs' && request.method === 'POST') {
    if (run()?.status === 'running') return send(response, 422, { detail: 'A reel is already being made' })
    scenario = 'live'
    started = Date.now()
    return send(response, 202, { started: true })
  }

  const [, id, reset] = /^\/api\/prompts\/(\w+)(\/reset)?$/.exec(path) ?? []
  if (!prompts[id]) return send(response, 404, { detail: 'Not found' })
  if (reset && request.method === 'POST') return send(response, 200, store(id, prompts[id].default_prompt))
  if (!reset && request.method === 'PUT') {
    const { prompt } = await json(request)
    if (!prompt.trim()) return send(response, 422, { detail: 'The prompt can’t be blank.' })
    if (prompt.length > 20_000) return send(response, 422, { detail: 'The prompt is longer than 20,000 characters.' })
    return send(response, 200, store(id, prompt))
  }
  send(response, 405, { detail: 'Method not allowed' })
}).listen(Number(process.env.PORT ?? 8000), () => console.log(`Mock API, scenario: ${scenario}`))
