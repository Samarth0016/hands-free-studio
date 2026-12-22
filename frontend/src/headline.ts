import { capitalise, stop, type Clock } from './format'
import type { AppState, CrewMember } from './types'

export interface Now {
  headline: string
  /** Same news without fast-changing detail, for screen readers and the tab title. */
  brief: string
  notes: string[]
  /** Which step of the colour script the page takes its colour from. */
  tone: string
}

/** Turns the state into one plain sentence and the few facts that explain it. */
export function describeNow(state: AppState, clock: Clock): Now {
  const { run, agents, schedule, setup } = state
  const first = agents[0]?.id ?? 'analyst'
  const last = agents.at(-1)?.id ?? 'uploader'
  const reached = agents.findLast((member) => member.status !== 'idle')?.id ?? first
  const working = agents.filter((member) => member.status === 'working')
  const missing = setup.some((item) => item.required && !item.ok)
  const nextCall = `${run || schedule.production.last ? 'Next' : 'First'} call ${clock.when(schedule.production.next)}`
  const attempt = run ? `Attempt ${run.attempt} of ${run.max_attempts}.` : ''
  const problem = run?.error ? stop(run.error) : ''
  const retryAt = run?.next_attempt_at ? clock.when(run.next_attempt_at) : ''

  const say = (headline: string, notes: string[], tone: string, brief = headline): Now => ({
    headline, brief, notes: notes.filter(Boolean), tone,
  })

  if (working.length > 0) {
    const lead = working.at(-1)!
    const started = lead.started_at ? `Started ${clock.since(lead.started_at)} ago.` : ''
    const inRun = run?.status === 'running'
    return say(
      working.length === 1 ? doing(lead) : `${list(working.map((member) => member.name))} are working`,
      [started, inRun ? attempt : '', inRun ? problem : ''],
      lead.id,
      `${list(working.map((member) => member.name))} working`,
    )
  }
  if (run?.status === 'running') return run.attempt ? say('Between steps', [attempt], reached) : say('Starting a new story', [], first)
  if (run?.status === 'retrying') {
    return say(retryAt ? `Trying again at ${retryAt}` : 'Trying again soon', [problem, attempt], reached)
  }
  if (run?.status === 'waiting') {
    return say(
      missing ? 'Waiting for setup' : retryAt ? `Paused until ${retryAt}` : 'Paused',
      [problem, retryAt && missing ? `Checks again at ${retryAt}.` : '', 'The run carries on by itself after that, and no attempt is used up.'],
      reached,
    )
  }
  if (run?.status === 'failed') {
    const day = clock.dayName(run.date)
    const failed = `${capitalise(day)}’s run failed`
    if (day === 'today') return say(failed, [problem, `${nextCall}, with a new story.`], 'failed')
    return say(nextCall, [`${/^\d/.test(day) ? `The run on ${day} failed` : failed}.`, problem], first)
  }
  if (missing) return say('Setup needed before the next run', [`${nextCall}.`], first)
  if (run && clock.dayName(run.date) === 'today') {
    return say(nextCall, [run.finished_at ? `Today’s run finished at ${clock.time(run.finished_at)}.` : 'Today’s run is finished.'], last)
  }
  return say(nextCall, [], first)
}

/** "Drafting 3 stories" -> "Writer is drafting 3 stories". Long or oddly shaped details stay out of the headline. */
function doing(member: CrewMember): string {
  const detail = member.detail.trim().replace(/[.…]+$/, '')
  const reads = /^[A-Z][a-z]+ing\b/.test(detail) && detail.length <= 60
  return reads ? `${member.name} is ${detail.charAt(0).toLowerCase()}${detail.slice(1)}` : `${member.name} is working`
}

const list = (names: string[]) => new Intl.ListFormat('en-GB').format(names)
