import { stop, type Clock } from './format'
import type { AppState } from './types'

export type Mood = 'curious' | 'watching' | 'happy' | 'worried' | 'asleep'

/** What the top of the page says at this moment. */
export interface Moment {
  mood: Mood
  headline: string
  text: string
  /** What is on the one button. '' when pressing it can't help. */
  button: string
  /** A reel is being made: the button shows how far it is. */
  making: boolean
}

const FRESH_HOURS = 12

export function say({ run, missing, demo, instagram_enabled, youtube_auto_schedule, visibility, series, usual_minutes, next_reel }: AppState, clock: Clock): Moment {
  const create = youtube_auto_schedule ? '' : demo ? 'Create a demo reel' : visibility === 'public' ? 'Create & publish' : 'Create & upload'
  const next = clock.when(next_reel)
  const place = series ? `Reel ${series.reel} of ${series.of} in ${series.name}.` : 'The first one of a new series.'
  const idle: Moment = {
    mood: 'curious',
    headline: `Next reel ${next}`,
    text: youtube_auto_schedule ? 'The studio makes and schedules reels in the background.' : `${place} Want it now? It takes about ${usual_minutes} minutes.`,
    button: create,
    making: false,
  }

  if (run?.status === 'running') {
    return {
      mood: 'watching',
      headline: run.question || (run.ideas.length ? 'Which kyun wins?' : 'Looking for the next kyun'),
      text: `${place} ${run.minutes_left > 1 ? `About ${run.minutes_left} minutes` : 'About a minute'} left. You can close this page, just keep the PC on.`,
      button: '',
      making: true,
    }
  }
  if (missing.length) {
    return {
      mood: 'worried',
      headline: missing.length > 1 ? `${missing.length} things to set up first` : 'One thing to set up first',
      text: 'Reels start by themselves once this is done.',
      button: '',
      making: false,
    }
  }
  if (run?.status === 'waiting') {
    return {
      ...idle,
      mood: 'asleep',
      headline: `Paused. Next try ${sameDay(run.goes_on_at, clock)}`,
      text: `${run.problem ? stop(run.problem) : 'Something outside the studio has to work again first.'} It goes on by itself.`,
      button: youtube_auto_schedule ? '' : 'Go on now',
    }
  }
  if (run?.status === 'retrying') {
    return {
      ...idle,
      mood: 'worried',
      headline: `That didn’t work. Next try ${sameDay(run.goes_on_at, clock)}`,
      text: `${run.problem ? `${stop(run.problem)} ` : ''}It goes on by itself.`,
      button: youtube_auto_schedule ? '' : 'Try now',
    }
  }
  if (youtube_auto_schedule) return idle
  if (!run?.finished_at || clock.hoursSince(run.finished_at) > FRESH_HOURS) return idle
  if (run.status === 'failed') {
    return {
      ...idle,
      mood: 'worried',
      headline: 'This reel didn’t work out',
      text: `${run.problem ? `${stop(run.problem)} ` : ''}The next one comes ${next}.`,
    }
  }
  if (run.saved_locally) {
    return {
      ...idle,
      mood: 'happy',
      headline: 'Your reel is ready',
      text: 'You can watch it in Your reels.',
    }
  }
  return {
    ...idle,
    mood: 'happy',
    headline: demo
      ? 'Your demo reel is ready'
      : instagram_enabled
        ? 'Your new reel is on YouTube & Instagram'
        : 'Your new reel is on YouTube',
    text: `The next one comes ${next}.`,
  }
}

export const OFFLINE: Moment = {
  mood: 'worried',
  headline: 'The studio isn’t answering',
  text: 'Is Docker Desktop running? This page comes back by itself.',
  button: '',
  making: false,
}

/** "at 9:41 AM", and with the day when it is not today. */
function sameDay(iso: string | null, clock: Clock): string {
  if (!iso) return 'in a moment'
  return clock.when(iso).replace(/^today /, '')
}
