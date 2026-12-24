import { useState } from 'react'
import {
  deleteUnpostedVideo,
  postVideoNow,
  RejectedError,
  scheduleVideo,
  unscheduleVideo,
  uploadScheduledVideo,
} from '../api'
import { capitalise, type Clock } from '../format'
import type { AppState, ScheduleInput, ScheduledPost } from '../types'
import { Icon } from './Icon'
import { Question } from './Question'
import { ScheduleFields } from './ScheduleFields'
import './ScheduledPosts.css'

interface Props {
  state: AppState
  clock: Clock
  refresh: () => void
}

function defaultSchedule(clock: Clock): ScheduleInput {
  return {
    date: clock.todayDate(),
    start_time: '11:00',
    end_time: '11:30',
    visibility: 'public',
  }
}

/** App-side scheduled posts: hold videos locally and post automatically inside the selected window. */
export function ScheduledPosts({ state, clock, refresh }: Props) {
  const scheduled = state.scheduled ?? []
  const [composerOpen, setComposerOpen] = useState(false)
  const [playing, setPlaying] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [hashtags, setHashtags] = useState('#Shorts')
  const [windowInput, setWindowInput] = useState<ScheduleInput>(() => defaultSchedule(clock))
  const [uploading, setUploading] = useState(false)
  const [formError, setFormError] = useState('')

  function toggleComposer() {
    setComposerOpen((open) => !open)
    setFormError('')
  }

  async function handleUpload(event: React.FormEvent) {
    event.preventDefault()
    if (!file) {
      setFormError('Choose a video file (.mp4) to schedule.')
      return
    }
    if (!title.trim()) {
      setFormError('Enter a title for this video.')
      return
    }
    setUploading(true)
    setFormError('')
    try {
      await uploadScheduledVideo(file, {
        title: title.trim(),
        description: description.trim(),
        hashtags: hashtags.trim(),
        start_time: windowInput.start_time,
        end_time: windowInput.end_time,
        date: windowInput.date || undefined,
        visibility: windowInput.visibility,
      })
      setFile(null)
      setTitle('')
      setDescription('')
      setComposerOpen(false)
      refresh()
    } catch (error) {
      setFormError(error instanceof RejectedError ? error.message : 'Could not schedule this video. Try again.')
    } finally {
      setUploading(false)
    }
  }

  return (
    <section className="wrap scheduled" aria-labelledby="scheduled-title">
      <div className="scheduled-head">
        <div>
          <h2 id="scheduled-title">Scheduled posts</h2>
          <p className="scheduled-sub">
            Scheduled inside this app — videos stay here until your chosen time window, then post automatically.
          </p>
        </div>
        <button type="button" className="sched-add" onClick={toggleComposer}>
          {composerOpen ? 'Close' : '+ Schedule a video'}
        </button>
      </div>

      {composerOpen && (
        <form className="sched-form" onSubmit={handleUpload}>
          <div className="sched-form-grid">
            <label className="sched-field" htmlFor="sched-file">
              <span>Video file (.mp4)</span>
              <input
                id="sched-file"
                type="file"
                accept="video/mp4,video/*"
                onChange={(e) => {
                  const chosen = e.target.files?.[0] ?? null
                  setFile(chosen)
                  if (chosen && !title.trim()) {
                    setTitle(chosen.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').slice(0, 95))
                  }
                }}
              />
            </label>
            <label className="sched-field" htmlFor="sched-title">
              <span>Title</span>
              <input
                id="sched-title"
                type="text"
                maxLength={95}
                placeholder="Why does this happen?"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
            </label>
            <label className="sched-field" htmlFor="sched-desc">
              <span>Description (optional)</span>
              <input
                id="sched-desc"
                type="text"
                placeholder="Short caption for YouTube & Instagram"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </label>
            <label className="sched-field" htmlFor="sched-tags">
              <span>Hashtags</span>
              <input
                id="sched-tags"
                type="text"
                placeholder="#Shorts #Facts"
                value={hashtags}
                onChange={(e) => setHashtags(e.target.value)}
              />
            </label>
          </div>
          <ScheduleFields
            value={windowInput}
            onChange={setWindowInput}
            minDate={clock.todayDate()}
            idPrefix="upload-sched"
          />
          {formError && <p className="sched-error" role="alert">{formError}</p>}
          <div className="sched-form-actions">
            <button type="submit" className="sched-primary" disabled={uploading}>
              {uploading ? 'Saving video…' : 'Schedule post'}
            </button>
            <button type="button" className="sched-secondary" onClick={toggleComposer} disabled={uploading}>
              Cancel
            </button>
          </div>
        </form>
      )}

      {scheduled.length > 0 ? (
        <ul className="sched-list">
          {scheduled.map((item) => (
            <ScheduledCard
              key={item.id}
              item={item}
              clock={clock}
              playing={playing === item.id}
              onPlay={() => setPlaying(item.id)}
              refresh={refresh}
            />
          ))}
        </ul>
      ) : (
        !composerOpen && (
          <p className="sched-empty">
            No posts scheduled right now. Toggle <strong>Scheduled post</strong> above when creating a reel, or click <strong>+ Schedule a video</strong>.
          </p>
        )
      )}
    </section>
  )
}

function ScheduledCard({
  item,
  clock,
  playing,
  onPlay,
  refresh,
}: {
  item: ScheduledPost
  clock: Clock
  playing: boolean
  onPlay: () => void
  refresh: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [draft, setDraft] = useState<ScheduleInput>({
    date: item.scheduled_at ? clock.dateOf(item.scheduled_at) : clock.todayDate(),
    start_time: item.schedule_start ? clock.hhmm(item.schedule_start) : '11:00',
    end_time: item.schedule_end ? clock.hhmm(item.schedule_end) : '11:30',
    visibility: item.visibility,
  })

  async function saveEdit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await scheduleVideo(item.id, draft)
      setEditing(false)
      refresh()
    } catch (err) {
      setError(err instanceof RejectedError ? err.message : 'Could not update schedule.')
    } finally {
      setBusy(false)
    }
  }

  async function handlePostNow() {
    setBusy(true)
    setError('')
    try {
      await postVideoNow(item.id)
      refresh()
    } catch (err) {
      setError(err instanceof RejectedError ? err.message : 'Could not trigger upload right now.')
    } finally {
      setBusy(false)
    }
  }

  async function handleCancel() {
    setBusy(true)
    setError('')
    try {
      if (item.manual) {
        await deleteUnpostedVideo(item.id)
      } else {
        await unscheduleVideo(item.id)
      }
      refresh()
    } catch (err) {
      setError(err instanceof RejectedError ? err.message : 'Could not cancel this scheduled post.')
    } finally {
      setBusy(false)
    }
  }

  const windowText =
    item.schedule_start && item.schedule_end
      ? `${clock.time(item.schedule_start)} – ${clock.time(item.schedule_end)}`
      : ''

  return (
    <li className="sched-card">
      <div className="sched-poster poster">
        {playing && item.video ? (
          <video src={item.video} poster={item.poster} controls autoPlay playsInline />
        ) : item.video ? (
          <button type="button" onClick={onPlay} aria-label={`Play ${item.title}`}>
            {item.poster && <img src={item.poster} alt="" />}
            <Icon name="play" />
          </button>
        ) : (
          item.poster && <img src={item.poster} alt="" />
        )}
        {!playing && (
          <span className="tag sched-tag">
            <Icon name="clock" />
            {capitalise(item.visibility)}
          </span>
        )}
      </div>

      <div className="sched-body">
        <h3><Question text={item.title} /></h3>
        <p className="sched-time">
          <strong>Posts {clock.when(item.scheduled_at)}</strong>
          {windowText && <span> · Window: {windowText}</span>}
        </p>
        {(error || item.error) && <p className="sched-error" role="alert">{error || item.error}</p>}

        {editing ? (
          <form className="sched-inline" onSubmit={saveEdit}>
            <ScheduleFields value={draft} onChange={setDraft} minDate={clock.todayDate()} idPrefix={`edit-${item.id}`} />
            <div className="sched-actions">
              <button type="submit" className="sched-primary" disabled={busy}>Save time</button>
              <button type="button" className="sched-secondary" onClick={() => setEditing(false)} disabled={busy}>Back</button>
            </div>
          </form>
        ) : (
          <div className="sched-actions">
            <button type="button" className="sched-primary" onClick={handlePostNow} disabled={busy}>Post now</button>
            <button type="button" className="sched-secondary" onClick={() => setEditing(true)} disabled={busy}>Edit time</button>
            <button type="button" className="link sched-cancel" onClick={handleCancel} disabled={busy}>
              {item.manual ? 'Remove' : 'Cancel schedule'}
            </button>
          </div>
        )}
      </div>
    </li>
  )
}
