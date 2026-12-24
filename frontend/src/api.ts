import type { AppState, PromptItem, ScheduleInput, ScheduledPost, Visibility } from './types'

/** The backend answered and said no; the message is written for the reader. */
export class RejectedError extends Error {}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const timeout = AbortSignal.timeout(10_000)
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout
  const response = await fetch(path, { ...init, signal })
  if (response.ok) return response.json()
  if (response.status === 422) {
    const body = await response.json().catch(() => null)
    throw new RejectedError(readDetail(body?.detail))
  }
  throw new Error(`${response.status} from ${path}`)
}

/** FastAPI sends a string for our own checks and a list for its schema checks. */
function readDetail(detail: unknown): string {
  if (typeof detail === 'string' && detail) return detail
  if (Array.isArray(detail) && typeof detail[0]?.msg === 'string') return detail[0].msg
  return 'The backend did not accept this.'
}

export const fetchState = (signal: AbortSignal) => request<AppState>('/api/state', { signal })

/** Makes a new reel from question to YouTube, or goes on with a paused one. Optionally schedules when to post it. */
export const makeReel = (schedule?: ScheduleInput) =>
  request<unknown>('/api/runs', {
    method: 'POST',
    ...(schedule
      ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ schedule }) }
      : {}),
  })

/** Uploads a local video file into the app and schedules it to post inside a time window. */
export async function uploadScheduledVideo(
  file: File,
  params: { title: string; start_time: string; end_time: string; date?: string; visibility: Visibility; description?: string; hashtags?: string },
): Promise<ScheduledPost> {
  const query = new URLSearchParams({
    title: params.title,
    start_time: params.start_time,
    end_time: params.end_time,
    visibility: params.visibility,
  })
  if (params.date) query.set('date', params.date)
  if (params.description) query.set('description', params.description)
  if (params.hashtags) query.set('hashtags', params.hashtags)
  const response = await fetch(`/api/scheduled/upload?${query.toString()}`, {
    method: 'POST',
    headers: { 'Content-Type': file.type || 'video/mp4' },
    body: file,
  })
  if (response.ok) return response.json()
  if (response.status === 422) {
    const body = await response.json().catch(() => null)
    throw new RejectedError(readDetail(body?.detail))
  }
  throw new Error(`${response.status} from /api/scheduled/upload`)
}

export const scheduleVideo = (partKey: string, schedule: ScheduleInput) =>
  request<ScheduledPost>(`/api/videos/${encodeURIComponent(partKey)}/schedule`, put(schedule))

export const postVideoNow = (partKey: string) =>
  request<unknown>(`/api/videos/${encodeURIComponent(partKey)}/post`, { method: 'POST' })

export const unscheduleVideo = (partKey: string) =>
  request<unknown>(`/api/videos/${encodeURIComponent(partKey)}/schedule`, { method: 'DELETE' })

export const deleteUnpostedVideo = (partKey: string) =>
  request<unknown>(`/api/videos/${encodeURIComponent(partKey)}`, { method: 'DELETE' })

/** Asks for fresh numbers from YouTube. They arrive with one of the next states. */
export const askForNumbers = () => request<unknown>('/api/numbers', { method: 'POST' })

const put = (body: unknown): RequestInit => ({
  method: 'PUT',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const saveVisibility = (visibility: Visibility) => request<unknown>('/api/visibility', put({ visibility }))

export const fetchPrompts = () => request<PromptItem[]>('/api/prompts')

export const savePrompt = (agentId: string, prompt: string) =>
  request<PromptItem>(`/api/prompts/${agentId}`, put({ prompt }))

export const resetPrompt = (agentId: string) =>
  request<PromptItem>(`/api/prompts/${agentId}/reset`, { method: 'POST' })
