import { useEffect, useRef, useState } from 'react'
import { askForNumbers, fetchState } from './api'
import type { AppState } from './types'

const LIVE = 2_000
const QUIET = 10_000
const OFFLINE = 4_000

interface Snapshot {
  state: AppState | null
  /** The backend's clock minus this device's clock, in ms. */
  skew: number
  offline: boolean
}

export interface Live extends Snapshot {
  /** Asks the backend right now instead of at the next poll. */
  refresh: () => void
}

/** Polls /api/state: fast while a reel is made, slow otherwise, not at all while the tab is hidden. */
export function useLiveState(): Live {
  const [live, setLive] = useState<Snapshot>({ state: null, skew: 0, offline: false })
  const pollNow = useRef(() => {})

  useEffect(() => {
    let timer: number | undefined
    let current: AbortController | undefined
    let misses = 0

    async function poll() {
      window.clearTimeout(timer)
      current?.abort()
      const mine = (current = new AbortController())
      let delay = OFFLINE
      try {
        const state = await fetchState(mine.signal)
        if (mine.signal.aborted) return
        misses = 0
        delay = state.run?.status === 'running' ? LIVE : QUIET
        setLive({ state, skew: Date.parse(state.now) - Date.now(), offline: false })
      } catch {
        if (mine.signal.aborted) return
        misses += 1
        // One dropped request is not news once the page has something to show.
        setLive((before) => ({ ...before, offline: misses > 1 || !before.state }))
      }
      timer = window.setTimeout(poll, delay)
    }

    function stop() {
      window.clearTimeout(timer)
      current?.abort()
    }

    pollNow.current = () => void poll()
    function onVisibility() {
      if (document.hidden) return stop()
      void poll()
      // Whoever comes back may have made a reel public in the meantime.
      askForNumbers().catch(() => {})
    }
    document.addEventListener('visibilitychange', onVisibility)
    onVisibility()
    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      stop()
    }
  }, [])

  return { ...live, refresh: () => pollNow.current() }
}
