import { useEffect, useState } from 'react'
import { makeVideo, RejectedError } from '../api'
import type { AppState } from '../types'
import './MakeVideo.css'

interface Props {
  state: AppState
  offline: boolean
  refresh: () => void
}

/** One press takes a new reel from the question to YouTube. */
export function MakeVideo({ state, offline, refresh }: Props) {
  const [sending, setSending] = useState(false)
  const [problem, setProblem] = useState('')
  const { label, note, ready } = offer(state)
  // Once the run moves on, what stopped the last press is old news.
  useEffect(() => setProblem(''), [state.run?.id, state.run?.status])

  const blocked = !ready || sending || offline

  async function press() {
    if (blocked) return
    setSending(true)
    setProblem('')
    try {
      await makeVideo()
    } catch (error) {
      setProblem(error instanceof RejectedError ? `${error.message}.` : 'The backend didn’t answer, so nothing may have started. Try again.')
    }
    refresh()
    setSending(false)
  }

  return (
    <div className="make">
      <button type="button" aria-disabled={blocked} aria-describedby="make-note" onClick={press}>{label}</button>
      <p id="make-note">{note}</p>
      {problem && <p className="make-problem" role="alert">{problem}</p>}
    </div>
  )
}

function offer({ run, setup, demo, privacy }: AppState): { label: string; note: string; ready: boolean } {
  if (run?.status === 'running') {
    const ending = demo ? 'Nothing reaches YouTube in demo mode.' : `The reel goes to YouTube as ${privacy} when it is ready.`
    return { label: 'Making a video', note: `${ending} You can close this page.`, ready: false }
  }
  if (setup.some((item) => item.required && !item.ok)) {
    return { label: 'Make and upload a video', note: 'Finish the setup below first.', ready: false }
  }
  if (run?.status === 'retrying' || run?.status === 'waiting') {
    return { label: 'Try again now', note: 'Carries on from where it stopped.', ready: true }
  }
  if (demo) return { label: 'Make a demo video', note: 'Films the sample reel with canned answers and uploads nothing.', ready: true }
  return {
    label: 'Make and upload a video',
    note: `Finds a new question, makes the reel and uploads it to YouTube as ${privacy}.`,
    ready: true,
  }
}
