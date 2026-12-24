import { useEffect, useState } from 'react'
import { makeReel, RejectedError, saveVisibility } from '../api'
import type { Clock } from '../format'
import type { Moment } from '../say'
import type { AppState, ScheduleInput, Visibility } from '../types'
import { MakeButton } from './MakeButton'
import { Mascot } from './Mascot'
import { Question } from './Question'
import { ScheduleFields } from './ScheduleFields'
import './Hero.css'

interface Props {
  state: AppState | null
  moment: Moment | null
  clock: Clock | null
  refresh: () => void
}

/** The next reel: when it comes, or how far it is, and the button that makes one now. */
export function Hero({ state, moment, clock, refresh }: Props) {
  const [starting, setStarting] = useState(false)
  const [problem, setProblem] = useState('')
  const [near, setNear] = useState(false)
  const [scheduleOn, setScheduleOn] = useState(false)
  const [schedule, setSchedule] = useState<ScheduleInput>({
    date: '',
    start_time: '11:00',
    end_time: '11:30',
    visibility: 'public',
  })
  const making = starting || !!moment?.making
  const run = state?.run

  // The run shows up a moment after the button is pressed.
  useEffect(() => {
    if (moment?.making) setStarting(false)
  }, [moment?.making])

  async function press() {
    setStarting(true)
    setProblem('')
    try {
      await makeReel(scheduleOn ? schedule : undefined)
      refresh()
      window.setTimeout(() => setStarting(false), 6_000)
    } catch (error) {
      setStarting(false)
      setProblem(error instanceof RejectedError ? `${error.message}.` : 'The studio didn’t answer. Try again in a moment.')
      refresh()
    }
  }

  return (
    <section className="wrap hero" data-making={making} aria-label="Next reel">
      <Mascot mood={starting || (near && moment?.mood === 'curious') ? 'watching' : (moment?.mood ?? 'curious')} />
      {moment && (
        <div className="hero-words">
          <h1>
            {moment.headline.split(/(?<=\.) /).map((sentence) => <span key={sentence}><Question text={sentence} /></span>)}
          </h1>
          <p className="hero-text">
            {moment.mood === 'happy' && state && <NewReel state={state} />}
            <Commands text={moment.text} />
          </p>
          {!making && state && moment.mood === 'worried' && !!state.missing.length && (
            <ul className="hero-missing">
              {state.missing.map((item) => (
                <li key={item.label}><strong>{item.label}</strong><Commands text={item.hint} /></li>
              ))}
            </ul>
          )}
          {(moment.button || making) && state && (
            <>
              <MakeButton
                label={scheduleOn && !making && moment.button ? 'Create & schedule' : moment.button}
                progress={making ? { doing: (!starting && run?.doing) || 'Starting', percent: starting ? 0 : (run?.percent ?? 0) } : null}
                onPress={press}
                onNear={setNear}
              />
              {problem && !making && <p className="hero-problem" role="alert">{problem}</p>}
              {!making && moment.button && clock && (
                <div className="hero-schedule">
                  <div className="hero-mode" role="group" aria-label="When to post">
                    <button type="button" aria-pressed={!scheduleOn} onClick={() => setScheduleOn(false)}>
                      Post right away
                    </button>
                    <button type="button" aria-pressed={scheduleOn} onClick={() => setScheduleOn(true)}>
                      Scheduled post
                    </button>
                  </div>
                  {scheduleOn && (
                    <div className="hero-schedule-box">
                      <ScheduleFields value={schedule} onChange={setSchedule} minDate={clock.todayDate()} idPrefix="hero-sched" />
                      <p className="hero-schedule-note">
                        Filming starts now. Leave the date blank to use the next available posting window.
                      </p>
                    </div>
                  )}
                </div>
              )}
              {!scheduleOn && <WhoCanSee state={state} refresh={refresh} />}
            </>
          )}
          <p className="visually-hidden" role="status">{moment.making ? run?.doing : ''}</p>
        </div>
      )}
    </section>
  )
}

/** What to do with the reel that was just finished. */
function NewReel({ state }: { state: AppState }) {
  const [reel] = state.reels
  if (!reel?.youtube_id && !reel?.instagram_url) return null
  return (
    <>
      {reel.youtube_id && (
        <>
          <a href={`https://www.youtube.com/shorts/${reel.youtube_id}`} target="_blank" rel="noreferrer">Watch it</a>
          {reel.visibility === 'private' && (
            <>
              {' or '}
              <a href={`https://studio.youtube.com/video/${reel.youtube_id}/edit`} target="_blank" rel="noreferrer">make it public</a>
            </>
          )}
        </>
      )}
      {reel.instagram_url && (
        <>
          {reel.youtube_id ? ' · ' : ''}
          <a href={reel.instagram_url} target="_blank" rel="noreferrer">Watch on Instagram</a>
        </>
      )}
      {'. '}
    </>
  )
}

/** Who can see new reels, as a sentence with its opposite next to it. */
function WhoCanSee({ state, refresh }: { state: AppState; refresh: () => void }) {
  const [wanted, setWanted] = useState<Visibility | null>(null)
  const [failed, setFailed] = useState(false)
  const now = wanted ?? state.visibility
  useEffect(() => setWanted(null), [state.visibility])
  if (state.demo) return <p className="hero-who">This is the demo mode, nothing is uploaded.</p>

  async function change(to: Visibility) {
    setWanted(to)
    setFailed(false)
    try {
      await saveVisibility(to)
      refresh()
    } catch {
      setWanted(null)
      setFailed(true)
    }
  }

  return (
    <p className="hero-who">
      {now === 'public' ? 'Everyone can see new reels right away. ' : now === 'unlisted' ? 'Only people with the link can see new reels. ' : 'Only you can see new reels on YouTube. '}
      <button type="button" className="link" onClick={() => change(now === 'public' ? 'private' : 'public')}>
        {now === 'public' ? 'Keep them private instead' : 'Publish them right away instead'}
      </button>
      {state.instagram_enabled && ' Instagram Reels are published publicly.'}
      {failed && <span role="alert"> That wasn’t saved, the studio didn’t answer.</span>}
    </p>
  )
}

/** Puts a command in the text on a line of its own, where it can be copied. */
function Commands({ text }: { text: string }) {
  return text.split(/(docker compose [\w\s-]*\w)\.?/).map((part, index) => (index % 2 ? <code key={index}>{part}</code> : part))
}
