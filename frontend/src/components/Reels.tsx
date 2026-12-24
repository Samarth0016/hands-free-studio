import { useState } from 'react'
import { postVideoNow, RejectedError, scheduleVideo } from '../api'
import { capitalise, plural, tally, type Clock } from '../format'
import type { AppState, Reel, ScheduleInput } from '../types'
import { Icon } from './Icon'
import { Question } from './Question'
import { ScheduleFields } from './ScheduleFields'
import './Reels.css'

interface Props {
  state: AppState
  clock: Clock
  refresh: () => void
}

/** Every reel on the channel, newest first, with how it is doing. */
export function Reels({ state: { reels, totals, demo }, clock, refresh }: Props) {
  const [playing, setPlaying] = useState('')
  const most = Math.max(...reels.map((reel) => reel.views))
  return (
    <section className="wrap reels" aria-labelledby="reels-title">
      <div className="reels-head">
        <h2 id="reels-title">Your reels</h2>
        {totals.views > 0 && <p><strong>{tally(totals.views)}</strong> {totals.views === 1 ? 'view' : 'views'} in all</p>}
      </div>
      {reels.length ? (
        <ul className="wall">
          {reels.map((reel) => (
            <Card
              key={reel.id}
              reel={reel}
              clock={clock}
              demo={demo}
              best={reels.length > 2 && reel.views === most && most > 0}
              playing={playing === reel.id}
              onPlay={() => setPlaying(reel.id)}
              refresh={refresh}
            />
          ))}
        </ul>
      ) : (
        <p className="reels-none">Your first reel shows up here, and then how many people watch it.</p>
      )}
    </section>
  )
}

interface CardProps {
  reel: Reel
  clock: Clock
  demo: boolean
  best: boolean
  playing: boolean
  onPlay: () => void
  refresh: () => void
}

function Card({ reel, clock, demo, best, playing, onPlay, refresh }: CardProps) {
  const [scheduling, setScheduling] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [draft, setDraft] = useState<ScheduleInput>({
    date: clock.todayDate(),
    start_time: '11:00',
    end_time: '11:30',
    visibility: 'public',
  })
  const link = { href: `https://www.youtube.com/shorts/${reel.youtube_id}`, target: '_blank', rel: 'noreferrer' }
  const title = <Question text={reel.title} />
  const poster = reel.poster && <img src={reel.poster} alt="" loading="lazy" />
  const tag = tagOf(reel, best, demo)
  const more = [reel.likes > 0 && plural(reel.likes, 'like'), reel.watched !== null && `${Math.round(reel.watched)}% watched`].filter(Boolean)

  async function submitSchedule(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await scheduleVideo(reel.id, draft)
      setScheduling(false)
      refresh()
    } catch (err) {
      setError(err instanceof RejectedError ? err.message : 'Could not schedule this reel.')
    } finally {
      setBusy(false)
    }
  }

  async function handlePostNow() {
    setBusy(true)
    setError('')
    try {
      await postVideoNow(reel.id)
      refresh()
    } catch (err) {
      setError(err instanceof RejectedError ? err.message : 'Could not start upload.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <li className="reel">
      <div className="poster">
        {playing ? (
          <video src={reel.video} poster={reel.poster} controls autoPlay playsInline />
        ) : reel.video ? (
          <button type="button" onClick={onPlay} aria-label={`Play ${reel.title}`}>{poster}<Icon name="play" /></button>
        ) : (
          <a {...link} aria-label={`Watch ${reel.title} on YouTube`}>{poster}<Icon name="play" /></a>
        )}
        {tag && !playing && <span className="tag" data-best={best}>{tag === 'Private' && <Icon name="lock" />}{tag}</span>}
      </div>
      <h3>{reel.youtube_id ? <a {...link}>{title}</a> : title}</h3>
      {reel.youtube_id && <p className="reel-views"><strong>{tally(reel.views)}</strong> {reel.views === 1 ? 'view' : 'views'}</p>}
      <p className="reel-more">{more.length ? more.join(', ') : capitalise(clock.day(reel.made_at))}</p>
      {more.length > 0 && <p className="reel-more">{capitalise(clock.day(reel.made_at))}</p>}
      {reel.visibility === 'private' && (
        <a className="reel-publish" href={`https://studio.youtube.com/video/${reel.youtube_id}/edit`} target="_blank" rel="noreferrer">
          Make it public
        </a>
      )}
      {reel.instagram_url && (
        <>
          {reel.visibility === 'private' && ' · '}
          <a className="reel-publish" href={reel.instagram_url} target="_blank" rel="noreferrer">
            View on Instagram
          </a>
        </>
      )}
      {reel.can_schedule && (
        <div className="reel-sched">
          {scheduling ? (
            <form className="reel-sched-form" onSubmit={submitSchedule}>
              <ScheduleFields value={draft} onChange={setDraft} minDate={clock.todayDate()} idPrefix={`reel-${reel.id}`} />
              {error && <p className="sched-error" role="alert">{error}</p>}
              <div className="sched-actions">
                <button type="submit" className="sched-primary" disabled={busy}>Save</button>
                <button type="button" className="sched-secondary" onClick={() => setScheduling(false)} disabled={busy}>Cancel</button>
              </div>
            </form>
          ) : (
            <div className="reel-sched-links">
              <button type="button" className="link reel-publish" onClick={() => setScheduling(true)} disabled={busy}>
                Schedule post
              </button>
              {' · '}
              <button type="button" className="link reel-publish" onClick={handlePostNow} disabled={busy}>
                Post now
              </button>
              {error && <p className="sched-error" role="alert">{error}</p>}
            </div>
          )}
        </div>
      )}
    </li>
  )
}

function tagOf(reel: Reel, best: boolean, demo: boolean): string {
  if (reel.visibility === 'private' || reel.visibility === 'unlisted') return capitalise(reel.visibility)
  if (!reel.youtube_id && !demo) return 'Not on YouTube'
  return best ? 'Most watched' : ''
}
