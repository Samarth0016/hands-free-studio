export type Visibility = 'private' | 'unlisted' | 'public'

export interface Scene {
  /** What is said in it. */
  text: string
  /** Address of the director's test picture, or '' while there is none. */
  picture: string
  /** The share that is filmed, 0 to 1. */
  filmed: number
}

export interface Run {
  id: number
  status: 'running' | 'retrying' | 'waiting' | 'done' | 'failed'
  started_at: string
  finished_at: string | null
  /** When a paused run tries again. */
  goes_on_at: string | null
  /** Set when this run's finished video is scheduled inside our app. */
  scheduled_at?: string | null
  schedule_missed?: boolean
  problem: string
  ideas: string[]
  question: string
  doing: string
  percent: number
  minutes_left: number
  scenes: Scene[]
}

export interface Reel {
  id: string
  title: string
  made_at: string
  youtube_id: string
  instagram_id?: string
  instagram_url?: string
  /** '' when it is not on YouTube. */
  visibility: Visibility | ''
  views: number
  likes: number
  /** Average percent watched, null until YouTube knows it. */
  watched: number | null
  /** Address of the file, or '' when it is only on YouTube. */
  video: string
  poster: string
  can_schedule?: boolean
  manual?: boolean
}

export interface ScheduledPost {
  id: string
  title: string
  description: string
  hashtags: string
  made_at: string
  schedule_start: string
  schedule_end: string
  scheduled_at: string
  visibility: Visibility
  error: string
  attempts: number
  video: string
  poster: string
  manual: boolean
}

export interface ScheduleInput {
  start_time: string
  end_time: string
  date?: string
  visibility: Visibility
}

export interface AppState {
  now: string
  timezone: string
  demo: boolean
  instagram_enabled?: boolean
  channel: { name: string; handle: string }
  /** Who can see new reels. */
  visibility: Visibility
  /** Where the next reel belongs, or the one that is being made. null when its series still has to be thought of. */
  series: { name: string; reel: number; of: number } | null
  /** What has to be set up before a reel can be made. */
  missing: { label: string; hint: string }[]
  next_reel: string
  usual_minutes: number
  /** The reel that is being made, or the last one. */
  run: Run | null
  /** Videos scheduled inside our app to post inside their chosen time window. */
  scheduled?: ScheduledPost[]
  /** Newest first. */
  reels: Reel[]
  totals: { reels: number; views: number }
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
  history: { version: number; prompt: string; created_at: string }[]
}
