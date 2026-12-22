import { useEffect, useState } from 'react'
import { fetchState } from './api'
import type { AppState } from './types'

const LIVE = 2_000
const QUIET = 10_000
const OFFLINE = 4_000

export interface Live {
  state: AppState | null
  /** The backend's clock minus this device's clock, in ms. */
  skew: number
  offline: boolean
}

const isBusy = (state: AppState) =>
  state.run?.status === 'running' || state.agents.some((agent) => agent.status === 'working')

/** Polls /api/state: fast while something runs, slow otherwise, not at all while the tab is hidden. */
export function useLiveState(): Live {
  const [live, setLive] = useState<Live>({ state: null, skew: 0, offline: false })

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
        delay = isBusy(state) ? LIVE : QUIET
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

    const onVisibility = () => (document.hidden ? stop() : void poll())
    document.addEventListener('visibilitychange', onVisibility)
    onVisibility()
    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      stop()
    }
  }, [])

  return live
}
