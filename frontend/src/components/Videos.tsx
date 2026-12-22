import { useState } from 'react'
import { capitalise, count, duration, hindi, sentence, tally, type Clock } from '../format'
import type { Video } from '../types'
import { Icon } from './Icon'
import './Videos.css'

/** Videos arrive newest first; the parts of one story sit together in viewing order. */
function byStory(videos: Video[]): Video[][] {
  const groups = Map.groupBy(videos, (video) => `${video.date} ${video.series_title}`)
  return [...groups.values()].map((parts) => parts.toSorted((a, b) => a.part_label.localeCompare(b.part_label)))
}

export function Videos({ videos, clock }: { videos: Video[]; clock: Clock }) {
  const [playing, setPlaying] = useState<string | null>(null)
  return (
    <section className="wrap videos" aria-labelledby="videos-title">
      <h2 id="videos-title">Recent shorts</h2>
      {videos.length === 0 ? (
        <p className="empty">None yet. Finished shorts show up here, ready to play.</p>
      ) : (
        <div className="stories-made">
          {byStory(videos).map((parts) => (
            <article key={parts[0].part_key}>
              <h3 {...hindi(parts[0].series_title)}>{parts[0].series_title || 'Untitled story'}</h3>
              <p className="made-on">{capitalise(clock.dayName(parts[0].date))}</p>
              <div className="parts">
                {parts.map((video) => (
                  <Part
                    key={video.part_key}
                    video={video}
                    playing={playing === video.part_key}
                    onPlay={() => setPlaying(video.part_key)}
                  />
                ))}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}

function Part({ video, playing, onPlay }: { video: Video; playing: boolean; onPlay: () => void }) {
  const [broken, setBroken] = useState(false)
  const label = sentence(video.part_label)
  const poster = video.poster_url ? <img src={video.poster_url} alt="" loading="lazy" /> : null
  return (
    <div className="part">
      {playing && !broken ? (
        <video
          className="poster"
          src={video.file_url}
          poster={video.poster_url || undefined}
          aria-label={`${label}: ${video.title}`}
          controls
          autoPlay
          playsInline
          ref={(element) => element?.focus({ preventScroll: true })}
          onError={() => setBroken(true)}
        />
      ) : video.file_url && !broken ? (
        <button type="button" className="poster" onClick={onPlay} aria-label={`Play ${label}: ${video.title}`}>
          {poster}
          <span className="play">
            <Icon name="play" />
            {video.duration ? duration(video.duration) : 'Play'}
          </span>
        </button>
      ) : (
        <div className="poster">
          {poster}
          {(broken || !poster) && <span className="poster-note">{broken ? 'The file can’t be played.' : 'No picture yet'}</span>}
        </div>
      )}
      <p className="part-label">
        <strong>{label}</strong> <span>{sentence(video.status)}</span>
      </p>
      {video.title && <p className="part-title" {...hindi(video.title)}>{video.title}</p>}
      {video.youtube_url && (
        <dl className="stats">
          <Stat label="views" value={video.views} />
          <Stat label="likes" value={video.likes} />
          <Stat label="comments" value={video.comments} />
        </dl>
      )}
      <p className="part-links">
        {video.youtube_url && <Out href={video.youtube_url} name="YouTube" what={`${label}: ${video.title}`} />}
        {video.drive_url && <Out href={video.drive_url} name="Drive" what={`${label}: ${video.title}`} />}
      </p>
    </div>
  )
}

function Stat({ label, value }: { label: string; value: number | null }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd title={value === null ? undefined : count(value)}>{value === null ? '–' : tally(value)}</dd>
    </div>
  )
}

function Out({ href, name, what }: { href: string; name: string; what: string }) {
  return (
    <a href={href} target="_blank" rel="noreferrer">
      {name}
      <span className="visually-hidden">, {what}, opens in a new tab</span>
      <Icon name="out" />
    </a>
  )
}
