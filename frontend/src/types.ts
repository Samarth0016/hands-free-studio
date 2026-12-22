// Shapes from ../docs/contract.md

export type AgentStatus = 'idle' | 'working' | 'done' | 'failed' | 'waiting'

export interface CrewMember {
  id: string
  name: string
  kind: 'agent' | 'worker'
  role: string
  status: AgentStatus
  detail: string
  started_at: string | null
  finished_at: string | null
}

export interface SetupItem {
  key: string
  label: string
  ok: boolean
  required: boolean
  hint: string
}

export interface Call {
  time: string
  next: string
  last: string | null
  last_status: 'done' | 'failed' | 'waiting' | 'skipped' | null
}

export interface Candidate {
  title: string
  premise: string
  score: number | null
  chosen: boolean
}

export interface Run {
  id: number
  date: string
  status: 'running' | 'retrying' | 'waiting' | 'done' | 'failed'
  attempt: number
  max_attempts: number
  next_attempt_at: string | null
  series_title: string
  core_message: string
  error: string
  started_at: string
  finished_at: string | null
  candidates: Candidate[]
}

export interface LogEvent {
  id: number
  ts: string
  agent: string
  level: 'info' | 'warn' | 'error'
  message: string
}

export interface Video {
  part_key: string
  title: string
  part_label: string
  series_title: string
  date: string
  status: string
  youtube_url: string
  drive_url: string
  views: number | null
  likes: number | null
  comments: number | null
  duration: number | null
  file_url: string
  poster_url: string
}

export interface AppState {
  now: string
  timezone: string
  demo: boolean
  /** Who can see new uploads on YouTube. */
  privacy: 'private' | 'unlisted' | 'public'
  setup: SetupItem[]
  schedule: { analytics: Call; production: Call }
  agents: CrewMember[]
  run: Run | null
  events: LogEvent[]
  videos: Video[]
}

export interface PromptVersion {
  version: number
  prompt: string
  created_at: string
}

export interface PromptItem {
  agent_id: string
  name: string
  role: string
  prompt: string
  default_prompt: string
  is_default: boolean
  version: number
  updated_at: string | null
  history: PromptVersion[]
}
