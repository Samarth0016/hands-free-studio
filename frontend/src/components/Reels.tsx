import { useState } from 'react'
import { capitalise, plural, tally, type Clock } from '../format'
import type { AppState, Reel } from '../types'
import { Icon } from './Icon'
import { Question } from './Question'
import './Reels.css'

interface Props {
  state: AppState
  clock: Clock
}

/** Every reel on the channel, newest first, with how it is doing. */
export function Reels({ state: { reels, totals, demo }, clock }: Props) {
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
}

function Card({ reel, clock, demo, best, playing, onPlay }: CardProps) {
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
    </li>
  )
}

function tagOf(reel: Reel, best: boolean, demo: boolean): string {
  if (reel.visibility === 'private' || reel.visibility === 'unlisted') return capitalise(reel.visibility)
  if (!reel.youtube_id && !demo) return 'Not on YouTube'
  return best ? 'Most watched' : ''
}
