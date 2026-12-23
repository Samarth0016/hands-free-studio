import { capitalise, clockTime, hindi, type Clock } from '../format'
import type { Now } from '../headline'
import type { AppState, Run, SetupItem } from '../types'
import { MakeVideo } from './MakeVideo'
import './NowPanel.css'

interface Props {
  state: AppState
  clock: Clock
  news: Now
  offline: boolean
  refresh: () => void
}

export function NowPanel({ state, clock, news, offline, refresh }: Props) {
  const missing = state.setup.filter((item) => !item.ok)
  return (
    <div className="wrap now">
      <section className="now-news" aria-labelledby="now-headline">
        <h2 id="now-headline">{news.headline}</h2>
        <p className="visually-hidden" role="status">{offline ? '' : news.brief}</p>
        {news.notes.length > 0 && <p className="now-notes">{news.notes.join(' ')}</p>}
        <MakeVideo state={state} offline={offline} refresh={refresh} />
        <Setup title="To fix" items={missing.filter((item) => item.required)} urgent />
        <Setup title="Optional, not set up" items={missing.filter((item) => !item.required)} />
      </section>
      <Reel run={state.run} clock={clock} callTime={clockTime(state.schedule.production.time)} />
    </div>
  )
}

function Setup({ title, items, urgent = false }: { title: string; items: SetupItem[]; urgent?: boolean }) {
  if (items.length === 0) return null
  return (
    <div className={urgent ? 'setup setup-urgent' : 'setup'}>
      <h3>{title}</h3>
      <ul>
        {items.map((item) => (
          <li key={item.key}>
            <strong>{item.label}</strong> <span>{item.hint}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Reel({ run, clock, callTime }: { run: Run | null; clock: Clock; callTime: string }) {
  if (!run) {
    return (
      <section className="now-reel">
        <h3>What happens at {callTime}</h3>
        <p>The crew below finds an everyday “why”, checks the answer, films it in 3D and uploads it as one short. It needs nothing from you.</p>
      </section>
    )
  }
  const day = clock.dayName(run.date)
  return (
    <section className="now-reel">
      <h3>{/^\d/.test(day) ? `Reel for ${day}` : `${capitalise(day)}’s reel`}</h3>
      {run.title ? (
        <>
          <p className="reel-title" {...hindi(run.title)}>{run.title}</p>
          <p {...hindi(run.question)}>{run.question}</p>
        </>
      ) : (
        <p>{run.status === 'failed' ? 'No script was picked.' : 'Not picked yet. The critic chooses it from the writer’s scripts.'}</p>
      )}
    </section>
  )
}
