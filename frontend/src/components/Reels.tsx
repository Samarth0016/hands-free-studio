import { useState, type FormEvent } from 'react'
import { RejectedError, scheduleOnYouTube } from '../api'
import { capitalise, plural, tally, type Clock } from '../format'
import type { AppState, Reel } from '../types'
import { Icon } from './Icon'
import { Question } from './Question'
import './Reels.css'

interface Props {
  state: AppState
  clock: Clock
  refresh: () => void
}

/** Every reel on the channel, newest first, with how it is doing. */
export function Reels({ state: { reels, totals, demo, timezone }, clock, refresh }: Props) {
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
              timezone={timezone}
              refresh={refresh}
              best={reels.length > 2 && reel.views === most && most > 0}
              playing={playing === reel.id}
              onPlay={() => setPlaying(reel.id)}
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
  timezone: string
  refresh: () => void
}

function Card({ reel, clock, demo, best, playing, onPlay, timezone, refresh }: CardProps) {
  const link = { href: `https://www.youtube.com/shorts/${reel.youtube_id}`, target: '_blank', rel: 'noreferrer' }
  const title = <Question text={reel.title} />
  const poster = reel.poster && <img src={reel.poster} alt="" loading="lazy" />
  const tag = tagOf(reel, best, demo)
  const more = [reel.likes > 0 && plural(reel.likes, 'like'), reel.watched !== null && `${Math.round(reel.watched)}% watched`].filter(Boolean)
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
          {reel.youtube_publish_at ? 'Open in YouTube Studio' : 'Make it public'}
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
      {!demo && reel.youtube_id && reel.visibility === 'private' &&
        <YouTubeSchedule reel={reel} clock={clock} timezone={timezone} refresh={refresh} />}
    </li>
  )
}

function YouTubeSchedule({ reel, clock, timezone, refresh }: Pick<CardProps, 'reel' | 'clock' | 'timezone' | 'refresh'>) {
  const [editing, setEditing] = useState(false)
  const [dateTime, setDateTime] = useState('')
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const publishAt = reel.youtube_publish_at

  function edit() {
    const time = publishAt ? new Date(publishAt) : null
    const date = time && new Intl.DateTimeFormat('en-CA', { timeZone: timezone }).format(time)
    const hour = time && new Intl.DateTimeFormat('en-GB', { timeZone: timezone, hour: '2-digit', minute: '2-digit' }).format(time)
    setDateTime(date && hour ? `${date}T${hour}` : '')
    setProblem('')
    setEditing(true)
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setProblem('')
    try {
      await scheduleOnYouTube(reel.id, dateTime)
      setEditing(false)
      refresh()
    } catch (error) {
      setProblem(error instanceof RejectedError ? error.message : 'Could not confirm the publish time. Check YouTube Studio before trying again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="youtube-schedule">
      {publishAt && <p>Publishes on YouTube {clock.when(publishAt)}</p>}
      {editing ? (
        <form onSubmit={save}>
          <p>YouTube will make this video public at the selected time.</p>
          <label>
            Publish time ({timezone})
            <input type="datetime-local" value={dateTime} onChange={(event) => setDateTime(event.target.value)} required disabled={busy} />
          </label>
          <div className="youtube-schedule-actions">
            <button className="link" type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save publish time'}</button>
            <button className="link" type="button" onClick={() => setEditing(false)} disabled={busy}>Cancel</button>
          </div>
          {problem && <p role="alert">{problem}</p>}
        </form>
      ) : (
        <button className="link" type="button" onClick={edit}>{publishAt ? 'Change publish time' : 'Schedule on YouTube'}</button>
      )}
    </div>
  )
}

function tagOf(reel: Reel, best: boolean, demo: boolean): string {
  if (reel.youtube_publish_at) return 'Scheduled'
  if (reel.visibility === 'private' || reel.visibility === 'unlisted') return capitalise(reel.visibility)
  if (!reel.youtube_id && !demo) return 'Not on YouTube'
  return best ? 'Most watched' : ''
}
