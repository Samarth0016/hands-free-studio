import { useEffect, useState } from 'react'
import { Activity } from './components/Activity'
import { Crew } from './components/Crew'
import { NowPanel } from './components/NowPanel'
import { PromptEditor } from './components/PromptEditor'
import { Stories } from './components/Stories'
import { TopBar } from './components/TopBar'
import { Videos } from './components/Videos'
import { makeClock } from './format'
import { describeNow } from './headline'
import { useLiveState } from './useLiveState'
import { usePrompts } from './usePrompts'

export default function App() {
  const { state, skew, offline, refresh } = useLiveState()
  const prompts = usePrompts(offline)
  const [selected, setSelected] = useState('analyst')
  const now = useTicker() + skew

  const clock = state && makeClock(state.timezone, now)
  const news = state && clock && describeNow(state, clock)

  useEffect(() => {
    document.title = news ? `${offline ? 'Offline' : news.brief} – Shorts Swarm` : 'Shorts Swarm'
  }, [news?.brief, offline])

  if (!state || !clock || !news) {
    return (
      <main className="field loading" data-tone="analyst">
        <div className="wrap" role="status">
          <h1>{offline ? 'Can’t reach the backend' : 'Loading the call sheet'}</h1>
          {offline && <p>Nothing has loaded yet. This page keeps trying and fills in by itself once the backend answers.</p>}
        </div>
      </main>
    )
  }

  const item = prompts.items?.find((prompt) => prompt.agent_id === selected)

  return (
    <>
      <header className="field" data-tone={news.tone}>
        <TopBar state={state} clock={clock} offline={offline} />
        <NowPanel state={state} clock={clock} news={news} offline={offline} refresh={refresh} />
      </header>
      <main>
        <Crew
          tone={news.tone}
          crew={state.agents}
          clock={clock}
          underway={state.run !== null && ['running', 'retrying', 'waiting'].includes(state.run.status)}
          selected={selected}
          onSelect={setSelected}
          prompts={prompts}
        />
        {item ? (
          <PromptEditor key={item.agent_id} item={item} prompts={prompts} clock={clock} />
        ) : (
          <p className="wrap editor-missing" role="status">
            {offline ? 'Prompts load once the backend answers.' : 'Loading prompts'}
          </p>
        )}
        <Videos videos={state.videos} clock={clock} />
        <div className="wrap two-up">
          <Stories run={state.run} clock={clock} />
          <Activity events={state.events} crew={state.agents} clock={clock} />
        </div>
      </main>
    </>
  )
}

/** Moves "4 min ago" along between polls. */
function useTicker(): number {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 5_000)
    return () => window.clearInterval(timer)
  }, [])
  return now
}
