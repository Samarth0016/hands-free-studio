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
  saved_locally?: boolean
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
  youtube_publish_at?: string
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
}

export interface ModelActivity {
  latest: Partial<Record<'text' | 'speech', string>>
  models: { mode: 'text' | 'speech'; model: string; responses: number; limited: number }[]
}

export interface AppState {
  now: string
  timezone: string
  demo: boolean
  instagram_enabled?: boolean
  youtube_auto_schedule?: boolean
  model_usage?: ModelActivity | null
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
