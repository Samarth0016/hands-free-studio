import { useEffect, useState } from 'react'
import { Header } from './components/Header'
import { Hero } from './components/Hero'
import { Making } from './components/Making'
import { Prompts } from './components/Prompts'
import { Reels } from './components/Reels'
import { ScheduledPosts } from './components/ScheduledPosts'
import { makeClock } from './format'
import { OFFLINE, say } from './say'
import { useLiveState } from './useLiveState'

export default function App() {
  const { state, skew, offline, refresh } = useLiveState()
  const [promptsOpen, setPromptsOpen] = useState(false)

  const clock = state && makeClock(state.timezone, Date.now() + skew)
  const moment = offline ? OFFLINE : state && clock && say(state, clock)
  const making = moment?.making ? state?.run : null
  const name = state?.channel.name ?? 'SochaKabhi'

  useEffect(() => {
    document.title = making ? `${making.percent}% ${making.question || making.doing}` : name
  }, [making?.percent, making?.question, making?.doing, name])

  return (
    <>
      <Header channel={state?.channel ?? null} onPrompts={() => setPromptsOpen(true)} />
      <main>
        <Hero state={state} moment={moment} clock={clock} refresh={refresh} />
        {/* A paused reel keeps its scenes on the page. */}
        {!offline && state?.run && !state.run.finished_at && <Making run={state.run} />}
        {state && clock && <ScheduledPosts state={state} clock={clock} refresh={refresh} />}
        {state && clock && <Reels state={state} clock={clock} refresh={refresh} />}
      </main>
      {clock && <Prompts open={promptsOpen} onClose={() => setPromptsOpen(false)} offline={offline} clock={clock} />}
    </>
  )
}
