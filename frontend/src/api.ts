import type { AppState, PromptItem } from './types'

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

/** Starts a new video from script to upload, or carries on with a paused one. */
export const makeVideo = () => request<unknown>('/api/runs', { method: 'POST' })

export const fetchPrompts = () => request<PromptItem[]>('/api/prompts')

export const savePrompt = (agentId: string, prompt: string) =>
  request<PromptItem>(`/api/prompts/${agentId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt }),
  })

export const resetPrompt = (agentId: string) =>
  request<PromptItem>(`/api/prompts/${agentId}/reset`, { method: 'POST' })
